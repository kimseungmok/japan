import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import tempfile  # noqa: E402
from update import build, cheapest_two_meal, iter_plans, track, write_feed, write_summary  # noqa: E402


def plan(dinner, breakfast, total, url="u"):
    return [
        {"roomBasicInfo": {"withDinnerFlag": dinner, "withBreakfastFlag": breakfast, "reserveUrl": url}},
        {"dailyCharge": {"stayDate": "2027-03-01", "total": total, "chargeFlag": 1}},
    ]


# synthetic response in formatVersion=2 shape
RESP_V2 = {"hotels": [
    [{"hotelBasicInfo": {"hotelNo": 32113}}, {"roomInfo": plan(1, 1, 41400, "a") + plan(0, 0, 18000) + plan(1, 1, 46800)}],
    [{"hotelBasicInfo": {"hotelNo": 14505}}, {"roomInfo": plan(1, 0, 30000)}],
]}
# same data in formatVersion=1 shape
RESP_V1 = {"hotels": [{"hotel": h} for h in RESP_V2["hotels"]]}


class T(unittest.TestCase):
    def test_two_meal_only_and_cheapest(self):
        for resp in (RESP_V2, RESP_V1):
            self.assertEqual(cheapest_two_meal(resp), {32113: (41400, "a")})
        self.assertEqual(len(list(iter_plans(RESP_V2))), 4)

    def test_missing_meal_flags_pass(self):
        resp = {"hotels": [[{"hotelBasicInfo": {"hotelNo": 1}}, {"roomInfo": [
            {"roomBasicInfo": {"reserveUrl": "r"}}, {"dailyCharge": {"total": 50000}}]}]]}
        self.assertEqual(cheapest_two_meal(resp), {1: (50000, "r")})

    def test_summary_cheapest_per_night_sorted(self):
        data = {"hotels": [{"id": "a", "nameKo": "A<료칸>", "area": "아타미"}],
                "nights": {"2027-03-01": {"a": {"jalan": {"total": 50000}, "rakuten": {"total": 41400}}},
                           "2027-02-27": {"a": {"jalan": {"soldOut": True}}},
                           "2027-02-26": {"a": {"jalan": {"total": 46800}}}}}
        with tempfile.TemporaryDirectory() as t:
            page = Path(t) / "p.html"
            page.write_text("x<!--summary:start-->old<!--summary:end-->y", encoding="utf-8")
            write_summary(data, page)
            out = page.read_text(encoding="utf-8")
        self.assertTrue(out.startswith("x<!--summary:start-->") and out.endswith("<!--summary:end-->y"))
        self.assertLess(out.index("2027-03-01(월)"), out.index("2027-02-26(금)"))
        self.assertIn("1인 20,700엔 (라쿠텐 트래블)", out)
        self.assertIn("A&lt;료칸&gt;", out)
        self.assertNotIn("2027-02-27", out)

    def test_track_drop_rise_and_feed(self):
        h, ins, new = track({}, {"2027-03-01": 46800, "2027-03-02": 50000}, "2026-12-20")
        self.assertEqual(new, [])
        self.assertEqual(ins["2027-03-01"], {"low": 46800})
        h, ins, new = track(h, {"2027-03-01": 41400, "2027-03-02": 52000}, "2026-12-21")
        self.assertEqual(new, [{"date": "2027-03-01", "was": 46800, "now": 41400, "seen": "2026-12-21"}])
        self.assertEqual(ins["2027-03-01"], {"low": 41400, "was": 46800})
        self.assertEqual(ins["2027-03-02"], {"low": 50000, "was": 50000})  # rose: low stays the old price
        h, ins, new = track(h, {"2027-03-01": 41400}, "2026-12-22")  # unchanged: no new drop, no new row
        self.assertEqual((new, len(h["nights"]["2027-03-01"]), len(h["drops"])), ([], 2, 1))
        self.assertNotIn("2027-03-02", ins)  # no price tonight: no insight
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "f.xml"
            write_feed(h, p)
            import xml.etree.ElementTree as ET
            items = ET.parse(p).getroot().findall("./channel/item")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].find("title").text, "3/1(월) 1인 20,700엔 (↓2,700엔)")
        self.assertTrue(items[0].find("link").text.endswith("#2027-03-01"))

    def test_empty_response(self):
        self.assertEqual(cheapest_two_meal({}), {})

    def test_build_merges_and_keeps_previous_api_data(self):
        manual = {"checkedAt": "2026-12-18", "prices": [
            {"hotelId": "kanichi", "site": "jalan", "date": "2027-03-01", "total": 41400},
            {"hotelId": "kanichi", "site": "jalan", "date": "2027-03-06", "soldOut": True}]}
        prev = {"nights": {"2027-03-01": {"kanichi": {"rakuten": {"total": 40000, "url": "x"}}}}}
        out = build([], manual, None, prev)
        self.assertEqual(out["nights"]["2027-03-01"]["kanichi"],
                         {"jalan": {"total": 41400}, "rakuten": {"total": 40000, "url": "x"}})
        self.assertEqual(out["nights"]["2027-03-06"]["kanichi"], {"jalan": {"soldOut": True}})
        fresh = build([], manual, {"2027-03-01": {"kanichi": {"soldOut": True}}}, prev)
        self.assertEqual(fresh["nights"]["2027-03-01"]["kanichi"]["rakuten"], {"soldOut": True})


if __name__ == "__main__":
    unittest.main()
