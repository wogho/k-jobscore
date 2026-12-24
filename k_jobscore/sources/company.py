"""회사 채용 사이트 — 채용 4사(원티드·사람인·잡코리아·리멤버)에 올리지 않고 회사 자체 채용 사이트에만 올린 공고.

설정 company_sites: [{"url", "name", "platform", "key", "kind", "company_id"(나인하이어만), "max_years"(선택 — 이 회사만의 허용 요구 경력),
"title_company"(선택 — 여러 계열사가 한 사이트를 쓰면 제목 앞 [회사명]을 회사로)}] — probe()가 추가할 때 채운다.
회사마다 채용 솔루션(ATS)이 달라 플랫폼별로 읽는다. 지금 지원:
  - jobflex  : recruiter.co.kr 새 채용 사이트(마이다스 JOBFLEX) — 공고 목록·상세 API(요청 머리 prefix = 사이트 호스트)
  - mrs      : recruiter.co.kr 예전 채용 게시판(/app/jobnotice/list) — list.json + 상세 화면(본문은 대개 이미지 → OCR)
  - ninehire : 나인하이어(자체 도메인 가능) — 공개 API identity-access/homepage/recruitments(companyId) + 상세 화면의 공고 본문
  - skcareers: SK 계열사 채용 사이트(<회사>.skcareers.com) — /Data/JobNotice(열린 공고 전체) + www.skcareers.com 상세 화면
  - greeting : 그리팅(자체 도메인 가능) — 채용 화면에 담긴 공고 목록(__NEXT_DATA__) + 상세 화면의 공고 본문
새 사이트를 넣기 전에 그 사이트의 robots.txt가 막은 경로인지 먼저 본다(막은 경로는 읽지 않는다 — LEGAL.md 1).
회사 사이트는 공고 수가 적어 검색어 없이 열린 공고 전체를 읽고, 직무·조건 거르기는 다른 사이트와 같다.
공고 번호 = '<사이트 key>-<공고 번호>'. 회사 종류(kind)는 기업 규모 필터와 공채 확인에 쓴다(collect가 learn_types로 기록).
"""
import json
import re
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from ._util import html_images, html_text
from ..normalize import deadline_norm

SITE = "company"
TYPED = False
JOBFLEX_API = "https://api-recruiter.recruiter.co.kr"
NINEHIRE_API = "https://api.ninehire.com"
CAREER_KO = {"NEW": "신입", "CAREER": "경력", "NEW_CAREER": "신입·경력", "INTERNSHIP": "인턴", "ANY": "경력무관", "FIELD_DIFFERENCE": "분야별 상이"}
CAREER_MIN = {"NEW": 0, "NEW_CAREER": 0, "INTERNSHIP": 0, "ANY": 0}   # 경력·분야별 상이는 연차를 모름 → 상세 본문으로 판정
NH_CAREER = {"newcomer": ("신입", 0), "new": ("신입", 0), "entry": ("신입", 0), "irrelevant": ("경력무관", 0), "any": ("경력무관", 0),
             "newcomer_or_experienced": ("신입·경력", 0), "intern": ("인턴", 0)}
NH_EMP = {"full_time": "정규직", "contractor": "계약직", "intern": "인턴", "part_time": "파트타임", "freelancer": "프리랜서"}
RE_FIN = re.compile(r"금융|은행|뱅크|증권|보험|카드|캐피탈|FIS|에프아이에스|저축|신용", re.I)
GR_CAREER = {"NEW_COMER": ("신입", 0), "NOT_MATTER": ("경력무관", 0)}
GR_EMP = {"FULL_TIME_WORKER": "정규직", "CONTRACT_WORKER": "계약직", "INTERN_WORKER": "인턴", "PART_TIME_WORKER": "파트타임", "FREELANCER": "프리랜서"}
KST = timezone(timedelta(hours=9))
PAGE_SIZE = 50
PLATFORMS = ("jobflex", "mrs", "ninehire", "skcareers", "greeting")
SUPPORTED = "recruiter.co.kr(마이다스)·나인하이어·그리팅·SK 계열사(skcareers.com) 채용 사이트"
UNSUPPORTED = f"아직 읽을 수 없는 채용 사이트 형식입니다 — 지금은 {SUPPORTED}를 읽을 수 있습니다"


