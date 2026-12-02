#!/usr/bin/env python3
"""주간 트렌드 분석 자동 작성 -> data/reports.json
- 지난주(월~일) 뉴스 vs 그 전주 뉴스: 카테고리·브랜드/업체 언급 변동, 급부상/하락, 주요 기사
- ANTHROPIC_API_KEY 가 있으면 AI가 한줄 요약/최종 요약을 작성, 없으면 규칙 기반 문장 사용
사용: python scripts/weekly_report.py [--force]"""
import json, os, re, sys, urllib.request
from datetime import datetime, timedelta, timezone
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))
def load(p, d):
    try:
        with open(os.path.join(R, p), encoding="utf-8") as f: return json.load(f)
    except Exception: return d
def save(p, o):
    with open(os.path.join(R, p), "w", encoding="utf-8") as f: json.dump(o, f, ensure_ascii=False, indent=1)

cfg = load("config.json", {}); news = load("data/news.json", {"items": []})
rk = load("data/rankings.json", {"sources": []}); hist = load("data/rank_history.json", {})
db = load("data/reports.json", {"reports": []})
now = datetime.now(KST); today = now.replace(hour=0, minute=0, second=0, microsecond=0)
w_start = today - timedelta(days=today.weekday() + 7); w_end = w_start + timedelta(days=7)   # 지난주 월~일
p_start = w_start - timedelta(days=7)
iso = w_start.isocalendar(); wid = f"{iso[0]}-W{iso[1]:02d}"
if any(r["id"] == wid for r in db["reports"]) and "--force" not in sys.argv:
    print(f"{wid} 리포트가 이미 있습니다."); sys.exit(0)

def when(i):
    try:
        d = datetime.fromisoformat(i.get("published") or i.get("first_seen")); return d if d.tzinfo else d.replace(tzinfo=KST)
    except Exception: return None
items = [i for i in news.get("items", []) if not i.get("sample") and when(i)]
cur = [i for i in items if w_start <= when(i) < w_end]; prv = [i for i in items if p_start <= when(i) < w_start]
fmt = lambda d: f"{d.month}/{d.day}"
period = f"{fmt(w_start)} ~ {fmt(w_end - timedelta(days=1))}"
norm = lambda t: re.sub(r"\s+", "", t).lower()
def hit(name, title):
    if name == "제닉": return bool(re.search(r"(?<![가-힣A-Za-z])제닉", title))
    return norm(name) in norm(title)

sections = []; facts = []
# 1) 카테고리별 기사량
names = {c["id"]: c["name"] for c in cfg.get("categories", [])}
rows = []
for cid, nm in names.items():
    a = sum(1 for i in cur if cid in i["categories"]); b = sum(1 for i in prv if cid in i["categories"])
    rows.append([nm, a, b, f"{a-b:+d}"])
sections.append({"h": "1) 주간 뉴스 흐름", "type": "table", "cols": ["분야", "지난주", "그 전주", "증감"], "rows": rows})
facts.append(f"기사 수: 지난주 {len(cur)}건, 그 전주 {len(prv)}건. " + ", ".join(f"{r[0]} {r[1]}건({r[3]})" for r in rows))

# 2) 브랜드/업체 언급 (+급부상/하락)
movers = []
for g in cfg.get("rank_entities", []):
    rows = []
    for nm in g["entities"]:
        a = sum(1 for i in cur if hit(nm, i["title"])); b = sum(1 for i in prv if hit(nm, i["title"]))
        if a or b: rows.append((nm, a, b))
    rows.sort(key=lambda r: (-r[1], -r[2]))
    if rows:
        sections.append({"h": f"2) {g['title'].replace(' 뉴스 언급 순위','')} 언급 변동", "type": "table", "cols": ["순위", "이름", "지난주", "그 전주", "증감"],
                         "rows": [[n, r[0], r[1], r[2], f"{r[1]-r[2]:+d}"] for n, r in enumerate(rows[:10], 1)]})
        movers += [(r[0], r[1], r[2]) for r in rows]
