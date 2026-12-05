"""포트폴리오 덩어리 화면. 당일 디자이너가 맡을 자리이며, 약속은 show_block(block) 하나다."""
import html

import streamlit as st

MERMAID = """<pre class="mermaid">{code}</pre>
<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.esm.min.mjs";
mermaid.initialize({{ startOnLoad: true, securityLevel: "strict" }});
</script>"""


def show_mermaid(code, height=260):
    # LLM이 만든 문자열이라 반드시 escape해서 넣는다. mermaid는 글자 내용만 읽는다.
    st.iframe(MERMAID.format(code=html.escape(code)), height=height)


def show_block(block):
    with st.container(border=True):
        st.subheader(block["title"])
        show_mermaid(block["visual"]["code"])
        for col, (label, key) in zip(st.columns(3), [("원인", "causes"), ("과정", "process"), ("결과", "results")]):
            col.markdown(f"**{label}**")
            for item in block[key]:
                col.markdown(f"- {item}")


def to_markdown(blocks, *, sections=(("원인", "causes"), ("과정", "process"), ("결과", "results")), title=None):
    out = [f"# {title}\n"] if title else []
    for b in blocks:
        out.append(f"## {b['title']}\n\n```mermaid\n{b['visual']['code']}\n```\n")
        for label, key in sections:
            out.append(f"### {label}\n" + "\n".join(f"- {x}" for x in b[key]) + "\n")
    return "\n".join(out)
