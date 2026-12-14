#!/usr/bin/env python3
"""아마존 US BSR(Top100) 일별 스냅샷으로 월간 리포트 생성 -> data/bsr_reports.json
사용: python scripts/bsr_report.py [카테고리=beauty] [--days N] [--force]
 - 기본: 수집된 전체 기간(최근 31일 이내)을 전/중/후 3구간으로 나눠 비교
 - ANTHROPIC_API_KEY 가 있으면 핵심 요약·결론을 AI가 작성"""
import glob, json, os, re, statistics as st, sys, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
def load(p, d):
    try:
        with open(os.path.join(R, p), encoding="utf-8") as f: return json.load(f)
    except Exception: return d
def save(p, o):
    with open(os.path.join(R, p), "w", encoding="utf-8") as f: json.dump(o, f, ensure_ascii=False, indent=1)
cfg = load("config.json", {}); now = datetime.now(KST)
a = [x for x in sys.argv[1:] if not x.startswith("--")]; cat = a[0] if a else "beauty"
days_arg = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 31
if "--days" in sys.argv: a = [x for x in a if x != str(days_arg)]; cat = a[0] if a else "beauty"
files = sorted(glob.glob(os.path.join(R, f"data/bsr/{cat}/*.json")))
snaps = [load(os.path.relpath(f, R), None) for f in files]; snaps = [s for s in snaps if s and len(s["items"]) >= 30]
if snaps:
    cut = (datetime.fromisoformat(snaps[-1]["date"]) - timedelta(days=days_arg - 1)).strftime("%Y-%m-%d"); snaps = [s for s in snaps if s["date"] >= cut]
if len(snaps) < 7: print(f"스냅샷 {len(snaps)}일치 - 최소 7일 이상 쌓여야 리포트를 만듭니다.", file=sys.stderr); sys.exit(0)
# 수집 범위 보정: 아마존이 일부 순위(예: 31~50위)를 주지 않으면, 수집된 항목을 순서대로 1..N 위로 재정렬해 매일 같은 기준으로 비교
COV = max(len(s["items"]) for s in snaps)
if COV < 95:
    for s in snaps:
        s["items"] = [dict(it, rank=n) for n, it in enumerate(sorted(s["items"], key=lambda x: x["rank"]), 1)]
    COV = max(len(s["items"]) for s in snaps)
else: COV = 100
MISS = COV + 1; TOPLBL = f"Top {COV}"
dates = [s["date"] for s in snaps]; N = len(dates)
rid = f"{cat}-{dates[0]}~{dates[-1]}"
db = load("data/bsr_reports.json", {"reports": []})
if any(r["id"] == rid for r in db["reports"]) and "--force" not in sys.argv: print("이미 있음"); sys.exit(0)
catname = next((c["name"] for c in cfg.get("bsr", {}).get("categories", []) if c["id"] == cat), cat)

# ---- 브랜드 정규화 ----
K = {re.sub(r"[^a-z0-9]", "", b.lower()): b for b in cfg.get("kbeauty", [])}
O = {re.sub(r"[^a-z0-9]", "", b.lower()): b for b in cfg.get("bsr_brands", [])}
allb = sorted({**O, **K}.items(), key=lambda kv: -len(kv[0]))
def brand_of(it):
    if it.get("brand"): return it["brand"]
    t = re.sub(r"[^a-z0-9]", "", it["title"].lower()[:40])
    for k, b in allb:
        if k and t.startswith(k): return b
    w = it["title"].split()
    return w[0].strip(",.-") if w else "?"
def is_k(b): return re.sub(r"[^a-z0-9]", "", b.lower()) in K
# ---- 제품 시계열 ----
P = {}
for si, s in enumerate(snaps):
    for it in s["items"]:
        k = it.get("asin") or it["title"][:40]
        p = P.setdefault(k, {"title": it["title"], "brand": brand_of(it), "rk": {}, "pr": {}})
        p["rk"][si] = it["rank"]
        if it.get("price"): p["pr"][si] = it["price"]
        p["title"] = it["title"]
for p in P.values():
    p["series"] = [p["rk"].get(i, MISS) for i in range(N)]
    p["avg"] = st.mean(p["series"]); p["days"] = len(p["rk"]); p["k"] = is_k(p["brand"])
    p["best"] = min(p["rk"].values()); p["worst"] = max(p["rk"].values())
