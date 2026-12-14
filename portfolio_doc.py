"""포트폴리오 결과물: 마크다운과 PDF(A3 세로). 문장 길이 검사에 쓰는 글꼴 폭 측정도 여기서 한다.

문서 모양(dict):
    {"title": "포트폴리오", "proficiency": [str], "project": str, "project_image": bytes | None,
     "sections": [{"title": str, "image": bytes | None, "causes": [str], "process": [str], "results": [str]}]}
문장 안의 `백틱`은 기술 식별자(인라인 코드)다.
"""
import io
import re
from functools import lru_cache
from pathlib import Path

from fpdf import FPDF
from PIL import Image

FONTS = Path(__file__).parent / "fonts"
PAGE_W, PAGE_H = 841.89, 1190.55  # A3 세로(pt)
MARGIN_X, TOP, BOTTOM = 72, 72, PAGE_H - 70
CONTENT_W = PAGE_W - 2 * MARGIN_X
BODY, LEADING = 10, 16.5
LABEL_X = 14  # "문제 원인" 같은 소제목의 글머리표 다음
ITEM_X = 36   # 번호 목록 글자 시작
TEXT_W = CONTENT_W - ITEM_X  # 목록 한 줄의 폭. 문장 길이는 이 폭에 견준다.
MIN_FILL = 2 / 3
IMAGE_MAX_W, IMAGE_MAX_H = 0.8 * CONTENT_W, 340
INK, GREY, RULE = (34, 34, 34), (120, 120, 120), (225, 225, 225)
CODE_INK, CODE_BG = (205, 60, 60), (242, 241, 238)
SUBTITLES = [("문제 원인", "causes", "num"), ("해결 과정", "process", "num"), ("결과", "results", "circle")]
ARCH_LABEL = "전체적인 아키텍처"


# ---------- 인라인 코드 ----------
def runs(text):
    """[(글자, 코드인가)]. 백틱 짝이 안 맞으면 백틱을 지우고 모두 보통 글자로 본다."""
    if text.count("`") % 2:
        return [(text.replace("`", ""), False)]
    return [(part, i % 2 == 1) for i, part in enumerate(text.split("`")) if part]


def plain(text):
    return text.replace("`", "")


# ---------- 글꼴과 폭 ----------
class _PDF(FPDF):
    doc_name = ""

    def footer(self):
        self.set_font("Pretendard", "", 8)
        self.set_text_color(*GREY)
        self.text(MARGIN_X - 40, PAGE_H - 36, self.doc_name)
        num = str(self.page_no())
        self.text(PAGE_W - MARGIN_X + 40 - self.get_string_width(num), PAGE_H - 36, num)


def _new_pdf():
    pdf = _PDF(unit="pt", format="A3")
    pdf.add_font("Pretendard", "", FONTS / "Pretendard-Regular.ttf")
    pdf.add_font("Pretendard", "B", FONTS / "Pretendard-Bold.ttf")
    pdf.set_auto_page_break(False)
    pdf.c_margin = 0
    return pdf


@lru_cache(maxsize=1)
def _meter():
    return _new_pdf()


def _code_font(s, size):
    # 영문 식별자는 고정폭(Courier, PDF 기본 글꼴), 한글이 섞이면 Pretendard
    return ("Courier", "", size - 1) if s.isascii() else ("Pretendard", "", size - 1)


CODE_PAD = 2.5


def _seg_width(pdf, s, code, size, bold):
    if code:
        pdf.set_font(*_code_font(s, size))
        return pdf.get_string_width(s) + 2 * CODE_PAD
    pdf.set_font("Pretendard", "B" if bold else "", size)
    return pdf.get_string_width(s)


def width(text, size=BODY, bold=False):
    """한 줄로 늘어놓았을 때의 폭(pt)."""
    pdf = _meter()
    return sum(_seg_width(pdf, s, code, size, bold) for s, code in runs(text))


def fill(text):
    """목록 한 줄 폭(TEXT_W)에 견준 길이. 1을 넘으면 두 줄 이상이다."""
    return width(text) / TEXT_W


def is_short(text):
    return fill(text) < MIN_FILL


# ---------- 줄 나누기 ----------
def _words(text):
    """띄어쓰기에서만 줄을 바꾼다(한국어 낱말을 쪼개지 않는다). 낱말 = [(글자, 코드인가)]."""
    words = [[]]
    for s, code in runs(text):
        if code:
            words[-1].append((s, True))
            continue
        for part in re.split(r"(\s+)", s):
            if not part:
                continue
            if part.isspace():
                words.append([])
            else:
                words[-1].append((part, False))
    return [w for w in words if w]


