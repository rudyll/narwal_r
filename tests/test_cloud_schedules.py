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
    from custom_components.narwal_r.presets import parse_quick_task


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

    def test_quick_task_preserves_room_order_water_and_independent_pass_counts(self):
        def room(room_id, order, water, sweep, mop):
            return {
                "order": order,
                "zone": {"zoneId": room_id, "zoneType": "ZONE_TYPE_ROOM"},
                "param": {"mode": "CLEAN_MODE_SWEEP_THEN_MOP", "mopHumidity": water,
                          "sweepTime": sweep, "mopTime": mop},
            }

        task = {
            "task_name": "房间清洁", "device_id": "robot", "product_id": "product",
            "map_id": 17, "map_generate_time": 1750000000000,
            "sweeper_scheme_task": {"cleanTask": {"mapId": 17, "items": [
                room(5, 2, "MOP_HUMIDITY_WET", 1, 3),
                room(9, 1, "MOP_HUMIDITY_NORMAL", 2, 1),
            ]}},
        }
        preset = parse_quick_task(task, "robot", "product")
        self.assertEqual(preset["map_created_at"], 1750000000)
        self.assertEqual(preset["rooms"], [
            {"room_id": 9, "water_level": "normal", "passes": {"sweep": 2, "mop": 1}},
            {"room_id": 5, "water_level": "wet", "passes": {"sweep": 1, "mop": 3}},
        ])
        with self.assertRaises(ValueError):
            parse_quick_task(task, "other-robot", "product")
        task["sweeper_scheme_task"]["cleanTask"]["items"][0]["zone"]["zoneType"] = "ZONE_TYPE_REGION"
        with self.assertRaises(ValueError):
            parse_quick_task(task, "robot", "product")
