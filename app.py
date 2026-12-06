"""신이비 프로토타입: 공고 분석 → 경험 질문기 → 포트폴리오. 정상 흐름 위주라 예외 처리는 최소다."""
import base64
import os
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

# 배포 환경(Streamlit Cloud)은 설정을 Secrets에 넣는다. 환경변수로 옮긴 뒤에 나머지 모듈을 불러온다.
try:
    SECRETS = {k: str(v) for k, v in st.secrets.items() if isinstance(v, (str, int, float))}
except FileNotFoundError:  # 로컬에는 secrets 파일이 없고 .env를 쓴다.
    SECRETS = {}
os.environ.update(SECRETS)

import agents
import core
import db
import jobkorea
import llm
import ncs
import portfolio_doc
from ui import portfolio_view
from ui.copy_button import copy_button

st.set_page_config(page_title="신이비 경험 정리", layout="wide")


@st.cache_data(max_entries=4, show_spinner="PDF를 만드는 중")
def pdf_bytes(doc):
    return portfolio_doc.to_pdf(doc)
DEMO = llm.ROOT / "data" / "demo"  # 개인 경험이 담긴 로컬 전용 시연 자료(커밋하지 않음)
PRE_PROMPT = llm.ROOT / "data" / "pre_prompt.txt"
STEPS = ["1. 공고 분석", "2. 경험 질문기", "3. 포트폴리오"]
MAX_QUESTIONS = 5  # 관점 4개를 한 번씩 듣고 한 번 더 파고들 수 있는 수
# NCS 분해 화면은 프로토타입 확인용. 해커톤 시연에서는 .env에 SHOW_NCS=off.
SHOW_NCS = os.getenv("SHOW_NCS", "on") == "on"
STATE_VERSION = 5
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
def show_signup(value):
    st.session_state.signup = value


if "user" not in st.session_state:
    signup = st.session_state.get("signup", False)
    # 로그인 화면에만 붙는 회색 버튼. 로그인한 뒤에는 이 스타일이 그려지지 않는다.
    st.html("<style>[data-testid='stFormSubmitButton'] button"
            "{background:#e5e7eb;border:1px solid #d1d5db;color:#111827}"
            "[data-testid='stFormSubmitButton'] button:hover{background:#d1d5db;border-color:#9ca3af;color:#111827}</style>")
    _, middle, _ = st.columns([1, 2, 1])  # 화면 폭의 절반만 쓴다.
    with middle:
        st.title("회원가입" if signup else "경험 정리")
        st.markdown(":red[프로토타입으로 회원정보 보안이 되지 않으니 실제 사용하는 비밀번호는 입력하지 마세요.]")
        if APP_CODE:
            st.info("팀 시험용입니다. 입력한 내용은 앱 서버에 저장되고 AI(OpenAI)로 보내집니다. 개인정보, 키, 실제 비밀번호는 넣지 마세요. 서버가 다시 시작되면 계정과 카드가 지워질 수 있습니다.")
        with st.form("signup_form" if signup else "login_form"):
            uid = st.text_input("아이디")
            pw = st.text_input("비밀번호", type="password")
            code = st.text_input("초대 코드", type="password") if APP_CODE else ""
            with st.container(horizontal=True, horizontal_alignment="right" if signup else "distribute"):
                if signup:
                    do_login, do_signup = False, st.form_submit_button("가입하기")
                else:
                    do_login, do_signup = st.form_submit_button("로그인"), False
                    st.form_submit_button("가입", on_click=show_signup, args=(True,))
        if signup:  # 폼 밖에 둬야 Enter가 [가입하기]로 간다.
            st.button("로그인으로 돌아가기", type="tertiary", on_click=show_signup, args=(False,))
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
            if state.get("v") in (2, 3, 4):
                # 카드는 남긴다. 새 칸을 더하고, AI가 한 일은 따로 옮긴다. v2는 NCS 분석부터 다시 한다.
                if state["v"] == 2:
                    state.pop("decomposition", None)
                for c in state.get("cards", []):
                    c.setdefault("decisions", [])
                    c.setdefault("collab", [])
                    core.split_ai(c)
                    c.update(matches=[], checks=[], thinking=[], process=None, top=0, total=0, fit="다시 채점 필요")
                if state["v"] < 4:
                    state.pop("question", None)  # v4의 진행 중 질문은 남겨 이어서 답할 수 있게 한다.
                state["v"] = STATE_VERSION
            elif state.get("v") != STATE_VERSION:
                # 카드 구조가 다른 더 이전 버전은 원문과 기본정보만 남긴다.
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
        with st.spinner("NCS와 연결하고 다시 검증하는 중"):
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
            with st.spinner("NCS와 다시 연결하는 중"):
                run_decompose(edited)
            save()

        if data.get("reqs") and not data.get("decomposition"):
            st.warning("분석 방식이 바뀌었습니다. '고친 요건으로 다시 분해'를 눌러 주세요.")
        if SHOW_NCS and data.get("decomposition"):
            st.subheader("NCS 분석 결과 (프로토타입 확인용)")
            st.caption("NCS 두 분야에서 후보를 고른 뒤, 후보마다 틀릴 이유를 따져 남긴 것입니다. 사람 검수 전입니다.")
            by_req = {x["req_id"]: x for x in data["decomposition"]}
            for r in data["reqs"]:
                item = by_req.get(r["id"])
                if not item:
                    continue
                if item["type"] == "지원조건":
                    st.markdown(f"**{r['id']}.** {r['text']}  ·  지원조건이라 경험 채점에서 뺍니다.")
                    continue
                flags = core.link_flags(item)
                with st.expander(f"{r['id']}. {r['text']}  ·  {item['type']}  ·  연결 {item['grade']}"):
                    if flags:
                        st.warning(" / ".join(flags))
                    st.caption("풀어쓴 행동: " + " / ".join(item["actions"]))
                    st.caption("듣고 싶어 하는 관점: " + (" / ".join(item.get("angles", [])) or "다시 분해하면 표시됩니다"))
                    for k in item["links"]:
                        st.markdown(f"- **{k['grade']}** · {ncs.label(k['id'])}  \n  `{k['id']}` 검토 메모: {k['note']}")
                    if item["gap_note"]:
                        st.caption(f"NCS로 설명되지 않는 부분: {item['gap_note']}")
                    st.markdown("**채점 기준**\n" + "\n".join(f"- {n}점: {t}" for n, t in enumerate(item["rubric"], 1)))
                    if item["rejected"]:
                        st.caption("제외한 후보  \n" + "  \n".join(
                            f"· {ncs.label(x['id'])} → {x['reason']}" for x in item["rejected"][:8]))

