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

# 1) 실제 쇼핑몰 상품 랭킹의 변화. 동일 카테고리의 성공 스냅샷만 비교합니다.
snapshots = [s for s in history.get("snapshots", []) if s.get("source_id") == "amazon" and s.get("items")]
latest = snapshots[-1] if snapshots else None
prior = snapshots[-2] if len(snapshots) > 1 else None
rank_rows = []
rank_movers = []
if latest:
    old_positions = {rank_key(p): p.get("rank") for p in (prior or {}).get("items", [])}
    for product in latest.get("items", [])[:10]:
        key = rank_key(product)
        old_rank = old_positions.get(key)
        new_rank = product.get("rank")
        if old_rank is None:
            movement = "비교 이력 없음" if prior is None else "신규 진입"
        else:
            delta = old_rank - new_rank
            movement = f"▲ {delta}" if delta > 0 else (f"▼ {abs(delta)}" if delta < 0 else "유지")
            if delta:
                rank_movers.append((delta, product.get("name", ""), old_rank, new_rank))
        rank_rows.append([new_rank, product.get("name", ""), old_rank if old_rank is not None else "-", movement])
else:
    rank_rows = [["-", "검증된 Amazon 마스크 카테고리 순위가 아직 없습니다.", "-", "-"]]

sections = [{
    "h": "1) 글로벌 마스크팩 상품 랭킹",
    "type": "table",
    "cols": ["현재 순위", "상품명", "직전 수집 순위", "변동"],
    "rows": rank_rows
}]
if latest:
    sections.append({
        "h": "랭킹 수집 기준",
        "type": "text",
        "text": f"출처: Amazon US Face Masks 카테고리 · 최근 수집: {latest.get('fetched', '날짜 미상')} · 비교 기준: {prior.get('fetched', '이전 스냅샷 없음') if prior else '비교 이력 없음'}. Amazon 카테고리 순위이며 판매 수량이나 매출액은 아닙니다."
    })
else:
    sections.append({
        "h": "랭킹 수집 기준",
        "type": "text",
        "text": "이번 주에는 비교 가능한 자동 수집 상품 랭킹이 없습니다. 순위 데이터가 확보되기 전까지 상품 순위나 판매량을 추정하지 않습니다."
    })

# 2) 제형 트렌드: 기사 제목에서 확인되는 언급 건수만 계산합니다.
formats = [
    ("하이드로겔", ["하이드로겔", "hydrogel"]),
    ("시트마스크", ["시트마스크", "시트 마스크", "sheet mask", "sheet-mask"]),
    ("래핑·필오프", ["래핑마스크", "래핑 마스크", "wrapping mask", "필오프", "peel-off"]),
    ("아이패치", ["아이패치", "아이 패치", "eye patch", "eye patches"]),
    ("슬리핑·오버나이트", ["슬리핑팩", "슬리핑 팩", "sleeping mask", "overnight mask"])
]
format_data = keyword_rows(formats)
sections.append({
    "h": "2) 제형 트렌드",
    "type": "table",
    "cols": ["제형", "지난주 기사 언급", "전주 언급", "증감"],
    "rows": [[label, count, old, f"{delta:+d}"] for label, count, old, delta in format_data]
})

# 3) 성분 트렌드
ingredients = [
    ("PDRN", ["PDRN", "폴리데옥시리보뉴클레오타이드"]),
    ("콜라겐", ["콜라겐", "collagen"]),
    ("펩타이드", ["펩타이드", "peptide"]),
    ("엑소좀", ["엑소좀", "exosome"]),
    ("레티놀·레티날", ["레티놀", "레티날", "retinol", "retinal"]),
    ("세라마이드", ["세라마이드", "ceramide"]),
    ("글루타치온", ["글루타치온", "glutathione"]),
    ("히알루론산", ["히알루론산", "hyaluronic acid"]),
    ("나이아신아마이드", ["나이아신아마이드", "niacinamide"]),
    ("병풀·시카", ["병풀", "시카", "centella", "cica"])
]
ingredient_data = keyword_rows(ingredients)
sections.append({
    "h": "3) 핵심 성분 트렌드",
    "type": "table",
    "cols": ["성분", "지난주 기사 언급", "전주 언급", "증감"],
    "rows": [[label, count, old, f"{delta:+d}"] for label, count, old, delta in ingredient_data]
})

# 4) 브랜드·제조사 뉴스 언급 변동. 판매 랭킹과 명확히 구분합니다.
def hit_entity(name, title):
    if name == "제닉":
        return bool(re.search(r"(?<![가-힣A-Za-z])제닉", title))
    return norm(name) in norm(title)

entity_groups = cfg.get("rank_entities", [])
entity_rows = []
for group in entity_groups:
    for name in group.get("entities", []):
        this_count = sum(1 for item in current if hit_entity(name, item["title"]))
        last_count = sum(1 for item in previous if hit_entity(name, item["title"]))
        if this_count or last_count:
            entity_rows.append([name, this_count, last_count, f"{this_count-last_count:+d}"])
entity_rows.sort(key=lambda row: (-row[1], -int(row[3]), row[0]))
sections.append({
    "h": "4) 브랜드·ODM 제조사 경쟁 동향",
    "type": "table",
    "cols": ["브랜드·기업", "지난주 기사 언급", "전주 언급", "증감"],
    "rows": entity_rows[:15] or [["집계 없음", 0, 0, "0"]]
})

