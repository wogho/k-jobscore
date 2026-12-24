"""미리 만든 설정(프리셋). `k-jobscore init --preset <이름>`으로 고르고, 이후 config.json에서 자유롭게 고친다.

직무(roles)는 제목 정규식 + 회사 종류(any / public 공공기관 / bank 은행권 / big 대기업)로 정의한다.
roles가 비어 있으면 직무로 거르지 않는다(검색어로 모은 공고를 모두 남김).
"""

NON_IT_TITLE = r"마케팅|마케터|\bMD\b|머천다이저|디자이너|회계|세무|노무|법무|홍보|상담|텔러|대출|콜센터|\bTM\b|아웃바운드|인바운드|영업|보험\s*설계|금융\s*플래너|설계사|간호사|경비|미화|청소|환경\s*미화|조리|급식|운전|기사\s*\(|시설\s*관리|소방|안전\s*관리|일반\s*사무|사무\s*보조|행정\s*보조|간호|요양|보육|돌봄|" \
               r"상담원|안내원|주차|검침|배송|생산직|현장직|물류|영양사|사서|강사|연구원\s*\(?(?:생명|화학|바이오)"
# 디지털·IT 직무 전용 추가 제외(2026-12-19 itnsa24.site: '디지털·IT(은행·공공·대기업)'로만 분류된 42건 중 과반이 IT가 아님 —
# SBSi '디지털뉴스콘텐츠 영상편집', LGU+ 'CS·가산디지털단지역', KT 'IT부문 임원 비서', 은행 '디지털금융센터' 전세·대출 연기, 디지털 취약계층 교육,
# 사이니지 시공, 'IT센터' 경비·시설직·서무). 제목의 '디지털'·'IT'가 업무가 아니라 부서·건물·지역 이름일 때가 많다.
DIGITAL_EXCLUDE = NON_IT_TITLE + r"|영상|편집|촬영|\bPD\b|에디터|콘텐츠\s*(?:제작|기획|성장|운영)|비서|서무|시설\s*직|시설직|업무\s*보조|교육\s*지원|멘토링|" \
    r"시공|광고|전세|연기\s*담당|방문\s*건강|디지털\s*단지"

# 시설 시스템(2026-12-20 itnsa24: SK쉴더스 '출입시스템 관리자' = 사원증 발급·구매·회계·응대 경영지원 자리가 '시스템 관리'로 인프라에 들어옴).
# 출입·주차·방재·설비 같은 건물 시설의 '시스템'은 IT 인프라가 아니다. '영상감시시스템 구축'(AI 개발 자리)은 IT라 넣지 않는다.
FACILITY_SYSTEM = r"(?:출입|출입\s*통제|주차|방재|소방|CCTV|공조|냉난방|빌딩|건물|설비|전기|기계|승강기|엘리베이터|급배수|조명|방범)\s*(?:통제\s*|관제\s*|관리\s*)?시스템"

# 인프라 제목의 비IT 일(2026-12-20 itnsa24: 한화 '데이터센터현장 품질관리자' = 건설현장 레미콘·자재 시험 — '데이터센터'·'인프라' 말만으로
# 시스템·인프라에 들어온 공고: 시공관리·품질관리·안전지킴이·방재기사·시설관리·FM 기계기사·전기/커미셔닝·UPS 현장 서비스·미화·보안대원·서무·상담원·
# 자동제어 설계·토목 인프라 공무·영업). 저장 인프라 제목 454개 실측으로 고름 — '소방'은 '[경기소방본부] 시스템 운영'(IT) 때문에 '소방설비' 같은 꼴만,
# '시공'은 '정보통신시스템 …시공'(IT) 때문에 '시공관리'만, '영업'은 엔지니어·개발을 함께 뽑는 제목('네트워크 엔지니어/영업')이면 남긴다.
INFRA_NON_IT = (r"품질\s*관리|안전\s*(?:관리|지킴이|보조|요원|담당)|시공\s*관리|토목|건축|감리|시설\s*관리|시설관리|방재|소방\s*(?:설비|기사|시설|관리)|"
                r"기계\s*(?:기사|설비|직)|기계/|전기\s*(?:/|기사|설비|공사|직)|전력\s*설비|전기/|커미셔닝|commissioning|미화|보안\s*대원|경비|서무|상담원|자동\s*제어|\bUPS\b|\bFM\s*분야|"
                r"공조|냉동|설비\s*(?:관리|기사|운영)|조경|청소|주차|식당|조리|운전원|^(?!.*(?:엔지니어|engineer|\bSE\b|개발)).*영업")

