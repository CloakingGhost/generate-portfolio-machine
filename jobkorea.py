"""잡코리아 공고 링크 한 건 읽기. 사용자가 버튼을 눌렀을 때만 두 번 요청하고, 원문은 저장하지 않는다.

상세 본문은 공고 페이지가 아니라 GI_Read_Comt_Ifrm 주소에서 따로 불러온다.
robots.txt상 일반 접속은 이 경로가 열려 있으나, 약관의 자동화 조항은 확인하지 못했다.
"""
import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE = "https://www.jobkorea.co.kr"
HEADERS = {"User-Agent": "prototype-client/0.1"}
MAX_IMAGES = 4


def posting_id(url):
    m = re.search(r"jobkorea\.co\.kr/Recruit/GI_Read/(\d+)", url or "")
    return m.group(1) if m else None


def fetch(url):
    """(본문 텍스트, [(mime, bytes)]). 이미지 공고면 본문 이미지를 함께 돌려줘 모델이 읽게 한다."""
    gno = posting_id(url)
    page_url = f"{BASE}/Recruit/GI_Read/{gno}"
    page = requests.get(page_url, headers=HEADERS, timeout=20)
    page.raise_for_status()
    title = BeautifulSoup(page.text, "html.parser").title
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
    return f"[공고 제목] {title.string if title else ''}\n{text}", images
