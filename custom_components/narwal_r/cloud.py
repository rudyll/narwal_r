"""Opt-in, read-only access to Narwal's cloud cleaning schedules."""

from __future__ import annotations

import asyncio
from datetime import datetime
import json
import re
from typing import Any
from zoneinfo import ZoneInfo

from aiohttp import ClientError, ClientSession
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

CONF_CONNECTION_TYPE = "connection_type"
CONNECTION_CLOUD = "cloud"
CLOUD_HOSTS = {
    "cn": "cn-app.narwaltech.com",
    "us": "us-app.narwaltech.com",
    "eu": "eu-app.narwaltech.com",
    "il": "il-app.narwaltech.com",
}
LOGIN_PATH = "/user-authentication-server/v2/login/loginByEmail"
PHONE_LOGIN_PATH = "/user-authentication-server/v2/login/loginByPw"
REFRESH_PATH = "/user-authentication-server/v1/token/refresh"
DEVICES_PATH = "/user-device-platform-server/device-info/getDeviceInfoList"
SCHEDULES_PATH = "/sweeper-schedule-app-server/v2/schedule/getScheduleTaskList"
QUICK_TASKS_PATH = "/sweeper-map-scheme-app-server/v2/map/getTaskList"


class CloudError(Exception):
    """The Narwal cloud request did not complete successfully."""


class CloudAuthError(CloudError):
    """The account has to be authenticated again."""