INFRA_ROLES = [
    {"id": "infra", "label": "시스템·인프라", "company": ["any"],
     "title": r"시스템\s*엔지니어|시스템\s*(운영|관리|엔지니어링|구축)|인프라|서버\s*(엔지니어|관리|운영)|클라우드\s*(엔지니어|운영|인프라|아키텍트)|"
              r"네트워크\s*(엔지니어|관리|운영|구축)|데이터\s*센터|\bIDC\b|system\s*engineer|infra|cloud\s*engineer|network\s*engineer|리눅스|linux",
     "exclude_title": FACILITY_SYSTEM + "|" + INFRA_NON_IT},
    {"id": "devops", "label": "DevOps", "company": ["any"],
     "title": r"dev\s*ops|데브옵스|devsecops|\bSRE\b|site\s*reliability|플랫폼\s*엔지니어|platform\s*engineer|CI\s*/?\s*CD|쿠버네티스|kubernetes|mlops"},
    {"id": "security", "label": "정보보안", "company": ["any"],
     "title": r"정보\s*보안|보안\s*(관제|엔지니어|전문가|컨설턴트|컨설팅|운영|담당|솔루션|진단|기술|분석|관리|인증)|사이버\s*보안|침해\s*(사고|대응)|모의\s*해킹|"
              r"화이트\s*해(?:커|킹)|침투\s*테스트|취약점|\bCERT\b|개인\s*정보\s*보호|정보\s*보호|\bISMS|security|보안\s*위협|위협\s*(?:분석|탐지)|보안\s*SW",
     # surveillance: 카지노 'Security / Surveillance 사원'(CCTV로 게임 테이블 감시 — IT 보안 아님, 12-20)
     # 물리 보안(12-20 사용자 "출입 키워드가 아직도 안 빠짐": 서울아산병원 '보안관리팀 보안원' = 출입 통제·위치 안내·3교대).
     # '보안원'은 '금융보안원'(IT 보안 기관)을 빼고 — 정보보안 제목 392개 실측: 물리 보안은 이 2건(보안원·'물리 보안 모니터링/통합 상황실')
     "exclude_title": r"보안\s*요원|경비|시설\s*보안|보안\s*검색|경호|surveillance|서베일런스|(?<!금융)보안\s*원(?![가-힣])|보안원\s*(?:모집|채용)|"
                      r"보안\s*대원|물리\s*보안|출입\s*통제|순찰|청원\s*경찰"},
    {"id": "digital", "label": "디지털·IT(은행·공공·대기업)", "company": ["bank", "public", "big"],
     # 디지털·IT = '디지털'·'IT'·'ICT'(디지털IT·디지털/ICT·IT개발 포함). '개발' 같은 넓은 말은 넣지 않는다 — 인재개발팀·헌혈개발팀·사업개발팀 오탐.
     # IT 뒤에 한글이 바로 붙는 'IT개발'도 잡히게 \b 대신 영문자만 막는다.
     "title": r"디지털|(?<![A-Za-z])(?:IT|ICT)(?![A-Za-z])|정보\s*기술",
     "exclude_title": DIGITAL_EXCLUDE},
    {"id": "jeonsan", "label": "전산(공공)", "company": ["public"], "title": r"전산|정보\s*보호|정보\s*보안|정보화"},
]

DEV_ROLES = [
    {"id": "backend", "label": "백엔드", "company": ["any"], "title": r"백엔드|back[\s-]?end|서버\s*개발|API\s*개발|java|spring|node\.?js|python|golang|\bgo\b"},
    {"id": "frontend", "label": "프론트엔드", "company": ["any"], "title": r"프론트|front[\s-]?end|웹\s*퍼블리|react|vue|typescript"},
    {"id": "mobile", "label": "모바일", "company": ["any"], "title": r"안드로이드|android|\biOS\b|모바일\s*앱|flutter|react\s*native"},
    {"id": "data", "label": "데이터·AI", "company": ["any"], "title": r"데이터\s*(엔지니어|분석|사이언)|data\s*(engineer|analyst|scien)|머신\s*러닝|machine\s*learning|\bAI\b|\bML\b|딥\s*러닝"},
]

PRESETS = {
    "infra-junior": {
        "label": "인프라·DevOps·보안 신입(고졸~초대졸)",
        "queries": ["시스템엔지니어", "인프라 엔지니어", "서버 엔지니어", "클라우드 엔지니어", "네트워크 엔지니어", "DevOps", "SRE",
                    "정보보안", "보안관제", "보안 엔지니어", "모의해킹", "정보보호", "전산", "디지털", "ICT"],
        "wanted_tag_ids": [665, 674, 671],
        "wanted_queries": ["전산", "디지털", "ICT", "정보보호"],
        "roles": INFRA_ROLES,
        "plus": ["EDR", "NGAV", ["클라우드", "Cloud"], "n8n", ["쿠버네티스", "k8s", "kubernetes"], "IaC", "CI/CD", "GPU"],
        "minus": ["datacenter", "데이터센터", "IDC", "OP", "교대근무", "총무", "사무기기", "영업", "파견", "사업", "헬프데스크", "키오스크", "PDA"],
        "my_level": "초대졸",
    },
    "dev-junior": {
        "label": "개발 신입(학력 제한 없음 기준)",
        "queries": ["백엔드 신입", "프론트엔드 신입", "웹개발 신입", "앱개발 신입", "데이터 엔지니어 신입"],
        "wanted_tag_ids": [872, 669, 873],
        "wanted_queries": [],
        "roles": DEV_ROLES,
        "plus": ["Spring", "React", "TypeScript", "AWS", "Docker", "CI/CD", "테스트"],
        "minus": ["SI", "파견", "상주", "영업", "교대근무"],
        "my_level": "대졸",
    },
    "all": {
        "label": "직무 제한 없음(검색어로 모은 공고 전부)",
        "queries": ["신입"],
        "wanted_tag_ids": [],
        "wanted_queries": ["신입"],
        "roles": [],
        "plus": [],
        "minus": ["파견"],
        "my_level": "대졸",
    },
}
