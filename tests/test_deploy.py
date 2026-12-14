"""외부 공개(배포) 모드 시험: 로그인 화면 문구, Secrets만으로 열림, 개발자 토글 조건. AI·네트워크를 쓰지 않는다. 자료는 모두 지어낸 것."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import devview  # noqa: E402


class DevToggleShared(unittest.TestCase):
    def test_shared_ignores_query(self):
        self.assertFalse(devview.enabled(None, "1", shared=True))
        self.assertFalse(devview.enabled("", "1", True))
        self.assertFalse(devview.enabled("off", "1", True))

    def test_shared_allows_env(self):
        for env in ("on", "1", "true", " TRUE "):
            self.assertTrue(devview.enabled(env, None, shared=True), env)
            self.assertTrue(devview.enabled(env, "1", shared=True), env)

    def test_local_unchanged(self):
        self.assertTrue(devview.enabled(None, "1"))
        self.assertTrue(devview.enabled(None, "1", shared=False))
        self.assertTrue(devview.enabled("on", None))
        for env, query in ((None, None), ("off", None), (None, "0"), (None, "on")):
            self.assertFalse(devview.enabled(env, query), (env, query))


class LoginScreen(unittest.TestCase):
    def run_app(self, secrets=None, signup=False):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=180)
        for k, v in (secrets or {}).items():
            at.secrets[k] = v
        at.session_state["signup"] = signup
        with mock.patch.dict(os.environ, {"FAKE_LLM": "on", "DEV_TOOLS": ""}):
            at.run()
        return at

    def texts(self, at):
        return [e.value for e in at.title] + [e.value for e in at.markdown] + [e.value for e in at.info] + \
            [e.value for e in at.error]

    def test_login_title_and_no_notices(self):
        at = self.run_app()
        self.assertFalse(at.exception)
        self.assertEqual([t.value for t in at.title], ["Experience Builder"])
        self.assertEqual(len(at.info), 0)
        self.assertFalse(any("프로토타입" in t or "팀 시험용" in t for t in self.texts(at)))
        self.assertEqual([t.label for t in at.text_input], ["아이디", "비밀번호"])

    def test_signup_title_kept(self):
        at = self.run_app(signup=True)
        self.assertEqual([t.value for t in at.title], ["회원가입"])
        self.assertEqual([t.label for t in at.text_input], ["아이디", "비밀번호"])

    def test_opens_with_secrets_only(self):
        """Secrets만 있고 초대 코드가 없어도 앱이 열린다."""
        at = self.run_app(secrets={"OPENAI_API_KEY": "fake-key-for-test"})
        self.assertFalse(at.exception)
        self.assertEqual(len(at.error), 0)
        self.assertEqual([t.value for t in at.title], ["Experience Builder"])
        self.assertEqual([t.label for t in at.text_input], ["아이디", "비밀번호"])


if __name__ == "__main__":
    unittest.main()
