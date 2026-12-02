#!/usr/bin/env python3
"""구글 뉴스 RSS에서 키워드별 기사를 모아 data/news.json 을 갱신합니다. (외부 패키지 불필요)
선택: 환경변수 ANTHROPIC_API_KEY 가 있으면 '오늘의 핵심 요약'(data/digest.json)을 AI로 생성합니다."""
import json, os, re, sys, hashlib, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = timezone(timedelta(hours=9))

def load(p, default):
    try:
        with open(os.path.join(ROOT, p), encoding="utf-8") as f: return json.load(f)
    except Exception: return default

def save(p, obj):
    with open(os.path.join(ROOT, p), "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, indent=1)

def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; GenicNewsBot/1.0)"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return r.read()

def norm(t): return re.sub(r"[\W_]+", "", t).lower()

def parse_rss(xml_bytes):
    out = []
    root = ET.fromstring(xml_bytes)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        src_el = it.find("source"); source = (src_el.text or "").strip() if src_el is not None else ""
        if source and title.endswith(" - " + source): title = title[: -len(source) - 3].strip()
        try: pub = parsedate_to_datetime(it.findtext("pubDate")).astimezone(KST).isoformat(timespec="minutes")
        except Exception: pub = None
        if title and link: out.append({"title": title, "url": link, "source": source, "published": pub})
    return out

def search(q, days):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": f"{q} when:{days}d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"})
    return parse_rss(fetch(url))

def main():
    cfg = load("config.json", {}); db = load("data/news.json", {"items": []})
    now = datetime.now(KST); keep_after = now - timedelta(days=cfg.get("max_age_days", 30))
    # 예시(sample) 기사는 첫 실제 수집이 성공하면 제거
    items = [i for i in db.get("items", []) if not i.get("sample")]
    by_key = {norm(i["title"]): i for i in items}
    new_ids, ok_queries = [], 0
    for cat in cfg["categories"]:
        for q in cat["queries"]:
            try: found = search(q, min(cfg.get("max_age_days", 30), 30))[: cfg.get("per_query_limit", 15)]; ok_queries += 1
            except Exception as e: print(f"[경고] '{q}' 수집 실패: {e}", file=sys.stderr); continue
            for a in found:
                k = norm(a["title"]); cur = by_key.get(k)
                if cur:
                    if cat["id"] not in cur["categories"]: cur["categories"].append(cat["id"])
                    continue
                a["id"] = hashlib.md5(k.encode()).hexdigest()[:12]; a["categories"] = [cat["id"]]
                a["first_seen"] = now.isoformat(timespec="minutes")
                by_key[k] = a; items.append(a); new_ids.append(a["id"])
    if ok_queries == 0:
        print("모든 검색이 실패하여 기존 데이터를 유지합니다.", file=sys.stderr); return 1
    hl = cfg.get("highlight", [])
    # 제외 규칙: exclude_words 포함 기사, 그리고 '포토제닉'처럼 다른 글자 뒤에 붙은 제닉(회사명 아님)
    ex = [w.lower() for w in cfg.get("exclude_words", [])]
    emb = re.compile(r"(?<![가-힣A-Za-z])제닉")
    def junk(t):
        tl = t.lower()
        if any(w in tl for w in ex): return True
        return "제닉" in t and not emb.search(t) and not any(h.lower() in tl for h in hl if h != "제닉")
    before = len(items); items = [i for i in items if not junk(i["title"])]
    print(f"제외 규칙으로 {before - len(items)}건 제거")
    for i in items:
        i["keywords"] = [h for h in hl if (emb.search(i["title"]) if h == "제닉" else h.lower() in i["title"].lower())]
    def when(i):
        try: return datetime.fromisoformat(i.get("published") or i.get("first_seen"))
        except Exception: return now
    items = [i for i in items if when(i) >= keep_after]
    items.sort(key=when, reverse=True); items = items[: cfg.get("max_items", 400)]
    save("data/news.json", {"updated": now.isoformat(timespec="minutes"), "items": items})
    print(f"기사 {len(items)}건 (신규 {len(new_ids)}건)")
    summarize(items, now)
    return 0

def summarize(items, now):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key: return
    recent = [i for i in items if (when_dt(i, now) >= now - timedelta(days=2))][:40]
    if not recent: return
    lines = "\n".join(f"- [{','.join(i['categories'])}] {i['title']} ({i['source']})" for i in recent)
    prompt = ("당신은 화장품 ODM 회사 '제닉'(하이드로겔 마스크팩 중심)의 영업팀을 돕는 분석가입니다. 아래는 최근 기사 제목입니다.\n"
              "영업사원이 고객 미팅 전에 알아야 할 핵심을 한국어로 3~5개의 짧은 문장(각 60자 이내) JSON 배열로만 답하세요. 제목에 없는 사실은 쓰지 마세요.\n" + lines)
    body = json.dumps({"model": os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5"), "max_tokens": 600,
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    try:
        txt = json.load(urllib.request.urlopen(req, timeout=60))["content"][0]["text"]
        pts = json.loads(re.search(r"\[.*\]", txt, re.S).group(0))
        save("data/digest.json", {"updated": now.isoformat(timespec="minutes"), "points": [str(p) for p in pts][:5]})
    except Exception as e: print(f"[경고] AI 요약 실패(무시): {e}", file=sys.stderr)

def when_dt(i, now):
    try: return datetime.fromisoformat(i.get("published") or i.get("first_seen"))
    except Exception: return now

if __name__ == "__main__": sys.exit(main())
