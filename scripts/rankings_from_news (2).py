#!/usr/bin/env python3
"""data/news.json 의 기사 제목에서 config.json 'rank_entities' 의 이름이 언급된 횟수를 세어
data/rankings.json 에 '자동 랭킹'으로 추가합니다. (rankings_from_csv.py 다음에 실행)"""
import json, os, re
from datetime import datetime, timezone, timedelta
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
def load(p, d):
    try:
        with open(os.path.join(R, p), encoding="utf-8") as f: return json.load(f)
    except Exception: return d
cfg = load("config.json", {}); news = load("data/news.json", {"items": []}); rk = load("data/rankings.json", {"updated": None, "sources": []})
now = datetime.now(KST)
def when(i):
    try:
        d = datetime.fromisoformat(i.get("published") or i.get("first_seen"))
        return d if d.tzinfo else d.replace(tzinfo=KST)
    except Exception: return now
items = [i for i in news.get("items", []) if not i.get("sample")]
norm = lambda t: re.sub(r"\s+", "", t).lower()
auto = []
for g in cfg.get("rank_entities", []):
    rows = []
    for name in g["entities"]:
        key = norm(name)
        if name == "제닉": hits = [i for i in items if re.search(r"(?<![가-힣A-Za-z])제닉", i["title"])]
        else: hits = [i for i in items if key in norm(i["title"])]
        if not hits: continue
        hits.sort(key=when, reverse=True)
        c7 = sum(1 for i in hits if now - when(i) <= timedelta(days=7))
        rows.append({"name": name, "count": len(hits), "c7": c7, "url": hits[0]["url"], "latest": hits[0]["title"]})
    rows.sort(key=lambda r: (-r["count"], -r["c7"]))
    if rows:
        auto.append({"name": g["title"] + " (최근 30일 기사 제목 기준)", "auto": True, "items": [
            {"rank": n, "brand": "", "name": r["name"], "url": r["url"],
             "note": f"30일 {r['count']}건 · 7일 {r['c7']}건 — 최신: {r['latest']}"} for n, r in enumerate(rows[:15], 1)]})
rk["sources"] = [s for s in rk.get("sources", []) if not s.get("auto")] + auto
if auto: rk["updated"] = now.isoformat(timespec="minutes")
json.dump(rk, open(os.path.join(R, "data/rankings.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"자동 랭킹 {len(auto)}개 생성")
