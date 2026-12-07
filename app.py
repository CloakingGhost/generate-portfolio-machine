"""신이비 프로토타입: 가입 → 로그인 → 공고·경험 입력 → 경험 카드 → 1분 대본 → 포트폴리오 → 예상 면접 → 결과.

정상 흐름 위주라 예외 처리는 최소다. AI를 부르지 않는 규칙은 core, flow, interview에 있다.
"""
import base64
import html
import os
from concurrent.futures import ThreadPoolExecutor

import streamlit as st

# 배포 환경(Streamlit Cloud)은 설정을 Secrets에 넣는다. 환경변수로 옮긴 뒤에 나머지 모듈을 불러온다.
try:
    SECRETS = {k: str(v) for k, v in st.secrets.items() if isinstance(v, (str, int, float))}
except FileNotFoundError:  # 로컬에는 secrets 파일이 없고 .env를 쓴다.
    SECRETS = {}
os.environ.update(SECRETS)

import agents  # noqa: E402
import core  # noqa: E402
import db  # noqa: E402
import devview  # noqa: E402
import flow  # noqa: E402
import interview  # noqa: E402
import jobkorea  # noqa: E402
import llm  # noqa: E402
import ncs  # noqa: E402
import portfolio_doc  # noqa: E402
from ui import portfolio_view  # noqa: E402
from ui.copy_button import copy_button  # noqa: E402

st.set_page_config(page_title="신이비 경험 정리", layout="wide")


@st.cache_data(max_entries=4, show_spinner="PDF를 만드는 중이에요")
def pdf_bytes(doc):
    return portfolio_doc.to_pdf(doc)


DEMO = llm.ROOT / "data" / "demo"  # 개인 경험이 담긴 로컬 전용 시연 자료(커밋하지 않음)
PRE_PROMPT = llm.ROOT / "data" / "pre_prompt.txt"
STEPS = ["3. 공고·경험 입력", "4. 경험 카드", "5. 1분 대본", "6. 포트폴리오", "7. 예상 면접", "8. 면접 결과"]
INPUT, CARDS, SCRIPT, PORTFOLIO, MOCK, RESULT = STEPS
MAX_QUESTIONS = 5  # 카드 하나에 받는 구체화 질문 수
SHOW_NCS = os.getenv("SHOW_NCS", "on") == "on"  # 공고 분석의 NCS 연결 표시. 시연에서는 SHOW_NCS=off.
STATE_VERSION = 6
# APP_CODE를 정하면 '공유 모드': 초대 코드를 요구하고, 내 경험이 담긴 시연 자료를 숨긴다.
APP_CODE = os.getenv("APP_CODE", "")


def demo_text(name):
    path = DEMO / name
    return path.read_text(encoding="utf-8") if path.exists() else ""


def save():
    db.save(st.session_state.user, st.session_state.data)


def go(step):
    """다음 실행 맨 앞에서 단계를 바꾼다. 단계 위젯이 그려진 뒤에는 그 값을 바로 바꿀 수 없어서다."""
    st.session_state.goto = step


def lines_of(text):
    return [x.strip("-•· ").strip() for x in text.splitlines() if x.strip()]


# 배포했는데 초대 코드를 빠뜨리면 누구나 API 키를 쓰게 되므로 열지 않는다.
if SECRETS and not APP_CODE:
    st.error("Secrets에 APP_CODE를 설정해야 앱이 열려요.")
    st.stop()


# ---------- 1. 가입 → 2. 로그인 ----------
def show_signup(value):
    st.session_state.signup = value


