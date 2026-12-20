import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from update import build, cheapest_two_meal, iter_plans  # noqa: E402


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
