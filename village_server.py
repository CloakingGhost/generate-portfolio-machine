"""Run the local village and its posting reader with python village_server.py."""
import base64
import hashlib
import json
import os
import secrets
import sqlite3
import threading
from contextlib import closing
from http.cookies import CookieError, SimpleCookie
import re
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import core
import db
import jobkorea
from village_journey import JourneyError, mutate, new_journey, snapshot, library_record, restore_library
from requests import RequestException

ROOT = Path(__file__).resolve().parent / "web/opening"
SIGNALS = {
    "field": r"지표|측정|수치|통계|실험|정량|성능 평가|데이터 분석|A/B",
    "link": r"협업|소통|커뮤니케이션|의사소통|갈등|팀워크",
    "record": r"기획|사용자 조사|요구사항|로드맵|우선순위|고객 니즈",
    "workshop": r"구현|개발|프로그래밍|코딩|배포|설계|서버|모델 학습|python|react|java|sql|api",
}


def recommend(job):
    best_score, coach, reason = 0, "record", ""
    for candidate, pattern in SIGNALS.items():
        hits = [(weight, line) for field, weight in (("requirements", 3), ("duties", 2), ("preferred", 1))
                for line in job[field] if re.search(pattern, line, re.I)]
        score = sum(weight for weight, _ in hits)
        if score > best_score:
            best_score, coach, reason = score, candidate, hits[0][1]
    return {"coach": coach, "reason": reason}