seg = [(0, N // 3), (N // 3, 2 * N // 3), (2 * N // 3, N)]
segname = ["초반", "중반", "후반"]
def segavg(series): return [round(st.mean(series[a:b]), 1) for a, b in seg]
short = lambda t, n=48: (t[:n] + "…") if len(t) > n else t
md = lambda d: f"{int(d[5:7])}/{int(d[8:10])}"
period = f"{md(dates[0])}~{md(dates[-1])} ({N}일)"
sections = []; facts = []

# 1) 분석 설계
sections.append({"h": "1) 분석 설계", "type": "text", "text":
 f"**{catname} Best Sellers 상위 {COV}개** 일별 수집 {N}일치({dates[0]} ~ {dates[-1]})를 {segname[0]}({md(dates[seg[0][0]])}~{md(dates[seg[0][1]-1])}), {segname[1]}({md(dates[seg[1][0]])}~{md(dates[seg[1][1]-1])}), {segname[2]}({md(dates[seg[2][0]])}~{md(dates[-1])}) 3구간으로 나눠 비교했습니다. "
 f"수집 범위에서 이탈한 날은 {MISS}위로 보정해 평균 순위를 계산했고, 브랜드는 제품명 앞부분으로 자동 인식했습니다(일부 오인식 가능). 제품명·가격은 수집 시점 표기 기준입니다."})

# 2) 요약 카드
kshare = []
for a_, b_ in seg:
    kshare.append(round(st.mean(sum(1 for it in snaps[i]["items"] if is_k(brand_of(it))) for i in range(a_, b_)), 1))
k10 = [sum(1 for it in s["items"] if it["rank"] <= 10 and is_k(brand_of(it))) for s in snaps]
byb = defaultdict(lambda: [0] * N)
for p in P.values():
    for i in p["rk"]: byb[p["brand"]][i] += 1
top_brand = max(byb.items(), key=lambda kv: sum(kv[1]))
first_top = sorted(P.values(), key=lambda p: p["avg"])[0]
rise = sorted([p for p in P.values() if p["days"] >= 3], key=lambda p: segavg(p["series"])[2] - segavg(p["series"])[0])
cards = [f"K-뷰티 {TOPLBL} 일평균 진입 수: **{kshare[0]} → {kshare[1]} → {kshare[2]}개** ({segname[0]}→{segname[1]}→{segname[2]}), Top 10 내 K-뷰티 최대 **{max(k10)}개** ({md(dates[k10.index(max(k10))])})",
         f"기간 평균 1위 제품: **{short(first_top['title'])}** ({first_top['brand']}, 평균 {first_top['avg']:.1f}위)",
         f"진입 수 1위 브랜드: **{top_brand[0]}** (일평균 {sum(top_brand[1])/N:.1f}개)"]
if rise and segavg(rise[0]["series"])[2] < segavg(rise[0]["series"])[0]:
    r_ = rise[0]; cards.append(f"최대 상승: **{short(r_['title'],40)}** ({r_['brand']}) {segavg(r_['series'])[0]}위 → {segavg(r_['series'])[2]}위")
if rise and segavg(rise[-1]["series"])[2] > segavg(rise[-1]["series"])[0]:
    r_ = rise[-1]; cards.append(f"최대 하락: **{short(r_['title'],40)}** ({r_['brand']}) {segavg(r_['series'])[0]}위 → {segavg(r_['series'])[2]}위")
sections.append({"h": "2) 핵심 요약", "type": "bullets", "items": cards})
facts += cards

# 3) K-뷰티 점유율 추이
step = max(1, N // 10); idx = list(range(0, N, step)) + ([N - 1] if (N - 1) % step else [])
sections.append({"h": "3) K-뷰티 점유율 추이", "type": "table", "cols": ["날짜", "Top 10 내 K-뷰티", f"Top {COV//2} 내 K-뷰티", f"{TOPLBL} 내 K-뷰티"],
                 "rows": [[md(dates[i]), *[f"{sum(1 for it in snaps[i]['items'] if it['rank'] <= n and is_k(brand_of(it)))}개" for n in (10, COV // 2, COV)]] for i in idx]})

# 4) 주요 제품 히트맵
top16 = sorted(P.values(), key=lambda p: p["avg"])[:16]; hi = sorted({round(k * (N - 1) / 8) for k in range(9)}) if N >= 9 else list(range(N))
sections.append({"h": "4) 주요 제품 순위 히트맵 (평균 순위 상위 16)", "type": "table", "heat": 2,
                 "cols": ["브랜드", "제품", *[md(dates[i]) for i in hi]],
                 "rows": [[p["brand"], short(p["title"], 34), *[(p["rk"].get(i) if i in p["rk"] else "권외") for i in hi]] for p in top16]})

# 5) TOP 50
def feature(p):
    t = p["title"].lower(); kw = []
    for g in cfg.get("bsr_keywords", []):
        for w in g["terms"]:
            if re.search(r"\b" + re.escape(w) + r"\b", t) and not any(w in k for k in kw): kw.append(w)
    s3 = segavg(p["series"]); tags = []
    if p["days"] >= N * 0.9: tags.append("상시 상위 유지" if p["avg"] <= 20 else "꾸준히 진입")
    elif p["days"] <= max(3, N * 0.25): tags.append("단기 스파이크")
    if s3[2] <= s3[0] - 8: tags.append("후반 상승")
    elif s3[2] >= s3[0] + 8: tags.append("후반 하락")
    pr = list(p["pr"].values())
    if len(pr) >= 3 and (max(pr) - min(pr)) / max(pr) >= 0.15: tags.append(f"가격 변동 ${min(pr):.0f}~${max(pr):.0f}")
    return ", ".join(tags + (["키워드: " + "/".join(kw[:4])] if kw else [])) or "-"
rows = []
for n, p in enumerate(sorted(P.values(), key=lambda p: (p["avg"], -p["days"]))[:50], 1):
    s3 = segavg(p["series"]); pk = sorted(p["pr"])
    price = f"${p['pr'][pk[0]]:.2f}→${p['pr'][pk[-1]]:.2f}" if pk else "-"
    rows.append([n, f"{s3[0]}→{s3[1]}→{s3[2]}", f"{p['days']}일 ({p['best']}~{p['worst']}위)", p["brand"], short(p["title"], 54), price, feature(p)])
sections.append({"h": "5) 월간 랭킹 TOP 50 및 제품 특징 (보정 평균 순위 기준)", "type": "table",
                 "cols": ["순위", "구간 평균(초→중→후)", "진입 일수 (최고~최저)", "브랜드", "제품명", "가격(최초→최종)", "제품 특징"], "rows": rows})

# 6) 브랜드 파워 TOP 30
rows = []; bl = sorted(byb.items(), key=lambda kv: -sum(kv[1]))
prod_by_b = defaultdict(list)
for p in P.values(): prod_by_b[p["brand"]].append(p)
for n, (b, cnt) in enumerate(bl[:30], 1):
    ps = sorted(prod_by_b[b], key=lambda p: -p["days"]); tot = sum(p["days"] for p in ps)
    cr2 = sum(p["days"] for p in ps[:2]) / tot * 100 if tot else 0
    s3 = [round(st.mean(cnt[a_:b_]), 1) for a_, b_ in seg]
    diag = ("포트폴리오 확장형 (다수 SKU 분산)" if len(ps) >= 8 and cr2 < 45 else "소수 히트 의존형" if cr2 >= 75 and len(ps) >= 2 else "단일 제품형" if len(ps) == 1 else "균형형")
    rows.append([n, ("🇰🇷 " if is_k(b) else "") + b, f"{s3[0]}→{s3[1]}→{s3[2]}", " / ".join(short(p["title"], 26) for p in ps[:2]), f"{cr2:.0f}%", f"{len(ps)}개 SKU · {diag}"])
brows = rows
sections.append({"h": f"6) 월간 브랜드 파워 TOP 30 ({TOPLBL} 일평균 진입 수 기준)", "type": "table",
                 "cols": ["순위", "브랜드", "일평균 진입(초→중→후)", "대표 2개 SKU", "상위2개 집중도(CR2)", "포트폴리오 진단"], "rows": rows})
facts.append("브랜드 상위: " + ", ".join(f"{b}({sum(c)/N:.1f})" for b, c in bl[:8]))

# 7) 동향·변동성
vol = sorted([p for p in P.values() if p["days"] >= 3], key=lambda p: -(max(p["series"]) - min(p["series"])))[:10]
def traj(p):
    pts = [(md(dates[i]), p["series"][i]) for i in (0, N // 3, 2 * N // 3, N - 1)]
    return "→".join(f"{'권외' if r == MISS else str(r) + '위'}({d})" for d, r in pts)
up = [p for p in rise[:5] if segavg(p["series"])[2] < segavg(p["series"])[0] - 5]; dn = [p for p in rise[::-1][:5] if segavg(p["series"])[2] > segavg(p["series"])[0] + 5]
sections.append({"h": "7-1) 급부상 🚀", "type": "bullets", "items": [f"**{p['brand']}** {short(p['title'],50)} — {segavg(p['series'])[0]}위 → {segavg(p['series'])[2]}위" for p in up] or ["뚜렷한 급상승 없음"]})
sections.append({"h": "7-2) 변동·하락 📉", "type": "bullets", "items": [f"**{p['brand']}** {short(p['title'],50)} — {segavg(p['series'])[0]}위 → {segavg(p['series'])[2]}위" for p in dn] or ["뚜렷한 하락 없음"]})
sections.append({"h": "7-3) 변동성 TOP 10", "type": "table", "cols": ["순위", "브랜드·제품", "최고~최저 (스프레드)", "궤적"],
                 "rows": [[n, f"{p['brand']} · {short(p['title'],38)}", f"{min(p['series'])}~{'권외' if max(p['series'])==MISS else max(p['series'])} ({max(p['series'])-min(p['series'])})", traj(p)] for n, p in enumerate(vol, 1)]})

# 8) 가격대
bands = [("$15 미만", 0, 15), ("$15~30", 15, 30), ("$30 초과", 30, 1e9)]
def band_share(i):
    pr = [it["price"] for it in snaps[i]["items"] if it.get("price")]
    return [sum(1 for x in pr if lo <= x < hi_) for _, lo, hi_ in bands], len(pr)
rows = []
for bi, (nm, lo, hi_) in enumerate(bands):
    vals = []
    for a_, b_ in seg:
        vals.append(st.mean(band_share(i)[0][bi] for i in range(a_, b_)))
    rows.append([nm, *[f"{v:.1f}개" for v in vals], f"{vals[2]-vals[0]:+.1f}"])
sections.append({"h": f"8) 가격대 분포 ({TOPLBL} 일평균 제품 수)", "type": "table", "cols": ["가격대", *segname, "초→후 증감"], "rows": rows})

# 9) 키워드 트렌드
for g in cfg.get("bsr_keywords", []):
    rows = []
    for w in dict.fromkeys(g["terms"]):
        rx = re.compile(r"\b" + re.escape(w) + r"\b")
        cnts = [st.mean(sum(1 for it in snaps[i]["items"] if rx.search(it["title"].lower())) for i in range(a_, b_)) for a_, b_ in seg]
        if max(cnts) < 0.5: continue
        lead = [brand_of(it) for it in snaps[-1]["items"] if rx.search(it["title"].lower())][:3]
        chg = f"{(cnts[2]/cnts[0]-1)*100:+.0f}%" if cnts[0] else "신규"
        rows.append([w, f"{cnts[0]:.1f}→{cnts[1]:.1f}→{cnts[2]:.1f}개", chg, ", ".join(dict.fromkeys(lead)) or "-"])
    rows.sort(key=lambda r: -float(r[1].split("→")[2][:-1]))
    sections.append({"h": f"9) {g['title']} (제품명 기준 {TOPLBL} 침투)", "type": "table", "cols": ["키워드", "일평균 침투(초→중→후)", "증감", "최근 주도 브랜드"],
                     "rows": [[n, *r] for n, r in enumerate(rows[:15], 1)] or [["-", "해당 없음", "", "", ""]]})
    facts.append(f"{g['title']} 상위: " + ", ".join(r[0] for r in rows[:6]))

# 10) 결론
concl = [f"K-뷰티 {TOPLBL} 진입은 {kshare[0]}개에서 {kshare[2]}개로 {'확대' if kshare[2] > kshare[0] else '축소'}. 제닉이 제조하는 하이드로겔·시트마스크 계열 제품과 직접 맞닿는 키워드(patch, mask, hydrogel)의 침투 변화를 4·9번 표에서 확인.",
         f"브랜드 파워 1위 {bl[0][0]}: {brows[0][5]}."]
summary = " ".join(concl); lead = f"{period} · K-뷰티 {TOPLBL} 일평균 {kshare[0]}→{kshare[2]}개 · 진입 1위 브랜드 {top_brand[0]}"
ai = False; key = os.environ.get("ANTHROPIC_API_KEY")
if key:
    prompt = ("당신은 화장품 ODM '제닉'(하이드로겔 마스크팩 중심) 영업팀용 아마존 US 뷰티 BSR 리포트 작성자입니다. 아래 집계만 근거로 쓰고 없는 사실·수치는 쓰지 마세요. 말투는 '~ 확인', '~ 견인' 같은 간결한 명사형 종결.\n"
              "JSON으로만 답: {\"lead\":\"핵심 한두 문장(90자 이내)\",\"conclusions\":[\"거시 인사이트 2개\",\"니치 인사이트 2개\",\"제닉 영업 시사점 2개\"(각 150자 이내)]}\n\n" + "\n".join(facts))
    body = json.dumps({"model": os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5"), "max_tokens": 1500, "messages": [{"role": "user", "content": prompt}]}).encode()
    try:
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        t = json.load(urllib.request.urlopen(req, timeout=120))["content"][0]["text"]; j = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
        lead = str(j["lead"]); concl = [str(x) for x in j["conclusions"]][:6]; ai = True
    except Exception as e: print(f"[경고] AI 작성 실패: {e}", file=sys.stderr)
sections.append({"h": "10) 결론 및 시사점", "type": "bullets", "items": concl})
rep = {"id": rid, "title": f"{catname} BSR {TOPLBL} 리포트 · {period}", "period": period, "lead": lead, "ai": ai,
       "generated": now.isoformat(timespec="minutes"), "sections": sections}
db["reports"] = sorted([rep] + [r for r in db["reports"] if r["id"] != rid], key=lambda r: r["id"], reverse=True)[:24]
save("data/bsr_reports.json", db); print(f"{rid} 리포트 생성 (AI={ai}, 제품 {len(P)}개)")
