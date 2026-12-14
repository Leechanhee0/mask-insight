#!/usr/bin/env python3
"""Amazon US Best Sellers(Top 100) 일별 스냅샷 수집 -> data/bsr/<카테고리>/YYYY-MM-DD.json
차단·구조 변경으로 실패해도 오류로 종료하지 않고(0), 상태를 data/bsr/status.json 에 기록합니다.
수동 입력: python scripts/bsr_collect.py --csv 파일.csv --cat beauty --date 2026-12-01  (컬럼: rank,brand,title,price,asin)"""
import csv, gzip, html, json, os, re, sys, time, urllib.request
from datetime import datetime, timezone, timedelta
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9)); NOW = datetime.now(KST)
def load(p, d):
    try:
        with open(os.path.join(R, p), encoding="utf-8") as f: return json.load(f)
    except Exception: return d
def save(p, o):
    fp = os.path.join(R, p); os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp, "w", encoding="utf-8") as f: json.dump(o, f, ensure_ascii=False, indent=1)
UA = ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
      "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15"]
def fetch(url, n=0):
    req = urllib.request.Request(url, headers={"User-Agent": UA[n % 2], "Accept-Language": "en-US,en;q=0.9", "Accept": "text/html,application/xhtml+xml", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=30) as r:
        b = r.read(); b = gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
        return b.decode("utf-8", "replace")
def clean(t): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()
def parse(page, offset=0):
    items, seen = [], set()
    blocks = re.split(r'id="gridItemRoot"', page)[1:] or re.split(r'class="[^"]*zg-grid-general-faceout', page)[1:]
    for b in blocks:
        a = re.search(r"/dp/([A-Z0-9]{10})", b)
        if not a or a.group(1) in seen: continue
        rk = re.search(r'zg-bdg-text[^>]*>\s*#?(\d+)', b)
        t = re.search(r'line-clamp-\d[^>]*>(.*?)</div>', b, re.S) or re.search(r'<img[^>]+alt="([^"]{8,})"', b)
        title = clean(t.group(1)) if t else ""
        pr = re.search(r'\$\s?([\d,]+\.\d{2})', b)
        if not title: continue
        seen.add(a.group(1))
        items.append({"rank": int(rk.group(1)) if rk else offset + len(items) + 1, "asin": a.group(1), "title": title[:200],
                      "price": float(pr.group(1).replace(",", "")) if pr else None})
    return items
def parse_anchor(page, offset=0):
    """보조 방식: /dp/ASIN 링크를 페이지 순서대로 읽어 순위로 사용 (제품명=링크 텍스트·이미지 alt)."""
    order, best = [], {}
    for m in re.finditer(r'<a\b[^>]*?href="([^"]*?/dp/([A-Z0-9]{10})[^"]*)"[^>]*>(.*?)</a>', page, re.S):
        asin, inner = m.group(2), m.group(3)
        t = clean(inner + " " + " ".join(re.findall(r'alt="([^"]{4,})"', inner)))
        t = re.sub(r"\s*(\d(\.\d)? out of 5 stars.*|\$[\d,.]+.*)$", "", t).strip()
        if asin not in best: order.append(asin); best[asin] = ""
        if len(t) > len(best[asin]): best[asin] = t
    return [{"rank": offset + n, "asin": a, "title": best[a][:200], "price": None} for n, a in enumerate([x for x in order if len(best[x]) >= 4], 1)]
def write(cat, date, items):
    items = sorted({i["rank"]: i for i in items}.values(), key=lambda x: x["rank"])
    save(f"data/bsr/{cat}/{date}.json", {"date": date, "category": cat, "collected": NOW.isoformat(timespec="minutes"), "items": items})
if "--csv" in sys.argv:
    a = sys.argv; f = a[a.index("--csv") + 1]; cat = a[a.index("--cat") + 1] if "--cat" in a else "beauty"; d = a[a.index("--date") + 1]
    its = [{"rank": int(r["rank"]), "brand": r.get("brand", ""), "asin": r.get("asin", ""), "title": r["title"], "price": float(r["price"]) if r.get("price") else None} for r in csv.DictReader(open(f, encoding="utf-8-sig"))]
    write(cat, d, its); print(f"{cat} {d} {len(its)}건 저장"); sys.exit(0)
cfg = load("config.json", {}); status = load("data/bsr/status.json", {})
for c in cfg.get("bsr", {}).get("categories", []):
    if not c.get("enabled") or not c.get("url"): continue
    items, err = [], ""; info = {}
    try:
        for pg in range(1, c.get("pages", 2) + 1):
            base = c["url"].split("?")[0]
            url = c["url"] + ("" if pg == 1 else ("&" if "?" in c["url"] else "?") + f"pg={pg}")
            try:
                page = fetch(url, pg)
                if re.search(r"robot check|automated access denied|enter the characters you see below", page, re.I): raise RuntimeError("봇 차단(캡차) 응답")
                got = parse(page, (pg - 1) * 50)
                if len(got) < 20: got = parse_anchor(page, (pg - 1) * 50)
                items += got; info[f"p{pg}"] = len(got); time.sleep(3)
                # 아마존은 페이지당 처음 30개만 HTML에 있고 나머지 20개는 추가 요청으로 불러옵니다 (실패해도 무시)
                for q in (f"{base}?_encoding=UTF8&pg={pg}&ajax=1&isAboveTheFold=0", f"{base}?_encoding=UTF8&pg={pg}&ajax=1"):
                    try:
                        more = parse(fetch(q, pg), (pg - 1) * 50)
                        new = [m for m in more if m["rank"] not in {i["rank"] for i in items}]
                        if new: items += new; info[f"p{pg}_more"] = len(new); break
                    except Exception as e2: info[f"p{pg}_more_err"] = str(e2)[:60]
                    time.sleep(3)
            except Exception as e1:
                if pg == 1: raise
                info[f"p{pg}_err"] = str(e1)[:80]
        if len(items) < 20: raise RuntimeError(f"순위 항목 {len(items)}건만 인식 - 페이지 구조 변경 또는 차단 가능성")
        write(c["id"], NOW.strftime("%Y-%m-%d"), items); status[c["id"]] = {"ok": True, "at": NOW.isoformat(timespec="minutes"), "count": len(items), "detail": info}
        print(f"[{c['id']}] {len(items)}건 저장 {info}")
    except Exception as e:
        status[c["id"]] = {"ok": False, "at": NOW.isoformat(timespec="minutes"), "error": str(e)[:200], "detail": info}; print(f"[경고] {c['id']} 수집 실패: {e}", file=sys.stderr)
save("data/bsr/status.json", status)