if "user" not in st.session_state:
    signup = st.session_state.get("signup", True)  # 처음 오면 가입부터
    st.html("<style>[data-testid='stFormSubmitButton'] button"
            "{background:#e5e7eb;border:1px solid #d1d5db;color:#111827}"
            "[data-testid='stFormSubmitButton'] button:hover{background:#d1d5db;border-color:#9ca3af;color:#111827}</style>")
    _, middle, _ = st.columns([1, 2, 1])  # 화면 폭의 절반만 쓴다.
    with middle:
        st.title("회원가입" if signup else "로그인")
        st.markdown(":red[프로토타입이라 회원정보 보안이 되지 않아요. 실제로 쓰는 비밀번호는 넣지 마세요.]")
        if APP_CODE:
            st.info("팀 시험용이에요. 입력한 내용은 앱 서버에 저장되고 AI(OpenAI)로 보내져요. 개인정보, 키, 실제 비밀번호는 넣지 마세요. "
                    "서버가 다시 시작되면 계정과 카드가 지워질 수 있어요.")
        if note := st.session_state.pop("login_note", None):
            st.success(note)
        with st.form("signup_form" if signup else "login_form"):
            uid = st.text_input("아이디")
            pw = st.text_input("비밀번호", type="password")
            code = st.text_input("초대 코드", type="password") if APP_CODE else ""
            submitted = st.form_submit_button("가입하기" if signup else "로그인")
        st.button("이미 계정이 있어요 · 로그인" if signup else "처음이에요 · 가입하기", type="tertiary",
                  on_click=show_signup, args=(not signup,))
    if submitted and uid and pw:
        if APP_CODE and code != APP_CODE:
            st.error("초대 코드가 달라요.")
            st.stop()
        if signup:
            if not db.signup(uid, pw):
                st.error("이미 있는 아이디예요.")
                st.stop()
            st.session_state.signup = False
            st.session_state.login_note = "가입했어요. 로그인해 주세요."
            st.rerun()
        state = db.login(uid, pw)
        if state is None:
            st.error("아이디 또는 비밀번호가 달라요.")
            st.stop()
        if state.get("v") != STATE_VERSION:
            # 이전 버전에는 걸러 낸 경험의 제목이 남아 있을 수 있어 새로 시작한다.
            state = {"v": STATE_VERSION}
        st.session_state.user, st.session_state.data = uid, state
        st.session_state.step = CARDS if state.get("cards") else INPUT
        st.rerun()
    st.stop()

data = st.session_state.data
cards = data.setdefault("cards", [])
by_id = {c["id"]: c for c in cards}
st.session_state.setdefault("step", INPUT)
if goto := st.session_state.pop("goto", None):
    st.session_state.step = goto

with st.sidebar:
    st.write(f"사용자: **{st.session_state.user}**")
    step = st.radio("단계", STEPS, key="step")
    st.caption(f"모델: {llm.LARGE}" + (" · 가짜 응답" if os.getenv("FAKE_LLM") == "on" else ""))
    st.caption(f"누적 예상 비용 ${llm.total_cost():.4f}")
    # 개발용. DEV_TOOLS=on이거나 주소에 ?dev=1이 있을 때만 보인다. 사용자 상태(DB)에는 저장하지 않는다.
    dev_view = devview.enabled(os.getenv("DEV_TOOLS"), st.query_params.get("dev")) and \
        st.toggle("개발자 보기: 판단 근거", key="dev_view", value=False)


def next_button(target, label=None):
    st.button(label or f"다음: {target[3:]}", type="primary", on_click=go, args=(target,))


# ---------- 3. 공고와 경험을 한 화면에서 ----------
if step == INPUT:
    st.header("공고와 내 경험을 함께 넣어 주세요")
    st.caption("공고 분석과 경험 고르기를 한 번에 해요. 공고와 이어지는 경험만 카드로 만들어요.")
    left, right = st.columns(2, gap="large")
    with left:
        st.subheader("지원할 공고")
        url = st.text_input("잡코리아 공고 링크", placeholder="링크를 붙여 넣어요. 휴대폰에서 공유한 문구(제목 + 링크)도 그대로 괜찮아요", key="job_url")
        if url.strip():
            link, title = jobkorea.split_paste(url)
            if not link:
                st.caption("http로 시작하는 링크를 찾지 못했어요.")
            elif not jobkorea.posting_id(link):
                st.caption("잡코리아 공고 링크가 아니에요. 공고 화면을 캡처해 올려 주세요.")
            else:
                st.caption("공고 링크를 찾았어요." + (f" 제목: {title}" if title else ""))
        files = st.file_uploader("또는 공고 캡처 (여러 장 가능)", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True)
        st.caption("캡처를 올리면 링크보다 캡처를 먼저 읽어요. 링크를 못 읽으면 캡처를 올려 주세요.")
    with right:
        st.subheader("내 경험")
        with st.expander("사전 프롬프트: 경험이 담긴 AI 대화에 붙여 넣으세요"):
            prompt = PRE_PROMPT.read_text(encoding="utf-8")
            copy_button(prompt, "사전 프롬프트 복사")
            st.code(prompt, language=None, wrap_lines=True, height=240)
        if not APP_CODE and (demo := demo_text("experience.txt")) and st.button("시연 경험 불러오기"):
            st.session_state.exp_text = demo
        raw = st.text_area("AI가 정리해 준 경험을 붙여 넣어 주세요", key="exp_text", height=300)
    if data.get("job"):
        st.caption("이미 분석한 결과가 있어요. 다시 분석하면 카드, 대본, 포트폴리오, 면접이 새로 바뀌어요.")
    if st.button("분석 시작", type="primary", disabled=not ((url or files) and raw.strip())):
        images = [(f.type, f.getvalue()) for f in files or []]
        with st.spinner("공고를 읽고, 내 경험 중 공고에 맞는 것을 골라 점수를 매기는 중이에요"):
            try:
                result = flow.analyze(url, images, raw)
            except flow.InputError as e:
                st.error(str(e))
                st.stop()
        for key in ("question", "scripts", "portfolio", "mock"):
            data.pop(key, None)
        data.update(result)
        save()
        go(CARDS)
        st.rerun()


