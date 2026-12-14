"""포트폴리오 결과물 시험. AI를 부르지 않는다(llm.call을 가짜로 바꾼다)."""
import io
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).parent))

from PIL import Image  # noqa: E402

import core  # noqa: E402
import fixtures  # noqa: E402
import llm  # noqa: E402
import portfolio_doc as P  # noqa: E402

# 카드(fixtures.card)에 있는 사실만으로 쓴, 줄 폭 2/3을 넘는 문장
LONG = {
    "causes": ["시험 기간에 열람실 좌석 현황 화면이 열리기까지 8초가 걸려 학생들이 새로고침을 반복했고 그만큼 같은 요청이 서버에 다시 쌓임",
               "좌석 120개의 상태를 요청마다 DB에서 하나씩 조회하는 구조였고 같은 열람실을 여러 명이 동시에 열어 같은 조회가 겹침"],
    "process": ["느린 구간을 찾으려고 요청별 처리 시간을 로그로 남긴 뒤 좌석 상태를 하나씩 읽는 조회 구간이 처리 시간의 대부분임을 확인함",
                "열람실 단위로 좌석 상태를 한 번에 읽는 쿼리로 바꿔 요청 하나에서 좌석 수만큼 실행되던 DB 조회를 한 번으로 줄이고 같은 조회가 겹치는 일도 줄임",
                "좌석 상태는 30초 늦어도 문제가 없어 Redis에 열람실별 좌석 상태를 30초 동안 저장하고 DB 부하를 줄이는 쪽을 고름"],
    "results": ["좌석 현황 화면 응답 시간 8초 → 2초로 줄었고 학생들이 새로고침을 반복하지 않아도 좌석 현황을 바로 볼 수 있게 됨",
                "시험 기간 동안 DB 연결 수 초과 오류가 다시 나지 않았고 관리자 화면 담당 팀원과 맞춘 30초 갱신 주기도 그대로 유지됨"],
}
SHORT = "좌석 조회를 한 번에 읽게 바꿈"


def block(title="열람실 단위 조회와 Redis 캐시로 좌석 현황 응답 시간 8초 → 2초 단축", **over):
    return {"title": title, **{k: list(v) for k, v in LONG.items()}, **over}


class Ratio(unittest.TestCase):
    def test_wrong_ratio_is_fixed(self):
        line, notes, ok = core.check_ratio("응답 시간 60초 → 40초 (30% 단축)")
        self.assertIn("약 33%", line)
        self.assertNotIn("30%", line)
        self.assertTrue(notes)
        self.assertEqual(ok, {"33"})

    def test_right_ratio_is_kept(self):
        line, notes, ok = core.check_ratio("응답 시간 8초 → 2초 (75% 단축)")
        self.assertEqual(line, "응답 시간 8초 → 2초 (75% 단축)")
        self.assertEqual((notes, ok), ([], {"75"}))

    def test_ratio_added_only_when_asked(self):
        self.assertEqual(core.check_ratio("처리량 200건 → 300건", add=True)[0], "처리량 200건 → 300건 (50% 증가)")
        self.assertEqual(core.check_ratio("오류 10건 → 4건", add=True)[0], "오류 10건 → 4건 (60% 감소)")
        self.assertEqual(core.check_ratio("처리량 200건 → 300건")[0], "처리량 200건 → 300건")

    def test_no_ratio_for_percent_points_or_two_pairs(self):
        self.assertEqual(core.check_ratio("정확도 70% → 85%", add=True)[0], "정확도 70% → 85%")
        two = "10초 → 2초, 2초 → 0.2초"
        self.assertEqual(core.check_ratio(two, add=True)[0], two)

    def test_human_text_is_only_flagged(self):
        line, notes, _ = core.check_ratio("60초 → 40초 (30% 단축)", fix=False)
        self.assertEqual(line, "60초 → 40초 (30% 단축)")
        self.assertIn("33%", notes[0])


class Width(unittest.TestCase):
    def test_long_and_short(self):
        for key, items in LONG.items():
            for t in items:
                self.assertFalse(P.is_short(t), f"{P.fill(t):.2f} {t}")
        self.assertTrue(P.is_short(SHORT))

    def test_wrap_fits_width(self):
        pdf = P._meter()
        text = " ".join(LONG["process"])
        lines = P.wrap(pdf, text, P.TEXT_W)
        self.assertGreater(len(lines), 1)
        for line in lines:
            x, s, code = line[-1]
            self.assertLessEqual(x + P._seg_width(pdf, s, code, P.BODY, False), P.TEXT_W + 0.01)

    def test_inline_code_runs(self):
        self.assertEqual(P.runs("`a_b` 키"), [("a_b", True), (" 키", False)])
        self.assertEqual(P.runs("짝이 `안 맞음"), [("짝이 안 맞음", False)])
        self.assertEqual(core.mark_code("seat_status 키와 getUser() 호출, macOS"),
                         "`seat_status` 키와 `getUser()` 호출, macOS")
        self.assertEqual(core.mark_code("`seat_status` 그대로"), "`seat_status` 그대로")


