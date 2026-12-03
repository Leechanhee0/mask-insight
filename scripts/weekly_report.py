#!/usr/bin/env python3
"""마스크팩 시장 트렌드 + 제닉 ODM 영업 인사이트 주간 리포트 생성기.
근거 데이터: 최근 1주 뉴스 제목, 자동 수집 쇼핑몰 랭킹 스냅샷.
기사 언급량을 판매량으로 해석하지 않으며, 실제 판매량이 없으면 추정하지 않습니다.
"""
import json, os, re, sys, urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))

def load(path, default):
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def save(path, obj):
    with open(os.path.join(ROOT, path), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)

cfg = load("config.json", {})
news = load("data/news.json", {"items": []})
history = load("data/rank_history.json", {"snapshots": []})
db = load("data/reports.json", {"reports": []})
now = datetime.now(KST)
today = now.replace(hour=0, minute=0, second=0, microsecond=0)
week_start = today - timedelta(days=today.weekday() + 7)
week_end = week_start + timedelta(days=7)
prev_start = week_start - timedelta(days=7)
week_id = f"{week_start.isocalendar()[0]}-W{week_start.isocalendar()[1]:02d}"

if any(report.get("id") == week_id for report in db.get("reports", [])) and "--force" not in sys.argv:
    print(f"{week_id} 리포트가 이미 있습니다.")
    sys.exit(0)

def when(item):
    try:
        value = datetime.fromisoformat(item.get("published") or item.get("first_seen"))
        return value if value.tzinfo else value.replace(tzinfo=KST)
    except Exception:
        return None

items = [item for item in news.get("items", []) if not item.get("sample") and when(item)]
current = [item for item in items if week_start <= when(item) < week_end]
previous = [item for item in items if prev_start <= when(item) < week_start]
current.sort(key=when, reverse=True)
previous.sort(key=when, reverse=True)
norm = lambda value: re.sub(r"\s+", "", value).lower()

def contains_any(title, terms):
    text = title.lower()
    return any(term.lower() in text for term in terms)

def keyword_rows(groups):
    rows = []
    for label, terms in groups:
        count = sum(1 for item in current if contains_any(item["title"], terms))
        prev_count = sum(1 for item in previous if contains_any(item["title"], terms))
        rows.append((label, count, prev_count, count - prev_count))
    return sorted(rows, key=lambda row: (-row[1], -row[3], row[0]))

def rank_key(item):
    match = re.search(r"/dp/([A-Z0-9]{10})", item.get("url", ""), re.I)
    return match.group(1).upper() if match else norm(item.get("name", ""))

# 랭킹은 시장 패턴 파악에만 활용하며, 순위표는 랭킹 탭에서 확인합니다.
snapshots = [s for s in history.get("snapshots", []) if s.get("items")]
latest_by_source, top_products = {}, []
for snap in sorted(snapshots, key=lambda s: s.get("fetched", "")):
    sid = snap.get("source_id") or snap.get("name") or "unknown"
    latest_by_source[sid] = snap
for sid, snap in latest_by_source.items():
    for p in sorted(snap.get("items", []), key=lambda x: x.get("rank", 999))[:10]:
        top_products.append({"source": snap.get("name") or sid, **p})

feature_terms = {
    "콜라겐": ["collagen", "콜라겐"], "PDRN": ["PDRN"], "펩타이드": ["peptide", "펩타이드"],
    "하이드로겔·젤": ["hydrogel", "hydro gel", "jelly gel", "gel mask", "하이드로겔"],
    "시트마스크": ["sheet mask", "sheet-mask", "시트마스크", "시트 마스크"],
    "슬리핑·오버나이트": ["overnight", "sleeping mask", "슬리핑"],
    "보습·수분": ["hydrating", "hydration", "moisture", "보습", "수분"],
}
feature_counts = {}
for label, terms in feature_terms.items():
    feature_counts[label] = sum(1 for p in top_products if any(t.lower() in f"{p.get('name','')} {p.get('note','')}".lower() for t in terms))

recent_cutoff = now - timedelta(days=30)
recent_items = [x for x in items if when(x) and recent_cutoff <= when(x) <= now]
recent_items.sort(key=when, reverse=True)
def find_articles(terms, limit=4):
    found = []
    for item in recent_items:
        if contains_any(item.get("title", ""), terms):
            found.append(item)
        if len(found) >= limit:
            break
    return found

