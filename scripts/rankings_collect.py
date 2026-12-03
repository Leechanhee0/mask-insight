#!/usr/bin/env python3
"""config.json의 자동 수집 가능 쇼핑몰 랭킹을 수집해 data/rankings.json과 data/rank_history.json에 저장합니다.
- 수집 실패 시 해당 채널을 정상 랭킹처럼 표시하지 않습니다.
- 마지막 성공 자료는 동일한 scope의 데이터일 때만 보조 표시합니다.
- 상품 키워드 필터로 마스크팩 카테고리 외 상품이 섞이는 것을 방지합니다.
"""
import gzip, html, json, os, re, sys, urllib.request
from datetime import datetime, timezone, timedelta

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
now = datetime.now(KST).isoformat(timespec="minutes")

def load(path, default):
    try:
        with open(os.path.join(R, path), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def save(path, obj):
    with open(os.path.join(R, path), "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept-Language": "en-US,en;q=0.9,ko;q=0.8",
        "Accept": "text/html,*/*",
        "Accept-Encoding": "gzip"
    })
    with urllib.request.urlopen(req, timeout=30) as response:
        body = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        return body.decode("utf-8", "replace"), response.geturl()

def clean(value):
    value = html.unescape(re.sub(r"<[^>]+>", " ", value))
    value = re.sub(r"\s+", " ", value).strip()
    value = re.sub(r"\s*\d\.\d{1,2}\s*\(?[\d,]*\)?\s*$", "", value)
    return value[:180]

def parse(page, base, pattern, limit, include_keywords=None):
    """상품 링크 순서대로 이름을 수집하고 카테고리 키워드로 범위를 검증합니다."""
    regex = re.compile(pattern, re.I)
    order, best, hrefs = [], {}, {}
    for match in re.finditer(r'<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', page, re.S | re.I):
        href = html.unescape(match.group(1))
        found = regex.search(href)
        if not found:
            continue
        product_id = found.group(1)
        inner = match.group(2)
        candidates = [clean(inner)]
        candidates.extend(clean(x) for x in re.findall(r'alt="([^"]{4,})"', inner, re.I))
        title = max(candidates, key=len)
        if product_id not in best:
            order.append(product_id)
            best[product_id] = ""
            hrefs[product_id] = href
        if len(title) > len(best[product_id]):
            best[product_id] = title

    out = []
    keywords = [str(x).lower() for x in (include_keywords or [])]
    for product_id in order:
        title = best[product_id]
        if len(title) < 3:
            continue
        if keywords and not any(word in title.lower() for word in keywords):
            continue
        href = hrefs[product_id]
        if not href.startswith("http"):
            origin = re.match(r"^(https?://[^/]+)", base).group(1)
            href = origin + (href if href.startswith("/") else "/" + href)
        out.append({
            "rank": len(out) + 1,
            "brand": "",
            "name": title,
            "note": "",
            "url": href.split("#")[0]
        })
        if len(out) >= limit:
            break
    return out

cfg = load("config.json", {})
rankings = load("data/rankings.json", {"updated": None, "sources": []})
cache = load("data/rank_collected.json", {})
history = load("data/rank_history.json", {"snapshots": []})
if not isinstance(history, dict):
    history = {"snapshots": []}

collected = []
for source in cfg.get("ranking_sources", []):
    if not source.get("enabled", True) or not source.get("platform", False):
        continue
    source_id = source["id"]
    scope = source.get("scope", "")
    status = ""
    try:
        page, final_url = fetch(source["url"])
        lower_page = page.lower()
        if any(flag in lower_page for flag in ("captcha", "robot check", "automated access")):
            raise RuntimeError("사이트의 봇 차단 응답")
        items = parse(
            page, final_url, source["link_pattern"],
            source.get("limit", 20), source.get("include_keywords")
        )
        if len(items) < 3:
            raise RuntimeError(f"유효한 상품 순위를 3건 미만으로 확인({len(items)}건)")
        snapshot = {
            "name": source["name"],
            "scope": scope,
            "items": items,
            "fetched": now
        }
        cache[source_id] = snapshot
        history.setdefault("snapshots", []).append({
            "source_id": source_id,
            "name": source["name"],
            "scope": scope,
            "fetched": now,
            "items": items
        })
        print(f"[{source_id}] {len(items)}개 상품 수집")
    except Exception as error:
        status = f"수집 실패: {error}"
        print(f"[경고] {source_id} {status}", file=sys.stderr)

    cached = cache.get(source_id)
    # 이전 카테고리의 순위를 새 카테고리 자료인 것처럼 재사용하지 않습니다.
    if cached and cached.get("scope") == scope:
        collected.append({
            "id": source_id,
            "name": source["name"],
            "platform": True,
            "scope": scope,
            "collected": True,
            "fetched": cached.get("fetched"),
            "status": (status + " · 동일 카테고리의 마지막 성공 자료") if status else "",
            "items": cached.get("items", [])
        })
    else:
        collected.append({
            "id": source_id,
            "name": source["name"],
            "platform": True,
            "scope": scope,
            "collected": True,
            "fetched": None,
            "status": status or "아직 수집된 자료가 없습니다.",
            "items": []
        })

history["snapshots"] = history.get("snapshots", [])[-60:]
save("data/rank_collected.json", cache)
save("data/rank_history.json", history)
# 플랫폼 판매 랭킹만 이 목록에 넣습니다. 뉴스 언급 순위는 별도 분석 데이터입니다.
rankings["sources"] = [item for item in rankings.get("sources", []) if not item.get("platform")] + collected
if any(item.get("fetched") for item in collected):
    rankings["updated"] = now
save("data/rankings.json", rankings)
