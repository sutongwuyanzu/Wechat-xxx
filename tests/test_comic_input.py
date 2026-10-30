import unittest
from datetime import date

from comic_input import prepare_transcript
from groupbrief_core import DataValidationError, period_bounds


class ComicInputTests(unittest.TestCase):
    def test_text_order_aliases_prefix_and_unread_media(self):
        day = date(2026, 10, 26)
        start, end = period_bounds(day)
        def row(seq, when, sender, kind, content):
            return {"sort_seq": seq, "create_time": when, "sender_username": sender,
                    "type": kind, "content": content}
        rows = [row(2, start + 2, "id_b", "文本", "id_b:\n第二条"),
                row(1, start + 1, "id_a", "文本", "第一条"),
                row(3, start + 3, "id_a", "语音", "[语音]"),
                row(4, end, "id_a", "文本", "次日")]
        result = prepare_transcript(rows, day)
        self.assertEqual([m["text"] for m in result["messages"]], ["第一条", "第二条"])
        self.assertEqual([m["sender"] for m in result["messages"]], ["群友1", "群友2"])
        self.assertEqual(result["skipped_types"], {"语音": 1})

    def test_unreadable_or_excess_text_fails(self):
        day = date(2026, 10, 26)
        start, _ = period_bounds(day)
        row = {"sort_seq": 1, "create_time": start, "sender_username": "a",
               "type": "文本", "content": "测试文字"}
        with self.assertRaises(DataValidationError):
            prepare_transcript([row], day, max_characters=2)
        row["content"] = "[文本]"
        with self.assertRaises(DataValidationError):
            prepare_transcript([row], day)


if __name__ == "__main__":
    unittest.main()
