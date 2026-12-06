# -*- coding: utf-8 -*-
"""Run:  PYTHONPATH=app/src/main/python python3 -I -m unittest discover -s tests -v"""
import json
import sys
import unittest

import brain
import weather
from jerry_text import translit, score

CONTACTS = [
    {"name": "John Mathew", "phone": "9847012345", "email": "john.m@gmail.com"},
    {"name": "Anu Raj", "phone": "9446098765", "email": ""},
    {"name": "Anil Kumar", "phone": "9946011111", "email": ""},
    {"name": "Amma", "phone": "9400000001", "email": ""},
]
APPS = [{"label": "YouTube", "pkg": "com.google.android.youtube"},
        {"label": "WhatsApp", "pkg": "com.whatsapp"},
        {"label": "Chrome", "pkg": "com.android.chrome"},
        {"label": "Settings", "pkg": "com.android.settings"}]


def H(text):
    return json.loads(brain.handle(text))


class BrainTests(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain.configure(json.dumps({"confirm_screen": True}))
        brain.set_context(json.dumps(CONTACTS), json.dumps(APPS))

    # ---- email
    def test_email_address_parsing(self):
        f = brain.spoken_to_email
        self.assertEqual(f("john dot doe at gmail dot com"), "john.doe@gmail.com")
        self.assertEqual(f("john doe 123 at the rate gmail dot com"), "johndoe123@gmail.com")
        self.assertEqual(f("j o h n one two three gmail dot com"), "john123@gmail.com")
        self.assertEqual(f("sai dot jyothish at gmail dot com"), "sai.jyothish@gmail.com")
        self.assertEqual(f("ജോൺ അറ്റ് ജിമെയിൽ ഡോട്ട് കോം".replace("ജോൺ", "john")), "john@gmail.com")
        self.assertIsNone(f("hello there"))

    def test_email_full_flow_multi_turn(self):
        r = H("send an email")
        self.assertEqual(r["type"], "say")
        r = H("raju dot k at gmail dot com")
        self.assertIn("subject", r["say"].lower())
        r = H("meeting tomorrow")
        r = H("I will be late by ten minutes")
        self.assertEqual(r["type"], "confirm")
        self.assertEqual(r["action"]["to"], "raju.k@gmail.com")
        self.assertEqual(r["action"]["subject"], "meeting tomorrow")
        r = H("yes")
        self.assertEqual(r["type"], "execute")
        self.assertEqual(r["action"]["kind"], "email")

    def test_email_one_shot_and_decline(self):
        r = H("send email to raju at gmail dot com subject hello saying see you soon")
        self.assertEqual(r["type"], "confirm", r)
        self.assertEqual(r["action"]["to"], "raju@gmail.com")
        self.assertEqual(r["action"]["subject"], "hello")
        self.assertIn("See you soon.", r["action"]["body"])
        r = H("no")
        self.assertEqual(r["type"], "say")
        r = H("yes")  # nothing pending now
        self.assertNotEqual(r["type"], "execute")

    def test_email_to_contact_with_email(self):
        r = H("send email to john")
        self.assertEqual(r["type"], "say")
        self.assertIn("subject", r["say"].lower())

    # ---- messaging
    def test_whatsapp_one_shot(self):
        r = H("send whatsapp message to john saying I am on my way")
        self.assertEqual(r["type"], "confirm", r)
        self.assertEqual(r["action"]["kind"], "whatsapp")
        self.assertEqual(r["action"]["phone"], "9847012345")
        self.assertEqual(r["action"]["text"], "I am on my way")
        self.assertEqual(H("yes")["type"], "execute")

    def test_whatsapp_multi_turn(self):
        r = H("whatsapp")
        self.assertIn("who", r["say"].lower())
        r = H("amma")
        self.assertIn("say", r["say"].lower())
        r = H("Dinner is ready")
        self.assertEqual(r["type"], "confirm")
        self.assertEqual(r["action"]["name"], "Amma")

    def test_telegram(self):
        r = H("send telegram to anu saying hi")
        self.assertEqual(r["type"], "confirm", r)
        self.assertEqual(r["action"]["kind"], "telegram")

    def test_ambiguous_contact_asks(self):
        brain.set_context(json.dumps(CONTACTS + [{"name": "Anu Thomas", "phone": "9000000002", "email": ""}]),
                          json.dumps(APPS))
        r = H("call anu")
        self.assertEqual(r["type"], "say", r)
        self.assertIn("anu", r["say"].lower())
        r = H("anu thomas")
        self.assertEqual(r["type"], "confirm", r)
        self.assertEqual(r["action"]["phone"], "9000000002")

    def test_malayalam_whatsapp(self):
        r = H("അമ്മയ്ക്ക് വാട്സാപ്പ് അയക്കൂ")
        self.assertEqual(r["type"], "say", r)
        self.assertEqual(r["lang"], "ml")
        r = H("ഞാൻ വൈകും")
        self.assertEqual(r["type"], "confirm", r)
        self.assertEqual(r["action"]["name"], "Amma")
        self.assertEqual(r["lang"], "ml")
        self.assertEqual(H("ശരി")["type"], "execute")

    # ---- calls
    def test_call(self):
        r = H("call john")
        self.assertEqual(r["type"], "confirm")
        self.assertEqual(r["action"]["phone"], "9847012345")
        r = H("yeah")
        self.assertEqual(r["type"], "execute")

    def test_call_malayalam(self):
        r = H("ജോണിനെ വിളിക്കൂ")
        self.assertEqual(r["type"], "confirm", r)
        self.assertEqual(r["action"]["name"], "John Mathew")
        self.assertEqual(H("വേണ്ട")["type"], "say")

    def test_call_number(self):
        r = H("call 9 8 4 7 0 1 2 3 4 5")
        self.assertEqual(r["type"], "confirm", r)
        self.assertEqual(r["action"]["phone"], "9847012345")

    def test_unknown_contact(self):
        r = H("call zebra")
        self.assertIn("couldn't find", r["say"])

    # ---- control words
    def test_end(self):
        self.assertEqual(H("stop listening")["type"], "end")
        self.assertEqual(H("ബൈ")["type"], "end")

    def test_confirm_requires_yes_or_no(self):
        H("call john")
        r = H("banana")
        self.assertEqual(r["type"], "say")
        self.assertIn("yes", r["say"].lower())
        self.assertEqual(H("yes")["type"], "execute")

    def test_scroll_and_nav(self):
        r = H("scroll down")
        self.assertEqual((r["type"], r["action"]["dir"]), ("execute", "down"))
        r = H("താഴേക്ക് സ്ക്രോൾ ചെയ്യൂ")
        self.assertEqual(r["action"]["dir"], "down")
        self.assertEqual(H("go back")["action"]["kind"], "back")
        self.assertEqual(H("next video")["action"]["dir"], "down")

    def test_open_app(self):
        r = H("open youtube")
        self.assertEqual(r["type"], "execute")
        self.assertEqual(r["action"]["package"], "com.google.android.youtube")
        r = H("യൂട്യൂബ് തുറക്കൂ")
        self.assertEqual(r["type"], "execute", r)
        self.assertEqual(r["action"]["package"], "com.google.android.youtube")

    def test_weather_time_hello(self):
        self.assertEqual(H("what's the weather")["type"], "weather")
        self.assertEqual(H("കാലാവസ്ഥ എങ്ങനെ")["type"], "weather")
        self.assertIn("It's", H("what time is it")["say"])
        self.assertEqual(H("hey jerry hello")["type"], "say")

    # ---- screen
    NODES = [
        {"i": 0, "t": "Cats compilation", "d": "", "c": False},
        {"i": 1, "t": "", "d": "like this video along with 12K other people", "c": True},
        {"i": 2, "t": "", "d": "Dislike this video", "c": True},
        {"i": 3, "t": "Subscribe", "d": "", "c": True},
        {"i": 4, "t": "Share", "d": "", "c": True},
        {"i": 5, "t": "Subscribed", "d": "", "c": True},
        {"i": 6, "t": "Search", "d": "", "c": True},
    ]

    def screen(self, utter):
        r = H(utter)
        self.assertEqual(r["type"], "screen", r)
        return json.loads(brain.handle_screen(r["op"], r["target"], json.dumps(self.NODES), "YouTube"))

    def test_like_picks_like_not_dislike(self):
        r = self.screen("like this video")
        self.assertEqual(r["type"], "confirm", r)
        self.assertTrue(r["action"]["label"].startswith("like this video"))
        self.assertEqual(H("yes")["type"], "execute")

    def test_subscribe_not_subscribed(self):
        r = self.screen("subscribe")
        self.assertEqual(r["action"]["label"], "Subscribe")

    def test_malayalam_screen_ops(self):
        r = self.screen("ലൈക്ക് ചെയ്യൂ")
        self.assertEqual(r["type"], "confirm", r)
        r = brain.reset_all() and None
        brain.reset_all()
        r = self.screen("സബ്സ്ക്രൈബ് ചെയ്യൂ")
        self.assertEqual(r["action"]["label"], "Subscribe")

    def test_click_target(self):
        r = self.screen("click on search")
        self.assertEqual(r["action"]["label"], "Search")

    def test_click_missing(self):
        r = self.screen("click on checkout")
        self.assertEqual(r["action"]["kind"], "click_text")          # the screen picture is read before giving up
        self.assertIn("don't know where", r["action"]["fail_say"])

    def test_no_confirm_mode(self):
        brain.configure(json.dumps({"confirm_screen": False}))
        r = self.screen("share")
        self.assertEqual(r["type"], "execute")

    def test_read_screen(self):
        r = H("what's on the screen")
        out = json.loads(brain.handle_screen(r["op"], "", json.dumps(self.NODES), "YouTube"))
        self.assertIn("YouTube", out["say"])
        self.assertIn("Cats compilation", out["say"])


class TextTests(unittest.TestCase):
    def test_translit(self):
        self.assertEqual(translit("ജോൺ"), "jon")
        self.assertEqual(translit("അമ്മ"), "amma")
        self.assertGreater(score("ജോൺ", "John Mathew"), 0.62)
        self.assertGreater(score("അനു", "Anu Raj"), 0.62)


class WeatherTests(unittest.TestCase):
    def test_thunder(self):
        j = {"current": {"temperature_2m": 27, "weather_code": 3, "wind_speed_10m": 10, "precipitation": 0},
             "hourly": {"time": ["a", "b", "c"], "weather_code": [3, 95, 3],
                        "precipitation_probability": [10, 80, 20]}}
        r = json.loads(weather.alert(json.dumps(j), "en"))
        self.assertEqual(r["kind"], "thunder")
        self.assertIn("thunder", r["say"].lower())
        r = json.loads(weather.alert(json.dumps(j), "ml"))
        self.assertIn("ഇടിമിന്നൽ", r["say"])

    def test_calm(self):
        j = {"current": {"temperature_2m": 30, "weather_code": 1, "wind_speed_10m": 5},
             "hourly": {"weather_code": [1, 1, 2], "precipitation_probability": [0, 5, 0]}}
        self.assertEqual(json.loads(weather.alert(json.dumps(j), "en"))["kind"], "none")
        rep = json.loads(weather.report(json.dumps(j), "en"))
        self.assertIn("30", rep["say"])

    def test_rain_and_old_key(self):
        j = {"current": {"temperature": 26, "weathercode": 61},
             "hourly": {"weathercode": [61, 63, 80], "precipitation_probability": [70, 90, 60]}}
        self.assertEqual(json.loads(weather.alert(json.dumps(j), "en"))["kind"], "rain")


if __name__ == "__main__":
    unittest.main()
