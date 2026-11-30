"""회사 채용 사이트 — 채용 4사(원티드·사람인·잡코리아·리멤버)에 올리지 않고 회사 자체 채용 사이트에만 올린 공고.

설정 company_sites: [{"url": "https://<회사>.recruiter.co.kr/career/home", "name": "회사 이름"}]
회사마다 채용 솔루션(ATS)이 달라 플랫폼별로 읽는다. 지금 지원:
  - recruiter.co.kr (JOBFLEX, 마이다스) — 공고 목록·상세 API(요청 머리 prefix = 사이트 호스트 이름)
지원하지 않는 형식이면 parse()가 ValueError로 알려 준다(설정 저장 단계에서 거절).
회사 사이트는 공고 수가 적어 검색어 없이 열린 공고 전체를 읽고, 직무·조건 거르기는 다른 사이트와 같다.
"""
import json
import re
import time
from urllib.parse import urlparse

from ._util import html_images, html_text
from ..normalize import deadline_norm

SITE = "company"
JOBFLEX_API = "https://api-recruiter.recruiter.co.kr"
CAREER_KO = {"NEW": "신입", "CAREER": "경력", "NEW_CAREER": "신입·경력", "INTERNSHIP": "인턴", "ANY": "경력무관", "FIELD_DIFFERENCE": "분야별 상이"}
CAREER_MIN = {"NEW": 0, "NEW_CAREER": 0, "INTERNSHIP": 0, "ANY": 0}   # 경력·분야별 상이는 연차를 모름 → 상세 본문으로 판정
PAGE_SIZE = 50


def parse(url):
    """채용 사이트 주소 → {platform, host, key}. 모르는 형식이면 ValueError."""
    u = urlparse(url.strip() if "://" in url else "https://" + url.strip())
    host = (u.hostname or "").lower()
    m = re.fullmatch(r"([a-z0-9][a-z0-9-]*)\.recruiter\.co\.kr", host)
    if m and m.group(1) not in ("www", "api-recruiter", "api-builder"):
        return {"platform": "jobflex", "host": host, "key": m.group(1)}
    raise ValueError("아직 읽을 수 없는 채용 사이트 형식입니다 — 지금은 recruiter.co.kr(마이다스 JOBFLEX) 사이트를 지원합니다")


def _positions(net, host, page):
    body = json.dumps({"pageableRq": {"page": page, "size": PAGE_SIZE, "sort": ["openDateTime,desc"]}, "filter": {"openStatusList": ["OPEN"]}})
    return json.loads(net.get(f"{JOBFLEX_API}/position/v1/jobflex", site=SITE, data=body,
                              headers={"Content-Type": "application/json", "prefix": host, "Origin": f"https://{host}"}))


def site_name(net, host):
    """사이트 첫 화면 제목('<회사> 채용 | 채용사이트') → 회사 이름."""
    try:
        h = net.get(f"https://{host}/career/home", site=SITE)
        t = re.search(r"<title>([^<]*)</title>", h or "", re.I)
        name = re.split(r"\s*(?:채용|\||-)\s*", (t.group(1) if t else "").strip())[0].strip()
        return name or host.split(".")[0]
    except Exception:  # noqa: BLE001
        return host.split(".")[0]


def probe(net, url):
    """설정에 넣기 전 확인 → {url, name, open}. 읽을 수 없으면 ValueError."""
    s = parse(url)
    try:
        d = _positions(net, s["host"], 1)
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"채용 사이트를 읽지 못했습니다({type(e).__name__}) — 주소를 확인해 주세요") from e
    total = (d.get("pagination") or {}).get("totalCount", len(d.get("list") or []))
    return {"url": f"https://{s['host']}/career/home", "name": site_name(net, s["host"]), "open": int(total or 0)}


def queries(cfg):
    return [""] if cfg.get("company_sites") else []


def _posting(s, name, j):
    ct = j.get("careerType") or ""
    tags = " ".join(t.get("tagName", "") for t in j.get("tagList") or [])
    always = j.get("announcementType") == "ALWAYS"
    return {"source": SITE, "sid": f"{s['key']}-{j['positionSn']}", "url": f"https://{s['host']}/career/jobs/{j['positionSn']}",
            "title": j.get("title") or "", "company": name, "location": "",
            "career": CAREER_KO.get(ct, ""), "career_min": CAREER_MIN.get(ct),
            "edu": "미표기", "emp_type": " ".join(x for x in (CAREER_KO.get(ct) if ct == "INTERNSHIP" else "", j.get("classificationCode") or "", tags) if x),
            "deadline": "상시" if always else (deadline_norm((j.get("endDateTime") or "")[:10]) or "채용시")}


def search(ctx, query, pages):
    out = []
    for site in ctx.cfg.get("company_sites") or []:
        s = parse(site["url"])
        name = site.get("name") or s["key"]
        for page in range(1, max(1, pages) * 5 + 1):   # 회사 사이트는 쪽 수가 적다 — 열린 공고를 끝까지
            d = _positions(ctx.net, s["host"], page)
            out += [_posting(s, name, j) for j in d.get("list") or []]
            if page >= (d.get("pagination") or {}).get("totalPages", 1):
                break
            time.sleep(ctx.net.delay)
        time.sleep(ctx.net.delay)
    return out


def detail(ctx, sid):
    key, sn = sid.rsplit("-", 1)
    host = f"{key}.recruiter.co.kr"
    d = json.loads(ctx.net.get(f"{JOBFLEX_API}/position/v2/jobflex/{sn}", site=SITE, headers={"prefix": host}))
    h = d.get("jobDescription") or ""
    return html_text(h), html_images(h, f"https://{host}"), ""