capacity_articles = find_articles(["증설", "생산능력", "생산라인", "주문", "수주", "가동률", "공급", "공장", "수율", "납기"])
global_articles = find_articles(["수출", "북미", "미국", "유럽", "일본", "글로벌", "해외", "아마존"])
regulatory_articles = find_articles(["규제", "인증", "안전성", "관세", "표시", "광고", "통관", "평가"])

sections = [
 {"h":"1) ODM 산업: 수주 경쟁에서 생산 운영 경쟁으로","type":"text","text":"K-뷰티의 해외 주문 확대는 ODM에 성장 기회를 주는 동시에 생산능력·수율·납기·품질 일관성이라는 제조업 기본기를 경쟁력의 중심으로 끌어올리고 있습니다. 수주가 늘어도 생산라인이 부족하거나 초기 수율이 낮으면 납기 지연과 원가 상승으로 이어집니다. 앞으로는 다품종·단납기 주문을 안정적으로 소화하는 공정 표준화, 자동화, 수율 관리, 원료 조달 및 품질 일관성이 경쟁력을 가를 가능성이 큽니다."},
 {"h":"제조업 관점에서 달라지는 경쟁력","type":"bullets","items":["브랜드는 제품 아이디어뿐 아니라 출시 일정과 안정적인 공급을 함께 요구합니다. 제조사는 개발 리드타임, 양산 전환 속도, 수율, 품질 클레임 대응까지 제안해야 합니다.","생산능력 증설 자체가 차별화가 되기는 어렵습니다. 설비 투자 이후 실제 가동률과 수율을 빠르게 안정화하는 역량이 수익성을 좌우합니다.","고객사 제안 시 단가뿐 아니라 예상 생산 리드타임, 최소 발주 수량, 품질 관리 포인트, 원료·부자재 수급 안정성을 함께 설명해야 합니다."]},
 {"h":"2) 마스크팩 시장: 제형이 곧 제품 경쟁력이 되는 흐름","type":"text","text":f"마스크팩은 기본 시트에 에센스를 함침하는 제품에서 밀착감·쿨링감·장시간 부착·사용 후 피부 표현까지 설계하는 제품으로 진화하고 있습니다. 하이드로겔은 제형 자체가 차별화 요소가 될 수 있지만 겔 조성·두께·수분 유지·피부 밀착·박리성·양산 수율을 함께 맞춰야 하는 제조 난도가 높은 영역입니다. 현재 상위 상품명에서도 시트마스크 표현 {feature_counts['시트마스크']}개, 하이드로겔·젤 표현 {feature_counts['하이드로겔·젤']}개가 확인되어 전통 시트와 젤·겔 제형이 함께 시장을 구성하는 모습입니다."},
 {"h":"마스크팩 제품 기획에서 볼 포인트","type":"bullets","items":["하이드로겔은 ‘고급 시트’라는 표현을 넘어 밀착력, 에센스 전달감, 쿨링감, 부착 시간, 사용 후 잔여감 등 소비자 체감 요소로 콘셉트를 구체화해야 합니다.","시트마스크는 대중적인 반복 구매·멀티팩 전략에 적합하고, 하이드로겔·아이패치·부분 패치류는 집중 케어와 프리미엄 라인으로 포지셔닝할 여지가 있습니다.","에센스 점도, 함침량, 시트 커팅, 밀착성, 포장 안정성, 보존 안정성까지 하나의 제품 경험으로 설계해야 합니다."]},
 {"h":"3) 성분 트렌드: 유행 성분보다 설계 완성도가 중요","type":"text","text":f"콜라겐·PDRN·펩타이드처럼 기능성 이미지를 전달하기 쉬운 성분이 상품 콘셉트에 반복적으로 활용되고 있습니다. 다만 성분명만으로 차별화가 오래가기는 어렵습니다. 실제 경쟁력은 배합 목적, 제형과의 궁합, 사용 직후 체감, 안정성 데이터, 표현 가능한 효능 근거를 얼마나 설득력 있게 연결하느냐로 이동합니다. 현재 상위 상품명·설명에서는 콜라겐 {feature_counts['콜라겐']}개, PDRN {feature_counts['PDRN']}개가 확인되며, 이는 시장 커뮤니케이션 신호이지 실제 판매 원인이나 효능의 우열을 입증하는 수치는 아닙니다."},
 {"h":"ODM 개발 관점의 시사점","type":"bullets","items":["성분을 단독으로 제안하기보다 ‘성분 + 제형 + 사용 순간 + 기대 피부 표현’을 한 세트로 설계해야 합니다.","원료 함량, 원료사 자료, 완제품 안정성, 인체적용시험 또는 사용성 평가 가능 여부를 초기 개발 단계에서 확인해야 과장 광고와 처방 변경 리스크를 줄일 수 있습니다.","유행 성분은 빠르게 모방될 수 있으므로 차별화 포인트를 원료명에만 두지 말고 제형 구현력과 사용감, 패키지·사용 편의성으로 확장해야 합니다."]},
 {"h":"4) K-뷰티 성장 구조: 인디브랜드와 해외 채널이 ODM 수요를 넓힌다","type":"text","text":"인디브랜드가 온라인 플랫폼과 해외 리테일 채널을 통해 성장하고 ODM이 개발·생산을 맡는 분업 구조가 확대되고 있습니다. 브랜드는 자체 공장 투자 없이 빠르게 신제품을 출시하고 시장 반응에 따라 SKU를 키울 수 있습니다. ODM에는 초기 소량 테스트, 빠른 샘플 대응, 다품종 생산, 성장 이후 증산까지 이어지는 고객사 성장 단계별 대응력이 요구됩니다. 판매 지역이 북미에서 유럽·일본 등으로 넓어질수록 국가별 규제·라벨·품질 문서 대응도 제품 개발의 일부가 됩니다."},
 {"h":"영업에서 읽어야 할 변화","type":"bullets","items":["초기 브랜드에는 빠른 샘플 대응, 소량 테스트, 핵심 SKU 집중, 합리적인 원가 구조가 중요합니다. 성장 브랜드에는 안정적인 증산, 국가별 라벨·규제 대응, 공급 일정 관리가 중요합니다.","목표 국가별 선호 제형과 가격대, 성분 표현, 표시·광고 규정이 다르므로 동일 처방을 그대로 수출하기보다 시장별 제품 사양 검토가 필요합니다.","ODM은 제조 견적 제공을 넘어 타깃 국가·유통 채널·가격대에 맞춰 제형과 패키지, 생산 전략을 함께 제안해야 합니다."]},
 {"h":"5) 수출 확대의 이면: 규제·품질 대응이 ODM의 기본 경쟁력","type":"text","text":"수출국과 유통 채널이 다양해질수록 제품 개발 단계부터 규제·품질 요건을 반영해야 합니다. 원료 적합성, 전성분 및 표시 문안, 효능 표현 근거, 안정성 자료, 제조 이력과 추적성은 출시 직전 확인하는 서류가 아니라 처방과 제품 콘셉트를 정할 때부터 관리해야 하는 개발 조건입니다."},
 {"h":"놓치기 쉬운 리스크","type":"bullets","items":["유행 성분이나 기능성 표현을 먼저 확정한 뒤 근거 자료를 찾으면 수출국별 표시·광고 기준에 맞지 않아 콘셉트를 수정해야 할 수 있습니다.","원료 대체, 부자재 변경, 생산 공장 변경이 발생하면 안정성·품질·납기 영향까지 함께 검토해야 합니다.","상담 초기부터 목표 국가, 판매 채널, 가격대, 제품 클레임, 필요한 인증·자료를 확인하는 것이 재작업을 줄입니다."]},
 {"h":"6) 제닉 영업에서 바로 활용할 제안 방향","type":"bullets","items":["하이드로겔·젤 마스크는 밀착감·쿨링감·부착 시간·박리성·수율 등 소비자가 체감하는 특성과 양산 안정성을 함께 제시","콜라겐·PDRN·펩타이드 콘셉트는 성분명 나열을 피하고 제형·사용감·안정성·효능 근거를 결합한 샘플 기획으로 차별화","초기 인디브랜드에는 소량 테스트와 빠른 샘플 대응, 성장 브랜드에는 증산 계획·품질 일관성·해외 규제 대응을 중심으로 제안","고객사 상담 시 목표 국가·유통 채널·소비자가·초기 발주량·희망 출시일·필수 효능 표현을 먼저 확인해 처방과 생산 조건을 함께 설계"]}
]

