"""사용자 구분용 저장소. 사용자마다 작업 상태(공고, 카드 보관함 등)를 JSON 한 덩어리로 둔다."""
import hashlib
import json
import sqlite3
from contextlib import closing

import llm

PATH = llm.ROOT / "data" / "app.db"


def _run(sql, args=()):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(PATH)) as con, con:
        con.execute("CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, pw TEXT, state TEXT)")
        return con.execute(sql, args).fetchall()


def _hash(user_id, pw):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), user_id.encode(), 100_000).hex()


def signup(user_id, pw):
    """아이디가 이미 있으면 False."""
    if _run("SELECT 1 FROM users WHERE id=?", (user_id,)):
        return False
    _run("INSERT INTO users VALUES(?,?,?)", (user_id, _hash(user_id, pw), "{}"))
    return True


def login(user_id, pw):
    """성공하면 저장된 상태, 실패하면 None."""
    rows = _run("SELECT state FROM users WHERE id=? AND pw=?", (user_id, _hash(user_id, pw)))
    return json.loads(rows[0][0]) if rows else None


def save(user_id, state):
    _run("UPDATE users SET state=? WHERE id=?", (json.dumps(state, ensure_ascii=False), user_id))
