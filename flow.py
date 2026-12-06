"""한 번에 입력한 공고와 경험을 함께 처리한다. 화면(Streamlit)을 쓰지 않아 AI 없이 시험할 수 있다.

공고 분석(읽기 → 요건 → NCS 연결)과 경험 정리(기본정보 → 경험 줄기)를 동시에 돌리고,
둘이 끝나면 경험을 공고 기준으로 채점해 연결 근거가 있는 것만 남긴다.
"""
from concurrent.futures import ThreadPoolExecutor

import core
import jobkorea


class InputError(ValueError):
    """사용자에게 그대로 보여 줄 입력 문제(해요체)."""


def read_job(url, images):
    """(공고 분석, 요건, NCS 연결). 캡처가 있으면 캡처를, 없으면 링크를 읽는다.

    url 칸에는 휴대폰에서 공유한 '공고 제목 + 링크' 글을 그대로 붙여 넣어도 된다.
    """
    body = ""
    if not images:
        link, title = jobkorea.split_paste(url)
        if not link:
            raise InputError("http로 시작하는 링크를 찾지 못했어요. 잡코리아 공고 링크를 붙여 넣거나 공고 화면을 캡처해 올려 주세요.")
        if not jobkorea.posting_id(link):
            raise InputError("잡코리아 공고 링크만 읽을 수 있어요. 공고 화면을 캡처해 올려 주세요.")
        body, images = jobkorea.fetch(link, title)
        if len(body) < 200 and not images:
            raise InputError("링크에서 공고 본문을 읽지 못했어요. 공고 화면을 캡처해 올려 주세요.")
    job = core.extract_job(body, images)
    lines = job["requirements"] or job["duties"]
    reqs = [{"id": f"R{i}", "text": t.strip("-•· ").strip()} for i, t in enumerate(lines, 1) if t.strip()]
    if not reqs:
        raise InputError("공고에서 필수요건이나 담당업무를 찾지 못했어요. 요건이 보이게 캡처해 올려 주세요.")
    return job, reqs, core.decompose(reqs)


def read_experience(text):
    experience = core.mask(text)
    profile = core.extract_profile(experience)
    return experience, profile, core.extract_experiences(experience, profile)


def analyze(url, images, experience_text):
    """공고와 경험을 함께 처리해 화면에 쓸 상태를 돌려준다. 탈락한 경험은 돌려주지 않는다."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        job_task = pool.submit(read_job, url, list(images))
        exp_task = pool.submit(read_experience, experience_text)
        job, reqs, decomposition = job_task.result()
        _, profile, found = exp_task.result()
    if found:
        core.score_cards(found, reqs, decomposition)
    cards = core.select_cards(found)
    # 경험 원문은 돌려주지 않는다. 원문에는 탈락한 경험도 들어 있어 저장하면 다시 보일 수 있다.
    return {"job": job, "reqs": reqs, "decomposition": decomposition, "profile": profile, "cards": cards}