up = sorted([m for m in movers if m[1] - m[2] >= 1], key=lambda m: -(m[1] - m[2]))[:5]
down = sorted([m for m in movers if m[2] - m[1] >= 1], key=lambda m: -(m[2] - m[1]))[:5]
def ex(nm):
    h = [i for i in sorted(cur, key=when, reverse=True) if hit(nm, i["title"])]
    return h[0]["title"] if h else ""
sections.append({"h": "3-1) 급부상 🚀", "type": "bullets", "items": [f"**{n}** 언급 {b}→{a}건 (+{a-b})" + (f" · 대표 기사: {ex(n)}" if ex(n) else "") for n, a, b in up] or ["뚜렷한 급증 없음"]})
sections.append({"h": "3-2) 변동·하락 📉", "type": "bullets", "items": [f"**{n}** 언급 {b}→{a}건 ({a-b})" for n, a, b in down] or ["뚜렷한 감소 없음"]})
facts.append("급부상: " + ", ".join(f"{n}({b}→{a})" for n, a, b in up) + " / 하락: " + ", ".join(f"{n}({b}→{a})" for n, a, b in down))

# 6) 주요 기사
pick = []
for cid, nm in names.items():
    c = [i for i in sorted(cur, key=when, reverse=True) if cid in i["categories"]][:3]
    pick += [{"title": i["title"], "url": i["url"], "meta": f"{nm} · {i.get('source','')}"} for i in c]
if pick: sections.append({"h": "4) 이번 주 주요 기사", "type": "links", "items": pick})

# 최종 요약
lead = f"지난주 기사 {len(cur)}건 (전주 대비 {len(cur)-len(prv):+d}건)" + (f" · 급부상 {up[0][0]}" if up else "")
summary = (f"지난주 수집 기사는 {len(cur)}건으로 전주 {len(prv)}건 대비 {len(cur)-len(prv):+d}건. "
           + (f"언급이 늘어난 곳은 {', '.join(n for n,_,_ in up[:3])}. " if up else "") + (f"언급이 줄어든 곳은 {', '.join(n for n,_,_ in down[:3])}. " if down else "") + "자세한 내용은 아래 기사 목록 참고.")
ai = False; key = os.environ.get("ANTHROPIC_API_KEY")
if key and cur:
    heads = "\n".join(f"- {i['title']}" for i in sorted(cur, key=when, reverse=True)[:60])
    prompt = ("당신은 화장품 ODM '제닉'(하이드로겔 마스크팩 중심) 영업팀용 주간 리포트 작성자입니다. 아래 집계와 기사 제목만 근거로 작성하세요. 제목에 없는 사실·수치는 쓰지 마세요.\n"
              "말투는 '~ 확인', '~ 견인'처럼 간결한 명사형 종결. JSON 객체로만 답하세요: {\"lead\":\"핵심 키워드 한두 문장(80자 이내)\",\"summary\":\"영업 관점의 최종 요약 4~6문장(제닉 영업 시사점 포함)\"}\n\n[집계]\n" + "\n".join(facts) + "\n\n[지난주 기사 제목]\n" + heads)
    body = json.dumps({"model": os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5"), "max_tokens": 900, "messages": [{"role": "user", "content": prompt}]}).encode()
    try:
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        t = json.load(urllib.request.urlopen(req, timeout=90))["content"][0]["text"]; j = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
        lead, summary, ai = str(j["lead"]), str(j["summary"]), True
    except Exception as e: print(f"[경고] AI 작성 실패, 규칙 기반 문장 사용: {e}", file=sys.stderr)
sections.append({"h": "5) 최종 요약", "type": "text", "text": summary})
rep = {"id": wid, "title": f"마스크팩·ODM 주간 트렌드 분석 ({period})", "period": period, "lead": lead, "ai": ai, "generated": now.isoformat(timespec="minutes"), "sections": sections}
db["reports"] = [rep] + [r for r in db["reports"] if r["id"] != wid]; db["reports"] = db["reports"][:52]
save("data/reports.json", db); print(f"{wid} 리포트 생성 (AI={ai}, 기사 {len(cur)}건)")
