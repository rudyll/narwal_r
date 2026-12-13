"""Read-only cloud results must not expose video schedules or unrelated data."""

from importlib import import_module
from importlib.util import find_spec
import unittest
from unittest.mock import AsyncMock

if find_spec("homeassistant"):
    import_module("homeassistant")
    from custom_components.narwal_r.cloud import (
        CloudAuthError,
        CloudError,
        NarwalCloudClient,
        PHONE_LOGIN_PATH,
    )


@unittest.skipUnless(find_spec("homeassistant"), "requires Home Assistant Core")
class CloudScheduleTests(unittest.IsolatedAsyncioTestCase):
    async def test_mainland_phone_session_with_no_refresh_token(self):
        client = NarwalCloudClient(AsyncMock(), "cn")
        client._request = AsyncMock(return_value={"token": "access", "uuid": "account"})

        await client.async_login("+8610000000000", "test-password")

        request = client._request.await_args
        self.assertEqual(request.args, ("POST", PHONE_LOGIN_PATH))
        self.assertEqual(request.kwargs["body"]["mobile"], "10000000000")
        self.assertEqual(request.kwargs["body"]["area_code"], "86")
        self.assertEqual(client.session_tokens, {
            "access_token": "access", "account_uuid": "account", "refresh_token": "",
        })

        client._request.side_effect = CloudAuthError
        with self.assertRaises(CloudAuthError):
            await client.async_devices()
        self.assertEqual(client._request.await_count, 2)

    async def test_read_only_result_is_scoped_to_the_selected_robot(self):
        client = NarwalCloudClient(AsyncMock(), "cn")
        client._get = AsyncMock(return_value={
            "scheduled_cleaning_tasks": {
                "kitchen": {
                    "enable": False,
                    "cron": "0 0 18 * * ?",
                    "task": {"mapId": 7, "extra": '{"taskName":"清洗厨房","token":"private"}'},
                },
            },
            "scheduled_video_cruise_tasks": {"video": {}},
            "account": "private",
        })
        results = await client.async_schedules("robot", "product", "Asia/Shanghai")
        self.assertEqual(results, [{
            "id": "kitchen", "name": "清洗厨房", "enabled": False,
            "cron": "0 0 18 * * ?", "map_id": 7,
        }])
        client._get.assert_awaited_once_with(
            "/sweeper-schedule-app-server/v2/schedule/getScheduleTaskList",
            {"device_id": "robot", "product_id": "product", "timezone": "UTC+8"},
        )

    async def test_wrong_response_is_distinct_from_no_schedules(self):
        client = NarwalCloudClient(AsyncMock(), "cn")
        client._get = AsyncMock(return_value={"scheduled_video_cruise_tasks": {}})
        with self.assertRaises(CloudError):
            await client.async_schedules("robot", "product", "Asia/Shanghai")
        client._get.return_value = {"scheduled_cleaning_tasks": {}}
        self.assertEqual(await client.async_schedules("robot", "product", "Asia/Shanghai"), [])