def _host(url):
    u = urlparse(url.strip() if "://" in url else "https://" + url.strip())
    return (u.hostname or "").lower()


def _key(host):
    """사이트 key(공고 번호 앞부분) — recruiter.co.kr은 회사 하위 도메인, 그 밖은 회사 도메인 이름."""
    parts = [p for p in host.split(".") if p not in ("www", "careers", "career", "recruit", "jobs", "co", "kr", "com", "net", "site", "io")]
    return re.sub(r"[^a-z0-9-]", "", (parts[0] if parts else host.split(".")[0]))[:30] or "site"


def parse(url):
    """주소 → {host, key, platform?}. recruiter.co.kr은 주소만으로 알고, 그 밖은 probe가 화면을 보고 정한다. 주소가 아니면 ValueError."""
    host = _host(url)
    if not host or "." not in host:
        raise ValueError("채용 사이트 주소가 올바르지 않습니다")
    m = re.fullmatch(r"([a-z0-9][a-z0-9-]*)\.recruiter\.co\.kr", host)
    if m and m.group(1) in ("www", "api-recruiter", "api-builder"):
        raise ValueError(UNSUPPORTED)
    sk = re.fullmatch(r"(?!www\.)[a-z0-9-]+\.skcareers\.com", host)
    return {"host": host, "key": _key(host), "platform": "recruiter" if m else "skcareers" if sk else ""}


def _jobflex(net, host, page):
    body = json.dumps({"pageableRq": {"page": page, "size": PAGE_SIZE, "sort": ["openDateTime,desc"]}, "filter": {"openStatusList": ["OPEN"]}})
    return json.loads(net.get(f"{JOBFLEX_API}/position/v1/jobflex", site=SITE, data=body,
                              headers={"Content-Type": "application/json", "prefix": host, "Origin": f"https://{host}"}))


def _mrs(net, host, page):
    body = f"recruitClassSn=&recruitClassName=&jobnoticeStateCode=10&pageSize={PAGE_SIZE}&searchByNameOnly=true&currentPage={page}"
    return json.loads(net.get(f"https://{host}/app/jobnotice/list.json", site=SITE, data=body,
                              headers={"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest",
                                       "Referer": f"https://{host}/app/jobnotice/list"}))


def _ninehire(net, company_id, page):
    return json.loads(net.get(f"{NINEHIRE_API}/identity-access/homepage/recruitments?companyId={company_id}&page={page}"
                              f"&countPerPage={PAGE_SIZE}&order=created_at_desc", site=SITE))


def _skcareers(net, host):
    d = json.loads(net.get(f"https://{host}/Data/JobNotice", site=SITE, data="{}", headers={"Content-Type": "application/json"}))
    if not isinstance(d.get("data"), list):
        raise RuntimeError("공고 목록 형식이 바뀜(skcareers)")
    return d["data"]


def _greeting(net, url):
    """채용 화면 → 공고 목록. 목록 위치가 바뀌어도 찾도록 '공고 번호·제목·직무 묶음'이 있는 목록을 고른다. 없으면 오류(조용히 0건이 되지 않게)."""
    nd = _next_data(net.get(url, site=SITE))
    for q in (((nd.get("props") or {}).get("pageProps") or {}).get("dehydratedState") or {}).get("queries") or []:
        rows = (q.get("state") or {}).get("data")
        if isinstance(rows, list) and rows and isinstance(rows[0], dict) and {"openingId", "title", "openingJobPosition"} <= set(rows[0]):
            return [j for j in rows if j.get("deploy", True)]
    raise RuntimeError("공고 목록을 찾지 못함(greeting)")