def wrap(pdf, text, max_w, size=BODY, bold=False):
    """줄마다 [(x, 글자, 코드인가)]."""
    pdf.set_font("Pretendard", "B" if bold else "", size)
    space = pdf.get_string_width(" ")
    lines, x = [[]], 0.0
    for word in _words(text):
        ww = sum(_seg_width(pdf, s, c, size, bold) for s, c in word)
        if lines[-1] and x + space + ww > max_w:
            lines.append([])
            x = 0.0
        elif lines[-1]:
            x += space
        for s, code in word:
            w = _seg_width(pdf, s, code, size, bold)
            if w > max_w - x and not code:  # 한 줄보다 긴 낱말은 글자 단위로 자른다
                for ch in s:
                    cw = _seg_width(pdf, ch, False, size, bold)
                    if x + cw > max_w and lines[-1]:
                        lines.append([])
                        x = 0.0
                    lines[-1].append((x, ch, False))
                    x += cw
                continue
            lines[-1].append((x, s, code))
            x += w
    return [ln for ln in lines if ln]


# ---------- 문서 조각 ----------
class Para:
    """글 한 덩어리. marker: None / "dot" / "circle" / 번호(int)."""

    def __init__(self, text, size=BODY, bold=False, x=0, marker=None, before=0, after=4,
                 leading=None, rule=False, keep_next=False):
        self.text, self.size, self.bold, self.x, self.marker = text, size, bold, x, marker
        self.before, self.after, self.rule, self.keep_next = before, after, rule, keep_next
        self.leading = leading or (LEADING if size <= 11 else size * 1.35)
        self.lines = None

    def layout(self, pdf):
        if self.lines is None:
            self.lines = wrap(pdf, self.text, CONTENT_W - self.x, self.size, self.bold)
        return self

    @property
    def height(self):
        return self.before + len(self.lines) * self.leading + self.after + (10 if self.rule else 0)

    def draw(self, pdf, y):
        y += self.before
        left = MARGIN_X + self.x
        base = y + self.leading * 0.5 + self.size * 0.36  # 줄 가운데에 글자를 앉힌다
        pdf.set_text_color(*INK)
        pdf.set_fill_color(*INK)
        pdf.set_draw_color(*INK)
        if self.marker == "dot":
            pdf.circle(x=left - 9, y=base - self.size * 0.33, radius=1.6, style="F")
        elif self.marker == "circle":
            pdf.set_line_width(0.6)
            pdf.circle(x=left - 9, y=base - self.size * 0.33, radius=1.8, style="D")
        elif isinstance(self.marker, int):
            pdf.set_font("Pretendard", "", self.size)
            num = f"{self.marker}."
            pdf.text(left - 6 - pdf.get_string_width(num), base, num)
        for n, line in enumerate(self.lines):
            b = base + n * self.leading
            for x, s, code in line:
                if code:
                    pdf.set_font(*_code_font(s, self.size))
                    w = pdf.get_string_width(s) + 2 * CODE_PAD
                    pdf.set_fill_color(*CODE_BG)
                    pdf.rect(left + x, b - self.size * 0.85, w, self.size * 1.2, style="F",
                             round_corners=True, corner_radius=2)
                    pdf.set_text_color(*CODE_INK)
                    pdf.text(left + x + CODE_PAD, b, s)
                    pdf.set_text_color(*INK)
                else:
                    pdf.set_font("Pretendard", "B" if self.bold else "", self.size)
                    pdf.text(left + x, b, s)
        if self.rule:
            ry = y + len(self.lines) * self.leading + self.after + 2
            pdf.set_draw_color(*RULE)
            pdf.set_line_width(0.6)
            pdf.line(MARGIN_X, ry, PAGE_W - MARGIN_X, ry)


class Picture:
    def __init__(self, data, before=6, after=10):
        self.data, self.before, self.after, self.keep_next = data, before, after, False
        w, h = Image.open(io.BytesIO(data)).size
        scale = min(IMAGE_MAX_W / w, IMAGE_MAX_H / h, 1.0 if w > 400 else 2.0)
        self.w, self.h = w * scale, h * scale

    def layout(self, pdf):
        return self

    @property
    def height(self):
        return self.before + self.h + self.after

    def draw(self, pdf, y):
        x = MARGIN_X + LABEL_X + (CONTENT_W - LABEL_X - self.w) / 2
        pdf.image(io.BytesIO(self.data), x=x, y=y + self.before, w=self.w, h=self.h)


def normalize_image(data, max_px=1600):
    """올린 그림을 PNG로 맞춘다. 투명한 곳은 흰색, 긴 변은 max_px까지 줄인다(저장 크기를 줄이려고)."""
    img = Image.open(io.BytesIO(data))
    img.load()
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGB", img.size, "white")
        bg.paste(img, mask=img.getchannel("A"))
        img = bg
    elif img.mode != "RGB":
        img = img.convert("RGB")
    img.thumbnail((max_px, max_px))
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


class Rule:
    keep_next = False

    def __init__(self, before=8, after=22):
        self.before, self.after = before, after

    def layout(self, pdf):
        return self

    @property
    def height(self):
        return self.before + self.after

    def draw(self, pdf, y):
        pdf.set_draw_color(*RULE)
        pdf.set_line_width(0.6)
        pdf.line(MARGIN_X, y + self.before, PAGE_W - MARGIN_X, y + self.before)


