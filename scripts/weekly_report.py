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

# 1) 채널별 최신 상품 랭킹과 직전 수집 대비 변화
# 같은 채널의 성공 스냅샷끼리만 비교하며, 순위는 판매 수량/매출액으로 해석하지 않습니다.
snapshots = [s for s in history.get("snapshots", []) if s.get("items")]
by_source = {}
for snap in snapshots:
    sid = snap.get("source_id") or snap.get("name") or "unknown"
    by_source.setdefault(sid, []).append(snap)

latest_by_source = {}
prior_by_source = {}
rank_rows = []
rank_movers = []
top_products = []
for sid, group in by_source.items():
    group.sort(key=lambda s: s.get("fetched", ""))
    latest = group[-1]
    prior = group[-2] if len(group) > 1 else None
    latest_by_source[sid] = latest
    prior_by_source[sid] = prior
    old_positions = {rank_key(p): p.get("rank") for p in (prior or {}).get("items", [])}
    source_name = latest.get("name") or sid
    for product in sorted(latest.get("items", []), key=lambda p: p.get("rank", 999))[:10]:
        key = rank_key(product)
        old_rank = old_positions.get(key)
        new_rank = product.get("rank")
        if old_rank is None:
            movement = "신규/이력 없음"
        else:
            delta = old_rank - new_rank
            movement = f"▲ {delta}" if delta > 0 else (f"▼ {abs(delta)}" if delta < 0 else "유지")
            if delta:
                rank_movers.append((delta, source_name, product.get("name", ""), old_rank, new_rank))
        rank_rows.append([source_name, new_rank, product.get("name", ""), old_rank if old_rank is not None else "-", movement])
        top_products.append({"source": source_name, **product})

if rank_rows:
    sections = [{
        "h": "1) 쇼핑몰별 마스크팩 상위 상품",
        "type": "table",
        "cols": ["채널", "현재 순위", "상품명", "직전 순위", "변동"],
        "rows": rank_rows
    }]
    source_notes = [
        f"{s.get('name') or sid}: {s.get('fetched', '수집일 미상')}"
        for sid, s in latest_by_source.items()
    ]
    sections.append({
        "h": "수집 기준",
        "type": "text",
        "text": "채널별 최신 성공 수집 시점 — " + " · ".join(source_notes) +
                ". 각 채널의 카테고리/정렬 기준이 달라 채널 간 순위를 직접 비교하지 않습니다. 순위는 판매 수량이나 매출액이 아닙니다."
    })
else:
    sections = [{
        "h": "1) 쇼핑몰별 마스크팩 상위 상품",
        "type": "text",
        "text": "현재 확인된 자동 수집 랭킹 스냅샷이 없습니다. 수집이 확인된 채널부터 순위 분석에 반영합니다."
    }]

# 1-A) 상품명/설명에 실제 표시된 키워드의 반복 패턴을 집계합니다.
rank_features = [
    ("성분", "PDRN", ["PDRN", "피디알엔"]),
    ("성분", "콜라겐", ["collagen", "콜라겐"]),
    ("성분", "펩타이드", ["peptide", "펩타이드"]),
    ("성분", "엑소좀", ["exosome", "엑소좀"]),
    ("성분", "히알루론산", ["hyaluronic", "히알루론산"]),
    ("성분", "세라마이드", ["ceramide", "세라마이드"]),
    ("성분", "글루타치온", ["glutathione", "글루타치온"]),
    ("성분", "시카·병풀", ["centella", "cica", "시카", "병풀"]),
    ("성분", "레티놀·레티날", ["retinol", "retinal", "레티놀", "레티날"]),
    ("제형", "하이드로겔·젤", ["hydrogel", "hydro gel", "jelly gel", "gel mask", "하이드로겔", "젤 마스크"]),
    ("제형", "시트마스크", ["sheet mask", "sheet-mask", "시트 마스크", "시트마스크"]),
    ("제형", "래핑·필오프", ["wrapping mask", "peel-off", "peel off", "래핑", "필오프"]),
    ("제형", "모델링", ["modeling mask", "modeling pack", "모델링"]),
    ("제형", "클레이·머드", ["clay mask", "mud mask", "clay stick", "클레이", "머드"]),
    ("사용 방식", "슬리핑·오버나이트", ["overnight", "sleeping mask", "슬리핑", "오버나이트"]),
    ("효능 표현", "보습·수분", ["hydrating", "hydration", "moisturizing", "moisture", "수분", "보습"]),
    ("효능 표현", "탄력·주름", ["firming", "elasticity", "plumping", "wrinkle", "탄력", "주름"]),
    ("효능 표현", "광채·톤", ["glow", "brightening", "radiance", "glass skin", "광채", "브라이트닝"]),
    ("효능 표현", "모공·피지", ["pore", "blackhead", "sebum", "모공", "피지"]),
]
feature_counts = []
for category, label, terms in rank_features:
    matched = []
    for product in top_products:
        text_value = f"{product.get('name', '')} {product.get('note', '')}".lower()
        if any(term.lower() in text_value for term in terms):
            matched.append(product)
    if matched:
        feature_counts.append((category, label, len(matched), ", ".join(dict.fromkeys(p["source"] for p in matched))))
feature_counts.sort(key=lambda row: (["성분", "제형", "사용 방식", "효능 표현"].index(row[0]), -row[2], row[1]))

