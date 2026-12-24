"""공고 하나가 지금도 지원을 받는지 공고 화면으로 확인 — 표시 마감일이 남아도 조기 마감되는 공고가 있다.

is_open(net, cfg, source, sid) → True(열림) / False(마감·삭제). 화면을 읽지 못하거나 모르는 형식이면 예외(열림으로 단정하지 않는다).
"""
import re

from .sources import company

PAGES = {"saramin": "https://www.saramin.co.kr/zf_user/jobs/view?rec_idx={}", "jobkorea": "https://www.jobkorea.co.kr/Recruit/GI_Read/{}",
         "wanted": "https://www.wanted.co.kr/wd/{}", "remember": "https://career.rememberapp.co.kr/job/posting/{}"}
CLOSED = {"saramin": r"sri_btn_expired|마감되었습니다", "jobkorea": r"마감되었습니다", "wanted": r"마감되었|마감된 포지션", "remember": r'"status"\s*:\s*"closed"'}
OPEN = {"saramin": r"btn_apply", "jobkorea": r'"validThrough"|즉시지원|홈페이지\s*지원|접수기간', "wanted": r'"@type"\s*:\s*"JobPosting"|"validThrough"', "remember": r'"status"\s*:\s*"published"'}


def judge(source, page):
    if re.search(CLOSED[source], page):
        return False
    if re.search(OPEN[source], page):
        return True
    raise ValueError(f"{source} 공고 화면에서 접수 상태를 찾지 못함")


def is_open(net, cfg, source, sid):
    if source == company.SITE:   # 회사 사이트는 열린 공고 목록에 있는지
        key = str(sid).rsplit("-", 1)[0]
        site = next((s for s in cfg.get("company_sites") or [] if s.get("key") == key), None)
        if not site:
            raise ValueError(f"설정에 없는 회사 채용 사이트: {key}")
        got = company.site_postings(net, site, delay=net.delay)
        if not got:   # 형식이 바뀌어 빈 목록이 온 것과 구분할 수 없다
            raise ValueError(f"{key} 채용 사이트의 공고 목록이 비어 있음")
        return any(p["sid"] == sid for p in got)
    try:
        return judge(source, net.get(PAGES[source].format(sid), site=source))
    except Exception as e:  # noqa: BLE001
        if getattr(e, "code", None) in (404, 410) or re.search(r"returned error: (404|410)\b", str(e)):   # 프록시(curl) 경로는 코드가 글에만 있다
            return False
        raise