class CheckBlock(unittest.TestCase):
    def test_clean_and_find_problems(self):
        card = fixtures.card()
        raw = block(causes=["1. " + LONG["causes"][0] + ".", LONG["causes"][0], SHORT],
                    process=LONG["process"] + ["요청 25개를 묶어 보내도록 바꾸고 그 결과를 운영 로그에서 다시 확인하며 열람실별 응답 시간을 비교함"])
        out, problems, _ = core.check_block(raw, card)
        self.assertEqual(out["causes"], [LONG["causes"][0], SHORT])  # 번호·마침표 제거, 중복 제거
        issues = {(p["key"], p["index"]): p["issue"] for p in problems}
        self.assertTrue(issues[("causes", 1)].startswith("짧음"))
        self.assertIn("25", issues[("process", 3)])
        self.assertIn("8초 → 2초(75% 단축)로 줄었고", out["results"][0])

    def test_no_result_card_has_no_results(self):
        card = fixtures.card(results=["(돌아보며) 캐시를 더 일찍 쓸 걸 그랬음"])
        out, _, _ = core.check_block(block(), card)
        self.assertEqual(out["results"], [])


class MakeBlock(unittest.TestCase):
    def run_make(self, *answers, card=None):
        card = card or fixtures.card()
        with mock.patch.object(llm, "call", side_effect=list(answers)) as call:
            out = core.make_block(card, [], [])
        return out, call

    def test_good_first_answer_is_one_call(self):
        out, call = self.run_make(block())
        self.assertEqual(call.call_count, 1)
        self.assertEqual(len(out["causes"]), 2)  # 3개로 채우지 않는다
        self.assertEqual(len(out["process"]), 3)
        self.assertEqual(out["notes"], [])
        self.assertNotIn("visual", out)
        self.assertEqual(out["card_id"], "c1")
        self.assertEqual(out["architecture"], fixtures.card()["architecture"])

    def test_short_line_is_rewritten_once(self):
        out, call = self.run_make(block(causes=[SHORT]), block())
        self.assertEqual(call.call_count, 2)
        self.assertEqual(call.call_args_list[1].args[0], "L8b")
        self.assertIn("짧음", call.call_args_list[1].args[2])
        self.assertEqual(out["causes"], LONG["causes"])
        self.assertEqual(out["notes"], [])

    def test_still_short_is_kept_and_reported(self):
        out, call = self.run_make(block(causes=[SHORT]), block(causes=[SHORT]))
        self.assertEqual(call.call_count, 2)
        self.assertEqual(out["causes"], [SHORT])
        self.assertTrue(any("짧습니다" in n for n in out["notes"]))
        text = " ".join(x for k in core.BLOCK_KEYS for x in out[k])
        self.assertNotIn("보완 필요", text)

    def test_unknown_number_is_dropped(self):
        bad = "요청 25개를 묶어 보내도록 바꾸고 그 결과를 운영 로그에서 다시 확인하며 열람실별 응답 시간을 비교함"
        out, _ = self.run_make(block(process=LONG["process"] + [bad]), block(process=LONG["process"] + [bad]))
        self.assertNotIn(bad, out["process"])
        self.assertTrue(any("25" in n for n in out["notes"]))

    def test_unknown_number_in_title_falls_back_to_card_title(self):
        t = "캐시로 응답 시간 8초 → 1초 단축"
        out, _ = self.run_make(block(title=t), block(title=t))
        self.assertEqual(out["title"], fixtures.card()["title"])

    def test_no_result_card(self):
        card = fixtures.card(results=[])
        out, call = self.run_make(block(title="열람실 단위 조회와 Redis 캐시로 좌석 조회 구조 개선"), card=card)
        self.assertIn("결과가 없다", call.call_args_list[0].args[2])
        self.assertEqual(out["results"], [])
        self.assertTrue(any("결과가 없어" in n for n in out["notes"]))

    def test_hindsight_not_sent_as_fact(self):
        _, call = self.run_make(block())
        self.assertNotIn("돌아보며", call.call_args_list[0].args[2].split("[카드]")[1])


class HumanEdit(unittest.TestCase):
    def test_recheck_only_reports(self):
        card = fixtures.card(results=[])
        edited = block(causes=[SHORT, "응답 시간 60초 → 40초 (30% 단축)"], results=["직접 확인한 결과를 사람이 적음"])
        out, notes = core.recheck_block(edited, card)
        self.assertEqual(out["causes"][1], "응답 시간 60초 → 40초 (30% 단축)")  # 사람 글은 고치지 않는다
        self.assertEqual(out["results"], ["직접 확인한 결과를 사람이 적음"])    # 사람이 쓴 결과는 남긴다
        joined = " ".join(notes)
        self.assertIn("짧음", joined)
        self.assertIn("60", joined)  # 카드에 없는 숫자
        self.assertIn("33%", joined)  # 비율 검산


