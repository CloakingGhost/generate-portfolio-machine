"""개발자 보기(판단 근거) 시험: 판정 추적(trace), 표시용 데이터, 예전 저장본, 탈락 숨김, 토글 조건. AI를 부르지 않는다."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

import agents  # noqa: E402
import core  # noqa: E402
import devview  # noqa: E402
import fake_llm  # noqa: E402
import fixtures  # noqa: E402
import flow  # noqa: E402
import llm  # noqa: E402
import ncs  # noqa: E402

KEY = list(ncs.ELEMENTS)[0]          # 첫 요소(모양만 쓴다)
IDS = ncs.ELEMENTS[KEY]["ids"]       # 수행준거 3개 + 지식·기술·태도
CRIT = [i for i in IDS if ncs.ITEMS[i]["field"] == "수행준거"]
OTHER = [i for i in IDS if ncs.ITEMS[i]["field"] != "수행준거"]


def verify_reply(kept_ids, dropped_ids):
    reviews = [{"item_id": i, "keep": True, "grade": "직접" if n % 2 else "부분", "objection": f"반박 {i}"}
               for n, i in enumerate(kept_ids)]
    reviews += [{"item_id": i, "keep": False, "grade": "인접", "objection": f"다른 일 {i}"} for i in dropped_ids]
    reviews += [{"item_id": kept_ids[0], "keep": False, "grade": "인접", "objection": "중복"},   # 같은 ID 두 번
                {"item_id": "99-99.9.9", "keep": True, "grade": "직접", "objection": "후보에 없는 ID"}]
    return {"reviews": reviews, "level1": "개념을 앎", "level2": "직접 만듦", "level3": "판단과 확인까지", "gap_note": "배포는 설명 안 됨"}


def decompose_with(cand, verified):
    def call(task, system, user, schema, model=None, images=()):
        return {"L2a": cand, "L2b": verified}[task]
    with mock.patch.object(llm, "call", side_effect=call):
        return core._decompose_one({"id": "R1", "text": "지어낸 요건: 서비스 API를 설계하고 개발한 경험"})


CAND = {"type": "수행", "actions": ["API를 설계함", "시험함"], "element_ids": [f"[{KEY}]"], "keywords": ["설계"],
        "core_terms": [], "angles": ["선택 이유"]}


class Trace(unittest.TestCase):
    def test_trace_records_all_kept_and_does_not_change_links(self):
        kept_ids = CRIT + OTHER[:3]          # 6개를 남기면 4개만 연결된다
        item = decompose_with(dict(CAND), verify_reply(kept_ids, OTHER[3:5]))
        t = item["trace"]
        self.assertEqual(t["element_ids"], [f"[{KEY}]"])
        self.assertEqual(t["keywords"], ["설계"])
        self.assertGreaterEqual(t["offered"], len(IDS))
        self.assertEqual(t["judged"], len(kept_ids) + 2)  # 중복과 후보 밖 ID는 판정 수에서 뺀다
        self.assertEqual(len(t["kept"]), len(kept_ids))
        self.assertEqual([k["cut"] for k in t["kept"]], [False] * 4 + [True] * (len(kept_ids) - 4))
        # 연결은 trace의 앞 4개와 같고, 연결 칸의 모양은 예전 그대로다.
        self.assertEqual([k["id"] for k in item["links"]], [k["id"] for k in t["kept"][:4]])
        for link, k in zip(item["links"], t["kept"]):
            self.assertEqual(set(link), {"id", "grade", "note", "named"})
            self.assertEqual((link["grade"], link["named"], link["note"]), (k["grade"], k["named"], k["note"]))
        self.assertEqual(item["grade"], item["links"][0]["grade"])
        self.assertEqual(len(item["rejected"]), 2)

    def test_trace_is_not_used_for_scoring(self):
        item = decompose_with(dict(CAND), verify_reply(CRIT, []))
        bare = {k: v for k, v in item.items() if k != "trace"}
        self.assertEqual(core.link_flags(item), core.link_flags(bare))
        reqs = [{"id": "R1", "text": "지어낸 요건"}]
        prompts = []

        def call(task, system, user, schema, model=None, images=()):
            prompts.append(user)
            return {"scores": [{"req_id": "R1", "item_id": CRIT[0], "score": 2, "quote": "열람실 단위로 좌석 상태를 한 번에 읽는 쿼리로 바꿈",
                                "reason": "직접 함", "check": ""}], "thinking": []}
        with mock.patch.object(llm, "call", side_effect=call):
            a, b = fixtures.card(), fixtures.card()
            core.score_cards([a], reqs, [item])
            core.score_cards([b], reqs, [bare])
        self.assertEqual(prompts[0], prompts[1])
        self.assertEqual((a["matches"], a["top"], a["process"]), (b["matches"], b["top"], b["process"]))

    def test_eligibility_has_no_trace(self):
        item = decompose_with(dict(CAND, type="지원조건"), None)
        self.assertNotIn("trace", item)
        self.assertEqual(item["links"], [])


class RequirementView(unittest.TestCase):
    def setUp(self):
        self.item = decompose_with(dict(CAND, core_terms=["Docker"]), verify_reply(CRIT + OTHER[:2], OTHER[2:3]))
        self.view = devview.requirement_view({"id": "R1", "text": "지어낸 요건"}, self.item)

    def test_has_every_field(self):
        v = self.view
        self.assertFalse(v["skipped"])
        self.assertEqual((v["type"], v["actions"], v["core_terms"], v["angles"]), ("수행", "API를 설계함, 시험함", "Docker", "선택 이유"))
        self.assertEqual(len(v["links"]), 4)
        row = v["links"][0]
        self.assertEqual(set(row), {"항목", "분야", "수준", "문장", "등급", "AI가 먼저 쓴 반박", "기술 이름 포함"})
        self.assertEqual(row["문장"], ncs.label(row["항목"]))
        self.assertEqual(row["기술 이름 포함"], "없음")
        self.assertEqual(row["등급"], "인접")  # 기술 이름이 없으면 코드가 '인접'으로 낮춘다
        self.assertEqual(v["rejected"][0]["제외 이유"], f"다른 일 {OTHER[2]}")
        self.assertEqual(v["rubric"], ["1점: 개념을 앎", "2점: 직접 만듦", "3점: 판단과 확인까지"])
        self.assertEqual(v["gap_note"], "배포는 설명 안 됨")
        self.assertEqual(v["flags"], core.link_flags(self.item))
        self.assertIn("NCS 연결 항목에 기술 이름 없음: Docker", v["flags"])
        self.assertEqual(len(v["trace"]["kept"]), 5)
        self.assertEqual(v["trace"]["kept"][-1]["4개 제한으로 잘림"], "예")
        self.assertIn("남김 5개 → 연결 4개", v["trace"]["summary"])

    def test_eligibility_is_only_marked(self):
        v = devview.requirement_view({"id": "R2", "text": "학력 무관"}, {"req_id": "R2", "type": "지원조건", "links": []})
        self.assertTrue(v["skipped"])
        self.assertEqual(v["note"], "지원조건이라 연결·채점 안 함")
        self.assertNotIn("links", v)


class OldData(unittest.TestCase):
    def test_requirement_without_trace_or_new_fields(self):
        old = {"req_id": "R1", "type": "수행", "links": [{"id": CRIT[0], "grade": "직접", "note": "반박"},
                                                        {"id": "99-99.9.9", "grade": "부분"}], "grade": "직접"}
        v = devview.requirement_view({"id": "R1", "text": "지어낸 요건"}, old)
        self.assertIsNone(v["trace"])
        self.assertEqual(v["actions"], devview.MISSING)
        self.assertEqual(v["rubric"], [devview.MISSING])
        self.assertEqual(v["gap_note"], devview.MISSING)
        self.assertEqual(v["links"][0]["기술 이름 포함"], devview.MISSING)
        self.assertIn("찾지 못함", v["links"][1]["문장"])
        self.assertTrue(v["flags"])
        json.dumps(v, ensure_ascii=False)

    def test_requirement_missing_from_decomposition(self):
        views = devview.requirement_views([{"id": "R9", "text": "지어낸 요건"}], None)
        self.assertEqual(views[0]["type"], devview.MISSING)
        self.assertEqual(views[0]["flags"], [devview.MISSING])

    def test_card_without_thinking_or_scores(self):
        c = {"id": "x", "title": "지어낸 카드", "matches": [{"req_id": "R1", "score": 2, "quote": "q"}]}
        v = devview.card_view(c, [{"id": "R1", "text": "지어낸 요건"}])
        self.assertEqual(v["process"], devview.MISSING)
        self.assertEqual(v["top"], devview.MISSING)
        self.assertEqual(v["thinking"], [])
        self.assertFalse(v["thinking_saved"])
        self.assertEqual(v["matches"][0]["기준 NCS 항목"], "NCS 항목 없이 요건 기준")
        self.assertEqual(v["matches"][0]["이유"], devview.MISSING)


class CardView(unittest.TestCase):
    def test_has_every_field(self):
        c = fixtures.card(
            matches=[{"req_id": "R1", "item_id": CRIT[0], "score": 3, "quote": "좌석 조회 API와 캐시 구성을 혼자 맡음", "reason": "직접 함"}],
            checks=[{"req_id": "R2", "note": "AI가 한 대조를 직접 확인했는지"}], top=3, total=3, fit="직접 수행+판단", process=65,
            thinking=[{"criterion": k, "level": n % 3, "quote": "인용" if n % 3 else "", "missing": "더 적으면 좋음"}
                      for n, k in enumerate(agents.WEIGHTS)])
        v = devview.card_view(c, [{"id": "R1", "text": "지어낸 요건 하나"}, {"id": "R2", "text": "지어낸 요건 둘"}])
        self.assertEqual((v["top"], v["total"], v["fit"], v["process"]), ("3", "3", "직접 수행+판단", "65/100"))
        m = v["matches"][0]
        self.assertEqual(set(m), {"점수", "요건", "기준 NCS 항목", "인용한 줄", "이유"})
        self.assertEqual((m["점수"], m["요건"], m["기준 NCS 항목"]), ("3", "R1 지어낸 요건 하나", ncs.label(CRIT[0])))
        self.assertEqual(v["checks"], [{"요건": "R2 지어낸 요건 둘", "확인할 점": "AI가 한 대조를 직접 확인했는지"}])
        self.assertEqual([r["항목"] for r in v["thinking"]], list(agents.WEIGHTS))
        row = v["thinking"][1]  # 판단 이유, 수준 1
        self.assertEqual((row["가중치"], row["수준"], row["환산 점수"]), ("35", "1 (조금)", "17.5"))
        self.assertEqual(v["ai_delegated"], ["AI가 쿼리 실행 계획을 설명함"])


class RejectedIsNowhere(unittest.TestCase):
    def test_views_built_from_saved_state_have_no_rejected_experience(self):
        with mock.patch.object(llm, "call", side_effect=lambda t, s, u, sc, model=None, images=(): fake_llm.respond(t, s, u, sc)):
            out = flow.analyze("", [("image/png", b"fake")], "### 경험 1: 지어낸 경험")
        views = {"reqs": devview.requirement_views(out["reqs"], out["decomposition"]),
                 "cards": [devview.card_view(c, out["reqs"]) for c in out["cards"]]}
        dumped = json.dumps(views, ensure_ascii=False)
        self.assertNotIn(fake_llm.REJECTED_TITLE, dumped)
        self.assertNotIn("MT", dumped)
        self.assertEqual(len(views["cards"]), len(fake_llm.EXPERIENCES) - 1)


class Toggle(unittest.TestCase):
    def test_enabled(self):
        for env in ("on", "1", "true", "TRUE", " On "):
            self.assertTrue(devview.enabled(env, None), env)
        self.assertTrue(devview.enabled(None, "1"))
        for env, query in ((None, None), ("", ""), ("off", None), ("0", "0"), ("yes", "true"), (None, "on")):
            self.assertFalse(devview.enabled(env, query), (env, query))


class Screen(unittest.TestCase):
    """경험 카드 화면에서 토글을 켜면 패널이 나오고 끄면 사라진다. 가입·DB 없이 상태를 직접 넣는다."""

    def setUp(self):
        from streamlit.testing.v1 import AppTest
        with mock.patch.object(llm, "call", side_effect=lambda t, s, u, sc, model=None, images=(): fake_llm.respond(t, s, u, sc)):
            state = {"v": 6, **flow.analyze("", [("image/png", b"fake")], "### 경험 1: 지어낸 경험")}
        self.at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
        self.at.session_state["user"] = "tester"
        self.at.session_state["data"] = state
        self.at.session_state["step"] = "2. 경험 카드"

    def panel_shown(self):
        return any("개발자 보기: 판단 근거" in s.value for s in self.at.subheader)

    def test_hidden_without_dev_flag(self):
        with mock.patch.dict(os.environ, {"DEV_TOOLS": ""}):
            self.at.run()
        self.assertFalse(self.at.exception)
        self.assertEqual([o[:2] for o in self.at.radio(key="step").options], ["1.", "2.", "3.", "4.", "5.", "6."])
        self.assertEqual(self.at.radio(key="step").value, "2. 경험 카드")
        self.assertEqual(len(self.at.toggle), 0)
        self.assertFalse(self.panel_shown())

    def test_toggle_shows_and_hides_panel(self):
        self.at.query_params["dev"] = "1"
        with mock.patch.dict(os.environ, {"DEV_TOOLS": ""}):
            self.at.run()
            self.assertFalse(self.panel_shown())
            self.at.toggle(key="dev_view").set_value(True).run()
            self.assertFalse(self.at.exception)
            self.assertTrue(self.panel_shown())
            labels = [e.label for e in self.at.expander]
            self.assertTrue(any(x.startswith("R1 · ") for x in labels))
            self.assertFalse(any(fake_llm.REJECTED_TITLE in x for x in labels))
            self.at.toggle(key="dev_view").set_value(False).run()
            self.assertFalse(self.panel_shown())
