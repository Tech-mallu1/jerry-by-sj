import json
import time

import brain
import echo
import gemini
import phones
import shopapp


def test_gemini_explicit():
    assert gemini.explicit("ask gemini what is a firewall") == "what is a firewall"
    assert gemini.explicit("Hey Jerry, ask Gemini about python lists") == "python lists"
    assert gemini.explicit("gemini, explain sql injection") == "explain sql injection"
    assert gemini.explicit("call amma") == ""


def test_gemini_private_and_worth():
    assert gemini.is_private("my otp is 123456")
    assert gemini.is_private("card number 4111 1111 1111 1111")
    assert not gemini.is_private("what is a firewall")
    assert gemini.worth_asking("what is the difference between tcp and udp")
    assert not gemini.worth_asking("hmm ok")


def test_gemini_request_and_response():
    gemini.reset()
    r = json.loads(gemini.request_json("what is xss", "gemini-2.5-flash"))
    assert r["url"].endswith("gemini-2.5-flash:generateContent")
    assert r["body"]["generationConfig"]["thinkingConfig"]["thinkingBudget"] == 0
    assert "x-goog" not in json.dumps(r)                       # the key is added by the app, never here
    old = json.loads(gemini.request_json("x", "gemini-2.0-flash"))
    assert "thinkingConfig" not in old["body"]["generationConfig"]
    ans = {"candidates": [{"content": {"parts": [{"text": "**XSS** is script injection.\n- It runs in the browser\n```js\nalert(1)\n```"}]}}]}
    say = gemini.parse_response(json.dumps(ans), "what is xss")
    assert "*" not in say and "```" not in say and "XSS is script injection" in say
    nxt = json.loads(gemini.request_json("and how to prevent it"))
    assert len(nxt["body"]["contents"]) == 3                   # earlier turn is remembered


def test_gemini_errors_in_words():
    assert "limit" in gemini.http_error_text(429, json.dumps({"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}}))
    assert "key" in gemini.http_error_text(403, "{}")
    assert "model" in gemini.http_error_text(404, "not json")
    assert "wouldn't" in gemini.parse_response(json.dumps({"promptFeedback": {"blockReason": "SAFETY"}}))


def test_gemini_long_answer_cut_at_sentence():
    long = ("This is a sentence about security. " * 60)
    out = gemini.clean(long)
    assert len(out) < 800 and out.endswith("short version.")


def test_brain_routes_to_gemini():
    brain.reset_all()
    brain.configure(json.dumps({"ai": True}))
    r = json.loads(brain.handle("ask gemini what is a firewall"))
    assert r["action"]["kind"] == "ask_ai" and r["action"]["question"] == "what is a firewall"
    r = json.loads(brain.handle("my otp is 482913 tell me what to do"))
    assert r.get("type") == "say" and "private" in r["say"].lower()


def test_brain_no_key_no_gemini():
    brain.reset_all()
    brain.configure(json.dumps({"ai": False}))
    r = json.loads(brain.handle("ask gemini what is a firewall"))
    assert "isn't set up" in r["say"]


def test_echo_strip():
    echo.reset()
    now = time.time()
    echo.said("I found four options, black and blue, in two storage sizes. Which one do you want?", now)
    assert echo.strip_echo("black and blue in two storage sizes", now + 1) == ""          # all Jerry's own words
    mixed = echo.strip_echo("black and blue in two storage sizes 256", now + 1)
    assert mixed == "256"                                                                  # echo removed, your answer kept
    assert echo.strip_echo("256", now + 1) == "256"
    assert echo.strip_echo("black blue", now + 1) == "black blue"                          # two words can be an answer
    assert echo.strip_echo("call amma", now + 1) == "call amma"
    assert echo.strip_echo("black and blue in two storage sizes", now + 60) == "black and blue in two storage sizes"   # old speech is not echo


def test_phone_text_fallback_answer():
    page = ("realme 14 Pro 5G Full Specifications - Beebom\nDisplay\nScreen Size\n6.77 inches\nDisplay Type\nOLED, 120 Hz\n"
            "Chipset\nMediaTek Dimensity 7300 Energy\nBattery Capacity\n6000 mAh\nCharging\n45W\nWeight\n179 g\n")
    a = phones.answer_text(page, "battery", "realme 14 pro")
    assert "6000 mAh" in a and "45W" in a and a.startswith("realme 14 Pro 5G")
    assert phones.answer_text("nothing useful\nhere", "", "x").startswith("I couldn't read")
    assert "Chipset" in phones.answer_text(page, "", "realme 14 pro")


def test_price_commands():
    a = shopapp.parse("price of realme 14 pro on amazon", "")["action"]
    assert a["mode"] == "price" and a["query"] == "realme 14 pro" and a["site"] == "amazon"
    assert shopapp.parse("how much is realme 14 pro in flipkart", "")["action"]["mode"] == "price"
    assert shopapp.parse("price of realme 14 pro on amazon and flipkart", "") is None      # several shops: web compare
    assert shopapp.parse("price of realme 14 pro", "") is None
    assert shopapp.dump_parse("jerry dump screen") and not shopapp.dump_parse("open screen")


def test_search_box_by_shape():
    nodes = [{"t": "Flipkart", "b": [45, 122, 265, 262], "c": True},
             {"t": "mobiles", "b": [45, 410, 915, 537], "c": True},
             {"t": "", "b": [0, 0, 1080, 2400]}]
    assert json.loads(shopapp.search_bounds(json.dumps(nodes))) == [45, 410, 915, 537]
    assert shopapp.search_bounds(json.dumps([{"t": "x", "b": [0, 0, 1080, 2400]}])) == ""


def test_price_from_results():
    res = [{"t": "Sponsored", "b": [10, 300, 300, 340]},
           {"t": "realme 14 Pro 5G (Suede Grey, 128 GB)", "b": [300, 500, 1000, 600]},
           {"t": "₹2,100 EMI", "b": [300, 610, 700, 650]},
           {"t": "₹24,999", "b": [300, 660, 600, 720]},
           {"t": "₹29,999", "b": [600, 660, 900, 720]}]
    say = shopapp.price_say(json.dumps(res), "realme 14 pro", "Flipkart")
    assert "24,999 rupees" in say and say.startswith("On Flipkart")
    assert shopapp.price_say(json.dumps(res[:2]), "realme 14 pro", "Flipkart") == ""
