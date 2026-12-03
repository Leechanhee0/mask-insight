#!/usr/bin/env python3
"""data/rankings.csv의 수동 랭킹을 기존 플랫폼 자동 랭킹과 함께 보존합니다."""
import csv, json, os, collections
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
g = collections.OrderedDict()
csv_path = os.path.join(ROOT, "data/rankings.csv")
if os.path.exists(csv_path):
    with open(csv_path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if not (row.get("source") or "").strip():
                continue
            g.setdefault(row["source"].strip(), []).append({
                "rank": int(row["rank"] or 0),
                "brand": row.get("brand", ""),
                "name": row.get("name", ""),
                "note": row.get("note", ""),
                "url": row.get("url", "")
            })
path = os.path.join(ROOT, "data/rankings.json")
try:
    old = json.load(open(path, encoding="utf-8"))
except Exception:
    old = {"updated": None, "sources": []}
manual = [{"name": name, "items": sorted(rows, key=lambda x: x["rank"])} for name, rows in g.items()]
platform = [s for s in old.get("sources", []) if s.get("platform")]
auto = [s for s in old.get("sources", []) if s.get("auto")]
out = {
    "updated": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="minutes") if manual else old.get("updated"),
    "sources": platform + manual + auto
}
json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"랭킹 유지: 자동 플랫폼 {len(platform)}개 · 수동 CSV {len(manual)}개 · 뉴스 분석 {len(auto)}개")
