"""신이비 프로토타입: 공고 분석 → 경험 질문기 → 포트폴리오. 정상 흐름 위주라 예외 처리는 최소다."""
import os

import streamlit as st

# 배포 환경(Streamlit Cloud)은 설정을 Secrets에 넣는다. 환경변수로 옮긴 뒤에 나머지 모듈을 불러온다.
try:
    SECRETS = {k: str(v) for k, v in st.secrets.items() if isinstance(v, (str, int, float))}
except FileNotFoundError:  # 로컬에는 secrets 파일이 없고 .env를 쓴다.
    SECRETS = {}
os.environ.update(SECRETS)

import core
import db
import jobkorea
import llm
from ui.portfolio_view import show_block, to_markdown

st.set_page_config(page_title="신이비 경험 정리", layout="wide")
DEMO = llm.ROOT / "data" / "demo"  # 개인 경험이 담긴 로컬 전용 시연 자료(커밋하지 않음)
PRE_PROMPT = llm.ROOT / "data" / "pre_prompt.txt"
STEPS = ["1. 공고 분석", "2. 경험 질문기", "3. 포트폴리오"]
MAX_QUESTIONS = 3
# NCS 분해 화면은 프로토타입 확인용. 해커톤 시연에서는 .env에 SHOW_NCS=off.
SHOW_NCS = os.getenv("SHOW_NCS", "on") == "on"
STATE_VERSION = 2
# APP_CODE를 정하면 '공유 모드': 초대 코드를 요구하고, 내 경험이 담긴 시연 자료를 숨긴다.
APP_CODE = os.getenv("APP_CODE", "")


def demo_text(name):
    path = DEMO / name
    return path.read_text(encoding="utf-8") if path.exists() else ""


def save():
    db.save(st.session_state.user, st.session_state.data)


def run_decompose(text):
    lines = [x.strip("-•· ").strip() for x in text.splitlines() if x.strip()]
    data["req_text"] = text
    data["reqs"] = [{"id": f"R{i}", "text": t} for i, t in enumerate(lines, 1)]
    data["decomposition"] = core.decompose(data["reqs"]) if lines else []
    # 요건이 바뀌면 기존 카드의 점수도 새 기준으로 다시 매긴다.
    if data["cards"] and lines:
        core.score_cards(data["cards"], data["reqs"], data["decomposition"])


# 배포했는데 초대 코드를 빠뜨리면 누구나 API 키를 쓰게 되므로 열지 않는다.
if SECRETS and not APP_CODE:
    st.error("Secrets에 APP_CODE를 설정해야 앱이 열립니다.")
    st.stop()

# ---------- 로그인 ----------
if "user" not in st.session_state:
    st.title("경험 정리")
    st.caption("구분용 로그인입니다. 보안 목적이 아니므로 실제로 쓰는 비밀번호를 넣지 마세요.")
    if APP_CODE:
        st.info("팀 시험용입니다. 입력한 내용은 앱 서버에 저장되고 AI(OpenAI)로 보내집니다. 개인정보, 키, 실제 비밀번호는 넣지 마세요. 서버가 다시 시작되면 계정과 카드가 지워질 수 있습니다.")
    with st.form("auth"):
        uid = st.text_input("아이디")
        pw = st.text_input("비밀번호", type="password")
        code = st.text_input("초대 코드", type="password") if APP_CODE else ""
        c1, c2 = st.columns(2)
        do_login = c1.form_submit_button("로그인", type="primary")
        do_signup = c2.form_submit_button("가입")
    if (do_login or do_signup) and uid and pw:
        if APP_CODE and code != APP_CODE:
            st.error("초대 코드가 다릅니다.")
            st.stop()
        if do_signup and not db.signup(uid, pw):
            st.error("이미 있는 아이디입니다.")
            st.stop()
        state = db.login(uid, pw)
        if state is None:
            st.error("아이디 또는 비밀번호가 다릅니다.")
        else:
            # 카드 구조가 바뀌어 이전 버전의 카드와 분해 결과는 버린다.
            if state.get("v") != STATE_VERSION:
                state = {k: state[k] for k in ("experience", "profile") if k in state}
                state["v"] = STATE_VERSION
            st.session_state.user, st.session_state.data = uid, state
            st.rerun()
    st.stop()

data = st.session_state.data
cards = data.setdefault("cards", [])

