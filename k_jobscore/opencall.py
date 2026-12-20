"""공채형 공고의 직무를 본문 '모집 부문'에서 확인.

은행·공공기관·대기업 공채는 제목에 직무가 없다("2026년 상반기 신입행원 채용"). 본문 모집 부문에 정보보안·디지털·AX가 있어도
제목으로만 직무를 나누면 목록 단계에서 버려진다. 그래서:
1) 목록 단계: 회사가 open_call.companies(기본 은행·공공·대기업)이고 제목이 공채형이면 버리지 않고 '_open'(직무 확인 중)으로 남긴다.
2) 상세 단계: 본문·이미지 글자 중 '모집 부문·모집 분야·채용 직무' 단락만 읽고 직무를 다시 나눈다.
   본문 전체를 보면 '디지털 금융', 'IT 역량' 같은 회사 소개 문구에 걸리므로 단락으로 제한한다.
   - 맞는 직무가 있으면 그 직무 + '_body'(본문에서 확인) 표시
   - 단락은 읽었는데 맞는 직무가 없으면 '_x'(화면에서 뺌)
   - 본문이 회사 채용 사이트 링크뿐이라 읽을 게 없거나 모집 부문 단락이 없으면 '_open' 그대로(보류 — 놓치는 것보다 낫다)
"""
import re

from .dedup import company_key
from .filters import _rx, categorize, company_kinds

OPEN = "_open"      # 공채형, 직무 확인 중(보류)
BODY = "_body"      # 직무를 본문 모집 부문에서 확인
EXCLUDED = "_x"     # 모집 부문을 읽었으나 맞는 직무 없음 — 화면에서 뺌

OPEN_TITLE = re.compile(r"공채|공개\s*채용|신입\s*(?:사원|행원|직원)|채용형\s*인턴|[상하]\s*반기|정기\s*채용|신규\s*(?:직원|채용)|일반직|대졸\s*신입|"
                        r"경력\s*사원\s*채용|\d{4}\s*년?\s*(?:도\s*)?(?:신입|채용)", re.I)
# 2026-12-19: '포지션 및 자격요건'·'이런 업무를 해요(담당 업무)'(잡코리아 새 양식)·표 이미지의 '업무내용'·'수행업무'도 부문 머리말 —
# 몰라서 본문을 다 읽고도 '공채 · 직무 확인 중'에 6일 머묾(케이티서비스남부 개통·AS 기사, 윈스테크넷·티에이케이정보시스템 인프라 공고)
SECTION_HEAD = re.compile(r"모집\s*(?:부문|분야|직무|직군|요강|개요)|채용\s*(?:부문|분야|직무|직군|분야\s*및)|지원\s*분야|선발\s*(?:분야|부문|직무)|"
                          r"직무\s*(?:소개|안내|및\s*자격|내용)|채용\s*인원|모집\s*인원|recruit(?:ing)?\s*(?:field|position)|"
                          r"포지션|담당\s*업무|이런\s*업무를\s*해요|주요\s*업무|업무\s*내용|수행\s*업무", re.I)
SECTION_END = re.compile(r"전형\s*(?:절차|일정|방법|안내)|접수\s*(?:기간|방법|안내)|지원\s*(?:방법|서류|기간)|제출\s*서류|복리\s*후생|복지|혜택|"
                         r"유의\s*사항|기타\s*사항|문의\s*처?|근무\s*조건|급여|처우", re.I)
