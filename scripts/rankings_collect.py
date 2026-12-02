#!/usr/bin/env python3
"""config.json 'ranking_sources' 의 공개 랭킹 페이지(화해·아마존·다이소몰 등)를 수집해 data/rankings.json 에 추가합니다.
- 실패(차단·페이지 변경)해도 전체 작업은 계속되며, 마지막 성공 결과를 '수집 실패' 표시와 함께 유지합니다.
- 실행 순서: rankings_from_csv.py -> rankings_collect.py -> rankings_from_news.py"""
import gzip, html, json, os, re, sys, urllib.request
from datetime import datetime, timezone, timedelta
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9)); now = datetime.now(KST).isoformat(timespec="minutes")
def load(p, d):
    try:
        with open(os.path.join(R, p), encoding="utf-8") as f: return json.load(f)
    except Exception: return d
def save(p, o):
    with open(os.path.join(R, p), "w", encoding="utf-8") as f: json.dump(o, f, ensure_ascii=False, indent=1)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8", "Accept": "text/html,*/*", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=30) as r:
        b = r.read(); b = gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
        return b.decode("utf-8", "replace"), r.geturl()
def clean(t):
    t = html.unescape(re.sub(r"<[^>]+>", " ", t)); t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"\s*\d\.\d{1,2}\s*\(?[\d,]*\)?\s*$", "", t)   # 끝에 붙은 평점/리뷰수 제거
    return t[:90]
def parse(page, base, pat, limit):
    """링크(상품 ID 패턴) 순서대로 상품명을 뽑는다. 같은 상품의 여러 링크 중 가장 긴 텍스트 사용."""
    rx = re.compile(pat); order, best, href = [], {}, {}
    for m in re.finditer(r'<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', page, re.S):
        h = html.unescape(m.group(1)); k = rx.search(h)
        if not k: continue
        pid = k.group(1)
        # 이미지 alt 도 텍스트 후보로
        inner = m.group(2); alt = re.findall(r'alt="([^"]{4,})"', inner)
        t = clean(inner) or (clean(alt[0]) if alt else "")
        if pid not in best: order.append(pid); best[pid] = ""; href[pid] = h
        if len(t) > len(best[pid]) and not re.fullmatch(r"[\d\s.,()%$₩원]+", t): best[pid] = t
    out = []
    for pid in order:
        if len(best[pid]) < 3: continue
        u = href[pid]; u = u if u.startswith("http") else re.sub(r"^(https?://[^/]+).*", r"\1", base) + (u if u.startswith("/") else "/" + u)
        out.append({"rank": len(out) + 1, "brand": "", "name": best[pid], "note": "", "url": u.split("#")[0]})
        if len(out) >= limit: break
    return out

cfg = load("config.json", {}); rk = load("data/rankings.json", {"updated": None, "sources": []}); cache = load("data/rank_collected.json", {})
added = []
for s in cfg.get("ranking_sources", []):
    if not s.get("enabled", True): continue
    sid = s["id"]; status = ""
    try:
        page, final = fetch(s["url"])
        low = page.lower()
        if "captcha" in low or "robot check" in low or "automated access" in low: raise RuntimeError("봇 차단(캡차) 응답")
        items = parse(page, final, s["link_pattern"], s.get("limit", 20))
        if len(items) < 3: raise RuntimeError(f"순위 항목을 찾지 못함({len(items)}건) - 페이지가 자바스크립트로 그려지거나 구조가 달라졌을 수 있음")
        cache[sid] = {"name": s["name"], "items": items, "fetched": now}; print(f"[{sid}] {len(items)}건 수집")
    except Exception as e:
        status = f"수집 실패: {e}"; print(f"[경고] {sid} {status}", file=sys.stderr)
    c = cache.get(sid)
    if c:
        added.append({"name": s["name"], "collected": True, "fetched": c["fetched"], "status": status and f"{status} · 마지막 성공 자료 표시 중", "items": c["items"]})
    else:
        added.append({"name": s["name"], "collected": True, "fetched": None, "status": status, "items": []})
save("data/rank_collected.json", cache)
rk["sources"] = [x for x in rk.get("sources", []) if not x.get("collected")] + added
if any(a["items"] for a in added): rk["updated"] = now
save("data/rankings.json", rk)