with st.sidebar:
    st.write(f"사용자: **{st.session_state.user}**")
    step = st.radio("단계", STEPS)
    done = sum(not core.missing_slots(c) for c in cards)
    st.metric("카드 보관함", f"{len(cards)}장", f"완성 {done}장", delta_color="off")
    st.caption(f"모델: {llm.LARGE} / {llm.SMALL}")
    st.caption(f"누적 예상 비용 ${llm.total_cost():.4f}")

# ---------- (A) 공고 분석 ----------
if step == STEPS[0]:
    st.header("공고 분석")
    url = st.text_input("잡코리아 공고 링크", placeholder="https://www.jobkorea.co.kr/Recruit/GI_Read/...", key="job_url")
    text = st.text_area("또는 본문 붙여넣기", key="job_text", height=140)
    files = st.file_uploader("또는 본문 캡처·이미지 공고", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True)
    if st.button("공고 읽기", type="primary", disabled=not (url or text or files)):
        images = [(f.type, f.getvalue()) for f in files or []]
        body = text
        if url and not (text or images):
            if not jobkorea.posting_id(url):
                st.error("잡코리아 공고 링크(GI_Read/번호)만 읽을 수 있습니다.")
                st.stop()
            with st.spinner("공고 페이지를 읽는 중"):
                body, images = jobkorea.fetch(url)
            st.session_state.fetched = f"링크에서 본문 {len(body)}자, 이미지 {len(images)}장을 읽었습니다."
            if len(body) < 200 and not images:
                st.error("본문을 읽지 못했습니다. 본문을 캡처해 이미지로 올려 주세요.")
                st.stop()
        with st.spinner("요건을 뽑는 중"):
            job = core.extract_job(body, images)
        data["job"], data["from_duties"] = job, not job["requirements"]
        req_text = "\n".join(job["requirements"] or job["duties"])
        with st.spinner("NCS 수행준거로 분해하는 중"):
            run_decompose(req_text)
        st.session_state.req_edit = req_text
        save()

    if job := data.get("job"):
        if note := st.session_state.get("fetched"):
            st.caption(note)
        st.subheader(job["position"])
        if data.get("from_duties"):
            st.info("필수요건 목록이 없어 담당업무를 요건 자리에 옮겼습니다.")
        if job["unreadable_parts"]:
            st.warning("읽지 못한 부분: " + ", ".join(job["unreadable_parts"]))
        for col, (label, key) in zip(st.columns(3), [("담당업무", "duties"), ("지원자격", "eligibility"), ("우대사항", "preferred")]):
            col.markdown(f"**{label}**")
            col.markdown("\n".join(f"- {x}" for x in job[key]) or "_없음_")
        st.session_state.setdefault("req_edit", data.get("req_text", ""))
        edited = st.text_area("필수요건 (한 줄에 하나, 틀렸으면 고치세요)", key="req_edit", height=160)
        if st.button("고친 요건으로 다시 분해"):
            with st.spinner("다시 분해하는 중"):
                run_decompose(edited)
            save()

        if SHOW_NCS and data.get("decomposition"):
            st.subheader("NCS 분해 결과 (프로토타입 확인용)")
            by_req = {x["req_id"]: x for x in data["decomposition"]}
            for r in data["reqs"]:
                item = by_req.get(r["id"], {"criterion_ids": [], "gap_note": None})
                with st.expander(f"{r['id']}. {r['text']}" + ("" if item["criterion_ids"] else "  ·  NCS 미수록")):
                    for cid in item["criterion_ids"]:
                        st.markdown(f"- {core.CRITERIA[cid]}  \n  `{cid}`")
                    if not item["criterion_ids"]:
                        st.caption((item["gap_note"] or "해당 수행준거 없음") + " · 경험 채점은 요건 문장으로 합니다.")