# ---------- (B) 경험 질문기 ----------
elif step == STEPS[1]:
    st.header("경험 질문기")
    if not data.get("reqs") or not data.get("decomposition"):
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
        rows, skipped = core.coverage(cards, data["reqs"], data["decomposition"])
        if rows:
            st.subheader("요건별 충족 현황")
            strong = sum(x["score"] >= 2 for x in rows)
            st.markdown(f"직접 수행 근거(2점 이상)가 있는 요건: **{strong} / {len(rows)}**  ·  3점: {sum(x['score'] == 3 for x in rows)}개")
            st.caption(f"분모는 채점 대상 요건 {len(rows)}줄입니다(지원조건 {skipped}줄 제외). 요건이 적으면 비율이 크게 흔들립니다.")
            st.markdown("\n".join(f"- {x['score']}점 · {x['id']} {x['text']}" + (f"  ← {x['card']}" if x["card"] else "")
                                   for x in rows))
        st.subheader("카드")
        req_text = {r["id"]: r["text"] for r in data["reqs"]}
        if any(c.get("process") is None for c in cards):
            if st.button("카드 다시 채점", type="primary"):
                with st.spinner("다시 채점하는 중"):
                    core.score_cards(cards, data["reqs"], data["decomposition"])
                save()
                st.rerun()
        order = sorted(range(len(cards)), key=lambda i: core.rank(cards[i]), reverse=True)
        for i in order:
            c = cards[i]
            missing = core.missing_slots(c)
            state = "완성" if not missing else "미완성: " + ", ".join(core.SLOTS[m] for m in missing)
            process = "미채점" if c.get("process") is None else f"{c['process']}/100"
            with st.expander(f"{c['title']}  ·  {c['fit']}  ·  생각 과정 {process}  ·  {state}"):
                if c.get("thinking"):
                    st.markdown(f"**생각 과정 {process}** (기술 난이도가 아니라 어떤 생각으로 했는지)")
                    st.markdown("\n".join(
                        f"- {t['criterion']} (가중치 {agents.WEIGHTS[t['criterion']]}): {['없음', '조금', '드러남'][t['level']]}"
                        + (f" — 더 있으면 좋은 것: {t['missing']}" if t["level"] < 2 and t["missing"] else "")
                        for t in c["thinking"]))
                st.markdown("**공고와 연결한 근거**")
                for m in c["matches"]:
                    st.markdown(f"- **{m['score']}점** · {m['req_id']} {req_text.get(m['req_id'], '')}")
                    crit = ncs.label(m["item_id"]) if m["item_id"] else "NCS 항목 없이 요건 기준으로 판단"
                    st.caption(f"기준: {crit}  \n내 경험: “{m['quote']}”  \n이유: {m['reason']}")
                if not c["matches"]:
                    st.caption("지금 요건과 연결되는 근거가 없습니다.")
                if c.get("checks"):
                    st.caption("확인 필요(점수에 넣지 않음)  \n" + "  \n".join(
                        f"· {x['req_id']} {x['note']}" for x in c["checks"]))
                # 칸 내용은 여기서 바로 고친다. 키에 rev를 넣어 답변 반영 뒤 새 값이 보이게 한다.
                with st.form(f"edit_{c['id']}_{c['rev']}"):
                    title = st.text_input("제목", value=c["title"])
                    inputs = {k: st.text_area(
                        f"{label}" + (f" (필요 {core.REQUIRED[k]}개 이상)" if k in core.REQUIRED else " (선택)"),
                        value="\n".join(c.get(k, [])), height=100, placeholder="한 줄에 하나") for k, label in core.SLOTS.items()}
                    arch = st.text_area("구성 요소와 데이터 흐름 (선택, 아키텍처 그림을 그릴 때 참고)", value="\n".join(c.get("architecture", [])),
                                        height=80, placeholder="예: 화면 → 서버: 질문 전달")
                    saved = st.form_submit_button("수정 저장")
                if saved:
                    c["title"], c["edited"], c["rev"] = title, True, c["rev"] + 1
                    for k, v in inputs.items():
                        c[k] = [x.strip("-•· ").strip() for x in v.splitlines() if x.strip()]
                    c["architecture"] = [x.strip("-•· ").strip() for x in arch.splitlines() if x.strip()]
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

        st.subheader("관점별 질문으로 경험 구체화")
        st.caption("기획자, 선배 개발자, 수치 담당, 인사·대표가 번갈아 묻습니다. 완성 기준: 문제 상황·내 역할·원인·선택과 이유·결과 1개, 과정 2개 이상.")
        by_id = {c["id"]: c for c in cards}
        card = by_id[st.selectbox("카드", [cards[i]["id"] for i in order], format_func=lambda x: by_id[x]["title"])]
        for turn in card["qa"]:
            who = agents.AGENTS.get(turn.get("agent"), {}).get("name", "질문")
            st.chat_message("assistant").markdown(f"**{who}** · {turn['question']}")
            if core.INTERVIEW_MARK in turn["answer"]:
                with st.chat_message("user"):
                    with st.expander("대화했던 AI와의 인터뷰 결과"):
                        st.text(turn["answer"])
            else:
                st.chat_message("user").write(turn["answer"])
            if turn["added"]:
                st.caption("카드에 넣은 것  \n" + "  \n".join(f"· {x}" for x in turn["added"]))
            elif turn["answer"] != "(넘어감)":
                st.caption("카드에 새로 넣을 내용을 찾지 못했어요.")
            if turn["feedback"]:
                st.caption(f"더 적으면 좋은 것: {turn['feedback']}")
        q = data.get("question")
        if len(card["qa"]) >= MAX_QUESTIONS:
            st.warning(f"질문 {MAX_QUESTIONS}번을 모두 썼습니다. 남은 내용은 위 '수정'에서 직접 채울 수 있습니다.")
        elif not q or q["card"] != card["id"] or "agent" not in q:
            choice = st.radio("누가 물어볼까요?", ["진행자에게 맡기기", *agents.AGENTS], horizontal=True,
                              format_func=lambda k: agents.AGENTS[k]["name"] if k in agents.AGENTS else k)
            if st.button(f"질문 받기 ({len(card['qa']) + 1}/{MAX_QUESTIONS})", type="primary"):
                with st.spinner("누가 물을지 정하고 질문을 만드는 중"):
                    forced = choice if choice in agents.AGENTS else None
                    data["question"] = {"card": card["id"], **agents.ask(card, data["reqs"], data["decomposition"], forced,
                                                                                  [core.SLOTS[m] for m in core.missing_slots(card)],
                                                                                  MAX_QUESTIONS - len(card["qa"]))}
                save()
                st.rerun()
        else:
            agent = agents.AGENTS[q["agent"]]
            req = next((r["text"] for r in data["reqs"] if r["id"] == q["req_id"]), None)
            st.caption(f"**{agent['name']}**{' · 이어서 묻기' if q['follow_up'] else ''} · 이 질문을 하는 이유: {q['why']}"
                       + (f"  \n공고 요건 “{req}” · 관점: {q['angle']}" if req else f"  \n관점: {q['angle']}"))
            st.chat_message("assistant").write(q["question"])
            what, frame, example = agent["guide"]
            with st.container(border=True):
                if q["think_about"]:
                    st.markdown("**이런 쪽도 떠올려 보세요**\n" + "\n".join(f"- {x}" for x in q["think_about"]))
                st.markdown(f"**답변 가이드**\n- 무엇을 쓰나: {what}\n- 이 틀로 써도 돼요: `{frame}`\n- 예시(다른 상황): {example}")
                st.caption(f"핵심만 짧게 써도 됩니다. {agents.HINDSIGHT}")
            left, right = st.columns([1, 1])
            if left.button("대화했던 AI에게 물어보기", help="기억이 안 날 때, 그 작업을 함께 한 AI에게 인터뷰를 받는 프롬프트를 만듭니다"):
                with st.spinner("인터뷰 프롬프트를 만드는 중"):
                    q["handoff"] = agents.handoff(card, q)
                save()
                st.rerun()
            if right.button("모르겠어요, 넘어가기"):
                core.skip(card, q)
                data.pop("question")
                save()
                st.rerun()
            if q.get("handoff"):
                st.info("1. 프롬프트를 복사해 그 작업을 했던 AI 대화에 붙여 넣으세요.  \n2. 인터뷰가 끝나면 나온 결과의 복사 버튼을 누르세요.  \n3. 아래 입력칸에 그대로 붙여 넣으세요.")
                copy_button(q["handoff"], "프롬프트 복사")
                st.code(q["handoff"], language="markdown", wrap_lines=True, height=280)
            if answer := st.chat_input("떠오르는 만큼 답하거나, 인터뷰 결과를 붙여 넣어 주세요"):
                with st.spinner("답변을 확인하는 중"):
                    core.review(card, q, answer)
                    core.score_cards([card], data["reqs"], data["decomposition"])
                data.pop("question")
                save()
                st.rerun()

