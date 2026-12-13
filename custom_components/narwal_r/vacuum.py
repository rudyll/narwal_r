"""Vacuum entity for Narwal robot vacuum."""

from __future__ import annotations

import asyncio
import logging

from typing import Any

from homeassistant.components.vacuum import (
    StateVacuumEntity,
    VacuumActivity,
    VacuumEntityFeature,
)

try:
    from homeassistant.components.vacuum import Segment
except ImportError:
    Segment = None  # HA < 2026.3 — room cleaning unavailable
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import NarwalConfigEntry
from .const import CONF_PRODUCT_KEY, DOMAIN, FAN_SPEED_LIST, FAN_SPEED_MAP
from .coordinator import NarwalCoordinator
from .entity import NarwalEntity
from .narwal_client import (
    NarwalCommandError,
    NarwalConnectionError,
    WorkingStatus,
)
from .narwal_client.models import MapData
from .presets import async_get_preset_store, normalize_map_time

_LOGGER = logging.getLogger(__name__)

WORKING_STATUS_TO_ACTIVITY: dict[WorkingStatus, VacuumActivity] = {
    WorkingStatus.DOCKED: VacuumActivity.DOCKED,
    WorkingStatus.CHARGED: VacuumActivity.DOCKED,
    WorkingStatus.STANDBY: VacuumActivity.IDLE,
    WorkingStatus.CLEANING: VacuumActivity.CLEANING,
    WorkingStatus.CLEANING_ALT: VacuumActivity.CLEANING,
    WorkingStatus.ERROR: VacuumActivity.ERROR,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NarwalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Narwal vacuum entity."""
    coordinator = entry.runtime_data
    async_add_entities([NarwalVacuum(coordinator)])


class NarwalVacuum(NarwalEntity, StateVacuumEntity):
    """Representation of a Narwal robot vacuum."""

    _attr_translation_key = "vacuum"
    _attr_supported_features = (
        VacuumEntityFeature.STATE
        | VacuumEntityFeature.START
        | VacuumEntityFeature.STOP
        | VacuumEntityFeature.PAUSE
        | VacuumEntityFeature.RETURN_HOME
        | VacuumEntityFeature.FAN_SPEED
        | VacuumEntityFeature.LOCATE
    ) | (VacuumEntityFeature.CLEAN_AREA if Segment is not None else VacuumEntityFeature(0))
    _attr_fan_speed_list = FAN_SPEED_LIST

    def __init__(self, coordinator: NarwalCoordinator) -> None:
        """Initialize the vacuum entity."""
        super().__init__(coordinator)
        self._attr_unique_id = coordinator.config_entry.data["device_id"]
        self._last_fan_speed: str | None = None
        self._room_start_lock = asyncio.Lock()

    @property
    def activity(self) -> VacuumActivity:
        """Return the current vacuum activity."""
        state = self.coordinator.data
        if state is None:
            return VacuumActivity.IDLE
        is_cleaning_state = state.working_status in (
            WorkingStatus.CLEANING, WorkingStatus.CLEANING_ALT,
        )
        # is_paused (field 3.2) stays stale after docking — only trust
        # during cleaning states. Paused takes priority over returning
        # since the robot physically stops when paused mid-return.
        if state.is_paused and is_cleaning_state:
            return VacuumActivity.PAUSED
        # Check returning before cleaning — robot keeps working_status=CLEANING
        # while navigating back to dock (field 3.7=1 indicates returning)
        if state.is_returning:
            return VacuumActivity.RETURNING
        if state.is_cleaning:
            return VacuumActivity.CLEANING
        if state.is_docked:
            return VacuumActivity.DOCKED
        return WORKING_STATUS_TO_ACTIVITY.get(
            state.working_status, VacuumActivity.IDLE
        )

    @property
    def fan_speed(self) -> str | None:
        """Return the current fan speed.

        The robot protocol does not broadcast the active fan speed setting,
        so we track the last value set via the integration. Returns None
        until the user sets a fan speed for the first time.
        """
        return self._last_fan_speed

    # Timeout for action commands (start/stop/return) — robot may need
    # time to load map, plan route, etc., especially after waking.
    _ACTION_TIMEOUT = 10.0

    async def _ensure_awake(self) -> None:
        """Wake the robot if it is not broadcasting.

        Sends a wake burst and waits for broadcasts. If the robot doesn't
        respond, the command is still attempted — it may work even without
        a wake confirmation (e.g., shallow sleep).
        """
        client = self.coordinator.client
        if not client.robot_awake:
            _LOGGER.debug("Robot not awake — sending wake burst")
            await client.wake(timeout=10.0)

    async def async_start(self) -> None:
        """Start or resume cleaning."""
        await self._ensure_awake()
        state = self.coordinator.data
        # is_paused stays stale after docking — only trust it during cleaning
        is_cleaning = state and state.working_status in (
            WorkingStatus.CLEANING, WorkingStatus.CLEANING_ALT,
        )
        if is_cleaning and state.is_paused:
            await self.coordinator.client.resume(timeout=self._ACTION_TIMEOUT)
        else:
            resp = await self.coordinator.client.start()
            _LOGGER.info(
                "Start command response: code=%s, success=%s",
                resp.result_code, resp.success,
            )
            if not resp.success:
                _LOGGER.warning(
                    "Start command did not succeed (code=%s) — robot may not have started",
                    resp.result_code,
                )

    async def async_stop(self, **kwargs) -> None:
        """Stop cleaning."""
        await self._ensure_awake()
        resp = await self.coordinator.client.stop()
        _LOGGER.info("Stop response: code=%s, success=%s", resp.result_code, resp.success)

    async def async_pause(self) -> None:
        """Pause cleaning."""
        resp = await self.coordinator.client.pause()
        _LOGGER.info("Pause response: code=%s, success=%s", resp.result_code, resp.success)

    async def async_return_to_base(self, **kwargs) -> None:
        """Return to the dock."""
        await self._ensure_awake()
        resp = await self.coordinator.client.return_to_base(timeout=self._ACTION_TIMEOUT)
        _LOGGER.info(
            "Return-to-base response: code=%s, success=%s",
            resp.result_code, resp.success,
        )
        if not resp.success:
            _LOGGER.warning(
                "Return-to-base did not succeed (code=%s)", resp.result_code,
            )

    async def async_locate(self, **kwargs) -> None:
        """Locate the vacuum — robot says 'Robot is here'."""
        await self._ensure_awake()
        await self.coordinator.client.locate()

    async def async_set_fan_speed(self, fan_speed: str, **kwargs) -> None:
        """Set the fan speed."""
        level = FAN_SPEED_MAP.get(fan_speed)
        if level is not None:
            await self.coordinator.client.set_fan_speed(level)
            self._last_fan_speed = fan_speed
            self.async_write_ha_state()

    # --- Segment API (HA 2026.3 room-specific cleaning) ---

    @staticmethod
    def _map_segments(map_data: MapData) -> list[Segment]:
        """Scope room selections to their floor even when room IDs are reused."""
        if not map_data.map_id:
            return []
        return [
            Segment(
                id=f"{map_data.map_id}:{room.room_id}",
                name=room.display_name,
                group="Rooms" if room.category == 1 else "Utility" if room.category == 2 else None,
            )
            for room in map_data.rooms
            if room.room_id > 0
        ]

    async def async_get_segments(self) -> list[Segment]:
        """Return map-scoped rooms, including cached labels while asleep."""
        if Segment is None:
            return []
        state = self.coordinator.data
        if state is None or state.map_data is None:
            return list(self.last_seen_segments or [])
        return self._map_segments(state.map_data)

    async def async_clean_preset(
        self, areas: list[str], mode: str, water_level: str, passes: int
    ) -> None:
        """Start a local preset using Home Assistant's existing area mappings."""
        entry = self.registry_entry
        mapping = entry.options.get("vacuum", {}).get("area_mapping", {}) if entry else {}
        missing = [area for area in areas if not mapping.get(area)]
        if missing:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="preset_unmapped_areas",
                translation_placeholders={"areas": ", ".join(missing)},
            )
        segment_ids = list(dict.fromkeys(
            segment for area in areas for segment in mapping[area]
        ))
        await self.async_clean_segments(
            segment_ids, mode=mode, water_level=water_level, passes=passes
        )

    async def async_run_imported_preset(self, preset_id: str) -> None:
        """Execute a saved snapshot locally after verifying the robot and map."""
        preset = await async_get_preset_store(self.hass).async_get(preset_id)
        client = self.coordinator.client
        if (
            preset is None or preset["device_id"] != client.device_id
            or preset["product_key"] != self.coordinator.config_entry.data.get(CONF_PRODUCT_KEY)
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="imported_preset_wrong_device"
            )
        async with self._room_start_lock:
            try:
                await self._ensure_awake()
                map_data = await client.get_map()
                if (
                    map_data.map_id != preset["map_id"]
                    or normalize_map_time(map_data.created_at) != preset["map_created_at"]
                    or not {room["room_id"] for room in preset["rooms"]}.issubset(
                        room.room_id for room in map_data.rooms
                    )
                ):
                    raise ServiceValidationError(
                        translation_domain=DOMAIN, translation_key="imported_preset_map_changed"
                    )
                response = await client.start_room_settings(
                    preset["rooms"], map_id=preset["map_id"], mode=preset["mode"],
                )
            except (NarwalCommandError, NarwalConnectionError) as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="preset_communication_error"
                ) from err
            if not response.success:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="preset_start_rejected",
                    translation_placeholders={"code": str(response.result_code)},
                )

    async def async_clean_segments(
        self,
        segment_ids: list[str],
        *,
        mode: str = "sweep_and_mop",
        water_level: str = "wet",
        passes: int = 1,
        **kwargs: Any,
    ) -> None:
        """Start room cleaning only when all selected rooms match the active map."""
        if not segment_ids or any(":" not in segment_id for segment_id in segment_ids):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="preset_map_changed"
            )
        client = self.coordinator.client
        async with self._room_start_lock:
            try:
                await self._ensure_awake()
                map_data = await client.get_map()
                original_names = {
                    segment.id: segment.name for segment in self.last_seen_segments or []
                }
                current_names = {
                    segment.id: segment.name for segment in self._map_segments(map_data)
                }
                if any(
                    segment not in current_names
                    or current_names[segment] != original_names.get(segment)
                    for segment in segment_ids
                ):
                    raise ServiceValidationError(
                        translation_domain=DOMAIN, translation_key="preset_map_changed"
                    )
                room_ids = [
                    int(segment.split(":", 1)[1])
                    for segment in dict.fromkeys(segment_ids)
                ]
                response = await client.start_rooms(
                    room_ids,
                    map_id=map_data.map_id,
                    mode=mode,
                    water_level=water_level,
                    passes=passes,
                )
            except (NarwalCommandError, NarwalConnectionError) as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="preset_communication_error"
                ) from err
            if not response.success:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="preset_start_rejected",
                    translation_placeholders={"code": str(response.result_code)},
                )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self._check_segment_changes()
        super()._handle_coordinator_update()

    def _check_segment_changes(self) -> None:
        """Detect segment changes and raise repair issue if needed.

        Compares current room data against last_seen_segments (managed by HA).
        If rooms have changed (added, removed, or renamed), creates a repair
        issue so the user can update their segment-to-area mappings.
        """
        last = getattr(self, "last_seen_segments", None)
        if last is None:
            return  # No mapping configured yet
        state = self.coordinator.data
        if state is None or state.map_data is None:
            return
        if not state.map_data.map_id:
            return
        current_set = {(s.id, s.name) for s in self._map_segments(state.map_data)}
        last_set = {(s.id, s.name) for s in last}
        if current_set != last_set:
            _LOGGER.info(
                "Segment change detected: %d -> %d rooms",
                len(last_set), len(current_set),
            )
            self.async_create_segments_issue()