# 제목에 IT가 아닌 직무가 분명히 적힌 공채는 받지 않는다(11-28 최종검증: '공무직(시설경비원)', '(미화)', '대체인력(일반사무)')
# 회사 이름으로 은행·공공·대기업이 확인되면 '…채용공고'·'…직원 모집'만 있어도 공채로 본다(11-28: '2026년도 한국자산관리공사 정규직 및 전문계약직 채용공고')
WEAK_OPEN_TITLE = re.compile(r"채용|모집|recruit", re.I)
# 제목에 '하나은행'만 넣은 인력·대행 회사 공고(대출상담사·콜센터 등)는 공채가 아니다
AGENCY = re.compile(r"인력|휴먼|파워|서치|아웃소싱|에이치알|HR|모기지|파트너스|에이전시|리크루|잡|커리어|매니지먼트|서비스\s*\(?주|텔레콤\s*서비스|씨에스|CS", re.I)
from .presets import NON_IT_TITLE   # 2026-12-19: 디지털·IT 직무의 제외 목록과 같이 쓰려고 presets로 옮김(한 곳)
MIN_READABLE = 200   # 공백 뺀 글자 수 — 이보다 짧으면 링크뿐인 본문으로 본다
SHORT_LINE = 40      # 모집 부문에서 직무를 찾을 줄의 최대 길이
# 본문에서는 제목용 표현이 너무 넓은 직무 — '개발'(기획개발·인재개발원), '데이터'(데이터 입력), '네트워크 구축'(투자사 네트워크)에 걸리지 않게
# 좁은 표현을 쓴다. 직무에 body 정규식이 있으면 그것을, 없으면 여기(프리셋 직무 id), 그것도 없으면 제목 표현을 쓴다.
BODY_RX = {
    "digital": r"디지털|(?<![A-Za-z])(?:IT|ICT)(?![A-Za-z])|전산|정보\s*기술|정보\s*시스템|정보화|소프트웨어|\bSW\b|AI\s*[·/]?\s*(?:AX|플랫폼|인프라|서비스)|\bAX\b",
    "infra": r"시스템\s*(?:엔지니어|운영|관리|구축)|IT\s*인프라|(?:AI|클라우드|서버|전산|네트워크|정보)\s*인프라|서버\s*(?:엔지니어|관리|운영)|"
             r"클라우드|네트워크\s*(?:엔지니어|장비|운영)|리눅스|linux|데이터\s*센터",
}


def opts(cfg):
    o = cfg.get("open_call") or {}
    return o.get("enabled", True), set(o.get("companies") or ["bank", "public", "big", "lab"])


# 제목에서 걷어낼 일반 말 — 이것과 회사 이름·연도·회차·지역을 빼고 남는 말이 없으면 '직무명 없음'(11-28 사용자:
# "제목에 직무명이 없는 공개채용·채용형 인턴 모집은 불러오고, 다른 직무명이 명확히 적힌 것은 제외하고 내용까지 확인")
GENERIC = re.compile(r"채용\s*연계형|채용\s*전제형|채용형|체험형|전문\s*계약직|무기\s*계약직|계약직|계약\s*사원|계약|정규직|기간제|대체\s*인력|육아\s*휴직\s*대체|"
                     r"공개\s*채용|공채|채용|공고|모집|선발|안내|신입|경력|인턴십|인턴|청년|직원|사원|행원|임직원|신규|정기|수시|상반기|하반기|"
                     r"일반직|일반|행정직|공무직|부문별|분야별|각\s*부문|부문|분야|및|등|년도|년|분기|회차|회|차|제|대졸|고졸|초대졸|학사|석사|박사|"
                     r"상시|급구|본사|지사|지역\s*본부|본부|센터|지점|전국|수도권|서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|"
                     r"경북|경남|제주|명|각|외|의|를|을|및|with|recruit(?:ment)?|hiring|intern(?:ship)?|new|grad(?:uate)?", re.I)
JOB_ABBR = re.compile(r"^(?:R&D|MD|HR|PM|PR|CS|TM|GFC|SCM|CRM|BD|UX|UI|QC|EHS|ESG|IR|PD)$", re.I)   # 영문 직무 약어 — 회사 약칭으로 지우지 않음(남으면 '다른 직무')
IT_ABBR = re.compile(r"^(?:IT|ICT|AI|AX|DX|SW|IDC|SRE|QA|DB|ERP|MES|OT|SOC|CERT)$", re.I)


def title_triage(title, company, cfg):
    """제목 → 'role'(설정한 직무가 제목에 있음) / 'none'(직무명 없음 — 본문 모집 부문 확인) / 'other'(다른 직무가 분명함)."""
    t = title or ""
    if categorize(t, company, cfg["roles"]):
        return "role"
    ck = company_key(company)
    s = t
    # 회사 이름(괄호 안 포함)과 영문 약칭(KT&G·HTT 같은 대문자 6자 이하, IT 약어는 남김)을 걷어낸다
    s = re.sub(r"[\[(【<]([^\])】>]*)[\])】>]", r" \1 ", s)   # 괄호는 풀기만 — 안의 '직영 총괄' 같은 말은 남긴다(회사 이름만 아래에서 지움)
    s = " ".join(w for w in re.split(r"[\s/·,|~\-_+:]+", s)
                 if not (re.fullmatch(r"[A-Z0-9&.]{1,6}", w) and not IT_ABBR.match(w) and not JOB_ABBR.match(w))
                 and not (ck and len(ck) >= 2 and ck in company_key(w)))
    s = re.sub(r"\d+", " ", s)
    s = GENERIC.sub(" ", s)
    rest = re.sub(r"[^0-9a-z가-힣\u3040-\u30ff\u4e00-\u9fff]", "", s.lower())   # 한자·가나도 남는 말(중국어 제목 등)
    if ck and len(ck) >= 2:
        rest = rest.replace(ck, "")
    return "none" if len(rest) <= 1 else "other"


