"""클릭 한 번으로 복사하는 버튼. st.code의 복사 아이콘은 마우스를 올려야 보여서 따로 둔다."""
import json

import streamlit as st


def copy_button(text, label="복사"):
    # 문자열 안의 "<"를 바꿔야 </script> 같은 글자가 태그를 끝내지 않는다.
    payload = json.dumps(text).replace("<", "\\u003c")
    st.html(f"""<button id="copy-button" type="button"
style="padding:0.5rem 1rem;border-radius:0.5rem;border:1px solid #ff4b4b;background:#ff4b4b;color:#fff;cursor:pointer;font:inherit">{label}</button>
<script>
const button = document.getElementById("copy-button");
button.onclick = () => navigator.clipboard.writeText({payload})
  .then(() => button.textContent = "복사했어요")
  .catch(() => button.textContent = "복사 실패: 아래 상자 오른쪽 위 아이콘을 눌러 주세요");
</script>""", unsafe_allow_javascript=True)