# ---------- 4. 경험 카드 (완성 / 미완성) + 구체화 질문 모달 ----------
def card_details(c):
    """점수 근거와 직접 고치기. 카드 하나의 자세한 내용."""
    req_text = {r["id"]: r["text"] for r in data["reqs"]}
    if c.get("thinking"):
        st.markdown(f"**생각 과정 {c['process']}/100** (기술 난이도가 아니라 어떤 생각으로 했는지)")
        st.markdown("\n".join(
            f"- {t['criterion']} (가중치 {agents.WEIGHTS[t['criterion']]}): {['없음', '조금', '드러남'][t['level']]}"
            + (f" — 더 있으면 좋은 것: {t['missing']}" if t["level"] < 2 and t["missing"] else "")
            for t in c["thinking"]))
    st.markdown("**공고와 연결한 근거**")
    for m in c["matches"]:
        st.markdown(f"- **{m['score']}점** · {m['req_id']} {req_text.get(m['req_id'], '')}")
        crit = ncs.label(m["item_id"]) if m.get("item_id") else "NCS 항목 없이 요건 기준으로 판단"
        st.caption(f"기준: {crit}  \n내 경험: “{m['quote']}”  \n이유: {m['reason']}")
    if c.get("checks"):
        st.caption("확인 필요(점수에 넣지 않음)  \n" + "  \n".join(f"· {x['req_id']} {x['note']}" for x in c["checks"]))
    if c.get("ai_delegated"):
        st.caption("AI에 맡긴 일(내 행동에서 제외): " + " / ".join(c["ai_delegated"]))
    # 칸 내용은 여기서 바로 고친다. 키에 rev를 넣어 답변 반영 뒤 새 값이 보이게 한다.
    with st.form(f"edit_{c['id']}_{c['rev']}"):
        title = st.text_input("제목", value=c["title"])
        inputs = {k: st.text_area(label + (f" (필요 {core.REQUIRED[k]}개 이상)" if k in core.REQUIRED else " (선택)"),
                                  value="\n".join(c.get(k, [])), height=90, placeholder="한 줄에 하나")
                  for k, label in core.SLOTS.items()}
        arch = st.text_area("구성 요소와 데이터 흐름 (선택, 아키텍처 그림을 그릴 때 참고)", value="\n".join(c.get("architecture", [])),
                            height=70, placeholder="예: 화면 → 서버: 질문 전달")
        saved = st.form_submit_button("수정 저장")
    if saved:
        c["title"], c["edited"], c["rev"] = title, True, c["rev"] + 1
        for k, v in inputs.items():
            c[k] = lines_of(v)
        c["architecture"] = lines_of(arch)
        with st.spinner("고친 내용으로 다시 채점하는 중이에요"):
            core.score_cards([c], data["reqs"], data["decomposition"])
        data.pop("question", None)
        save()
        st.rerun()


