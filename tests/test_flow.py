"""서비스 흐름 시험: 입력 통합, 탈락 숨김, 1분 대본, 예상 면접 규칙. AI를 부르지 않는다(가짜 응답)."""
import itertools
import json
import random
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
import interview  # noqa: E402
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


class Script(unittest.TestCase):
    def test_length_is_counted_without_spaces_and_bold(self):
        self.assertEqual(core.script_len("**캐시** 를 골랐습니다"), 8)
        # 1분에 소리 내어 읽는 양: 초당 4.5~6자 안팎
        self.assertGreaterEqual(core.SCRIPT_MIN, 240)
        self.assertLessEqual(core.SCRIPT_MAX, 380)

    def test_unknown_number_sentence_is_dropped(self):
        card = fixtures.card()
        text = "결론부터 말씀드리면 **8초 → 2초**로 줄였습니다. 사용자가 **500명** 늘었습니다. 좌석 120개를 한 번에 읽었습니다."
        out, problems = core.check_script(text, card)
        self.assertNotIn("500", out)
        self.assertIn("8초 → 2초", out)
        self.assertIn("120개", out)
        self.assertTrue(any("500" in p for p in problems))

    def test_short_and_no_bold_are_reported(self):
        out, problems = core.check_script("캐시를 골랐습니다.", fixtures.card())
        self.assertTrue(any(p.startswith("짧음") for p in problems))
        self.assertTrue(any("볼드" in p for p in problems))

    def test_good_script_is_one_call_and_in_range(self):
        card = fixtures.card()
        calls = []
        with fake(calls):
            out = core.make_script(card, [{"id": "R1", "text": "응답 속도 개선"}], [])
        self.assertEqual(calls, ["L10"])
        self.assertEqual(out["notes"], [])
        self.assertTrue(core.SCRIPT_MIN <= out["chars"] <= core.SCRIPT_MAX)
        self.assertGreaterEqual(len(core.BOLD.findall(out["text"])), 2)
        self.assertNotIn(core.SCRIPT_GUIDE, out["text"])  # 안내는 본문이 아니라 ⓘ에만
        self.assertEqual((out["card_id"], out["rev"]), (card["id"], card["rev"]))

    def test_bad_first_draft_is_rewritten_once(self):
        good = fake_llm.respond("L10", "", f"[카드] {json.dumps(core._facts(fixtures.card()), ensure_ascii=False)}", None)
        with mock.patch.object(llm, "call", side_effect=[{"text": "캐시를 골랐습니다."}, good]) as call:
            out = core.make_script(fixtures.card(), [], [])
        self.assertEqual(call.call_count, 2)
        self.assertEqual(call.call_args_list[1].args[0], "L10b")
        self.assertIn("짧음", call.call_args_list[1].args[2])
        self.assertEqual(out["notes"], [])


def run_interview(pair, decide):
    """decide(차례 번호) → 그 답이 부족한가. 묻는 사람 순서를 돌려준다."""
    turns = []
    while (who := interview.next_asker(pair, turns, bool(turns) and decide(len(turns)))) is not None:
        turns.append({"agent": who, "question": "q", "answer": "a"})
    return [t["agent"] for t in turns]


class MockInterview(unittest.TestCase):
    def test_pair_is_two_random_agents(self):
        seen = set()
        for seed in range(40):
            pair = interview.pick_pair(random.Random(seed))
            self.assertEqual(len(set(pair)), 2)
            self.assertTrue(set(pair) <= set(interview.agents.AGENTS))
            seen.update(pair)
        self.assertEqual(seen, set(interview.agents.AGENTS))
        self.assertEqual(interview.pick_pair(random.Random(7)), interview.pick_pair(random.Random(7)))

    def test_rules_hold_for_every_answer_pattern(self):
        pair = ["planner", "number"]
        for mask in range(2 ** interview.MAX_TURNS):
            order = run_interview(pair, lambda n: bool(mask >> (n - 1) & 1))
            self.assertTrue(interview.MIN_TURNS <= len(order) <= interview.MAX_TURNS, order)
            self.assertEqual(order[0], pair[0])  # 먼저 뽑힌 사람부터
            self.assertEqual(set(order), set(pair))  # 둘 다 최소 1번
            streak = max(len(list(g)) for _, g in itertools.groupby(order))
            self.assertLessEqual(streak, interview.MAX_STREAK)

    def test_follow_up_keeps_same_interviewer(self):
        pair = ["senior", "people"]
        self.assertEqual(run_interview(pair, lambda n: False), ["senior", "people", "senior"])
        self.assertEqual(run_interview(pair, lambda n: True), ["senior", "senior", "senior", "people", "people"])
        self.assertEqual(run_interview(pair, lambda n: n == 1), ["senior", "senior", "people"])

    def test_quit_keeps_only_answered(self):
        state = interview.new(random.Random(1))
        state["turns"] = [{"agent": state["pair"][0], "question": "q1", "answer": "답"}]
        state["current"] = {"agent": state["pair"][1], "question": "q2", "follow_up": False}
        interview.quit_(state)
        self.assertTrue(state["done"])
        self.assertIsNone(state["current"])
        self.assertEqual([t["question"] for t in interview.answered(state)], ["q1"])

    def test_feedback_matches_answered_turns(self):
        turns = [{"agent": "planner", "question": "q", "answer": "a"}] * 2
        pf = {"project": "p", "proficiency": [], "blocks": []}
        with mock.patch.object(llm, "call", return_value={"items": [{"intent": "i", "improve": "m"}]}):
            from agents import mock_feedback
            out = mock_feedback(turns, pf, [], [])
        self.assertEqual(len(out), 2)  # 모델이 덜 줘도 차례 수에 맞춘다
        self.assertEqual(out[1], {"intent": "", "improve": ""})


if __name__ == "__main__":
    unittest.main()
