"""Builds data/prices.json from data/manual.json plus (if keys are set) Rakuten Travel VacantHotelSearch.

Env:
  RAKUTEN_APP_ID, RAKUTEN_ACCESS_KEY  required for the API step (skipped when missing)
  RAKUTEN_AFFILIATE_ID                optional, makes reserve links affiliate links
  SITE_URL                            the domain registered as the app's "allowed website" (sent as Referer/Origin)
  START, END                          check-in date range, YYYY-MM-DD (default 2027-02-01 .. 2027-03-31)
"""
import html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://openapi.rakuten.co.jp/engine/api/Travel/VacantHotelSearch/20170426"
JST = timezone(timedelta(hours=9))


def load(name):
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def iter_plans(resp):
    """Yield (hotelNo, roomBasicInfo, dailyCharge) from a VacantHotelSearch JSON response (formatVersion 1 or 2)."""
    for h in resp.get("hotels", []):
        parts = h.get("hotel", h) if isinstance(h, dict) else h  # v1: {"hotel":[...]}, v2: [...]
        hotel_no, rooms = None, []
        for part in parts:
            if "hotelBasicInfo" in part:
                hotel_no = part["hotelBasicInfo"].get("hotelNo")
            if "roomInfo" in part:
                rooms.extend(part["roomInfo"])
        basic = None
        for item in rooms:  # roomInfo alternates roomBasicInfo, dailyCharge
            if "roomBasicInfo" in item:
                basic = item["roomBasicInfo"]
            elif "dailyCharge" in item and basic is not None:
                yield hotel_no, basic, item["dailyCharge"]
                basic = None


def cheapest_two_meal(resp):
    """{hotelNo: (total, reserveUrl)} keeping only plans with dinner AND breakfast."""
    best = {}
    for no, basic, charge in iter_plans(resp):
        # absent flags pass: squeezeCondition=breakfast,dinner already filtered the plans server-side
        if basic.get("withDinnerFlag", 1) != 1 or basic.get("withBreakfastFlag", 1) != 1:
            continue
        total = charge.get("total")
        if not total:
            continue
        if no not in best or total < best[no][0]:
            best[no] = (int(total), basic.get("reserveUrl"))
    return best


def call(params, key, site):
    url = API + "?" + urllib.parse.urlencode(params)
    headers = {"accessKey": key}
    if site:
        headers |= {"Referer": site, "Origin": site.rstrip("/")}
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:  # Rakuten answers 404 not_found when nothing is vacant
                return {}
            if e.code in (429, 503) and attempt < 3:
                time.sleep(5 * (attempt + 1))
                continue
            sys.exit(f"Rakuten API {e.code}: {e.read()[:300]!r}")  # stop: keep yesterday's prices.json untouched
    return {}


def fetch_rakuten(hotels, start, end):
    app_id, key = os.environ.get("RAKUTEN_APP_ID"), os.environ.get("RAKUTEN_ACCESS_KEY")
    if not (app_id and key):
        print("Rakuten keys not set: skipping API step")
        return None
    by_no = {h["rakutenNo"]: h["id"] for h in hotels if h.get("rakutenNo")}
    nos = list(by_no)
    out = {}
    d = start
    while d <= end:
        found = {}
        for i in range(0, len(nos), 15):  # API takes up to 15 hotelNo per request
            page = 1
            while True:
                params = {
                    "applicationId": app_id, "format": "json", "formatVersion": 2,
                    "hotelNo": ",".join(map(str, nos[i:i + 15])),
                    "checkinDate": d.isoformat(), "checkoutDate": (d + timedelta(days=1)).isoformat(),
                    "adultNum": 2, "roomNum": 1, "searchPattern": 1,
                    "squeezeCondition": "breakfast,dinner", "hits": 30, "page": page,
                }
                if os.environ.get("RAKUTEN_AFFILIATE_ID"):
                    params["affiliateId"] = os.environ["RAKUTEN_AFFILIATE_ID"]
                resp = call(params, key, os.environ.get("SITE_URL"))
                for no, v in cheapest_two_meal(resp).items():
                    if no not in found or v[0] < found[no][0]:
                        found[no] = v
                time.sleep(1.1)  # 1 request/second per applicationId
                if page >= resp.get("pagingInfo", {}).get("pageCount", 1):
                    break
                page += 1
        out[d.isoformat()] = {
            by_no[no]: ({"total": found[no][0], "url": found[no][1]} if no in found else {"soldOut": True})
            for no in nos
        }
        d += timedelta(days=1)
    return out


def build(hotels, manual, rakuten, previous):
    nights = {}
    for p in manual["prices"]:
        entry = {"soldOut": True} if p.get("soldOut") else {"total": p["total"]}
        nights.setdefault(p["date"], {}).setdefault(p["hotelId"], {})[p["site"]] = entry
    if rakuten is None:  # no keys: carry over earlier API data instead of dropping it
        rakuten = {d: {h: s["rakuten"] for h, s in hs.items() if "rakuten" in s}
                   for d, hs in previous.get("nights", {}).items()}
    for d, hs in rakuten.items():
        for hid, entry in hs.items():
            nights.setdefault(d, {}).setdefault(hid, {})["rakuten"] = entry
    return {
        "updatedAt": datetime.now(JST).isoformat(timespec="minutes"),
        "manualCheckedAt": manual.get("checkedAt"),
        "hotels": hotels,
        "nights": dict(sorted(nights.items())),
    }