def is_open(title, company, cfg):
    """공채로 받아 상세 모집 부문에서 직무를 확인할 공고인지.
    - 회사가 대기업·공공기관·연구기관·은행(사이트 기업형태 필터에서 본 회사 또는 이름으로 확인)이고
    - 제목에 직무명이 없음(title_triage = none — 다른 직무가 분명하면 제외)
    - 제목 감점·즉시 제외 단어가 없음(상세를 읽지 않으므로 직무 확인이 끝나지 않는다)"""
    on, kinds = opts(cfg)
    t = title or ""
    if not on:
        return False
    own = company_kinds("", company) & kinds
    via_title = OPEN_TITLE.search(t) and company_kinds(t, company) & kinds and not AGENCY.search(company or "")   # 법인명이라 회사로 안 잡힐 때
    if not (own or via_title):
        return False
    if re.search((cfg.get("open_call") or {}).get("exclude_title") or NON_IT_TITLE, t, re.I):
        return False
    if title_triage(t, company, cfg) != "none":
        return False
    from .score import score
    return score(t, "", cfg, False)["stage"] not in ("title_minus", "veto")


def section(text):
    """모집 부문 단락들(머리말부터 전형·접수·복리 같은 다음 머리말 전까지, 한 단락 최대 60줄)을 이어 붙인 것. 없으면 ''."""
    lines = [x.strip() for x in re.split(r"\n+", text or "")]
    out, i = [], 0
    while i < len(lines):
        if SECTION_HEAD.search(lines[i]) and len(lines[i]) <= 40:
            j = i + 1
            while j < len(lines) and j - i <= 60 and not (len(lines[j]) <= 30 and SECTION_END.search(lines[j])):
                j += 1
            out.extend(lines[i:j])
            i = j
        else:
            i += 1
    return "\n".join(x for x in out if x)


def body_roles(title, company, text, roles, whole=False):
    """모집 부문 단락에서 맞는 직무 id 목록. 줄 단위로 대조하고, 직무의 제외 표현(예: '보안 요원')이 든 줄은 그 직무에 쓰지 않는다.
    whole=True: 단락이 아니라 본문 전체의 짧은 줄을 본다(제외로 결론 내기 전 확인용)."""
    sec = text if whole else section(text)
    kinds = company_kinds(title, company)
    out = []
    for r in roles:
        if not kinds & set(r.get("company") or ["any"]):
            continue
        for line in sec.splitlines():
            if len(line) > SHORT_LINE:
                continue   # 부문 이름·표 칸 같은 짧은 줄만 — 업무 설명 문장의 '개발·데이터'에 걸리지 않게(11-28 실수집: 물리치료사·매장 관리가 디지털로)
            if _rx(r.get("body") or BODY_RX.get(r["id"]) or r["title"]).search(line) and not (r.get("exclude_title") and _rx(r["exclude_title"]).search(line)):
                out.append(r["id"])
                break
    return out, bool(sec)


def resolve(title, company, text, cfg):
    """상세를 읽은 공채형 공고의 직무 → cats 목록."""
    found, has_section = body_roles(title, company, text, cfg["roles"])
    if found:
        return found + [BODY]
    readable = len(re.sub(r"\s", "", text or "")) >= MIN_READABLE
    if has_section and readable:
        # 2026-12-19: 부문 단락에 IT 직무가 없어도, 본문 전체의 짧은 줄에 IT 직무 표현이 있으면 지우지 않고 '확인 중'으로 남긴다
        # (더금융서비스 표 이미지: 준법감시팀 개인정보보호·정보보안 자리가 단락 밖 줄에 있었다). 확실할 때만 지운다.
        # 단, '디지털·IT'는 회사 소개 문구('디지털·IT 혁신 선도')에 흔해 이 확인에서는 쓰지 않는다 — 정보보안·인프라·DevOps·전산 같은 좁은 직무만.
        anywhere, _ = body_roles(title, company, text, [r for r in cfg["roles"] if r["id"] != "digital"], whole=True)
        return [OPEN] if anywhere else [EXCLUDED]
    return [OPEN]