class NarwalCloudClient:
    """Call only the chosen regional host with credentials held in memory."""

    def __init__(
        self, session: ClientSession, region: str, refresh_token: str = "",
        *, access_token: str = "", account_uuid: str = "",
    ) -> None:
        self._session = session
        self._region = region
        self._host = CLOUD_HOSTS[region]
        self.access_token = access_token
        self.account_uuid = account_uuid
        self._refresh_token = refresh_token

    @property
    def session_tokens(self) -> dict[str, str]:
        """Return only the values needed to resume the user-authorized session."""
        return {
            "access_token": self.access_token,
            "account_uuid": self.account_uuid,
            "refresh_token": self._refresh_token,
        }

    async def _request(
        self, method: str, path: str, *, body: dict | None = None,
        params: dict | None = None, authenticated: bool = False,
    ) -> Any:
        headers = {}
        if self._region == "cn":
            headers.update(country_code="CN", language_code="zh_CN", isMainland="true")
        if authenticated:
            headers["Auth-Token"] = self.access_token
            if self.account_uuid:
                headers["UUID"] = self.account_uuid
            if params and "device_id" in params:
                headers["did"] = params["device_id"]
            if params and "product_id" in params:
                headers["Aiot-Application-Id"] = params["product_id"]
        try:
            async with self._session.request(
                method, f"https://{self._host}{path}", json=body, params=params,
                headers=headers, timeout=15, allow_redirects=False,
            ) as response:
                if response.status in (401, 403):
                    raise CloudAuthError
                if response.status != 200:
                    raise CloudError
                payload = await response.json()
        except (ClientError, TimeoutError, ValueError):
            raise CloudError from None
        if not isinstance(payload, dict):
            raise CloudError
        if str(payload.get("err_code")) in ("130105", "100202400", "100202600"):
            raise CloudAuthError
        if str(payload.get("code")) != "0":
            raise CloudError
        return payload.get("result", payload.get("data"))

    def _set_tokens(self, result: Any) -> None:
        if not isinstance(result, dict):
            raise CloudAuthError
        token = result.get("token")
        refresh = result.get("refresh_token") or result.get("refreshToken")
        if not isinstance(token, str) or not token:
            raise CloudAuthError
        if isinstance(refresh, str) and refresh:
            self._refresh_token = refresh
        if isinstance(uuid := result.get("uuid"), str) and uuid:
            self.account_uuid = uuid
        self.access_token = token

    async def async_login(self, account: str, password: str) -> None:
        """Exchange credentials for a session without keeping the password."""
        if self._region == "cn" and (
            phone := re.fullmatch(r"(?:\+86|0086)?(1[0-9]{10})", account)
        ):
            result = await self._request("POST", PHONE_LOGIN_PATH, body={
                "area_code": "86",
                "mobile": phone.group(1),
                "password": password,
                "last_login_system": 3,
                "terminal_brand": "Home Assistant",
                "terminal_device_name": "Home Assistant",
                "app_language": "zh_CN",
                "source": 1,
            })
        else:
            result = await self._request("POST", LOGIN_PATH, body={"email": account, "password": password})
        self._set_tokens(result)

    async def _refresh(self) -> None:
        if not self._refresh_token:
            raise CloudAuthError
        self._set_tokens(await self._request(
            "POST", REFRESH_PATH, body={"refreshToken": self._refresh_token}
        ))

    async def _get(self, path: str, params: dict | None = None) -> Any:
        if not self.access_token:
            await self._refresh()
        try:
            return await self._request("GET", path, params=params, authenticated=True)
        except CloudAuthError:
            await self._refresh()
            return await self._request("GET", path, params=params, authenticated=True)

    async def async_devices(self) -> dict[str, tuple[str, str]]:
        """Get device names and product keys from the signed-in account."""
        result = await self._get(DEVICES_PATH)
        devices = result.get("deviceInfoList") if isinstance(result, dict) else None
        if not isinstance(devices, list):
            raise CloudError
        return {
            device["deviceId"]: (device["productId"], str(device.get("robotName") or "Narwal"))
            for device in devices
            if isinstance(device, dict)
            and isinstance(device.get("deviceId"), str) and device["deviceId"]
            and isinstance(device.get("productId"), str) and device["productId"]
        }

    async def async_schedules(self, device_id: str, product_id: str, timezone: str) -> list[dict]:
        """List scheduled cleaning tasks, excluding video cruises and account metadata."""
        offset = datetime.now(ZoneInfo(timezone)).utcoffset()
        minutes = int(offset.total_seconds()) // 60 if offset is not None else 0
        hours, remainder = divmod(abs(minutes), 60)
        offset_name = f"UTC{'-' if minutes < 0 else '+'}{hours}"
        if remainder:
            offset_name += f":{remainder:02d}"
        result = await self._get(SCHEDULES_PATH, {
            "device_id": device_id, "product_id": product_id, "timezone": offset_name,
        })
        schedules = result.get("scheduled_cleaning_tasks") if isinstance(result, dict) else None
        if not isinstance(schedules, dict):
            raise CloudError

        items = []
        for schedule_id, schedule in schedules.items():
            if not isinstance(schedule, dict) or not isinstance(task := schedule.get("task"), dict):
                continue
            extra = task.get("extra")
            name = None
            if isinstance(extra, str):
                try:
                    metadata = json.loads(extra)
                except ValueError:
                    metadata = None
                if isinstance(metadata, dict) and isinstance(metadata.get("taskName"), str):
                    name = metadata["taskName"]
            items.append({
                "id": schedule_id,
                "name": name,
                "enabled": schedule.get("enable"),
                "cron": schedule.get("cron"),
                "map_id": task.get("mapId"),
            })
        return items

    async def async_quick_tasks(self, device_id: str, product_id: str) -> list:
        """Read App shortcuts for the selected robot using the verified CN route."""
        result = await self._get(QUICK_TASKS_PATH, {
            "device_id": device_id, "product_id": product_id,
        })
        if not isinstance(result, list):
            raise CloudError
        return result


class NarwalCloudConnection:
    """Track the selected robot and save any rotated session tokens."""

    def __init__(self, hass: HomeAssistant, client: NarwalCloudClient, entry: ConfigEntry) -> None:
        self._hass = hass
        self._client = client
        self._entry = entry
        self._lock = asyncio.Lock()

    async def async_read(self, timezone: str) -> list[dict[str, Any]]:
        return await self._async_read(self._client.async_schedules, timezone)

    async def async_quick_tasks(self) -> list:
        return await self._async_read(self._client.async_quick_tasks)

    async def _async_read(self, read, *args) -> list:
        async with self._lock:
            data = self._entry.data
            try:
                return await read(data["device_id"], data["product_key"], *args)
            finally:
                if (
                    any(data.get(key) != val for key, val in self._client.session_tokens.items())
                    and self._hass.config_entries.async_get_entry(self._entry.entry_id) is self._entry
                ):
                    self._hass.config_entries.async_update_entry(
                        self._entry, data={**data, **self._client.session_tokens}
                    )
