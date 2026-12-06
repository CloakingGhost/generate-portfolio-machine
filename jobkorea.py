"""잡코리아 공고 링크 한 건 읽기. 사용자가 버튼을 눌렀을 때만 두 번 요청하고, 원문은 저장하지 않는다.

상세 본문은 공고 페이지가 아니라 GI_Read_Comt_Ifrm 주소에서 따로 불러온다.
robots.txt상 일반 접속은 이 경로가 열려 있으나, 약관의 자동화 조항은 확인하지 못했다.
"""
import re
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE = "https://www.jobkorea.co.kr"
HEADERS = {"User-Agent": "prototype-client/0.1"}
MAX_IMAGES = 4
HOST = "jobkorea.co.kr"


def split_paste(text):
    """붙여 넣은 글 → (링크, 제목). 휴대폰 공유 문구는 '공고 제목 + 링크'가 한 덩어리로 온다.

    첫 http(s):// 부터 다음 공백·줄바꿈까지가 링크, 그 앞 글이 제목이다. 링크 뒤 글은 버린다.
    http가 없으면 링크는 None, 제목이 비었으면 None. 제목은 한 줄로 정리한다.
    """
    text = text or ""
    m = re.search(r"https?://\S+", text, re.I)
    if not m:
        return None, None
    title = " ".join(text[:m.start()].split())
    return m.group(0), title or None


def posting_id(url):
    """잡코리아(www, m 포함) 주소에서 공고 번호를. 잡코리아가 아니거나 번호가 없으면 None.

    GI_Read/<번호> 와 휴대폰 공유 주소의 Gno=<번호>(대소문자 무관)를 모두 읽는다.
    """
    try:
        parts = urlparse((url or "").strip())
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if parts.scheme.lower() not in ("http", "https") or not (host == HOST or host.endswith("." + HOST)):
        return None
    m = re.search(r"/Recruit/GI_Read/(\d+)", parts.path, re.I)
    if m:
        return m.group(1)
    for key, values in parse_qs(parts.query).items():
        if key.lower() == "gno" and values[0].isdigit():
            return values[0]
    return None


def fetch(url, title=None):
    """(본문 텍스트, [(mime, bytes)]). 이미지 공고면 본문 이미지를 함께 돌려줘 모델이 읽게 한다.

    title(붙여 넣은 공고 제목)이 있으면 페이지의 <title> 대신 그것을 [공고 제목] 줄에 쓴다.
    """
    gno = posting_id(url)
    page_url = f"{BASE}/Recruit/GI_Read/{gno}"
    page = requests.get(page_url, headers=HEADERS, timeout=20)
    page.raise_for_status()
    page_title = BeautifulSoup(page.text, "html.parser").title
    frame = requests.get(f"{BASE}/Recruit/GI_Read_Comt_Ifrm?Gno={gno}",
                         headers={**HEADERS, "Referer": page_url}, timeout=20)
    frame.raise_for_status()
    soup = BeautifulSoup(frame.text, "html.parser")
    sources = [i.get("data-src") or i.get("src") for i in soup.find_all("img")]
    for tag in soup(["script", "style"]):
        tag.decompose()
    text = re.sub(r"\n{2,}", "\n", soup.get_text("\n", strip=True))
    images = []
    for src in [s for s in sources if s][:MAX_IMAGES]:
        res = requests.get(urljoin(BASE, src), headers=HEADERS, timeout=20)
        mime = res.headers.get("content-type", "").split(";")[0]
        # 20KB 미만은 아이콘이나 장식 이미지로 보고 건너뛴다.
        if mime in ("image/png", "image/jpeg", "image/webp") and 20_000 < len(res.content) < 8_000_000:
            images.append((mime, res.content))
    if not title:
        title = (page_title.string or "").strip() if page_title else ""
    return f"[공고 제목] {title}\n{text}", images