# ---------- (B) 경험 질문기 ----------
elif step == STEPS[1]:
    st.header("경험 질문기")
    if not data.get("reqs"):
        st.info("먼저 1. 공고 분석을 끝내 주세요.")
        st.stop()

    with st.expander("사전 프롬프트 (경험이 있는 AI 세션에 붙여 넣으세요)"):
        st.code(PRE_PROMPT.read_text(encoding="utf-8"), language=None, wrap_lines=True)
    if not APP_CODE and st.button("시연 경험 불러오기"):
        st.session_state.exp_text = demo_text("experience.txt")
    raw = st.text_area("추출 결과 붙여넣기 (또는 직접 입력)", key="exp_text", height=200)
    if st.button("기본정보 읽기", type="primary", disabled=not raw):
        data["experience"] = core.mask(raw)
        with st.spinner("기본정보를 찾는 중"):
            data["profile"] = core.extract_profile(data["experience"])
        for k in [k for k in st.session_state if k.startswith("p_")]:
            del st.session_state[k]
        data["pending"] = True  # 이 원문으로 아직 카드를 만들지 않았다.
        save()

    if profile := data.get("profile"):
        st.subheader("프로젝트 기본정보 확인")
        if not APP_CODE and (memo := demo_text("basic_info.txt")):
            st.caption(memo)
        if data.get("pending"):
            st.warning("새로 읽은 경험입니다. 아래 버튼을 눌러야 카드가 만들어집니다.")
        labels = {"org": "소속", "topic": "프로젝트 주제", "mode": "solo(개인) / team(팀)", "team_size": "인원",
                  "period_start": "시작(YYYY.MM)", "period_end": "끝(YYYY.MM)", "role": "내 담당"}
        with st.form("profile"):
            values = {k: st.text_input(v, value=str(profile.get(k) or ""), key=f"p_{k}") for k, v in labels.items()}
            confirm = st.form_submit_button("확인하고 카드 만들기", type="primary")
        if confirm:
            data["profile"] = values
            with st.spinner("경험 줄기를 정리하는 중"):
                new = core.extract_experiences(data["experience"], values)
            if new:
                with st.spinner("공고 기준으로 점수를 매기는 중"):
                    core.score_cards(new, data["reqs"], data["decomposition"])
            data["report"] = core.merge_cards(cards, new)
            data["pending"] = False
            save()
            st.rerun()

    if report := data.get("report"):
        st.info(f"새 카드 {len(report['added'])}장 · 갱신 {len(report['updated'])}장 · "
                f"손댄 카드라 유지 {len(report['kept'])}장 · 제외 {len(report['excluded'])}장")
        if report["excluded"]:
            st.caption("제외(공고와 연결 근거 없음 또는 상위 5개 밖): " + " / ".join(report["excluded"]))
        if not any(report.values()):
            st.error("경험을 찾지 못했습니다. 문제와 한 일이 드러나게 더 적어 주세요.")

    if cards:
        st.subheader("카드")
        req_text = {r["id"]: r["text"] for r in data["reqs"]}
        order = sorted(range(len(cards)), key=lambda i: (cards[i]["top"], cards[i]["total"]), reverse=True)
        for i in order:
            c = cards[i]
            missing = core.missing_slots(c)
            state = "완성" if not missing else "미완성: " + ", ".join(core.SLOTS[m] for m in missing)
            with st.expander(f"{c['title']}  ·  {c['fit']} (합계 {c['total']}점)  ·  {state}"):
                st.markdown("**공고와 연결한 근거**")
                for m in c["matches"]:
                    st.markdown(f"- **{m['score']}점** · {m['req_id']} {req_text.get(m['req_id'], '')}")
                    crit = core.CRITERIA.get(m["criterion_id"], "NCS 미수록(요건 문장으로 판단)")
                    st.caption(f"기준: {crit}  \n내 경험: “{m['quote']}”  \n이유: {m['reason']}")
                if not c["matches"]:
                    st.caption("지금 요건과 연결되는 근거가 없습니다.")
                # 칸 내용은 여기서 바로 고친다. 키에 rev를 넣어 답변 반영 뒤 새 값이 보이게 한다.
                with st.form(f"edit_{c['id']}_{c['rev']}"):
                    title = st.text_input("제목", value=c["title"])
                    inputs = {k: st.text_area(
                        f"{label}" + (f" (필요 {core.REQUIRED[k]}개 이상)" if k in core.REQUIRED else " (선택)"),
                        value="\n".join(c[k]), height=100, placeholder="한 줄에 하나") for k, label in core.SLOTS.items()}
                    saved = st.form_submit_button("수정 저장")
                if saved:
                    c["title"], c["edited"], c["rev"] = title, True, c["rev"] + 1
                    for k, v in inputs.items():
                        c[k] = [x.strip("-•· ").strip() for x in v.splitlines() if x.strip()]
                    with st.spinner("고친 내용으로 다시 채점하는 중"):
                        core.score_cards([c], data["reqs"], data["decomposition"])
                    data.pop("question", None)
                    save()
                    st.rerun()
                if c["ai_delegated"]:
                    st.caption("AI에 맡긴 일(내 행동에서 제외): " + " / ".join(c["ai_delegated"]))
                if st.button("삭제", key=f"del_{c['id']}"):
                    cards.pop(i)
                    data.pop("question", None)
                    save()
                    st.rerun()

        open_ids = [c["id"] for c in cards if core.missing_slots(c) or c["qa"]]
        if open_ids:
            st.subheader("질문으로 빈 칸 채우기")
            st.caption("완성 기준: 문제 상황 1, 내 역할 1, 원인 1, 과정 2, 결과 1개 이상. 숫자는 없어도 됩니다.")
            by_id = {c["id"]: c for c in cards}
            card = by_id[st.selectbox("카드", open_ids, format_func=lambda x: by_id[x]["title"])]
            for turn in card["qa"]:
                st.chat_message("assistant").write(turn["question"])
                st.chat_message("user").write(turn["answer"])
                if turn["added"]:
                    st.caption("카드에 넣은 것  \n" + "  \n".join(f"· {x}" for x in turn["added"]))
                elif turn["answer"] != "(넘어감)":
                    st.caption("카드에 새로 넣을 내용을 찾지 못했어요.")
                if turn["feedback"]:
                    st.caption(f"더 적으면 좋은 것: {turn['feedback']}")
            q = data.get("question")
            if not core.missing_slots(card):
                st.success("완성 카드입니다.")
            elif len(card["qa"]) >= MAX_QUESTIONS:
                st.warning("질문 3번을 모두 썼습니다. 남은 칸은 위 '수정'에서 직접 채울 수 있습니다.")
            elif not q or q["card"] != card["id"]:
                if st.button(f"질문 받기 ({len(card['qa']) + 1}/{MAX_QUESTIONS})", type="primary"):
                    with st.spinner("질문을 만드는 중"):
                        data["question"] = {"card": card["id"], **core.ask(card, data["profile"])}
                    save()
                    st.rerun()
            else:
                st.chat_message("assistant").write(q["question"])
                label = core.SLOTS.get(q["slot"], "전과 후의 수치")
                what, frame, example = core.GUIDES[q["slot"]]
                with st.container(border=True):
                    st.markdown(f"**답변 가이드** · {q['stage']} · {label}")
                    st.markdown(f"- 무엇을 쓰나: {what}\n- 이 틀로 써도 돼요: `{frame}`\n- 예시(다른 상황): {example}")
                    st.caption("짧게 써도 됩니다. 모르거나 기억나지 않으면 넘어가세요.")
                if st.button("모르겠어요, 넘어가기"):
                    core.skip(card, q)
                    data.pop("question")
                    save()
                    st.rerun()
                if answer := st.chat_input("떠오르는 만큼 답해 주세요"):
                    with st.spinner("답변을 확인하는 중"):
                        core.review(card, q, answer)
                        core.score_cards([card], data["reqs"], data["decomposition"])
                    data.pop("question")
                    save()
                    st.rerun()

# ---------- (C) 포트폴리오 ----------
else:
    st.header("포트폴리오 3덩어리")
    if len(cards) < 3:
        st.info("카드가 3장 이상 필요합니다.")
        st.stop()
    by_id = {c["id"]: c for c in cards}
    # 추천은 LLM 없이 코드 점수: 완성 여부 > 최고점 > 합계
    order = sorted(by_id, key=lambda x: (not core.missing_slots(by_id[x]), by_id[x]["top"], by_id[x]["total"]), reverse=True)
    chosen = st.multiselect("추천 카드 3장 (바꿀 수 있습니다)", order, default=order[:3], max_selections=3,
                            format_func=lambda x: by_id[x]["title"] + ("" if not core.missing_slots(by_id[x]) else " (미완성)"))
    if st.button("포트폴리오 만들기", type="primary", disabled=len(chosen) != 3):
        with st.spinner("세 덩어리를 만드는 중"):
            data["blocks"] = [core.make_block(by_id[x], data["reqs"]) for x in chosen]
        save()
    if blocks := data.get("blocks"):
        for b in blocks:
            show_block(b)
        st.download_button("마크다운 내려받기", to_markdown(blocks), "portfolio.md")
