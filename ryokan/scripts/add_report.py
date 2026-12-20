"""Adds one price report (a GitHub issue-form body in env BODY) to data/manual.json."""
import json, os, re, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITES = {"jalan", "rakuten", "ikyu", "agoda"}


def parse_issue(body, hotel_ids, today):
    """Issue-form markdown -> manual.json entry. Raises ValueError with a Korean message on bad input."""
    f = {k.strip(): v.strip() for k, v in re.findall(r"### (.+?)\n\n(.*?)(?=\n\n### |\Z)", body.replace("\r", ""), re.S)}
    hotel = f.get("숙소", "").split(" ")[0]
    if hotel not in hotel_ids:
        raise ValueError(f"숙소를 모르겠어요: {hotel!r}")
    site = f.get("사이트", "")
    if site not in SITES:
        raise ValueError(f"사이트를 모르겠어요: {site!r}")
    raw = f.get("숙박일", "")
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})|(\d{1,2})[/.](\d{1,2})", raw)
    if not m:
        raise ValueError(f"날짜는 2027-03-01 또는 3/1 형식으로 써주세요: {raw!r}")
    if m[1]:
        d = date(int(m[1]), int(m[2]), int(m[3]))
    else:  # month/day only: the next such date from today
        d = date(today.year, int(m[4]), int(m[5]))
        if d < today:
            d = date(today.year + 1, d.month, d.day)
    entry = {"hotelId": hotel, "site": site, "date": d.isoformat()}
    if "[x]" in f.get("매진", "").lower():
        entry["soldOut"] = True
        return entry
    digits = re.sub(r"\D", "", f.get("2인 총액 (엔)", ""))
    if not digits or not 5000 <= int(digits) <= 500000:
        raise ValueError("2인 총액은 5,000~500,000엔 사이 숫자로 써주세요 (매진이면 매진 체크)")
    entry["total"] = int(digits)
    return entry


def apply(manual, entry, today):
    """Replace any older report for the same hotel/site/date."""
    key = (entry["hotelId"], entry["site"], entry["date"])
    manual["prices"] = sorted(
        [p for p in manual["prices"] if (p["hotelId"], p["site"], p["date"]) != key] + [entry],
        key=lambda p: (p["hotelId"], p["date"], p["site"]))
    manual["checkedAt"] = today.isoformat()
    return manual


def main():
    today = datetime.now(timezone(timedelta(hours=9))).date()
    hotels = json.loads((ROOT / "data" / "hotels.json").read_text(encoding="utf-8"))["hotels"]
    path = ROOT / "data" / "manual.json"
    manual = json.loads(path.read_text(encoding="utf-8"))
    try:
        entry = parse_issue(os.environ["BODY"], {h["id"] for h in hotels}, today)
    except ValueError as e:
        Path(os.environ.get("ERR_FILE", "/tmp/report_error.txt")).write_text(str(e), encoding="utf-8")
        sys.exit(str(e))
    path.write_text(json.dumps(apply(manual, entry, today), ensure_ascii=False, indent=1), encoding="utf-8")
    print("added", entry)


if __name__ == "__main__":
    main()