SESSION_NAME = "ibi_village"
INVITE = os.getenv("APP_CODE", "")
IMAGES_MAX = 3
IMAGE_BYTES = 4 * 1024 * 1024
MAX_BODY = 18 * 1024 * 1024
# Bounded per-session serialization while model calls run outside a DB transaction.
LOCKS = [threading.Lock() for _ in range(64)]
CARD_PROGRESS = {}
PROGRESS_LOCK = threading.Lock()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def connect():
    con = sqlite3.connect(db.PATH, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def initialize():
    with closing(connect()) as con, con:
        con.executescript("""
            CREATE TABLE IF NOT EXISTS village_sessions (
                owner TEXT PRIMARY KEY, version INTEGER NOT NULL DEFAULT 0,
                active TEXT, last_request TEXT, allowed INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS village_libraries (
                owner TEXT PRIMARY KEY, data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS village_logins (
                client TEXT PRIMARY KEY, username TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS village_journeys (
                owner TEXT NOT NULL, source TEXT NOT NULL, data TEXT NOT NULL,
                PRIMARY KEY(owner,source)
            );
        """)


def decode_images(values):
    if not isinstance(values, list) or len(values) > IMAGES_MAX:
        raise JourneyError("공고 이미지는 세 장까지 올릴 수 있어.")
    images = []
    for image in values:
        if not isinstance(image, dict) or image.get("mime") not in ("image/jpeg", "image/png", "image/webp"):
            raise JourneyError("PNG, JPEG, WebP 이미지로 올려 줘.")
        encoded = image.get("data")
        if not isinstance(encoded, str):
            raise JourneyError("이미지를 다시 선택해 줘.")
        try:
            data = base64.b64decode(encoded, validate=True)
        except ValueError:
            raise JourneyError("이미지를 다시 선택해 줘.") from None
        if not 0 < len(data) <= IMAGE_BYTES:
            raise JourneyError("이미지 한 장은 4MB까지 올릴 수 있어.")
        images.append((image["mime"], data))
    return images


def posting_source(p):
    number, text = p.get("id") or "", p.get("text", "")
    if not isinstance(number, str) or (number and not re.fullmatch(r"[0-9]{1,15}", number)):
        raise JourneyError("잡코리아 공고 번호를 확인해 줘.")
    if not isinstance(text, str) or len(text) > 120000:
        raise JourneyError("공고 본문은 12만 자까지 입력할 수 있어.")
    images = decode_images(p.get("images", []))
    if not number and not text.strip() and not images:
        raise JourneyError("공고 링크, 본문 또는 이미지를 넣어 줘.")
    source = "jobkorea/" + number if number else digest(text.strip() + "".join(
        hashlib.sha256(data).hexdigest() for _, data in images))
    return source, number, text.strip(), images


def read_posting(number, text, images):
    if not text and not images:
        try:
            text, images = jobkorea.fetch(f"{jobkorea.BASE}/Recruit/GI_Read/{number}")
        except RequestException:
            text = ""
        if len(text) < 200 and not images:
            raise JourneyError("링크에서 본문을 읽기 어려워. 담당 업무와 지원 요건이 보이는 공고 캡처를 올려 줘.")
    job = core.extract_job(text, images)
    if not (job.get("requirements") or job.get("duties")):
        raise JourneyError("공고에서 담당 업무나 필수 요건을 찾지 못했어. 해당 부분이 보이는 캡처를 올려 줘.")
    return job


def current(con, owner, source):
    row = con.execute("SELECT data FROM village_journeys WHERE owner=? AND source=?", (owner, source)).fetchone()
    return json.loads(row["data"]) if row else {}


def identity(con, client):
    row = con.execute("SELECT username FROM village_logins WHERE client=?", (client,)).fetchone()
    return ("account:" + row[0], row[0]) if row else (client, None)


def public_state(state, username):
    result = snapshot(state)
    if username:
        result["account"] = {"user": username}
    return result


def posting_list(con, owner, active):
    rows = con.execute("SELECT source,data FROM village_journeys WHERE owner=? ORDER BY rowid DESC", (owner,))
    saved = []
    for row in rows:
        s = json.loads(row["data"])
        saved.append({"posting_id": s["posting_id"], "source_id": s.get("source_id", ""),
                      "position": s["job"]["position"], "active": row["source"] == active})
    return {"postings": saved}


class Village(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        self.cookie = None
        self.cookie_path = "/"
        self.cookie_name = SESSION_NAME
        self.progress_key = None
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def scope_journey(self):
        match = re.fullmatch(r"/journeys/([a-f0-9-]{36})(/api/[^?]+)", self.path)
        if match:
            self.cookie_name = SESSION_NAME + "_journey"
            self.cookie_path = "/journeys/" + match[1] + "/"
            self.path = match[2]

    def session(self, con):
        supplied = SimpleCookie()
        try:
            supplied.load(self.headers.get("Cookie", ""))
        except CookieError:
            pass
        item = supplied.get(self.cookie_name)
        if item and re.fullmatch(r"[A-Za-z0-9_-]{43}", item.value):
            owner = digest(item.value)
            if con.execute("SELECT 1 FROM village_sessions WHERE owner=?", (owner,)).fetchone():
                return owner
        self.cookie = secrets.token_urlsafe(32)
        owner = digest(self.cookie)
        con.execute("INSERT INTO village_sessions(owner) VALUES (?)", (owner,))
        con.commit()
        return owner

    def end_headers(self):
        if self.cookie is not None:
            self.send_header("Set-Cookie", f"{self.cookie_name}={self.cookie}; Path={self.cookie_path}; Max-Age=2592000; HttpOnly; SameSite=Strict")
        super().end_headers()

    def reply(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        try:
            return urlsplit("//" + self.headers.get("Host", "")).hostname in ("localhost", "127.0.0.1")
        except ValueError:
            return False

    def do_GET(self):
        self.scope_journey()
        if not self.valid_host():
            return self.reply(403, {"error": "로컬 마을 주소로 접속해 줘."})
        path = urlsplit(self.path).path
        endpoints = ("/api/journey", "/api/postings", "/api/journey/card-progress")
        if path not in (*endpoints, "/", "/index.html"):
            return super().do_GET()
        with closing(connect()) as con:
            client = self.session(con)
            if path in endpoints:
                if INVITE and not con.execute("SELECT allowed FROM village_sessions WHERE owner=?", (client,)).fetchone()[0]:
                    return self.reply(401, {"error": "초대 코드를 입력해 줘."})
                owner, name = identity(con, client)
                active = con.execute("SELECT active FROM village_sessions WHERE owner=?", (owner,)).fetchone()[0]
                if path == "/api/journey/card-progress":
                    with PROGRESS_LOCK:
                        progress = CARD_PROGRESS.get((owner, active), {"active": False})
                    return self.reply(200, progress)
                if path == "/api/postings":
                    return self.reply(200, posting_list(con, owner, active))
                return self.reply(200, public_state(current(con, owner, active), name))
        return super().do_GET()

    def do_POST(self):
        self.scope_journey()
        try:
            if (not self.valid_host() or self.headers.get("Origin") != "http://" + self.headers.get("Host", "")):
                raise JourneyError("같은 마을 화면에서 다시 시도해 줘.", 403)
            if self.headers.get_content_type() != "application/json":
                raise JourneyError("JSON 형식이 필요해.", 415)
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= MAX_BODY:
                raise JourneyError("본문이나 이미지 크기를 줄여 줘.", 413)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                raise JourneyError("입력 내용을 확인해 줘.")
        except (ValueError, UnicodeError):
            return self.reply(400, {"error": "입력 내용을 읽기 어려워. 다시 시도해 줘."})
        except JourneyError as e:
            return self.reply(e.status, {"error": str(e)})
        try:
            with closing(connect()) as con:
                client = self.session(con)
                owner, _ = identity(con, client)
                with LOCKS[int(digest(owner)[:4], 16) % len(LOCKS)]:
                    try:
                        result = self.process(con, client, data)
                    finally:
                        if self.progress_key is not None:
                            with PROGRESS_LOCK:
                                CARD_PROGRESS.pop(self.progress_key, None)
        except JourneyError as e:
            return self.reply(e.status, {"error": str(e)})
        except Exception as e:
            self.log_error("journey action failed (%s)", type(e).__name__)
            msg = "지금은 작업을 마치지 못했어. 입력을 그대로 두고 잠시 뒤 다시 시도해 줘."
            if isinstance(e, RuntimeError) and str(e).startswith("설정한 비용 한도"):
                msg = str(e)
            return self.reply(503, {"error": msg})
        self.reply(200, result)

    def account(self, con, client, name, action, p):
        if action == "logout":
            with con:
                con.execute("DELETE FROM village_logins WHERE client=?", (client,))
            # Keep the invite grant, but switch this browser to a fresh anonymous notebook.
            self.cookie = secrets.token_urlsafe(32)
            with con:
                con.execute("INSERT INTO village_sessions(owner,allowed) SELECT ?,allowed FROM village_sessions WHERE owner=?",
                            (digest(self.cookie), client))
            return {}
        if action not in ("login", "signup"):
            raise JourneyError("요청한 기능을 찾을 수 없어.", 404)
        name_input, password = p.get("user"), p.get("password")
        if not isinstance(name_input, str) or not (1 <= len(name_input.strip()) <= 100):
            raise JourneyError("사용할 아이디를 입력해 줘.")
        name_input = name_input.strip()
        if not isinstance(password, str) or not 1 <= len(password) <= 1000:
            raise JourneyError("비밀번호를 입력해 줘.")
        workspace = "account:" + name_input
        # Same transaction for credentials, linking the notebook and signing in.
        with con:
            con.execute("CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,pw TEXT,state TEXT)")
            if action == "signup":
                try:
                    con.execute("INSERT INTO users VALUES(?,?,?)", (name_input, db._hash(name_input,password), "{}"))
                except sqlite3.IntegrityError:
                    raise JourneyError("이미 사용 중인 아이디야.") from None
            else:
                existing = con.execute("SELECT pw FROM users WHERE id=?", (name_input,)).fetchone()
                if not existing or not secrets.compare_digest(existing[0], db._hash(name_input,password)):
                    raise JourneyError("아이디와 비밀번호를 확인해 줘.")
            if not con.execute("SELECT 1 FROM village_sessions WHERE owner=?", (workspace,)).fetchone():
                con.execute("INSERT INTO village_sessions(owner) VALUES(?)", (workspace,))
                if action == "signup" and not name:
                    con.execute("UPDATE village_libraries SET owner=? WHERE owner=?", (workspace, client))
                    con.execute("UPDATE village_journeys SET owner=? WHERE owner=?", (workspace, client))
                    con.execute("UPDATE village_sessions SET (version,active)=(SELECT version,active FROM village_sessions WHERE owner=?) WHERE owner=?",
                                (client,workspace))
                    con.execute("UPDATE village_sessions SET active=NULL,version=0,last_request=NULL WHERE owner=?", (client,))
            self.cookie = secrets.token_urlsafe(32)
            fresh_client = digest(self.cookie)
            con.execute("INSERT INTO village_sessions(owner,allowed) SELECT ?,allowed FROM village_sessions WHERE owner=?",
                        (fresh_client, client))
            con.execute("INSERT INTO village_logins(client,username) VALUES(?,?)", (fresh_client, name_input))
            con.execute("DELETE FROM village_logins WHERE client=?", (client,))
        active = con.execute("SELECT active FROM village_sessions WHERE owner=?", (workspace,)).fetchone()[0]
        return public_state(current(con, workspace, active), name_input)

    def process(self, con, client, p):
        owner, name = identity(con, client)
        row = con.execute("SELECT * FROM village_sessions WHERE owner=?", (owner,)).fetchone()
        if self.path == "/api/unlock":
            if not isinstance(p.get("code"), str) or not secrets.compare_digest(INVITE.encode(), p["code"].encode()):
                raise JourneyError("초대 코드를 다시 확인해 줘.", 401)
            with con:
                con.execute("UPDATE village_sessions SET allowed=1 WHERE owner=?", (client,))
            return public_state(current(con, owner, row["active"]), name)
        if INVITE and not con.execute("SELECT allowed FROM village_sessions WHERE owner=?", (client,)).fetchone()[0]:
            raise JourneyError("초대 코드를 입력해 줘.", 401)
        if self.path.startswith("/api/account/"):
            return self.account(con, client, name, self.path.removeprefix("/api/account/"), p)
        posting = self.path == "/api/posting"
        if not posting and not self.path.startswith("/api/journey/"):
            raise JourneyError("요청한 기능을 찾을 수 없어.", 404)
        active = row["active"]
        state = current(con, owner, active)
        version = p.get("version", 0 if posting else None)
        fingerprint = digest(self.path + json.dumps(p, sort_keys=True, ensure_ascii=False))
        if fingerprint == row["last_request"]:
            return public_state(state, name)
        if type(version) is not int or version != row["version"]:
            raise JourneyError("다른 화면에서 진행 상황이 바뀌었어. 최신 기록을 불러와 줘.", 409)
        switching = posting or self.path == "/api/journey/restore"
        library = None
        if switching:
            stored = con.execute("SELECT data FROM village_libraries WHERE owner=?", (owner,)).fetchone()
            if stored:
                library = json.loads(stored["data"])
        if posting:
            source, number, text, images = posting_source(p)
            restored = current(con, owner, source)
            if restored:
                state = restored
                if library:
                    restore_library(state, library)
            else:
                job = read_posting(number, text, images)
                career = p.get("career", 0)
                if type(career) is not int or not 0 <= career < 6:
                    raise JourneyError("트레이너를 다시 골라 줘.")
                state = new_journey(job, career, recommend(job), state.get("cards", []), state.get("projects", []))
            active = source
            state["source_id"] = number
        elif self.path == "/api/journey/restore":
            found = con.execute("""SELECT source,data FROM village_journeys WHERE owner=?
                                  AND json_extract(data,'$.posting_id')=?""",(owner, p.get("posting_id"))).fetchone()
            if not found:
                raise JourneyError("저장된 공고를 다시 골라 줘.")
            state, active = json.loads(found["data"]), found["source"]
            if library:
                restore_library(state, library)
        elif self.path == "/api/journey/cards":
            def progress(stage, done, total):
                self.progress_key = (owner, active)
                with PROGRESS_LOCK:
                    CARD_PROGRESS[self.progress_key] = {
                        "active": True, "posting_id": state["posting_id"], "version": version,
                        "stage": stage, "done": done, "total": total,
                    }
            mutate(state, "cards", p, on_progress=progress)
        else:
            mutate(state, self.path.removeprefix("/api/journey/"), p)
        if switching and not state.get("confirmed") and state["reqs"]:
            from village_journey import configure_requirements
            configure_requirements(state, [r["text"] for r in state["reqs"]])
        state["version"] = version + 1
        with con:
            changed = con.execute("UPDATE village_sessions SET version=?,active=?,last_request=? WHERE owner=? AND version=?",
                                  (state["version"], active, fingerprint, owner, version)).rowcount
            if not changed:
                raise JourneyError("다른 화면에서 진행 상황이 바뀌었어. 최신 기록을 불러와 줘.", 409)
            library = {"cards": [library_record(c) for c in state["cards"]], "projects": state.get("projects", [])}
            con.execute("INSERT OR REPLACE INTO village_libraries(owner,data) VALUES(?,?)",
                        (owner, json.dumps(library, ensure_ascii=False)))
            con.execute("INSERT OR REPLACE INTO village_journeys(owner,source,data) VALUES(?,?,?)",
                        (owner, active, json.dumps(state, ensure_ascii=False)))
        return public_state(state, name)


if __name__ == "__main__":
    initialize()
    ThreadingHTTPServer(("127.0.0.1", 5173), Village).serve_forever()