@st.dialog("경험 구체화", width="large")
def refine(card_id):
    """질문 하나에 답하면 카드를 보완한다. 대화 기록은 쌓아 보이지 않고 지금 질문만 보여 준다."""
    card = by_id[card_id]
    st.markdown(f"#### {card['title']}")
    missing = [core.SLOTS[m] for m in core.missing_slots(card)]
    st.caption(("채울 칸: " + ", ".join(missing)) if missing else "완성 카드예요. 답하면 더 구체적인 카드가 돼요.")
    note = st.session_state.get("refine_note")
    q = data.get("question") if (data.get("question") or {}).get("card") == card_id else None
    if note and note["card"] == card_id and not q:
        if note["added"]:
            st.success("카드에 넣은 것\n" + "\n".join(f"- {x}" for x in note["added"]))
        elif note["skipped"]:
            st.info("이 질문은 넘어갔어요.")
        else:
            st.info("카드에 새로 넣을 내용을 찾지 못했어요.")
        if note.get("feedback"):
            st.caption(f"더 적으면 좋은 것: {note['feedback']}")
    if len(card["qa"]) >= MAX_QUESTIONS:
        st.info(f"이 카드의 질문 {MAX_QUESTIONS}번을 모두 썼어요. 남은 내용은 '자세히 보기'에서 직접 고칠 수 있어요.")
        if st.button("카드 보기", type="primary"):
            st.session_state.pop("refine_note", None)
            st.rerun()
        return
    if not q:
        if note and note["card"] == card_id:
            left, right = st.columns(2)
            ask_more = left.button(f"다음 질문 받기 ({len(card['qa']) + 1}/{MAX_QUESTIONS})", type="primary")
            if right.button("카드 보기"):
                st.session_state.pop("refine_note", None)
                st.rerun()
            if not ask_more:
                return
        with st.spinner("누가 물을지 정하고 질문을 만드는 중이에요"):
            data["question"] = {"card": card_id, **agents.ask(card, data["reqs"], data["decomposition"], None, missing,
                                                              MAX_QUESTIONS - len(card["qa"]))}
        st.session_state.pop("refine_note", None)
        save()
        q = data["question"]
    agent = agents.AGENTS[q["agent"]]
    st.caption(f"**{agent['name']}**{' · 이어서 묻기' if q['follow_up'] else ''} · {q['why']}")
    st.markdown(f"### {q['question']}")
    what, frame, example = agent["guide"]
    with st.expander("답변 가이드"):
        if q["think_about"]:
            st.markdown("**이런 쪽도 떠올려 보세요**\n" + "\n".join(f"- {x}" for x in q["think_about"]))
        st.markdown(f"- 무엇을 쓰나: {what}\n- 이 틀로 써도 돼요: `{frame}`\n- 예시(다른 상황): {example}")
        st.caption(f"핵심만 짧게 써도 돼요. {agents.HINDSIGHT}")
    answer = st.text_area("답변", key=f"ans_{card_id}_{len(card['qa'])}", height=140,
                          placeholder="떠오르는 만큼 적거나, 대화했던 AI의 인터뷰 결과를 붙여 넣어 주세요")
    a, b, c = st.columns(3)
    send = a.button("답변 반영", type="primary", disabled=not answer.strip())
    skip = b.button("모르겠어요, 넘어가기")
    if c.button("대화했던 AI에게 물어보기", help="기억이 안 날 때, 그 작업을 함께 한 AI에게 인터뷰를 받는 프롬프트를 만들어요"):
        with st.spinner("인터뷰 프롬프트를 만드는 중이에요"):
            q["handoff"] = agents.handoff(card, q)
        save()
    if q.get("handoff"):
        st.info("1. 프롬프트를 복사해 그 작업을 했던 AI 대화에 붙여 넣으세요.  \n2. 인터뷰가 끝나면 나온 결과를 복사해 위 답변 칸에 붙여 넣으세요.")
        st.code(q["handoff"], language="markdown", wrap_lines=True, height=220)
    if send or skip:
        if send:
            with st.spinner("답변을 카드에 넣고 다시 채점하는 중이에요"):
                core.review(card, q, answer)
                core.score_cards([card], data["reqs"], data["decomposition"])
        else:
            core.skip(card, q)
        turn = card["qa"][-1]
        st.session_state.refine_note = {"card": card_id, "added": turn["added"], "feedback": turn["feedback"], "skipped": skip}
        data.pop("question", None)
        save()
        st.rerun(scope="fragment")


