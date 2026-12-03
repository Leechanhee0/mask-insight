#!/usr/bin/env python3
"""공개 상품 랭킹 페이지에서 자동 수집 가능한 마스크팩 채널을 수집합니다."""
import gzip, html, json, os, re, sys, urllib.request
from html.parser import HTMLParser
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
NOW = datetime.now(KST).isoformat(timespec="minutes")
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

def load(path, default):
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def save(path, value):
    with open(os.path.join(ROOT, path), "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=1)

def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9,ja;q=0.8,ko;q=0.7",
        "Accept-Encoding": "gzip"
    })
    with urllib.request.urlopen(req, timeout=35) as response:
        raw = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
        return raw.decode("utf-8", "replace"), response.geturl()

def clean(value):
    value = html.unescape(re.sub(r"<[^>]+>", " ", value))
    value = re.sub(r"\s+", " ", value).strip()
    value = re.sub(r"^(FLASH SALE|MOST POPULAR|Value Set Available|公式)\s+", "", value, flags=re.I)
    return value[:220]

class AnchorParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.current = [], None
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "a" and attrs.get("href"):
            self.current = {"href": html.unescape(attrs["href"]), "text": [], "alts": []}
        elif tag.lower() == "img" and self.current and attrs.get("alt"):
            self.current["alts"].append(attrs["alt"])
    def handle_data(self, data):
        if self.current is not None:
            self.current["text"].append(data)
    def handle_endtag(self, tag):
        if tag.lower() == "a" and self.current is not None:
            self.rows.append(self.current)
            self.current = None

def absolute_url(href, base):
    href = html.unescape(href).split("#")[0]
    if href.startswith("//"):
        return "https:" + href
    if href.startswith("/"):
        m = re.match(r"^(https?://[^/]+)", base)
        return (m.group(1) if m else "") + href
    if href.startswith("http"):
        return href
    return base.rstrip("/") + "/" + href.lstrip("/")

def parse_products(page, base, source):
    parser = AnchorParser()
    parser.feed(page)
    pattern = re.compile(source["product_link_pattern"], re.I)
    keywords = [str(x).lower() for x in source.get("include_keywords", [])]
    seen, out = set(), []
    source_position = 0
    for anchor in parser.rows:
        href = anchor["href"]
        match = pattern.search(href)
        if not match:
            continue
        product_key = match.group(1).lower()
        if product_key in seen:
            continue
        seen.add(product_key)
        source_position += 1
        title = clean(" ".join(anchor["text"] + anchor["alts"]))
        if len(title) < 4:
            continue
        if keywords and not any(word in title.lower() for word in keywords):
            continue
        out.append({
            "rank": source_position,
            "brand": "",
            "name": title,
            "note": source.get("basis", ""),
            "url": absolute_url(href, base)
        })
        if len(out) >= int(source.get("limit", 30)):
            break
    return out

cfg = load("config.json", {})
rankings = load("data/rankings.json", {"updated": None, "sources": []})
cache = load("data/rank_collected.json", {})
history = load("data/rank_history.json", {"snapshots": []})
if not isinstance(cache, dict): cache = {}
if not isinstance(history, dict): history = {"snapshots": []}
history.setdefault("snapshots", [])

collected = []
for source in cfg.get("ranking_sources", []):
    if not source.get("enabled", True) or not source.get("platform", False):
        continue
    source_id = source["id"]
    scope = source.get("scope", "")
    status = ""
    try:
        page, final_url = fetch(source["url"])
        lower = page.lower()
        if any(flag in lower for flag in ("captcha", "robot check", "automated access denied", "access denied")):
            raise RuntimeError("사이트에서 자동 접근을 차단했습니다.")
        items = parse_products(page, final_url, source)
        if len(items) < 3:
            debug_parser = AnchorParser()
            debug_parser.feed(page)
            host = re.sub(r"^https?://", "", final_url).split("/")[0]
            samples = [a["href"] for a in debug_parser.rows if host in a["href"] or a["href"].startswith("/")]
            raise RuntimeError(f"마스크 상품 순위를 3건 이상 확인하지 못했습니다 ({len(items)}건); 링크 샘플={samples[:12]}")
        snapshot = {
            "name": source["name"], "scope": scope,
            "items": items, "fetched": NOW,
            "basis": source.get("basis", "")
        }
        cache[source_id] = snapshot
        history["snapshots"].append({
            "source_id": source_id, "name": source["name"],
            "scope": scope, "fetched": NOW, "items": items
        })
        print(f"[성공] {source_id}: {len(items)}개")
    except Exception as error:
        status = f"수집 실패: {error}"
        print(f"[실패] {source_id}: {status}", file=sys.stderr)

    cached = cache.get(source_id)
    if cached and cached.get("scope") == scope:
        collected.append({
            "id": source_id, "name": source["name"], "platform": True,
            "scope": scope, "basis": source.get("basis", ""),
            "collected": True, "fetched": cached.get("fetched"),
            "status": (status + " · 마지막 성공 자료 표시") if status else "",
            "items": cached.get("items", [])
        })
    else:
        collected.append({
            "id": source_id, "name": source["name"], "platform": True,
            "scope": scope, "basis": source.get("basis", ""),
            "collected": True, "fetched": None,
            "status": status or "첫 자동 수집 대기 중",
            "items": []
        })

history["snapshots"] = history["snapshots"][-120:]
save("data/rank_collected.json", cache)
save("data/rank_history.json", history)
# 기존 수동 CSV 랭킹 및 뉴스 언급 분석은 유지하고 플랫폼 자동 랭킹만 교체
rankings["sources"] = [s for s in rankings.get("sources", []) if not s.get("platform")] + collected
if any(s.get("fetched") for s in collected):
    rankings["updated"] = NOW
save("data/rankings.json", rankings)
