"""Import App quick tasks as local, device-scoped room presets."""

from __future__ import annotations

import asyncio
from hashlib import sha256
from typing import TypedDict

from homeassistant.core import HomeAssistant
from homeassistant.helpers.singleton import singleton
from homeassistant.helpers.storage import Store

from .const import DOMAIN
from .narwal_client.const import ROOM_CLEAN_MODES, ROOM_CLEAN_WATER_LEVELS
from .narwal_client.models import RoomCleaning

CLOUD_MODES = {
    f"CLEAN_MODE_{mode.upper()}": mode for mode in ROOM_CLEAN_MODES
} | {"CLEAN_MODE_SWEEP_MOP_SYNC": "sweep_and_mop"}
CLOUD_WATER_LEVELS = {
    f"MOP_HUMIDITY_{level.upper()}": level for level in ROOM_CLEAN_WATER_LEVELS
}
CLOUD_PASS_FIELDS = {
    "sweep": "sweepTime", "mop": "mopTime", "sweep_and_mop": "sweepMopSyncTime",
}


class ImportedPreset(TypedDict):
    """A snapshot executable through the local robot connection."""

    name: str
    device_id: str
    product_key: str
    map_id: int
    map_created_at: int
    mode: str
    rooms: list[RoomCleaning]


def normalize_map_time(timestamp: int) -> int:
    """Express map creation times in seconds on both transports."""
    return timestamp // 1000 if timestamp >= 10**12 else timestamp


def parse_quick_task(row: dict, device_id: str, product_key: str) -> ImportedPreset:
    """Convert the supported App fields without guessing unknown settings."""
    if row["device_id"] != device_id or row["product_id"] != product_key:
        raise ValueError
    name, map_id, map_time = row["task_name"], row["map_id"], row["map_generate_time"]
    task = row["sweeper_scheme_task"]["cleanTask"]
    if (
        not isinstance(name, str) or not name.strip()
        or type(map_id) is not int or map_id <= 0 or task["mapId"] != map_id
        or type(map_time) is not int or map_time <= 0
        or any(task.get("option", {}).values())
        or not isinstance(items := task["items"], list) or not items
    ):
        raise ValueError

    ordered_rooms = {}
    room_ids = set()
    modes = set()
    for item in items:
        order, zone, params = item["order"], item["zone"], item["param"]
        room_id = zone["zoneId"]
        if (
            type(order) is not int or order <= 0 or order in ordered_rooms
            or zone["zoneType"] != "ZONE_TYPE_ROOM"
            or type(room_id) is not int or room_id <= 0 or room_id in room_ids
            or params.get("enableSmartMode")
            or params.get("fanLevel", "FAN_LEVEL_NORMAL") != "FAN_LEVEL_NORMAL"
            or params.get("mopStrengthLevel", "MOP_STRENGTH_LEVEL_NORMAL") != "MOP_STRENGTH_LEVEL_NORMAL"
            or params.get("overlapLevel", "OVERLAP_LEVEL_NORMAL") != "OVERLAP_LEVEL_NORMAL"
        ):
            raise ValueError
        mode = CLOUD_MODES[params["mode"]]
        water_level = CLOUD_WATER_LEVELS.get(params.get("mopHumidity"))
        if water_level is None and mode != "sweep":
            raise ValueError
        passes = {
            phase: params[CLOUD_PASS_FIELDS[phase]] for phase in ROOM_CLEAN_MODES[mode][2]
        }
        if any(type(value) is not int or not 1 <= value <= 3 for value in passes.values()):
            raise ValueError
        ordered_rooms[order] = {
            "room_id": room_id, "water_level": water_level or "normal", "passes": passes,
        }
        room_ids.add(room_id)
        modes.add(mode)
    if len(modes) != 1:
        raise ValueError
    return {
        "name": name, "device_id": device_id, "product_key": product_key,
        "map_id": map_id, "map_created_at": normalize_map_time(map_time),
        "mode": modes.pop(), "rooms": [ordered_rooms[order] for order in sorted(ordered_rooms)],
    }


class PresetStore:
    """Persist imported snapshots independently of the optional cloud entry."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._store = Store[dict[str, ImportedPreset]](
            hass, 1, f"{DOMAIN}.imported_presets", private=True, atomic_writes=True,
        )
        self._lock = asyncio.Lock()

    async def async_import(self, rows: list, device_id: str, product_key: str) -> dict:
        imported = {}
        skipped = []
        for row in rows:
            name = row.get("task_name") if isinstance(row, dict) else None
            try:
                source_id = row["id"]
                if type(source_id) is not int or source_id <= 0:
                    raise ValueError
                preset = parse_quick_task(row, device_id, product_key)
            except (KeyError, TypeError, ValueError, AttributeError):
                skipped.append({"name": name if isinstance(name, str) else None,
                                "reason": "unsupported_quick_task"})
                continue
            identity = sha256(f"{product_key}/{device_id}/{source_id}".encode()).hexdigest()[:16]
            imported[identity] = preset

        async with self._lock:
            if imported:
                existing = await self._store.async_load() or {}
                updated = {**existing, **imported}
                if updated != existing:
                    await self._store.async_save(updated)

        return {
            "imported": [
                {"preset_id": key, "name": preset["name"], "map_id": preset["map_id"],
                 "mode": preset["mode"], "rooms": preset["rooms"]}
                for key, preset in imported.items()
            ],
            "skipped": skipped,
        }

    async def async_get(self, preset_id: str) -> ImportedPreset | None:
        async with self._lock:
            return (await self._store.async_load() or {}).get(preset_id)


@singleton(f"{DOMAIN}.preset_store")
def async_get_preset_store(hass: HomeAssistant) -> PresetStore:
    """Return the shared storage and lock for this HA instance."""
    return PresetStore(hass)