def _label(text):
    return Para(text, bold=True, x=LABEL_X, marker="dot", before=4, after=4, keep_next=True)


def _arch(image):
    return [_label(ARCH_LABEL), Picture(image)] if image else []


def groups(doc):
    """쪽을 나눌 때 한 덩어리로 다루는 묶음들. (조각 목록, 다음 묶음과 붙일지)."""
    head = [Para(doc.get("title") or "포트폴리오", size=25, bold=True, after=18)]
    if doc.get("proficiency"):
        head += [Para("Proficiency", size=19, bold=True, after=6, rule=True, keep_next=True)]
        head += [Para(t, x=LABEL_X, marker="dot", after=3) for t in doc["proficiency"]]
        head[-1].after = 26
    out = [(head, False)]
    project = [Para("Project Portfolio", size=19, bold=True, after=6, rule=True, keep_next=True)]
    if doc.get("project"):
        project.append(Para(doc["project"], size=13, bold=True, after=6, keep_next=True))
    project += _arch(doc.get("project_image"))
    out.append((project, True))  # 프로젝트 제목만 쪽 끝에 남지 않게 첫 섹션과 붙인다.
    for n, sec in enumerate(doc["sections"], 1):
        parts = [Para(f"{n}. {sec['title']}", size=13, bold=True, before=4, after=6, keep_next=True)]
        parts += _arch(sec.get("image"))
        for label, key, marker in SUBTITLES:
            items = sec.get(key) or []
            if not items:
                continue
            parts.append(_label(label))
            parts += [Para(t, x=ITEM_X, marker=(i if marker == "num" else "circle"), after=3)
                      for i, t in enumerate(items, 1)]
        parts.append(Rule())
        out.append((parts, False))
    return out


def plan(doc, pdf=None):
    """조각마다 (쪽 번호, y). 섹션이 지금 쪽에 다 들어가지 않으면 통째로 다음 쪽에서 시작한다.

    한 쪽보다 긴 섹션만 중간에서 나누고, 그때도 끝의 한두 줄만 넘어가지 않게 앞 조각을 함께 넘긴다.
    """
    pdf = pdf or _meter()
    gs = [([p.layout(pdf) for p in parts], glue) for parts, glue in groups(doc)]
    body = BOTTOM - TOP
    placed, page, y = [], 0, TOP
    for gi, (parts, glue) in enumerate(gs):
        need = sum(p.height for p in parts)
        if glue and gi + 1 < len(gs):
            need += sum(p.height for p in gs[gi + 1][0])
        if y > TOP and y + need > BOTTOM and need <= body:
            page, y = page + 1, TOP
        i = 0
        while i < len(parts):
            p = parts[i]
            h = p.height + (parts[i + 1].height if p.keep_next and i + 1 < len(parts) else 0)
            if y > TOP and y + h > BOTTOM:
                rest = sum(q.height for q in parts[i:])
                # 남은 것이 두 줄 남짓이면 앞 조각 하나를 데리고 넘어간다.
                if rest <= 2 * LEADING + 12 and i > 0 and placed and placed[-1][1] == page:
                    placed.pop()
                    i -= 1
                page, y = page + 1, TOP
                continue
            placed.append((p, page, y))
            y += p.height
            i += 1
    return placed


def to_pdf(doc):
    pdf = _new_pdf()
    pdf.doc_name = plain(doc.get("title") or "포트폴리오")
    pdf.set_title(pdf.doc_name)
    placed = plan(doc, pdf)
    current = -1
    for part, page, y in placed:
        while current < page:
            pdf.add_page()
            current += 1
        part.draw(pdf, y)
    return bytes(pdf.output())


# ---------- 마크다운 ----------
def to_markdown(doc):
    out = [f"# {doc.get('title') or '포트폴리오'}", ""]
    if doc.get("proficiency"):
        out += ["## Proficiency", ""] + [f"- {t}" for t in doc["proficiency"]] + [""]
    out += ["## Project Portfolio", ""]
    if doc.get("project"):
        out += [f"### {doc['project']}", ""]
    if doc.get("project_image"):
        out += [f"- **{ARCH_LABEL}**", "", "  (직접 그린 그림을 이 자리에 붙여 넣으세요)", ""]
    for n, sec in enumerate(doc["sections"], 1):
        out += [f"### {n}. {sec['title']}", ""]
        if sec.get("image"):
            out += [f"- **{ARCH_LABEL}**", "", "  (직접 그린 그림을 이 자리에 붙여 넣으세요)", ""]
        for label, key, marker in SUBTITLES:
            items = sec.get(key) or []
            if not items:
                continue
            out += [f"- **{label}**"]
            out += [f"    {i}. {t}" if marker == "num" else f"    - {t}" for i, t in enumerate(items, 1)]
            out.append("")
        out += ["---", ""]
    return "\n".join(out)