def card_tile(c):
    with st.container(border=True):
        st.markdown(f"**{c['title']}**")
        process = "미채점" if c.get("process") is None else f"{c['process']}/100"
        missing = core.missing_slots(c)
        st.caption(f"공고 적합: {c['fit']} · 생각 과정 {process}"
                   + (f"  \n채울 칸: {', '.join(core.SLOTS[m] for m in missing)}" if missing else ""))
        for label, key in (("문제", "problem"), ("결과", "results")):
            if c.get(key):
                st.markdown(f"- {label}: {c[key][0]}")
        left, right = st.columns(2)
        left.button("질문에 답해 보완하기", key=f"refine_{c['id']}", type="primary" if missing else "secondary",
                    on_click=lambda: st.session_state.update(refine=c["id"], refine_note=None))
        right.button("1분 대본 만들기", key=f"to_script_{c['id']}",
                     on_click=lambda: st.session_state.update(goto=SCRIPT, script_card=c["id"]))
        with st.expander("자세히 보기 · 직접 고치기"):
            card_details(c)


def table(rows, empty):
    if rows:
        st.dataframe(rows, hide_index=True)
    else:
        st.caption(empty)


def dev_panel():
    """개발자 보기: 저장된 판단 근거만 보여 준다. 새로 계산하지 않는다."""
    with st.container(border=True):
        st.subheader("개발자 보기: 판단 근거")
        st.caption(f"저장된 값만 보여 줘요. 없는 값은 '{devview.MISSING}'으로 나와요.")
        st.markdown("**공고 요건별 NCS 연결**")
        for v in devview.requirement_views(data["reqs"], data.get("decomposition")):
            with st.expander(f"{v['id']} · {v['type']} · {v['text']}"):
                if v["skipped"]:
                    st.caption(v["note"])
                    continue
                st.markdown(f"- 풀어쓴 행동: {v['actions']}\n- 핵심 기술 이름: {v['core_terms']}\n"
                            f"- 면접 관점: {v['angles']}\n- 연결 등급: {v['grade']}")
                st.markdown("**연결한 NCS 항목**")
                table(v["links"], "연결한 항목이 없어요." if v["links_saved"] else devview.MISSING)
                if t := v["trace"]:
                    st.markdown("**판정 과정**")
                    st.caption(f"{t['summary']}  \n1단계 요소: {t['element_ids']}  \n찾아본 낱말: {t['keywords']}")
                    table(t["kept"], "남긴 항목이 없어요.")
                else:
                    st.caption(f"판정 과정: {devview.MISSING}")
                st.markdown("**제외한 항목**")
                table(v["rejected"], "제외한 항목이 없어요.")
                st.markdown("**채점 기준**\n" + "\n".join(f"- {x}" for x in v["rubric"]))
                st.markdown(f"**설명 안 되는 부분**: {v['gap_note']}")
                st.markdown("**확인할 점**\n" + ("\n".join(f"- {x}" for x in v["flags"]) or "- 없음"))
        st.markdown("**경험 카드별 채점**")
        if not cards:
            st.caption("저장된 카드가 없어요.")
        for c in sorted(cards, key=core.rank, reverse=True):
            v = devview.card_view(c, data["reqs"])
            with st.expander(f"{v['title']} · {v['fit']} · 생각 과정 {v['process']}"):
                st.markdown(f"- 공고 적합: 최고 {v['top']}점 · 합계 {v['total']}점 · {v['fit']}\n- 생각 과정: {v['process']}")
                st.markdown("**요건별 점수**")
                table(v["matches"], "연결된 요건이 없어요.")
                st.markdown("**확인 필요 (점수에 넣지 않음)**")
                table(v["checks"], "없어요.")
                st.markdown("**생각 과정 5항목**")
                table(v["thinking"], "없어요." if v["thinking_saved"] else devview.MISSING)
                st.markdown("**점수에서 뺀 AI가 한 일**\n" + ("\n".join(f"- {x}" for x in v["ai_delegated"]) or "- 없음"))