def _next_data(h):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h or "", re.S)
    return json.loads(m.group(1)) if m else {}


def _title_name(h, host):
    for pat in (r'<meta\s+property="og:site_name"\s+content="([^"]+)"', r'<meta\s+name="author"\s+content="([^"]+)"', r"<title>([^<]*)</title>"):
        m = re.search(pat, h or "", re.I)
        if m and m.group(1).strip():
            name = re.split(r"\s*(?:공식\s*)?(?:채용|\||-|\[|\])\s*", m.group(1).strip().strip("[]"))[0].strip()
            if name:
                return name
    return host.split(".")[0]


def kind_of(name):
    """회사 종류 — 금융 계열은 은행·금융, 그 밖은 대기업으로 본다(사용자가 골라 넣은 회사라 공채 확인 대상)."""
    return "bank" if RE_FIN.search(name or "") else "big"


def probe(net, url):
    """설정에 넣기 전 확인 — 플랫폼을 알아내고 실제로 읽어 본다 → 사이트 설정 + open(열린 공고 수). 읽을 수 없으면 ValueError."""
    s = parse(url)
    host = s["host"]
    try:
        if s["platform"] == "recruiter":
            d = None
            try:
                d = _jobflex(net, host, 1)
            except Exception:  # noqa: BLE001 — 새 사이트가 아니면(400) 예전 게시판
                d = None
            if d is not None and "list" in d:
                h = net.get(f"https://{host}/career/home", site=SITE)
                site = {"platform": "jobflex", "url": f"https://{host}/career/home", "name": _title_name(h, host)}
                n = (d.get("pagination") or {}).get("totalCount", len(d.get("list") or []))
            else:
                d = _mrs(net, host, 1)
                h = net.get(f"https://{host}/app/jobnotice/list", site=SITE)
                site = {"platform": "mrs", "url": f"https://{host}/app/jobnotice/list", "name": _title_name(h, host)}
                n = sum(1 for j in d.get("list") or [] if _mrs_open(j))
        elif s["platform"] == "skcareers":
            n = len(_skcareers(net, host))
            site = {"platform": "skcareers", "url": f"https://{host}/", "name": _title_name(net.get(f"https://{host}/", site=SITE), host)}
        else:
            page = f"https://{host}{urlparse(url if '://' in url else 'https://' + url).path or '/'}"
            h = net.get(page, site=SITE)
            nd = _next_data(h)
            if "greetinghr" in (h or "") and nd:
                n = len(_greeting(net, page))
                site = {"platform": "greeting", "url": page, "name": _title_name(h, host)}
                site.update(key=s["key"], kind=kind_of(site["name"]))
                return {**site, "open": n}
            if "ninehire" not in (h or ""):
                raise ValueError(UNSUPPORTED)
            cid = re.search(r'"companyId"\s*:\s*"([0-9a-f-]{36})"', json.dumps(nd))
            if not cid:
                raise ValueError(UNSUPPORTED)
            d = _ninehire(net, cid.group(1), 1)
            site = {"platform": "ninehire", "url": f"https://{host}/jobpositions", "name": _title_name(h, host), "company_id": cid.group(1)}
            n = int(d.get("count") or 0)
    except ValueError:
        raise
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"채용 사이트를 읽지 못했습니다({type(e).__name__}) — 주소를 확인해 주세요") from e
    site.update(key=s["key"], kind=kind_of(site["name"]))
    return {**site, "open": int(n or 0)}


def queries(cfg):
    return [""] if cfg.get("company_sites") else []


