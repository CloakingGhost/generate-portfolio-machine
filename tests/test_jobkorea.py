"""공고 링크 읽기 시험: 휴대폰 공유 문구(제목 + 링크) 나누기, 공고 번호 읽기, 제목 반영.

네트워크와 AI를 부르지 않는다. 번호와 제목은 모두 지어낸 값이다.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import fake_llm  # noqa: E402
import flow  # noqa: E402
import jobkorea  # noqa: E402
import llm  # noqa: E402

TITLE = "2026년 가짜 엔지니어 채용 - 가짜 소프트웨어 엔지니어㈜가짜회사"
MOBILE = "https://m.jobkorea.co.kr/info/app_down.asp?Gno=12345678&positionId=0ABC"
WWW = "https://www.jobkorea.co.kr/Recruit/GI_Read/12345678"


class SplitPaste(unittest.TestCase):
    def test_title_and_link_on_two_lines(self):
        self.assertEqual(jobkorea.split_paste(f"{TITLE}\n{MOBILE}"), (MOBILE, TITLE))

    def test_title_and_link_with_one_space(self):
        self.assertEqual(jobkorea.split_paste(f"{TITLE} {MOBILE}"), (MOBILE, TITLE))

    def test_title_and_link_without_separator(self):
        # 입력 칸이 줄바꿈을 지우면 제목 끝에 링크가 바로 붙는다.
        self.assertEqual(jobkorea.split_paste(f"{TITLE}{MOBILE}"), (MOBILE, TITLE))

    def test_link_only(self):
        self.assertEqual(jobkorea.split_paste(WWW), (WWW, None))
        self.assertEqual(jobkorea.split_paste(f"  {WWW}\n"), (WWW, None))

    def test_text_after_link_is_dropped(self):
        self.assertEqual(jobkorea.split_paste(f"{TITLE}\n{MOBILE}\n공유하기 더 보기 http://x"), (MOBILE, TITLE))
        self.assertEqual(jobkorea.split_paste(f"{WWW} 뒤에 붙은 글"), (WWW, None))

    def test_no_http(self):
        self.assertEqual(jobkorea.split_paste(TITLE), (None, None))
        self.assertEqual(jobkorea.split_paste("www.jobkorea.co.kr/Recruit/GI_Read/12345678"), (None, None))
        self.assertEqual(jobkorea.split_paste(""), (None, None))
        self.assertEqual(jobkorea.split_paste(None), (None, None))

    def test_title_whitespace_is_trimmed(self):
        self.assertEqual(jobkorea.split_paste(f"\n  {TITLE}  \n\n{WWW}"), (WWW, TITLE))
        # 제목이 여러 줄이어도 [공고 제목] 한 줄에 들어가게 한 줄로 합친다.
        self.assertEqual(jobkorea.split_paste(f"가짜 제목\n둘째 줄\n{WWW}"), (WWW, "가짜 제목 둘째 줄"))

    def test_scheme_case_is_ignored(self):
        self.assertEqual(jobkorea.split_paste(f"제목 HTTPS://m.jobkorea.co.kr/x?Gno=1"), ("HTTPS://m.jobkorea.co.kr/x?Gno=1", "제목"))


class PostingId(unittest.TestCase):
    def test_mobile_gno(self):
        self.assertEqual(jobkorea.posting_id(MOBILE), "12345678")

    def test_gno_case_insensitive(self):
        for key in ("Gno", "gno", "GNO", "gNo"):
            url = f"https://m.jobkorea.co.kr/info/app_down.asp?{key}=12345678&positionId=0ABC"
            self.assertEqual(jobkorea.posting_id(url), "12345678", key)
        self.assertEqual(jobkorea.posting_id("https://m.jobkorea.co.kr/x?a=1&GNO=87654321"), "87654321")

    def test_gi_read(self):
        self.assertEqual(jobkorea.posting_id(WWW), "12345678")
        self.assertEqual(jobkorea.posting_id(WWW + "?Oem_Code=C1"), "12345678")

    def test_hosts(self):
        for host in ("www.jobkorea.co.kr", "m.jobkorea.co.kr", "jobkorea.co.kr"):
            self.assertEqual(jobkorea.posting_id(f"https://{host}/Recruit/GI_Read/12345678"), "12345678", host)
            self.assertEqual(jobkorea.posting_id(f"http://{host}/a?Gno=12345678"), "12345678", host)

    def test_not_jobkorea_is_rejected(self):
        self.assertIsNone(jobkorea.posting_id("https://example.com/job/1"))
        self.assertIsNone(jobkorea.posting_id("https://example.com/info?Gno=12345678"))
        self.assertIsNone(jobkorea.posting_id("https://example.com/Recruit/GI_Read/12345678"))
        # 이름만 비슷한 주소, 주소 안에 잡코리아 주소를 끼운 경우
        self.assertIsNone(jobkorea.posting_id("https://evil-jobkorea.co.kr/Recruit/GI_Read/12345678"))
        self.assertIsNone(jobkorea.posting_id("https://jobkorea.co.kr.evil.com/a?Gno=12345678"))
        self.assertIsNone(jobkorea.posting_id("https://example.com/?u=https://www.jobkorea.co.kr/Recruit/GI_Read/12345678"))

    def test_no_number(self):
        self.assertIsNone(jobkorea.posting_id("https://m.jobkorea.co.kr/info/app_down.asp"))
        self.assertIsNone(jobkorea.posting_id("https://m.jobkorea.co.kr/info/app_down.asp?Gno=abc"))
        self.assertIsNone(jobkorea.posting_id("https://m.jobkorea.co.kr/info/app_down.asp?Gno="))
        self.assertIsNone(jobkorea.posting_id(None))
        self.assertIsNone(jobkorea.posting_id(""))


class Response:
    def __init__(self, text="", content=b"", headers=None):
        self.text, self.content, self.headers = text, content, headers or {}

    def raise_for_status(self):
        pass


BODY = "<html><body>" + "가짜 공고 본문 줄입니다. " * 30 + "</body></html>"


def fake_get(requested):
    def get(url, **kwargs):
        requested.append(url)
        if "GI_Read_Comt_Ifrm" in url:
            return Response(BODY)
        return Response("<html><head><title>페이지 제목</title></head></html>")
    return mock.patch.object(jobkorea.requests, "get", side_effect=get)


class Fetch(unittest.TestCase):
    def test_posted_title_wins_over_page_title(self):
        requested = []
        with fake_get(requested):
            body, images = jobkorea.fetch(MOBILE, TITLE)
        self.assertTrue(body.startswith(f"[공고 제목] {TITLE}\n"))
        self.assertNotIn("페이지 제목", body)
        self.assertEqual(images, [])
        # 읽은 번호로 www의 GI_Read 주소를 만들어 가져온다.
        self.assertEqual(requested, [WWW, "https://www.jobkorea.co.kr/Recruit/GI_Read_Comt_Ifrm?Gno=12345678"])

    def test_page_title_is_used_when_no_posted_title(self):
        for title in (None, ""):
            with fake_get([]):
                body, _ = jobkorea.fetch(WWW, title)
            self.assertTrue(body.startswith("[공고 제목] 페이지 제목\n"), title)

    def test_no_page_title(self):
        with mock.patch.object(jobkorea.requests, "get", side_effect=lambda url, **kw: Response(BODY)):
            body, _ = jobkorea.fetch(WWW)
        self.assertTrue(body.startswith("[공고 제목] \n"))


class ReadJob(unittest.TestCase):
    def run_read_job(self, pasted, images=()):
        sent = []

        def call(task, system, user, schema, model=None, images=()):
            if task == "L1":
                sent.append(user)
            return fake_llm.respond(task, system, user, schema)

        requested = []
        with fake_get(requested), mock.patch.object(llm, "call", side_effect=call):
            flow.read_job(pasted, list(images))
        return sent, requested

    def test_pasted_phone_text_reaches_model_with_title_line(self):
        sent, requested = self.run_read_job(f"{TITLE}\n{MOBILE}")
        self.assertEqual(len(sent), 1)
        self.assertIn(f"[공고 제목] {TITLE}\n", sent[0])
        self.assertEqual(requested[0], WWW)

    def test_link_only_uses_page_title(self):
        sent, _ = self.run_read_job(MOBILE)
        self.assertIn("[공고 제목] 페이지 제목\n", sent[0])

    def test_no_http_stops_before_network_and_ai(self):
        with mock.patch.object(jobkorea.requests, "get", side_effect=AssertionError("요청하면 안 됨")), \
                mock.patch.object(llm, "call", side_effect=AssertionError("AI를 부르면 안 됨")):
            with self.assertRaises(flow.InputError) as ctx:
                flow.read_job(TITLE, [])
        self.assertIn("링크", str(ctx.exception))

    def test_other_site_stops_before_network_and_ai(self):
        with mock.patch.object(jobkorea.requests, "get", side_effect=AssertionError("요청하면 안 됨")), \
                mock.patch.object(llm, "call", side_effect=AssertionError("AI를 부르면 안 됨")):
            with self.assertRaises(flow.InputError):
                flow.read_job(f"{TITLE}\nhttps://example.com/info?Gno=12345678", [])

    def test_capture_ignores_link_and_does_not_fetch(self):
        with mock.patch.object(jobkorea.requests, "get", side_effect=AssertionError("요청하면 안 됨")):
            with mock.patch.object(llm, "call", side_effect=lambda task, system, user, schema, model=None, images=():
                                   fake_llm.respond(task, system, user, schema)):
                flow.read_job("", [("image/png", b"fake")])
                flow.read_job(f"{TITLE}\n{MOBILE}", [("image/png", b"fake")])


if __name__ == "__main__":
    unittest.main()