class Proficiency(unittest.TestCase):
    def test_only_quoted_abilities(self):
        items = [
            {"text": "요청별 처리 시간을 기록해 느린 구간을 찾고 쿼리를 바꿀 수 있습니다", "quote": "느린 구간을 찾으려고 요청별 처리 시간을 로그로 남김"},
            {"text": "Kafka로 이벤트를 처리할 수 있습니다", "quote": "Kafka 이벤트 처리를 맡음"},          # 카드에 없음
            {"text": "실행 계획을 읽을 수 있습니다", "quote": "AI가 쿼리 실행 계획을 설명함"},          # AI가 한 일
            {"text": "Redis 캐시를 씁니다", "quote": "Redis에 열람실별 좌석 상태를 30초 동안 저장함"},  # 모양이 다름
            {"text": "캐시로 응답을 90% 줄일 수 있습니다", "quote": "Redis에 열람실별 좌석 상태를 30초 동안 저장함"},  # 없는 숫자
        ]
        with mock.patch.object(llm, "call", return_value={"items": items}):
            out = core.make_proficiency([fixtures.card()])
        self.assertEqual(out, ["요청별 처리 시간을 기록해 느린 구간을 찾고 쿼리를 바꿀 수 있습니다."])


class Document(unittest.TestCase):
    def test_markdown_structure(self):
        md = P.to_markdown(fixtures.doc())
        order = [md.index(x) for x in ("# 포트폴리오", "## Proficiency", "## Project Portfolio",
                                       "### 학교 열람실", "### 1. ", "- **문제 원인**", "- **해결 과정**", "- **결과**", "### 2. ")]
        self.assertEqual(order, sorted(order))
        self.assertIn("    1. 시험 기간에", md)
        self.assertIn("    - 좌석 현황 화면", md)
        self.assertIn("`seat_status:{room_id}`", md)
        self.assertNotIn("mermaid", md)

    def test_markdown_skips_missing_parts(self):
        d = fixtures.doc(images=False)
        d["proficiency"], d["sections"][0]["results"] = [], []
        md = P.to_markdown(d)
        self.assertNotIn("Proficiency", md)
        self.assertNotIn(P.ARCH_LABEL, md)
        self.assertEqual(md.count("- **결과**"), 2)

    def test_pdf_is_a3(self):
        pdf = P.to_pdf(fixtures.doc())
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertIn(b"/MediaBox [0 0 841.89 1190.55]", pdf)
        self.assertGreaterEqual(len(re.findall(rb"/Type /Page\b(?!s)", pdf)), 2)

    def test_sections_are_not_split_when_they_fit(self):
        body = P.BOTTOM - P.TOP
        for sections in (3, 5, 7):
            d = fixtures.doc(sections=sections)
            placed = P.plan(d)
            # plan()은 묶음 순서대로 조각을 놓는다. 같은 길이로 잘라 섹션별로 본다(0: 머리, 1: 프로젝트).
            gs, start = [], 0
            for parts, _ in P.groups(d):
                gs.append(placed[start:start + len(parts)])
                start += len(parts)
            self.assertEqual(start, len(placed))
            for g in gs[2:]:
                self.assertLessEqual(sum(p.height for p, _, _ in g), body)
                self.assertEqual(len({page for _, page, _ in g}), 1, f"sections={sections}")
            for p, page, y in placed:
                self.assertGreaterEqual(y, P.TOP)
                self.assertLessEqual(y + p.height, P.BOTTOM + 0.01)

    def test_long_section_has_no_tiny_tail(self):
        d = fixtures.doc(images=False, sections=1)
        d["sections"][0]["process"] = LONG["process"] * 30
        placed = P.plan(d)
        last_page = placed[-1][1]
        tail = sum(p.height for p, page, _ in placed if page == last_page)
        self.assertGreater(tail, 2 * P.LEADING + 12)

    def test_images_by_card_id(self):
        pf = {"title": "", "project": "p", "proficiency": [], "blocks": [dict(block(), card_id="c1")]}
        doc = core.document(pf, {"c1": b"img", "project": b"top"})
        self.assertEqual(doc["title"], "포트폴리오")
        self.assertEqual(doc["sections"][0]["image"], b"img")
        self.assertEqual(doc["project_image"], b"top")

    def test_normalize_image(self):
        buf = io.BytesIO()
        Image.new("RGBA", (3200, 800), (0, 0, 0, 0)).save(buf, "PNG")
        img = Image.open(io.BytesIO(P.normalize_image(buf.getvalue())))
        self.assertEqual((img.format, img.mode, img.size), ("PNG", "RGB", (1600, 400)))
        self.assertEqual(img.getpixel((0, 0)), (255, 255, 255))


class Inputs(unittest.TestCase):
    def test_pre_prompt_asks_for_architecture(self):
        text = (ROOT / "data" / "pre_prompt.txt").read_text(encoding="utf-8")
        self.assertIn("구성 요소와 데이터 흐름", text)

    def test_font_and_license_are_in_repo(self):
        for name in ("Pretendard-Regular.ttf", "Pretendard-Bold.ttf", "OFL.txt"):
            self.assertTrue((ROOT / "fonts" / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
