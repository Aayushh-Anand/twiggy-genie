"""Pure rule tests: no network, LLM, or database required."""
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from app.genie.guard import explicit_constraints, is_yes, is_no, cancel_target
from app.services.context_suggestions import period_at,rank_dishes,weather_kind,fetch_weather


class BonusRules(unittest.TestCase):
    def test_hinglish_constraints(self):
        p=explicit_constraints("500 ke andar sirf veg, bina moongfali, 30 minute mein, kam teekha")
        self.assertEqual(p["budget"],500)
        self.assertEqual(p["diet"],"veg")
        self.assertEqual(p["exclude_allergens"],["peanut"])
        self.assertEqual(p["max_eta_minutes"],30)
        self.assertEqual(p["max_spice"],2)

    def test_hindi_allergen(self):
        self.assertEqual(explicit_constraints("मूंगफली से एलर्जी")["exclude_allergens"],["peanut"])
        self.assertEqual(explicit_constraints("bina peanut aur dairy khana")["exclude_allergens"],["dairy","peanut"])

    def test_unknown_allergy_rejected(self):
        with self.assertRaises(ValueError):
            explicit_constraints("sesame se allergy")

    def test_eval_budget_retained(self):
        self.assertEqual(explicit_constraints("5000 ke andar sirf veg")["budget"],2000)
        self.assertEqual(explicit_constraints("budget 5000")["budget"],2000)

    def test_commands(self):
        self.assertTrue(is_yes("हाँ ऑर्डर कर दो।"))
        self.assertTrue(is_yes("haan order kar do"))
        self.assertFalse(is_yes("haan order kar do?"))
        self.assertFalse(is_yes("haan but make it two"))
        self.assertTrue(is_no("नहीं"))
        self.assertEqual(cancel_target("mera order cancel karo","id"),"id")

    def test_time_ist(self):
        self.assertEqual(period_at(datetime(2026,1,1,3,0,tzinfo=timezone.utc)),"Breakfast")
        self.assertEqual(period_at(datetime(2026,1,1,13,0,tzinfo=timezone.utc)),"Evening snacks")
        self.assertEqual(period_at(datetime(2026,1,1,15,0,tzinfo=timezone.utc)),"Dinner")

    def test_weather_codes(self):
        self.assertEqual(weather_kind(35,61),"Rainy")
        self.assertEqual(weather_kind(35,0),"Hot")
        self.assertEqual(weather_kind(12,0),"Cool")

    def test_rank_only_real_dishes_and_deduplicates(self):
        rows=[{"id":"D1","name":"Dal Makhani","rating":4.8,"price":250},
              {"id":"D2","name":"Idli Sambar","rating":4.3,"price":90},
              {"id":"D3","name":"Idli Sambar (Large)","rating":4,"price":120}]
        result=rank_dishes(rows,"Breakfast")
        self.assertEqual(result[0]["dish"]["id"],"D2")
        self.assertEqual(len(result),2)
        self.assertEqual(result[0]["reason"],"Breakfast pick")
        self.assertEqual(rank_dishes(rows,"Breakfast",{"condition":"Cool"})[0]["dish"]["id"],"D1")

    def test_weather_failure_is_none(self):
        import httpx
        with patch("app.services.context_suggestions.httpx.Client",side_effect=httpx.ConnectError("offline")):
            self.assertIsNone(fetch_weather("Delhi"))

if __name__=="__main__":
    unittest.main()
