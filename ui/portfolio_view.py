"""포트폴리오 화면. 전체 폭 세로 배치, 소제목은 검은색. 문서 모양은 portfolio_doc(PDF·마크다운)과 같다."""
import streamlit as st

from portfolio_doc import ARCH_LABEL, SUBTITLES

DRAW_GUIDE = ("아키텍처 그림은 엑스칼리드로우, PPT, 그림판처럼 쓸 수 있는 도구로 **직접 그려 넣어 주세요**. "
              "직접 그린 그림이 AI가 만든 그림보다 진정성 있게 보입니다. 올린 그림만 PDF에 들어갑니다.")


def show_proficiency(items):
    if items:
        st.markdown("### Proficiency\n" + "\n".join(f"- {t}" for t in items))


def show_block(block, n):
    st.markdown(f"#### {n}. {block['title']}")
    body = []
    for label, key, marker in SUBTITLES:
        items = block.get(key) or []
        if not items:
            continue
        body.append(f"- **{label}**")
        body += [f"    {i}. {t}" if marker == "num" else f"    - {t}" for i, t in enumerate(items, 1)]
    st.markdown("\n".join(body))


def show_hints(lines):
    """그릴 때 참고할 구성 요소와 데이터 흐름. 없으면 아무것도 보이지 않는다."""
    if lines:
        st.caption("그릴 때 참고할 구성 요소와 데이터 흐름  \n" + "  \n".join(f"· {x}" for x in lines))


def show_notes(notes):
    """보완할 점. 화면에만 보이고 문서에는 들어가지 않는다."""
    if notes:
        st.warning("**보완할 점** (문서에는 들어가지 않습니다)\n" + "\n".join(f"- {x}" for x in notes))


__all__ = ["ARCH_LABEL", "DRAW_GUIDE", "show_block", "show_hints", "show_notes", "show_proficiency"]