if top_products:
    feature_rows = [[category, label, f"{count}/{len(top_products)}개", channels] for category, label, count, channels in feature_counts]
    sections.append({
        "h": "2) 상위 상품에서 반복되는 특징",
        "type": "table",
        "cols": ["구분", "반복 키워드", "상위 상품 포함", "확인 채널"],
        "rows": feature_rows or [["-", "공통 키워드 없음", "-", "-"]]
    })
    lead_features = [f"{label}({count}개)" for _, label, count, _ in sorted(feature_counts, key=lambda x: -x[2])[:4]]
    pattern_items = []
    if lead_features:
        pattern_items.append("관찰된 반복 요소: " + ", ".join(lead_features) + ". 상품명·수집 설명에 실제로 등장한 표현을 기준으로 집계")
    pattern_items.append("해석: 여러 상품에서 같은 성분·제형·효능 표현이 함께 확인되면 브랜드들이 해당 콘셉트를 상품 전면에 내세우고 있다는 신호로 볼 수 있음")
    pattern_items.append("주의: 상품명 키워드만으로 소비자의 구매 이유나 성분의 실제 함량·효능을 확정할 수 없음. 제품 상세페이지와 전성분으로 후속 확인 필요")
    sections.append({"h": "3) 랭킹 분포가 나타내는 시장 신호", "type": "bullets", "items": pattern_items})
else:
    sections.append({
        "h": "2) 상위 상품에서 반복되는 특징",
        "type": "text",
        "text": "상품 순위 데이터가 없어 성분·제형별 반복 패턴을 산출하지 않았습니다."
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
    "h": "4) 뉴스 제목 기준 제형 트렌드",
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
    "h": "5) 뉴스 제목 기준 핵심 성분 트렌드",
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
    "h": "6) 브랜드·ODM 제조사 뉴스 동향",
    "type": "table",
    "cols": ["브랜드·기업", "지난주 기사 언급", "전주 언급", "증감"],
    "rows": entity_rows[:15] or [["집계 없음", 0, 0, "0"]]
})

# 7) 제닉 ODM 영업 적용 포인트
sales_points = []
top_formats = [row for row in format_data if row[1] > 0][:3]
top_ingredients = [row for row in ingredient_data if row[1] > 0][:4]
if top_formats:
    sales_points.append("뉴스 기반 제형 확인: " + ", ".join(f"{row[0]}({row[1]}건)" for row in top_formats) + " 관련 고객사 문의·신제품 동향을 확인")
if top_ingredients:
    sales_points.append("뉴스 기반 성분 확인: " + ", ".join(f"{row[0]}({row[1]}건)" for row in top_ingredients) + " 관련 효능 콘셉트와 원료 수급·안정성 검토")
if top_products:
    recurring = sorted(feature_counts, key=lambda x: -x[2])[:5]
    if recurring:
        sales_points.append("랭킹 벤치마크: " + ", ".join(f"{label}({count}개 상품)" for _, label, count, _ in recurring) + " 키워드를 활용해 제형·성분 조합 및 고객사 타깃별 제품 콘셉트 검토")
    sales_points.append("제닉 제안 방향: 반복 노출된 제형·성분 조합을 제닉의 하이드로겔 제조 역량 및 구현 가능한 제형과 대조해 차별화 샘플·처방 제안 후보 도출")
else:
    sales_points.append("랭킹 기반 제안은 검증된 상품 데이터가 확보된 채널부터 순차적으로 확대")
if not top_formats and not top_ingredients and not top_products:
    sales_points.append("이번 주 데이터만으로는 뚜렷한 제품 트렌드를 특정하기 어려움. 다음 수집 주기와 고객사 문의를 함께 확인")
sales_points.append("분석 원칙: 뉴스 언급량은 판매량이 아니며, 쇼핑몰 순위도 실제 판매 수량이 아닙니다. 반복 키워드는 상품명·설명에서 관찰된 시장 표현으로만 해석")
sections.append({"h": "7) 제닉 ODM 영업 적용 포인트", "type": "bullets", "items": sales_points})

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
    sections.append({"h": "8) 이번 주 주요 기사", "type": "links", "items": picked[:12]})

# 7) 요약
format_leaders = ", ".join(f"{row[0]} {row[1]}건" for row in top_formats) or "뚜렷한 제형 언급 없음"
ingredient_leaders = ", ".join(f"{row[0]} {row[1]}건" for row in top_ingredients) or "뚜렷한 성분 언급 없음"
rank_summary = f"{len(latest_by_source)}개 채널에서 상위 상품 {len(rank_rows)}개 확인" if latest_by_source else "마스크 상품 랭킹 데이터 미확보"
lead = f"지난주 기사 {len(current)}건 · 제형 신호: {format_leaders} · 성분 신호: {ingredient_leaders}"
summary = (
    f"지난주 수집 기사 {len(current)}건, 전주 {len(previous)}건. "
    f"기사 제목 기준 제형 언급은 {format_leaders}, 성분 언급은 {ingredient_leaders}. "
    f"{rank_summary}. "
    "랭킹 상품명에서 반복되는 성분·제형·효능 표현은 시장의 상품 기획 신호로 보고, 고객사 수요와 제품 상세정보로 추가 검증하는 것이 적절합니다."
)
facts = [
    f"기사 {len(current)}건 / 전주 {len(previous)}건",
    f"제형 키워드 언급: {format_leaders}",
    f"성분 키워드 언급: {ingredient_leaders}",
    rank_summary,
    "랭킹 반복 키워드: " + (", ".join(f"{label} {count}개" for _, label, count, _ in sorted(feature_counts, key=lambda x: -x[2])[:5]) if feature_counts else "집계 없음")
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

sections.append({"h": "9) 주간 요약", "type": "text", "text": summary})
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
