import sys, unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from add_report import apply, parse_issue  # noqa: E402

IDS = {"kanichi", "tachibana"}
TODAY = date(2026, 12, 20)


def body(hotel="kanichi (호텔 칸이치)", day="2027-03-01", site="jalan", total="41,400", sold="- [ ] 2식 매진"):
    return f"### 숙소\n\n{hotel}\n\n### 숙박일\n\n{day}\n\n### 사이트\n\n{site}\n\n### 2인 총액 (엔)\n\n{total}\n\n### 매진\n\n{sold}"


class T(unittest.TestCase):
    def test_price(self):
        self.assertEqual(parse_issue(body(), IDS, TODAY),
                         {"hotelId": "kanichi", "site": "jalan", "date": "2027-03-01", "total": 41400})

    def test_sold_out_and_short_date(self):
        e = parse_issue(body(day="2/27", total="_No response_", sold="- [X] 2식 매진"), IDS, TODAY)
        self.assertEqual(e, {"hotelId": "kanichi", "site": "jalan", "date": "2027-02-27", "soldOut": True})

    def test_rejects_bad_input(self):
        for bad in (body(hotel="evil"), body(site="x"), body(day="내일"), body(total="12"), body(total="_No response_")):
            with self.assertRaises(ValueError):
                parse_issue(bad, IDS, TODAY)

    def test_apply_replaces_same_key(self):
        manual = {"checkedAt": "2026-12-18", "prices": [
            {"hotelId": "kanichi", "site": "jalan", "date": "2027-03-01", "total": 41400},
            {"hotelId": "kanichi", "site": "rakuten", "date": "2027-03-01", "total": 40000}]}
        out = apply(manual, {"hotelId": "kanichi", "site": "jalan", "date": "2027-03-01", "soldOut": True}, TODAY)
        self.assertEqual(len(out["prices"]), 2)
        self.assertIn({"hotelId": "kanichi", "site": "jalan", "date": "2027-03-01", "soldOut": True}, out["prices"])
        self.assertEqual(out["checkedAt"], "2026-12-20")


if __name__ == "__main__":
    unittest.main()