# 5) 제닉 ODM 영업 적용 포인트. 뉴스/랭킹 근거가 있을 때만 구체적인 신호를 제시합니다.
sales_points = []
top_formats = [row for row in format_data if row[1] > 0][:3]
top_ingredients = [row for row in ingredient_data if row[1] > 0][:4]
if top_formats:
    sales_points.append("제형 제안 검토: " + ", ".join(f"{row[0]}({row[1]}건)" for row in top_formats) + " 관련 고객사 문의·신제품 동향을 우선 확인")
if top_ingredients:
    sales_points.append("성분 제안 검토: " + ", ".join(f"{row[0]}({row[1]}건)" for row in top_ingredients) + " 관련 효능 콘셉트와 원료 수급·안정성 확인")
if latest and latest.get("items"):
    names = [p.get("name", "") for p in latest.get("items", [])[:5]]
    sales_points.append("경쟁 상품 모니터링: Amazon 마스크 카테고리 상위 상품의 제형·핵심 성분·용량·구성 수량을 비교해 고객사 제안서의 벤치마크 후보로 활용")
    sales_points.append("고객사 제안 방향: 상위 상품에서 반복 확인되는 제형·성분 조합을 확인한 뒤, 제닉의 하이드로겔 제조 강점과 연결 가능한 차별화 처방 및 패키지 구성을 검토")
else:
    sales_points.append("랭킹 기반 제안은 보류: 검증된 상품 순위가 확보된 뒤 상위 제품의 제형·성분·구성을 비교")
if not top_formats and not top_ingredients:
    sales_points.append("뉴스 제목만으로는 제형·성분 트렌드를 판단하기 어려움. 다음 주 데이터 누적 후 재확인")
sales_points.append("주의: 기사 언급량은 시장 판매량이 아니며, 쇼핑몰 순위도 실제 판매 수량을 공개하지 않는 한 매출 규모로 환산하지 않음")
sections.append({"h": "5) 제닉 ODM 영업 적용 포인트", "type": "bullets", "items": sales_points})

# 6) 이번 주 주요 기사
picked = []
categories = {category["id"]: category["name"] for category in cfg.get("categories", [])}
for category_id, category_name in categories.items():
    group = [item for item in current if category_id in item.get("categories", [])][:2]
    picked.extend({
        "title": item["title"],
        "url": item["url"],
        "meta": f"{category_name} · {item.get('source', '')}"
    } for item in group)
if picked:
    sections.append({"h": "6) 이번 주 주요 기사", "type": "links", "items": picked[:12]})

# 7) 요약
format_leaders = ", ".join(f"{row[0]} {row[1]}건" for row in top_formats) or "뚜렷한 제형 언급 없음"
ingredient_leaders = ", ".join(f"{row[0]} {row[1]}건" for row in top_ingredients) or "뚜렷한 성분 언급 없음"
rank_summary = f"Amazon 마스크 카테고리 {len(rank_rows)}개 항목 확인" if latest else "마스크 상품 랭킹 데이터 미확보"
lead = f"지난주 기사 {len(current)}건 · 제형 신호: {format_leaders} · 성분 신호: {ingredient_leaders}"
summary = (
    f"지난주 수집 기사 {len(current)}건, 전주 {len(previous)}건. "
    f"기사 제목 기준 제형 언급은 {format_leaders}, 성분 언급은 {ingredient_leaders}. "
    f"{rank_summary}. "
    "제닉 영업에서는 확인된 제형·성분 키워드를 고객사 신제품 기획 및 처방 제안의 가설로 활용하고, 실제 수요는 고객사 문의와 시장 자료로 추가 검증하는 것이 적절합니다."
)
facts = [
    f"기사 {len(current)}건 / 전주 {len(previous)}건",
    f"제형 키워드 언급: {format_leaders}",
    f"성분 키워드 언급: {ingredient_leaders}",
    rank_summary
]

# AI는 수치와 사실을 추가하지 않고 문장만 다듬도록 제한합니다.
ai = False
api_key = os.environ.get("ANTHROPIC_API_KEY")
if api_key and current:
    headlines = "\n".join(f"- {item['title']}" for item in current[:50])
    prompt = (
        "당신은 화장품 ODM 제닉의 영업팀을 돕는 시장 분석가입니다. 아래 집계와 뉴스 제목만 근거로 문장을 작성하세요. "
        "새로운 수치·사실·시장 규모·판매량을 추정하지 마세요. 기사 언급 건수와 판매량을 혼동하지 마세요. "
        "한국어 명사형의 간결한 실무 문체로 JSON 객체만 반환하세요: "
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

sections.append({"h": "7) 주간 요약", "type": "text", "text": summary})
report = {
    "id": week_id,
    "title": f"마스크팩 시장 트렌드 · 제닉 ODM 영업 인사이트 ({week_start.month}/{week_start.day} ~ {(week_end-timedelta(days=1)).month}/{(week_end-timedelta(days=1)).day})",
    "period": f"{week_start.month}/{week_start.day} ~ {(week_end-timedelta(days=1)).month}/{(week_end-timedelta(days=1)).day}",
    "lead": lead,
    "ai": ai,
    "generated": now.isoformat(timespec="minutes"),
    "sections": sections
}
db["reports"] = [report] + [item for item in db.get("reports", []) if item.get("id") != week_id]
db["reports"] = db["reports"][:52]
save("data/reports.json", db)
print(f"{week_id} 시장 트렌드 리포트 생성 (AI={ai}, 뉴스 {len(current)}건, 랭킹 스냅샷 {len(snapshots)}건)")