# ---------- (C) 포트폴리오 ----------
else:
    st.header("포트폴리오")
    st.info(portfolio_view.DRAW_GUIDE)
    if len(cards) < 3:
        st.info("카드가 3장 이상 필요합니다.")
        st.stop()
    by_id = {c["id"]: c for c in cards}
    # 추천은 LLM 없이 코드 점수: 완성 여부 > 최고점 > 합계
    order = sorted(by_id, key=lambda x: (not core.missing_slots(by_id[x]), *core.rank(by_id[x])), reverse=True)
    chosen = st.multiselect("추천 카드 3장 (바꿀 수 있습니다)", order, default=order[:3], max_selections=3,
                            format_func=lambda x: by_id[x]["title"] + ("" if not core.missing_slots(by_id[x]) else " (미완성)"))
    if st.button("포트폴리오 만들기", type="primary", disabled=len(chosen) != 3):
        picked = [by_id[x] for x in chosen]
        with st.spinner("세 섹션과 Proficiency를 쓰고, 문장 길이와 숫자를 확인하는 중"):
            with ThreadPoolExecutor(max_workers=4) as pool:
                prof_job = pool.submit(core.make_proficiency, picked)
                blocks = list(pool.map(lambda c: core.make_block(c, data["reqs"], data.get("decomposition", [])), picked))
                proficiency = prof_job.result()
        old = data.get("portfolio", {})
        data["portfolio"] = {"title": old.get("title") or "포트폴리오",
                             "project": old.get("project") or (data.get("profile") or {}).get("topic") or "",
                             "proficiency": proficiency, "blocks": blocks}
        data["interview"] = {}
        save()

    images = data.setdefault("images", {})  # {"project" 또는 카드 id: base64 PNG}. 카드를 다시 만들어도 남는다.

    def image_slot(key, hints):
        st.markdown(f"**{portfolio_view.ARCH_LABEL}** (선택)")
        portfolio_view.show_hints(hints)
        gen = st.session_state.setdefault("img_gen", 0)
        up = st.file_uploader("직접 그린 그림 올리기", type=["png", "jpg", "jpeg"], key=f"img_{key}_{gen}")
        if up is not None:
            encoded = base64.b64encode(portfolio_doc.normalize_image(up.getvalue())).decode()
            if images.get(key) != encoded:
                images[key] = encoded
                save()
        if key in images:
            st.image(base64.b64decode(images[key]), width=480)
            if st.button("그림 빼기", key=f"rm_{key}"):
                images.pop(key)
                st.session_state.img_gen = gen + 1  # 올림 칸을 비운다
                save()
                st.rerun()

    if pf := data.get("portfolio"):
        with st.expander("문서 제목, 프로젝트 이름, Proficiency 직접 고치기"):
            with st.form("pf_head"):
                title = st.text_input("문서 제목", value=pf["title"])
                project = st.text_input("프로젝트 이름", value=pf["project"])
                prof = st.text_area("Proficiency (한 줄에 하나)", value="\n".join(pf["proficiency"]), height=160)
                if st.form_submit_button("저장"):
                    pf.update(title=title.strip() or "포트폴리오", project=project.strip(),
                              proficiency=[x.strip("-•· ").strip() for x in prof.splitlines() if x.strip()])
                    save()
                    st.rerun()
        st.markdown(f"## {pf['title']}")
        portfolio_view.show_proficiency(pf["proficiency"])
        if not pf["proficiency"]:
            st.caption("카드에서 근거를 찾은 Proficiency가 없습니다. 위 '직접 고치기'에서 쓸 수 있습니다.")
        st.markdown("### Project Portfolio")
        if pf["project"]:
            st.markdown(f"**{pf['project']}**")
        image_slot("project", list(dict.fromkeys(x for b in pf["blocks"] for x in b.get("architecture", []))))
        asked = data.setdefault("interview", {})
        for n, b in enumerate(pf["blocks"]):
            st.divider()
            portfolio_view.show_block(b, n + 1)
            portfolio_view.show_notes(b.get("notes"))
            with st.expander("이 섹션 직접 고치기"):
                with st.form(f"edit_block_{n}"):
                    title = st.text_input("제목", value=b["title"])
                    edited = {k: st.text_area(f"{label} (한 줄에 하나)", value="\n".join(b[k]), height=120)
                              for k, label in core.BLOCK_KEYS.items()}
                    if st.form_submit_button("저장"):
                        new = {"title": title, **{k: [x for x in v.splitlines() if x.strip()] for k, v in edited.items()}}
                        if card := by_id.get(b.get("card_id")):
                            checked, notes = core.recheck_block(new, card)
                            b.update(checked, notes=notes)
                        else:  # 카드를 지웠으면 대조할 근거가 없어 그대로 둔다.
                            b.update(new, notes=["카드가 보관함에 없어 숫자와 길이를 확인하지 못했습니다."])
                        save()
                        st.rerun()
            image_slot(b.get("card_id", f"s{n}"), b.get("architecture", []))
            if st.button("이 섹션으로 면접 예상 질문 받기", key=f"iv_{n}"):
                with st.spinner("네 관점에서 읽는 중"):
                    asked[str(n)] = agents.interview(b, data["reqs"], data.get("decomposition", []))
                save()
            for x in asked.get(str(n), []):
                st.markdown(f"- **{agents.AGENTS[x['agent']]['name']}**: {x['question']}")

        st.divider()
        doc = core.document(pf, {k: base64.b64decode(v) for k, v in images.items()})
        markdown = portfolio_doc.to_markdown(doc)
        left, right = st.columns(2)
        with left:
            copy_button(markdown, "마크다운 복사")
        right.download_button("PDF 다운로드", pdf_bytes(doc), f"{portfolio_doc.plain(pf['title'])}.pdf",
                              mime="application/pdf", type="primary")
        with st.expander("마크다운 미리보기"):
            st.code(markdown, language="markdown", wrap_lines=True)