def _jobflex_posting(s, j):
    ct = j.get("careerType") or ""
    tags = " ".join(t.get("tagName", "") for t in j.get("tagList") or [])
    always = j.get("announcementType") == "ALWAYS"
    return {"source": SITE, "sid": f"{s['key']}-{j['positionSn']}", "url": f"https://{_host(s['url'])}/career/jobs/{j['positionSn']}",
            "title": j.get("title") or "", "company": s.get("name") or s["key"], "location": "",
            "career": CAREER_KO.get(ct, ""), "career_min": CAREER_MIN.get(ct),
            "edu": "미표기", "emp_type": " ".join(x for x in (CAREER_KO.get(ct) if ct == "INTERNSHIP" else "", j.get("classificationCode") or "", tags) if x),
            "deadline": "상시" if always else (deadline_norm((j.get("endDateTime") or "")[:10]) or "채용시")}


def _ms_date(v):
    try:
        return datetime.fromtimestamp(int(v["time"]) / 1000)
    except (TypeError, KeyError, ValueError):
        return None


def _mrs_open(j):
    end = _ms_date(j.get("applyEndDate"))
    return end is None or end >= datetime.now()


def _mrs_emp(j):
    """고용형태 — 분류 칸을 부서 이름(Security, Infra)으로 쓰는 회사가 있어, 채용 구분일 때만 쓰고 아니면 제목의 (계약직)·(… 인턴)을 본다."""
    c = j.get("recruitClassName") or ""
    if re.search(r"신입|경력|인턴|정규|계약|채용|공채", c):
        return c
    return " ".join(dict.fromkeys(re.findall(r"정규직|계약직|인턴", j.get("jobnoticeName") or "")))


def _mrs_posting(s, j):
    text = f"{j.get('jobnoticeName') or ''} {j.get('recruitClassName') or ''}"
    career, cmin = ("신입", 0) if "신입" in text else ("경력", None) if "경력" in text else ("인턴", 0) if "인턴" in text else ("", None)
    end = _ms_date(j.get("applyEndDate"))
    host = _host(s["url"])
    return {"source": SITE, "sid": f"{s['key']}-{j['jobnoticeSn']}",
            "url": f"https://{host}/app/jobnotice/view?systemKindCode={j.get('systemKindCode') or 'MRS2'}&jobnoticeSn={j['jobnoticeSn']}",
            "title": j.get("jobnoticeName") or "", "company": s.get("name") or s["key"], "location": "",
            "career": career, "career_min": cmin, "edu": "미표기", "emp_type": _mrs_emp(j),
            "deadline": end.strftime("%Y-%m-%d") if end else "채용시"}


def _ninehire_posting(s, j):
    c = j.get("career") or {}
    if c.get("type") == "experienced":
        lo = ((c.get("range") or {}).get("over"))
        career, cmin = (f"경력 {lo}년↑" if lo else "경력"), (int(lo) if lo is not None else None)
    else:
        career, cmin = NH_CAREER.get(c.get("type") or "", ("", None))
    loc = ((j.get("jobLocations") or [{}])[0] or {}).get("addressName") or ""
    loc = re.sub(r"^대한민국\s*", "", loc)
    end = (j.get("endAt") or "")[:10]
    return {"source": SITE, "sid": f"{s['key']}-{j['addressKey']}", "url": f"https://{_host(s['url'])}/job_posting/{j['addressKey']}",
            "title": j.get("externalTitle") or j.get("title") or "", "company": s.get("name") or s["key"], "location": loc,
            "career": career, "career_min": cmin, "edu": "미표기",
            "emp_type": " ".join(NH_EMP.get(x, x) for x in j.get("employmentType") or []),
            "deadline": deadline_norm(end) if end else ("상시" if j.get("deadlineType") == "open_ended" else "채용시")}