if step == CARDS:
    st.header("경험 카드")
    if not data.get("job"):
        st.info("먼저 3. 공고·경험 입력을 끝내 주세요.")
        next_button(INPUT, "입력하러 가기")
        st.stop()
    job = data["job"]
    st.caption(f"지원 공고: **{job['position']}** · 공고와 이어지는 경험만 점수 순으로 보여 드려요.")
    with st.expander("공고에서 읽은 요건"):
        by_req = {x["req_id"]: x for x in data.get("decomposition", [])}
        for r in data["reqs"]:
            item = by_req.get(r["id"], {})
            extra = "지원조건이라 채점하지 않아요" if item.get("type") == "지원조건" else \
                "듣고 싶어 하는 관점: " + (", ".join(item.get("angles", [])) or "-")
            st.markdown(f"- **{r['id']}** {r['text']}  \n  {extra}" + (f" · NCS 연결 {item.get('grade', '없음')}" if SHOW_NCS else ""))
    if dev_view:
        dev_panel()
    if not cards:
        st.warning("공고와 이어지는 경험을 찾지 못했어요. 문제와 내가 한 일이 드러나게 경험을 더 적어 다시 분석해 주세요.")
        next_button(INPUT, "입력으로 돌아가기")
        st.stop()
    order = sorted(cards, key=core.rank, reverse=True)
    done = [c for c in order if not core.missing_slots(c)]
    todo = [c for c in order if core.missing_slots(c)]
    for title, group, empty in (("완성 카드", done, "아직 완성 카드가 없어요. 아래 미완성 카드의 질문에 답해 보세요."),
                                ("미완성 카드", todo, "모든 카드가 완성됐어요.")):
        st.subheader(f"{title} {len(group)}장")
        if title == "미완성 카드" and group:
            st.caption("'질문에 답해 보완하기'를 누르면 면접관 관점의 질문이 나와요. 답하면 카드가 채워져요.")
        if not group:
            st.caption(empty)
        cols = st.columns(2)
        for n, c in enumerate(group):
            with cols[n % 2]:
                card_tile(c)
    next_button(SCRIPT)
    if (rid := st.session_state.pop("refine", None)) in by_id:
        refine(rid)


# ---------- 5. 두괄식 면접용 1분 대본 ----------
TIP_CSS = """<style>
.tip{position:relative;display:inline-block;cursor:help;color:#6b7280;font-size:1.05rem;margin-left:.35rem}
.tip .tiptext{visibility:hidden;opacity:0;transition:opacity .15s;position:absolute;left:1.4rem;top:-.2rem;z-index:10;
 width:300px;background:#111827;color:#fff;font-size:.85rem;font-weight:400;line-height:1.45;padding:.55rem .7rem;border-radius:.45rem}
.tip:hover .tiptext{visibility:visible;opacity:1}
.script{font-size:1.12rem;line-height:1.95}
</style>"""