# 본문 담당업무가 사무·경영지원뿐인 공고(2026-12-20 itnsa24 사용자 "이게 IT 공고인가 — 조건 더 추가"):
# 제목이 IT 직무 표현에 걸려도(SK쉴더스 '출입시스템 관리자'), 본문에 사무 업무 묶음이 3종 이상이고 IT 업무 단어가 하나도 없으면 IT 공고가 아니다.
# 실측(저장 공고 1,016건): 3종 이상은 이 1건만 걸림, 2종으로 낮추면 'AX 빌더' 같은 IT 공고까지 걸려 3종으로 둔다.
OFFICE_DUTY = {
    "사원증·출입증 발급": r"사원증|출입증|출입\s*카드|스마트\s*태그|(?:카드|증)\s*발급",
    "구매": r"자재\s*구매|구매\s*(?:업무|관리|발주)|발주\s*업무|구매,",
    "비용 정산·회계": r"비용\s*정산|회계\s*(?:업무|처리|관리)|전표|세금\s*계산서|경비\s*처리",
    "고객·구성원 응대": r"(?:고객|구성원|민원|방문객|내방객)\s*(?:및\s*\S+\s*)?응대|전화\s*응대|안내\s*데스크|리셉션",
    "경영지원·총무": r"경영\s*지원|총무|비품|우편|문서\s*수발|사무\s*(?:업무|보조|행정)|서무|일반\s*사무",
    "인사·급여": r"인사\s*(?:업무|관리|행정)|급여\s*(?:업무|관리|계산|정산|지급\s*업무)|근태\s*관리|채용\s*업무",   # '급여'만은 복리후생 칸에 흔함(12-20)
    # 건설 현장 업무(12-20 한화 '데이터센터현장 품질관리자': 건설현장 레미콘·자재 시험) — 저장 공고 실측: IT 단어 없는 공고 중 이 1건만
    "레미콘·자재 시험": r"레미콘|자재\s*시험|콘크리트|철근",
    "건설 현장": r"건설\s*현장|공사\s*현장|현장\s*(?:소장|기사|관리\s*감독)",
    "현장 안전·품질": r"(?:현장|건설|시공)\s*(?:안전|품질)|산업\s*안전|안전\s*보건",
    # 물리 보안(12-20 서울아산병원 보안원: 방문객 출입 통제·위치 안내) — IT 업무 단어가 있으면(IDC OP·정보보안 운영) 빼지 않는다
    "출입 통제": r"출입\s*(?:통제|관리)|방문객\s*출입",
    "순찰·경비": r"순찰|경비\s*(?:업무|근무)|초소",
    "위치 안내": r"위치\s*안내|길\s*안내|내원객\s*안내",
}
IT_DUTY = re.compile(
    r"서버|네트워크|리눅스|linux|unix|윈도우\s*서버|클라우드|\baws\b|azure|\bgcp\b|가상화|vmware|스토리지|데이터\s*베이스|\bDB\b|오라클|oracle|mysql|"
    r"방화벽|보안\s*(?:장비|관제|솔루션|정책|점검|진단)|취약점|침해|\bIDS\b|\bIPS\b|\bEDR\b|SIEM|\bVPN\b|라우터|스위치|\bTCP|전산|정보\s*보안|정보\s*보호|"
    r"개발|프로그래밍|코딩|스크립트|python|java|shell|쿠버|kubernetes|docker|도커|CI\s*/?\s*CD|장애\s*(?:대응|처리|조치)|정보\s*시스템|\bERP\b|\bMES\b|\bSAP\b|"
    r"PC\s*(?:관리|유지\s*보수|점검)|헬프\s*데스크|help\s*desk|\bIT\b|인프라|DevOps|데브옵스|백업|로그\s*분석|\bAPI\b|\bSQL\b", re.I)


def office_duty(text):
    """본문이 사무·경영지원 업무뿐이면 걸린 업무 묶음 이름 목록, 아니면 None."""
    t = text or ""
    hits = [k for k, rx in OFFICE_DUTY.items() if re.search(rx, t, re.I)]
    return hits if len(hits) >= 3 and not IT_DUTY.search(t) else None


def scoring_text(cats, body):
    """공채형은 점수도 모집 부문 단락의 단어로만(여러 부문·회사 소개 문구가 섞이지 않게). 단락이 없으면 본문 그대로."""
    if OPEN in cats or BODY in cats:
        return section(body) or body
    return body