def _sk_posting(s, j):
    num = (j.get("link") or "").rstrip("/").rsplit("/", 1)[-1]
    career = j.get("recruitType") or ""
    ends = re.findall(r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일", j.get("date") or "")
    return {"source": SITE, "sid": f"{s['key']}-{num}", "url": j.get("link") or "", "title": (j.get("title") or "").strip(),
            "company": s.get("name") or s["key"], "location": (j.get("workingArea") or "").replace("/", "·"),
            "career": career, "career_min": 0 if re.search(r"신입|인턴|무관", career) else None, "edu": "미표기",
            "emp_type": re.sub(r"^(정규|계약)$", r"\1직", (j.get("workingType") or "").strip()),
            "deadline": "%s-%02d-%02d" % (ends[1][0], int(ends[1][1]), int(ends[1][2])) if len(ends) > 1 else "채용시"}


def _greeting_deadline(v):
    """UTC 시각 → 지원할 수 있는 마지막 날(한국 시각). '3월 19일 00:00까지'는 3월 18일이다."""
    if not v:
        return "채용시"
    end = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return (end.astimezone(KST) - timedelta(seconds=1)).strftime("%Y-%m-%d")


def _greeting_posting(s, j):
    """모집 직무가 여러 개면 경력 요구가 가장 낮은 것."""
    pos = (j.get("openingJobPosition") or {}).get("openingJobPositions") or [{}]
    got = []
    for x in pos:
        c = x.get("jobPositionCareer") or {}
        if c.get("careerType") == "EXPERIENCED":
            lo, hi = c.get("careerFrom"), c.get("careerTo")
            got.append(("경력" + (f" {lo}~{hi}년" if lo and hi else f" {lo}년↑" if lo else ""), lo))
        else:
            got.append(GR_CAREER.get(c.get("careerType") or "", ("", None)))
    career, cmin = min(got, key=lambda g: 99 if g[1] is None else g[1])
    place = (pos[0].get("workspacePlace") or {}).get("place") or ""
    emp = [GR_EMP.get(e, "") for e in ((x.get("jobPositionEmployment") or {}).get("employmentType") for x in pos)]
    return {"source": SITE, "sid": f"{s['key']}-{j['openingId']}", "url": f"https://{_host(s['url'])}/ko/o/{j['openingId']}",
            "title": (j.get("title") or "").strip(), "company": s.get("name") or s["key"], "location": place, "career": career, "career_min": cmin,
            "edu": "미표기", "emp_type": " ".join(dict.fromkeys(e for e in emp if e)), "deadline": _greeting_deadline(j.get("dueDate"))}


def site_postings(net, s, pages=10, delay=0):
    """사이트 하나의 열린 공고 전체."""
    out, plat = [], s.get("platform")
    if plat == "skcareers":   # 한 번에 전체를 준다
        return [_sk_posting(s, j) for j in _skcareers(net, _host(s["url"])) if j.get("link")]
    if plat == "greeting":
        return [_greeting_posting(s, j) for j in _greeting(net, s["url"])]
    for page in range(1, pages + 1):
        if plat == "jobflex":
            d = _jobflex(net, _host(s["url"]), page)
            out += [_jobflex_posting(s, j) for j in d.get("list") or []]
            last = (d.get("pagination") or {}).get("totalPages", 1)
        elif plat == "mrs":
            d = _mrs(net, _host(s["url"]), page)
            out += [_mrs_posting(s, j) for j in d.get("list") or [] if _mrs_open(j)]
            last = (d.get("pageUtil") or {}).get("lastPage", 1)
        elif plat == "ninehire":
            d = _ninehire(net, s["company_id"], page)
            out += [_ninehire_posting(s, j) for j in d.get("results") or [] if j.get("status") == "in_progress"]
            last = -(-int(d.get("count") or 0) // PAGE_SIZE)
        else:
            raise ValueError(f"모르는 채용 사이트 형식: {plat}")
        if page >= (last or 1):
            break
        time.sleep(delay)
    return out


def split_company(p):
    """'[가나클라우드] AI Engineer' → 회사·제목. '모회사 관계사_자회사'는 자회사. 대괄호가 없으면 그대로."""
    m = re.match(r"\s*\[([^\]]{2,40})\]\s*(.+)", p["title"])
    return {**p, "company": m[1].rsplit("_", 1)[-1].strip(), "title": m[2].strip()} if m else p


def search(ctx, query, pages):
    out = []
    sites, errs = ctx.cfg.get("company_sites") or [], []
    for s in sites:
        try:   # 한 회사 사이트가 막히거나 바뀌어도 나머지 회사는 계속 읽는다
            got = site_postings(ctx.net, s, delay=ctx.net.delay)
            out += [split_company(p) for p in got] if s.get("title_company") else got
        except Exception as e:  # noqa: BLE001
            errs.append(f"{s.get('name') or s['key']} {type(e).__name__}: {e}"[:120])
        time.sleep(ctx.net.delay)
    if errs and len(errs) == len(sites):
        raise RuntimeError(" / ".join(errs))
    ctx.site_errors = errs
    return out


def max_years(cfg, source, sid):
    """이 공고에 쓸 허용 요구 경력 — 회사 채용 사이트에 max_years가 있으면 그 값, 아니면 공통 조건."""
    if source == SITE:
        key = str(sid).rsplit("-", 1)[0]
        for s in cfg.get("company_sites") or []:
            if s.get("key") == key and s.get("max_years") is not None:
                return s["max_years"]
    return cfg["conditions"]["career"]["max_required_years"]


def conditions(cfg, source, sid):
    """verify에 넘길 조건 — 회사별 경력 한도를 반영한 사본."""
    c = cfg["conditions"]
    n = max_years(cfg, source, sid)
    return c if n == c["career"]["max_required_years"] else {**c, "career": {**c["career"], "max_required_years": n}}


def kinds(cfg):
    """사이트 key → 회사 종류(collect가 기업 규모·공채 확인용으로 기록)."""
    return {s["key"]: s.get("kind") or "big" for s in cfg.get("company_sites") or []}


def detail(ctx, sid):
    key, num = sid.rsplit("-", 1)
    s = next((x for x in ctx.cfg.get("company_sites") or [] if x.get("key") == key), None)
    if not s:
        raise ValueError(f"설정에서 빠진 채용 사이트: {key}")
    host = _host(s["url"])
    if s["platform"] == "jobflex":
        d = json.loads(ctx.net.get(f"{JOBFLEX_API}/position/v2/jobflex/{num}", site=SITE, headers={"prefix": host}))
        h = d.get("jobDescription") or ""
    elif s["platform"] == "mrs":
        page = ctx.net.get(f"https://{host}/app/jobnotice/view?systemKindCode=MRS2&jobnoticeSn={num}", site=SITE)
        h = re.sub(r"<(header|footer|nav)\b.*?</\1>", " ", page or "", flags=re.S | re.I)
        imgs = [u for u in html_images(h, f"https://{host}") if "/upload/" in u]
        return html_text(h), list(dict.fromkeys(imgs)), ""
    elif s["platform"] == "skcareers":
        page = ctx.net.get(f"https://www.skcareers.com/Recruit/Detail/{num}", site=SITE) or ""
        a = page.find('id="content')
        b = page.find('class="float-share-box', a)
        if a < 0:
            raise RuntimeError("공고 본문을 찾지 못함(skcareers)")
        h, host = "<div " + page[a:page.rfind("<", a, b) if b > a else None], "www.skcareers.com"
    elif s["platform"] == "greeting":
        nd = _next_data(ctx.net.get(f"https://{host}/ko/o/{num}", site=SITE))
        h = ""
        for q in (((nd.get("props") or {}).get("pageProps") or {}).get("dehydratedState") or {}).get("queries") or []:
            d = (q.get("state") or {}).get("data")
            d = d.get("data") if isinstance(d, dict) else None
            if isinstance(d, dict) and d.get("openingsInfo"):
                h = d["openingsInfo"].get("detail") or ""
        if not h:
            raise RuntimeError("공고 본문을 찾지 못함(greeting)")
    else:
        nd = _next_data(ctx.net.get(f"https://{host}/job_posting/{num}", site=SITE))
        h = ((nd.get("props") or {}).get("pageProps") or {}).get("jobPosting", {}).get("content") or ""
    return html_text(h), html_images(h, f"https://{host}"), ""
