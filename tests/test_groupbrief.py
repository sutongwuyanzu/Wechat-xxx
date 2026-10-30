import unittest
from datetime import date

from groupbrief_core import DataValidationError, build_stats, period_bounds
from groupbrief_v2 import _read_all


class GroupBriefCoreTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2026, 10, 25)
        self.start, self.end = period_bounds(self.day)

    def row(self, local_id, created, sender="member_a", kind="文本"):
        return {
            "shard": "message_0.db",
            "local_id": local_id,
            "sort_seq": local_id,
            "create_time": created,
            "sender_username": sender,
            "type": kind,
        }

    def stats(self, rows, names=None):
        return build_stats(
            group_name="测试群",
            group_id="test@chatroom",
            day=self.day,
            rows=rows,
            member_names=names or {"member_a": "甲", "member_b": "乙"},
        )

    def test_date_boundaries_system_filter_and_rank_sum(self):
        rows = [
            self.row(1, self.start - 1),
            self.row(2, self.start),
            self.row(3, self.end - 1, "member_b", "图片"),
            self.row(4, self.end, "member_b"),
            self.row(5, self.start + 5, "", "系统消息"),
        ]
        report = self.stats(rows)
        self.assertEqual(report["day_rows"], 3)
        self.assertEqual(report["system_messages_excluded"], 1)
        self.assertEqual(report["message_count"], 2)
        self.assertEqual(report["speaker_count"], 2)
        self.assertEqual(sum(x["count"] for x in report["ranking"]), 2)
        self.assertEqual(sum(report["hourly_counts"]), 2)

    def test_same_nickname_does_not_merge_senders(self):
        report = self.stats(
            [
                self.row(1, self.start, "member_a"),
                self.row(2, self.start + 1, "member_b"),
            ],
            {"member_a": "同名", "member_b": "同名"},
        )
        self.assertEqual(report["speaker_count"], 2)
        self.assertEqual(len({x["name"] for x in report["ranking"]}), 2)

    def test_duplicate_and_unknown_sender_fail(self):
        row = self.row(1, self.start)
        with self.assertRaises(DataValidationError):
            self.stats([row, dict(row)])
        with self.assertRaises(DataValidationError):
            self.stats([self.row(2, self.start, "")])

    def test_fingerprint_independent_of_input_order(self):
        rows = [
            self.row(1, self.start),
            self.row(2, self.start + 1, "member_b"),
        ]
        self.assertEqual(
            self.stats(rows)["fingerprint"],
            self.stats(list(reversed(rows)))["fingerprint"],
        )
        self.assertNotEqual(
            self.stats(rows)["fingerprint"],
            self.stats(rows, {"member_a": "改名后", "member_b": "乙"})["fingerprint"],
        )
        self.assertNotEqual(
            self.stats(rows)["fingerprint"],
            self.stats(rows + [self.row(3, self.end + 1)])["fingerprint"],
        )

    def test_reads_once_without_silent_limit(self):
        rows = [self.row(i + 1, self.start + i) for i in range(5)]
        calls = []

        class FakeDB:
            def get_messages(self, group_id, limit, offset):
                calls.append((group_id, limit, offset))
                return rows[offset : offset + limit]

        self.assertEqual(len(_read_all(FakeDB(), "test@chatroom", 10)), 5)
        self.assertEqual(calls, [("test@chatroom", 11, 0)])
        with self.assertRaises(DataValidationError):
            _read_all(FakeDB(), "test@chatroom", 4)


if __name__ == "__main__":
    unittest.main()