source_items, seen_urls = [], set()
for group in (capacity_articles, global_articles, regulatory_articles):
    for item in group:
        if item.get("url") and item["url"] not in seen_urls:
            seen_urls.add(item["url"])
            source_items.append({"title":item.get("title",""),"url":item["url"],"meta":f"{item.get('source','')} · {item.get('published','')[:10]}"})
if source_items:
    sections.append({"h":"7) 최근 시장 변화 관련 기사","type":"links","items":source_items[:10]})

# 8) 시장 흐름 종합 해석
lead = "K-뷰티 ODM 경쟁은 생산 안정성·제형 차별화·글로벌 규제 대응을 함께 요구하는 단계로 이동"
summary = ("K-뷰티 수출 확대는 ODM에 더 많은 주문 기회를 만들고 있지만, 동시에 생산능력·수율·납기·품질 일관성의 중요성을 높이고 있습니다. "
"마스크팩은 하이드로겔 등 사용 경험을 차별화하는 제형과 기능성 성분 콘셉트가 함께 부각되며, 단순 원료 유행보다 제형 구현력과 효능 근거가 중요해지는 흐름입니다. "
"인디브랜드의 해외 진출이 늘수록 ODM은 소량 테스트부터 글로벌 양산까지 대응하고 국가별 규제·표시 요건을 개발 초기부터 반영해야 합니다. "
"제닉 영업에서는 하이드로겔 제조 역량을 중심으로 고객사 단계별 생산 전략과 차별화 콘셉트를 함께 제안하는 접근이 유효합니다.")
facts = [f"최근 30일 업계 기사 {len(recent_items)}건 참고", f"랭킹 상품 내부 참고 {len(top_products)}개",
         f"상품 키워드: 콜라겐 {feature_counts['콜라겐']}개, PDRN {feature_counts['PDRN']}개, 시트마스크 {feature_counts['시트마스크']}개, 하이드로겔·젤 {feature_counts['하이드로겔·젤']}개"]

