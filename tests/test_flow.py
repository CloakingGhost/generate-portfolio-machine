"""서비스 흐름 시험: 입력 통합, 탈락 숨김, 1분 대본, 예상 면접 규칙. AI를 부르지 않는다(가짜 응답)."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

import core  # noqa: E402
import fake_llm  # noqa: E402
import fixtures  # noqa: E402
import flow  # noqa: E402
import llm  # noqa: E402

CAPTURE = [("image/png", b"fake")]


def fake(calls=None):
    def call(task, system, user, schema, model=None, images=()):
        if calls is not None:
            calls.append(task)
        return fake_llm.respond(task, system, user, schema)
    return mock.patch.object(llm, "call", side_effect=call)


class Analyze(unittest.TestCase):
    def run_analyze(self):
        calls = []
        with fake(calls):
            out = flow.analyze("", CAPTURE, "### 경험 1: 지어낸 경험")
        return out, calls

    def test_rejected_experience_is_nowhere(self):
        out, _ = self.run_analyze()
        dumped = json.dumps(out, ensure_ascii=False)
        self.assertNotIn(fake_llm.REJECTED_TITLE, dumped)
        self.assertNotIn("MT", dumped)
        self.assertEqual(len(out["cards"]), len(fake_llm.EXPERIENCES) - 1)
        # 몇 개를 걸렀는지 알 수 있는 칸도 두지 않는다.
        self.assertEqual(set(out), {"job", "reqs", "decomposition", "profile", "cards"})

    def test_job_and_experience_in_one_run(self):
        out, calls = self.run_analyze()
        for task in ("L1", "L2a", "L3", "L4", "L5"):
            self.assertIn(task, calls)
        self.assertEqual([r["text"] for r in out["reqs"]], fake_llm.REQS)
        self.assertTrue(all(c["matches"] for c in out["cards"]))

    def test_cards_split_into_complete_and_incomplete(self):
        out, _ = self.run_analyze()
        done = [c for c in out["cards"] if not core.missing_slots(c)]
        self.assertEqual(len(done), 2)
        self.assertEqual(len(out["cards"]) - len(done), 1)

    def test_bad_link_stops_before_ai(self):
        with mock.patch.object(llm, "call", side_effect=AssertionError("AI를 부르면 안 됨")):
            with self.assertRaises(flow.InputError):
                flow.read_job("https://example.com/job/1", [])

    def test_select_cards(self):
        a = fixtures.card(id="a", matches=[{"req_id": "R1", "score": 3}], top=3, total=3, process=80)
        b = fixtures.card(id="b", matches=[{"req_id": "R1", "score": 2}], top=2, total=2, process=90)
        gone = fixtures.card(id="x", title="탈락", matches=[], top=0, total=0, process=0)
        self.assertEqual([c["id"] for c in core.select_cards([b, gone, a])], ["a", "b"])
        self.assertEqual(len(core.select_cards([a, b], limit=1)), 1)



if __name__ == "__main__":
    unittest.main()
