"""Local room-cleaning protocol regression tests."""

from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock

import blackboxprotobuf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "custom_components" / "narwal_r"))
from narwal_client import NarwalClient
from narwal_client.models import MapData


class RoomPresetTests(unittest.IsolatedAsyncioTestCase):
    async def test_task_targets_rooms_on_the_explicit_map(self):
        client = NarwalClient("127.0.0.1")
        client.send_command = AsyncMock()
        for mode, task_type, room_mode, pass_fields in (
            ("sweep", 1, 2, ("5",)),
            ("mop", 2, 3, ("6",)),
            ("sweep_then_mop", 3, 5, ("5", "6")),
            ("sweep_and_mop", 4, 4, ("7",)),
        ):
            with self.subTest(mode=mode):
                await client.start_rooms(
                    [9, 3], map_id=12, mode=mode, water_level="wet", passes=2
                )
                command = client.send_command.await_args
                self.assertEqual(command.args, ("clean/start_clean",))
                payload, _ = blackboxprotobuf.decode_message(command.kwargs["payload"])
                task = payload["1"]
                self.assertEqual(task["1"], 12)
                self.assertEqual(task["5"], task_type)
                self.assertEqual(
                    task["2"],
                    [
                        {
                            "1": {"1": 1, "2": room_id},
                            "2": {
                                "1": room_mode,
                                "2": 2,
                                "3": 1,
                                "4": 3,
                                **dict.fromkeys(pass_fields, 2),
                                "8": 1,
                            },
                            "3": order,
                        }
                        for order, room_id in enumerate((9, 3), start=1)
                    ],
                )

    async def test_invalid_target_never_starts_a_fallback_clean(self):
        client = NarwalClient("127.0.0.1")
        client.send_command = AsyncMock()
        for map_id, rooms in ((12, []), (0, [9]), (12, [0])):
            with self.subTest(map_id=map_id, rooms=rooms), self.assertRaises(ValueError):
                await client.start_rooms(rooms, map_id=map_id)
        client.send_command.assert_not_awaited()

    async def test_distinct_room_settings_encode_in_one_local_task(self):
        client = NarwalClient("127.0.0.1")
        client.send_command = AsyncMock()
        await client.start_room_settings([
            {"room_id": 9, "water_level": "normal", "passes": {"sweep": 2, "mop": 1}},
            {"room_id": 3, "water_level": "wet", "passes": {"sweep": 1, "mop": 3}},
        ], map_id=12, mode="sweep_then_mop")
        client.send_command.assert_awaited_once()
        payload, _ = blackboxprotobuf.decode_message(client.send_command.await_args.kwargs["payload"])
        self.assertEqual(
            [(item["1"]["2"], item["2"]["4"], item["2"]["5"], item["2"]["6"])
             for item in payload["1"]["2"]],
            [(9, 2, 2, 1), (3, 3, 1, 3)],
        )

    def test_map_id_comes_from_get_map(self):
        self.assertEqual(MapData.from_response({"2": {"1": 12}}).map_id, 12)
        self.assertEqual(MapData.from_response({"2": {"1": "12"}}).map_id, 0)
        self.assertEqual(MapData.from_response({"2": {}}).map_id, 0)