# AI는 수치와 사실을 추가하지 않고 문장만 다듬도록 제한합니다.
ai = False
api_key = os.environ.get("ANTHROPIC_API_KEY")
if api_key and current:
    headlines = "\n".join(f"- {item['title']}" for item in current[:50])
    prompt = (
        "당신은 화장품 ODM 제닉의 영업팀을 돕는 시장 분석가입니다. 아래 집계와 뉴스 제목만 근거로 문장을 작성하세요. "
        "새로운 수치·사실·시장 규모·판매량을 추정하지 마세요. 기사 언급 건수와 판매량을 혼동하지 마세요. "
        "ODM 산업 구조, 마스크팩 제형 경쟁, 성분 기획, 글로벌 브랜드 수요, 규제·품질 대응의 시장 의미를 설명하세요. 단순 수치 나열 대신 인과관계와 실무 시사점을 쓰고 근거 없는 원인을 단정하지 마세요. 한국어 실무 문체로 JSON 객체만 반환하세요: "
        "{\"lead\":\"핵심 요약 100자 이내\",\"summary\":\"영업 시사점 포함 3~4문장\"}\n\n"
        + "\n".join(facts) + "\n\n[기사 제목]\n" + headlines
    )
    body = json.dumps({
        "model": os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5"),
        "max_tokens": 700,
        "messages": [{"role": "user", "content": prompt}]
    }).encode()
    try:
        request = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=body,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json"
            }
        )
        response_text = json.load(urllib.request.urlopen(request, timeout=90))["content"][0]["text"]
        result = json.loads(re.search(r"\{.*\}", response_text, re.S).group(0))
        lead = str(result.get("lead", lead))
        summary = str(result.get("summary", summary))
        ai = True
    except Exception as error:
        print(f"[경고] AI 문장 다듬기 실패, 규칙 기반 요약 사용: {error}", file=sys.stderr)

sections.append({"h": "8) 시장 흐름 종합 해석", "type": "text", "text": summary})
report = {
    "id": week_id,
    "title": f"화장품 ODM · 마스크팩 시장 인사이트 · 제닉 영업 관점 ({week_start.month}/{week_start.day} ~ {(week_end-timedelta(days=1)).month}/{(week_end-timedelta(days=1)).day})",
    "period": f"{week_start.month}/{week_start.day} ~ {(week_end-timedelta(days=1)).month}/{(week_end-timedelta(days=1)).day}",
    "lead": lead,
    "ai": ai,
    "generated": now.isoformat(timespec="minutes"),
    "sections": sections
}
db["reports"] = [report] + [item for item in db.get("reports", []) if item.get("id") != week_id]
db["reports"] = db["reports"][:52]
save("data/reports.json", db)
print(f"{week_id} 시장 인사이트 생성 (AI={ai}, 최근 30일 기사 {len(recent_items)}건, 랭킹 상품 {len(top_products)}개)")