if step == SCRIPT:
    st.header("면접용 1분 대본")
    if not cards:
        st.info("먼저 경험 카드를 만들어 주세요.")
        next_button(INPUT, "입력하러 가기")
        st.stop()
    order = [c["id"] for c in sorted(cards, key=lambda c: (not core.missing_slots(c), *core.rank(c)), reverse=True)]
    first = st.session_state.get("script_card")
    pick = st.selectbox("어느 경험으로 만들까요?", order, index=order.index(first) if first in order else 0,
                        format_func=lambda x: by_id[x]["title"] + ("" if not core.missing_slots(by_id[x]) else " (미완성)"))
    st.session_state.script_card = pick
    card = by_id[pick]
    scripts = data.setdefault("scripts", {})
    current = scripts.get(pick)
    if st.button("다시 만들기" if current else "대본 만들기", type="primary"):
        with st.spinner("공고가 듣고 싶어 하는 관점으로 1분 대본을 쓰고, 길이와 숫자를 확인하는 중이에요"):
            scripts[pick] = core.make_script(card, data["reqs"], data["decomposition"])
        save()
        current = scripts[pick]
    if current:
        st.html(TIP_CSS)
        tip = html.escape(core.SCRIPT_GUIDE)
        st.markdown(f"#### {html.escape(card['title'])}<span class='tip'>ⓘ<span class='tiptext'>{tip}</span></span>",
                    unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown(f"<div class='script'>\n\n{current['text']}\n\n</div>", unsafe_allow_html=True)
        st.caption(f"공백 빼고 {current['chars']}자 · 소리 내어 읽으면 1분 안팎이에요.")
        if current["rev"] != card["rev"]:
            st.info("카드가 바뀌었어요. 다시 만들면 바뀐 내용이 들어가요.")
        if current["notes"]:
            st.caption("확인할 점  \n" + "  \n".join(f"· {x}" for x in current["notes"]))
    next_button(PORTFOLIO)


# ---------- 6. 카드 3장 → 포트폴리오 ----------
if step == PORTFOLIO:
    st.header("포트폴리오")
    if not cards:
        st.info("먼저 경험 카드를 만들어 주세요.")
        next_button(INPUT, "입력하러 가기")
        st.stop()
    st.info(portfolio_view.DRAW_GUIDE)
    # 추천은 LLM 없이 코드 점수: 완성 여부 > 최고점 > 합계
    order = sorted(by_id, key=lambda x: (not core.missing_slots(by_id[x]), *core.rank(by_id[x])), reverse=True)
    chosen = st.multiselect("추천 카드 3장 (바꿀 수 있어요)", order, default=order[:3], max_selections=3,
                            format_func=lambda x: by_id[x]["title"] + ("" if not core.missing_slots(by_id[x]) else " (미완성)"))
    if len(order) < 3:
        st.caption(f"카드가 {len(order)}장이라 있는 만큼으로 만들어요.")
    if st.button("포트폴리오 만들기", type="primary", disabled=not chosen):
        picked = [by_id[x] for x in chosen]
        with st.spinner("섹션과 Proficiency를 쓰고, 문장 길이와 숫자를 확인하는 중이에요"):
            with ThreadPoolExecutor(max_workers=4) as pool:
                prof_job = pool.submit(core.make_proficiency, picked)
                blocks = list(pool.map(lambda c: core.make_block(c, data["reqs"], data.get("decomposition", [])), picked))
                proficiency = prof_job.result()
        old = data.get("portfolio", {})
        data["portfolio"] = {"title": old.get("title") or "포트폴리오",
                             "project": old.get("project") or (data.get("profile") or {}).get("topic") or "",
                             "proficiency": proficiency, "blocks": blocks}
        data.pop("mock", None)  # 포트폴리오가 바뀌면 면접도 새로 한다.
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
                    pf.update(title=title.strip() or "포트폴리오", project=project.strip(), proficiency=lines_of(prof))
                    save()
                    st.rerun()
        st.markdown(f"## {pf['title']}")
        portfolio_view.show_proficiency(pf["proficiency"])
        if not pf["proficiency"]:
            st.caption("카드에서 근거를 찾은 Proficiency가 없어요. 위 '직접 고치기'에서 쓸 수 있어요.")
        st.markdown("### Project Portfolio")
        if pf["project"]:
            st.markdown(f"**{pf['project']}**")
        image_slot("project", list(dict.fromkeys(x for b in pf["blocks"] for x in b.get("architecture", []))))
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
                            b.update(new, notes=["카드가 보관함에 없어 숫자와 길이를 확인하지 못했어요."])
                        data.pop("mock", None)
                        save()
                        st.rerun()
            image_slot(b.get("card_id", f"s{n}"), b.get("architecture", []))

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
        next_button(MOCK)


# ---------- 7. 예상 면접: 면접관 두 명, 지금 질문만 ----------
STAGE_CSS = """<style>
.seat{display:flex;flex-direction:column;align-items:center;border:2px solid #111827;border-radius:14px;padding:18px 14px 14px;
 min-height:330px;background:#fafafa}
.bubble{position:relative;width:92%;min-height:96px;background:#fff;border:2px solid #111827;border-radius:18px;padding:12px 16px;
 font-size:1.05rem;line-height:1.55;color:#111827;margin-bottom:22px}
.bubble:after{content:"";position:absolute;bottom:-12px;left:46%;border-width:12px 10px 0;border-style:solid;
 border-color:#111827 transparent transparent}
.bubble.quiet{visibility:hidden}
.head{width:74px;height:74px;border:2px solid #111827;border-radius:50%;background:#fff}
.body{width:150px;height:78px;border:2px solid #111827;border-radius:28px 28px 10px 10px;background:#fff;margin-top:6px}
.who{margin-top:10px;font-weight:600;color:#111827}
.seat.on{border-color:#2563eb;background:#eff6ff}
</style>"""


def seat(key, question=None):
    on = question is not None
    bubble = f"<div class='bubble'>{html.escape(question)}</div>" if on else "<div class='bubble quiet'>.</div>"
    st.html(f"{STAGE_CSS}<div class='seat{' on' if on else ''}'>{bubble}<div class='head'></div><div class='body'></div>"
            f"<div class='who'>{agents.AGENTS[key]['name']} 면접관</div></div>")


def ask_next(mock, follow_up=False):
    """규칙(interview)이 다음 사람을 정하고, 그 사람의 질문만 AI가 만든다."""
    nxt = interview.next_asker(mock["pair"], mock["turns"], follow_up)
    if nxt is None:
        mock["current"], mock["done"] = None, True
        return
    again = follow_up and mock["turns"] and nxt == mock["turns"][-1]["agent"]
    question = agents.mock_question(nxt, data["portfolio"], data["reqs"], data["decomposition"], mock["turns"], bool(again))
    mock["current"] = {"agent": nxt, "question": question, "follow_up": bool(again)}


if step == MOCK:
    st.header("예상 면접")
    if not data.get("portfolio"):
        st.info("먼저 6. 포트폴리오를 만들어 주세요. 면접관은 만든 포트폴리오와 공고를 보고 물어요.")
        next_button(PORTFOLIO, "포트폴리오 만들러 가기")
        st.stop()
    mock = data.get("mock")
    if not mock:
        st.markdown("포트폴리오와 공고를 읽은 면접관 두 명이 번갈아 물어요. "
                    f"모두 {interview.MIN_TURNS}~{interview.MAX_TURNS}번 묻고, 중간에 그만둬도 답한 것까지 돌아볼 수 있어요.")
        if st.button("면접 시작", type="primary"):
            mock = data["mock"] = interview.new()
            with st.spinner("면접관이 포트폴리오를 읽는 중이에요"):
                ask_next(mock)
            save()
            st.rerun()
        st.stop()
    if mock["done"]:
        st.success(f"면접이 끝났어요. 질문 {len(interview.answered(mock))}개에 답했어요.")
        left, right = st.columns(2)
        left.button("결과 보기", type="primary", on_click=go, args=(RESULT,))
        if right.button("면접 다시 하기"):
            data.pop("mock")
            save()
            st.rerun()
        st.stop()
    cur = mock["current"]
    n = len(mock["turns"]) + 1
    st.caption(f"질문 {n} · 모두 {interview.MIN_TURNS}~{interview.MAX_TURNS}번 물어요. 말하듯 편하게 답해 주세요.")
    left, right = st.columns(2, gap="large")
    for col, key in zip((left, right), mock["pair"]):
        with col:
            seat(key, cur["question"] if key == cur["agent"] else None)
    answer = st.text_area("내 답변", key=f"mock_answer_{n}", height=150, placeholder="면접관에게 말하듯 적어 주세요")
    a, b = st.columns([1, 1])
    if a.button("답변하기", type="primary", disabled=not answer.strip()):
        mock["turns"].append({**cur, "answer": answer.strip()})
        with st.spinner("면접관이 답을 듣고 다음 질문을 생각하는 중이에요"):
            deeper = False
            if len(mock["turns"]) < interview.MAX_TURNS:
                deeper = agents.mock_judge(cur["agent"], cur["question"], answer, data["portfolio"])["insufficient"]
            ask_next(mock, deeper)
        save()
        if mock["done"]:
            go(RESULT)
        st.rerun()
    if b.button("그만하고 결과 보기"):
        interview.quit_(mock)
        save()
        go(RESULT)
        st.rerun()


# ---------- 8. 면접 결과: 질문마다 의도와 보완점 ----------
if step == RESULT:
    st.header("면접 결과")
    mock = data.get("mock")
    turns = interview.answered(mock) if mock else []
    if not turns:
        st.info("아직 답한 면접 질문이 없어요.")
        next_button(MOCK, "예상 면접 하러 가기")
        st.stop()
    if mock.get("feedback") is None or len(mock["feedback"]) != len(turns):
        with st.spinner("질문마다 의도와 답변 보완점을 정리하는 중이에요"):
            mock["feedback"] = agents.mock_feedback(turns, data["portfolio"], data["reqs"], data["decomposition"])
        save()
    for i, (t, fb) in enumerate(zip(turns, mock["feedback"]), 1):
        with st.container(border=True):
            st.markdown(f"**질문 {i} · {agents.AGENTS[t['agent']]['name']} 면접관**" + (" · 이어서 물음" if t.get("follow_up") else ""))
            st.markdown(f"> {t['question']}")
            st.markdown(f"**내 답변**  \n{html.escape(t['answer'])}")
            st.markdown(f"**질문 의도**  \n{fb['intent'] or '-'}")
            st.markdown(f"**답변 보완점**  \n{fb['improve'] or '-'}")
    if st.button("면접 다시 하기"):
        data.pop("mock")
        save()
        go(MOCK)
        st.rerun()
