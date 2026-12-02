#!/usr/bin/env python3
"""data/rankings.csv (source,rank,brand,name,note,url) -> data/rankings.json 변환. 엑셀에서 CSV(UTF-8)로 저장해 올리면 됩니다."""
import csv, json, os, collections
from datetime import datetime, timezone, timedelta
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
g = collections.OrderedDict()
with open(os.path.join(R, "data/rankings.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        if not (r.get("source") or "").strip(): continue
        g.setdefault(r["source"].strip(), []).append({"rank": int(r["rank"] or 0), "brand": r.get("brand", ""), "name": r.get("name", ""), "note": r.get("note", ""), "url": r.get("url", "")})
out = {"updated": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="minutes") if g else None,
       "sources": [{"name": k, "items": sorted(v, key=lambda x: x["rank"])} for k, v in g.items()]}
json.dump(out, open(os.path.join(R, "data/rankings.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"랭킹 출처 {len(g)}개 변환")