SITE_KO = {"jalan": "자란", "rakuten": "라쿠텐 트래블", "ikyu": "잇큐", "agoda": "아고다"}


def write_summary(data, page, n=5):
    """Writes the n cheapest nights as plain HTML into the page, so search engines and AI readers see them without JS."""
    hotels = {h["id"]: h for h in data["hotels"]}
    best = {}  # date -> (total, hotelId, site)
    for d, hs in data["nights"].items():
        for hid, sites in hs.items():
            for site, e in sites.items():
                if e.get("total") and (d not in best or e["total"] < best[d][0]):
                    best[d] = (e["total"], hid, site)
    rows = []
    for d, (total, hid, site) in sorted(best.items(), key=lambda kv: kv[1][0])[:n]:
        h = hotels.get(hid, {"nameKo": hid, "area": ""})
        wd = "월화수목금토일"[date.fromisoformat(d).weekday()]
        rows.append(f"<li>{d}({wd}) {html.escape(h['nameKo'])} · {html.escape(h['area'])} — "
                    f"1인 {total // 2:,}엔 ({SITE_KO.get(site, html.escape(site))})</li>")
    block = f'<section id="top"><h2>가장 싼 날 TOP {n}</h2><ol>{"".join(rows)}</ol></section>'
    text = page.read_text(encoding="utf-8")
    new, count = re.subn(r"<!--summary:start-->.*?<!--summary:end-->",
                         f"<!--summary:start-->{block}<!--summary:end-->", text, flags=re.S)
    if count != 1:
        sys.exit(f"summary markers missing in {page}")
    page.write_text(new, encoding="utf-8")


def night_mins(data):
    """{date: cheapest 2-person total across hotels and sites} for nights that have a price."""
    out = {}
    for d, hs in data["nights"].items():
        totals = [e["total"] for sites in hs.values() for e in sites.values() if e.get("total")]
        if totals:
            out[d] = min(totals)
    return out


def track(history, mins, today):
    """Append changed night prices to history; return (history, insight, new_drops)."""
    nights, drops, new = history.setdefault("nights", {}), history.setdefault("drops", []), []
    for d, m in mins.items():
        seen = nights.setdefault(d, [])
        if seen and m < seen[-1][1]:
            new.append({"date": d, "was": seen[-1][1], "now": m, "seen": today})
        if not seen or seen[-1][1] != m:
            seen.append([today, m])
    history["drops"] = (new[::-1] + drops)[:30]  # newest first, keep 30 for the feed
    insight = {}
    for d, seen in nights.items():
        if d in mins:
            insight[d] = {"low": min(v for _, v in seen)}
            if len(seen) > 1:
                insight[d]["was"] = seen[-2][1]
    return history, insight, new


def write_feed(history, path, site="https://kimseungmok.github.io/japan/ryokan/"):
    """RSS of price drops, so people can follow the deals in any feed reader."""
    items = []
    for x in history["drops"]:
        d = date.fromisoformat(x["date"])
        title = (f"{d.month}/{d.day}({'월화수목금토일'[d.weekday()]}) 1인 {x['now'] // 2:,}엔 "
                 f"(↓{(x['was'] - x['now']) // 2:,}엔)")
        pub = datetime.fromisoformat(x["seen"] + "T06:00:00+09:00").strftime("%a, %d %b %Y %H:%M:%S +0900")
        items.append(f"<item><title>{html.escape(title)}</title><link>{site}#{x['date']}</link>"
                     f"<guid isPermaLink=\"false\">{x['date']}-{x['seen']}-{x['now']}</guid><pubDate>{pub}</pubDate></item>")
    path.write_text('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
                    f"<title>아타미 가성비 료칸 가격 하락 알림</title><link>{site}</link>"
                    "<description>가족탕+석식+조식 료칸의 날짜별 최저가가 내려가면 알려줘요</description>"
                    + "".join(items) + "</channel></rss>", encoding="utf-8")


def main():
    hotels = load("hotels.json")["hotels"]
    manual = load("manual.json")
    out_path = ROOT / "data" / "prices.json"
    previous = json.loads(out_path.read_text(encoding="utf-8")) if out_path.exists() else {}
    start = date.fromisoformat(os.environ.get("START", "2027-02-01"))
    end = date.fromisoformat(os.environ.get("END", "2027-03-31"))
    data = build(hotels, manual, fetch_rakuten(hotels, start, end), previous)
    data["insight"] = previous.get("insight", {})
    if {**data, "updatedAt": None} == {**previous, "updatedAt": None}:
        print("no change")  # keep the old timestamp so the workflow commits nothing
        return
    hist_path = ROOT / "data" / "history.json"
    history = json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() else {}
    history, data["insight"], drops = track(history, night_mins(data), data["updatedAt"][:10])
    hist_path.write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    write_summary(data, ROOT / "index.html")
    write_feed(history, ROOT / "feed.xml")
    print(f"{len(drops)} price drops")
    print(f"wrote {out_path} ({len(data['nights'])} nights)")


if __name__ == "__main__":
    main()
