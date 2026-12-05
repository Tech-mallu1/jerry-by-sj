import datetime
import json

import brain
import psc
import reminder


def H(t):
    return json.loads(brain.handle(t))


NOW = datetime.datetime(2026, 12, 4, 18, 20)


def test_reminder_clock_time():
    r = reminder.parse('remind me to "drink water" at 3:00 pm', NOW)
    assert r["text"] == "drink water" and r["abs"] and (r["h"], r["m"]) == (15, 0)
    assert r["at_ms"] > int(NOW.timestamp() * 1000)


def test_reminder_relative():
    r = reminder.parse("remind me to drink water after 5 minutes", NOW)
    assert r["text"] == "drink water" and not r["abs"] and r["rel_s"] == 300
    assert r["at_ms"] == int((NOW + datetime.timedelta(minutes=5)).timestamp() * 1000)
    assert reminder.parse("remind me in half an hour to stretch", NOW)["rel_s"] == 1800
    assert reminder.parse("remind me to call mom in 2 hours", NOW)["rel_s"] == 7200


def test_reminder_bare_hour_means_daytime():
    r = reminder.parse("remind me to pray at 3", NOW)
    assert r["h"] == 15


def test_reminder_command_routes():
    a = H("remind me to drink water after 5 minutes")["action"]
    assert a["kind"] == "reminder" and a["text"] == "drink water" and not a["abs"]
    assert "drink water" in a["ok_say"]
    assert H("cancel all reminders")["action"] == {**H("cancel all reminders")["action"], "kind": "reminder_cancel", "query": "*"}
    assert H("show my reminders")["action"]["kind"] == "reminder_list"
    assert H("remind me to drink water")["type"] == "say"          # no time: it asks when


def test_psc_commands():
    assert psc.parse("check psc notifications")["mode"] == "check"
    assert psc.parse("apply psc 175") == {"mode": "apply", "arg": "175"}
    a = H("check psc notifications")["action"]
    assert a["kind"] == "psc_run" and a["mode"] == "check"
    assert psc.parse("what is the weather") is None


def test_captcha_voice():
    assert psc.parse_code("capital Y three capital M three nine five") == "Y3M395"
    assert psc.parse_code("g e p y a f") == "GEPYAF"
    assert psc.parse_code("small t capital V h u d q") == "tVHUDQ"
    psc.need_code(True)
    r = H("capital Y three capital M three nine five")
    assert r["action"]["kind"] == "psc_code" and r["action"]["code"] == "Y3M395"
    assert not psc.waiting_code()


def N(t, b, cl="", e=False):
    return {"t": t, "d": "", "r": "", "cl": cl, "b": b, "c": True, "e": e}


def test_login_page():
    nodes = [N("Registered User Login", [240, 360, 915, 420]), N("User ID", [260, 500, 400, 540]),
             N("", [260, 550, 680, 625], "android.widget.EditText", True), N("Password", [260, 650, 420, 700]),
             N("", [260, 705, 680, 783], "android.widget.EditText", True), N("Access Code (Case sensitive)", [260, 810, 750, 850]),
             N("", [268, 985, 690, 1062], "android.widget.EditText", True), N("Log In", [262, 1086, 510, 1160])]
    s = json.loads(psc.scan(json.dumps(nodes)))
    assert s["kind"] == "login" and s["login"]["ok"]
    assert s["login"]["img"][1] < s["login"]["code"][1]
    assert s["login"]["refresh"][0] > s["login"]["img"][0]


def test_summary_and_list_and_result():
    summ = [N("Summary of Active Notifications", [70, 420, 690, 455]), N("Statewide - Direct - General", [178, 500, 340, 520]),
            N("16 Posts", [580, 500, 632, 520]), N("Statewide - Direct - SR", [178, 536, 310, 556]), N("2 Posts", [580, 536, 625, 556])]
    s = json.loads(psc.scan(json.dumps(summ)))
    assert s["kind"] == "summary" and [c["n"] for c in s["cats"]] == [16, 2]
    lst = [N("Statewide - Direct - General Notifications", [42, 440, 758, 475]),
           N("175/2026", [42, 495, 110, 515]), N("SYSTEMS MANAGER", [128, 482, 262, 500]), N("Kerala State Housing Board", [128, 506, 298, 524]),
           N("CHECK ELIGIBILITY", [650, 485, 755, 515]), N("Last Date : 16th December 2026", [166, 545, 352, 560]),
           N("177/2026", [42, 588, 110, 608]), N("MARKETING EXECUTIVE", [128, 575, 285, 593]), N("Kerala Tourism Development Corpn. Ltd.", [128, 600, 377, 616]),
           N("CHECK ELIGIBILITY", [650, 578, 755, 608]), N("Last Date : 16th December 2026", [166, 638, 352, 652])]
    s = json.loads(psc.scan(json.dumps(lst)))
    assert s["kind"] == "list" and [p["no"] for p in s["posts"]] == ["175/2026", "177/2026"]
    p0 = s["posts"][0]
    assert p0["title"] == "SYSTEMS MANAGER" and p0["dept"] == "Kerala State Housing Board" and p0["last"] == "16th December 2026"
    assert p0["b"] == [650, 485, 755, 515] and not p0["est"]
    res = [N("Statewide - Direct - General Notifications", [42, 440, 758, 475]), N("175/2026", [42, 495, 110, 515]),
           N("SYSTEMS MANAGER", [128, 482, 262, 500]), N("INELIGIBLE", [650, 492, 735, 522]), N("Why I am Ineligible?", [389, 553, 504, 568]),
           N("Last Date : 16th December 2026", [166, 553, 352, 568]), N("Back", [604, 585, 742, 615])]
    s = json.loads(psc.scan(json.dumps(res)))
    assert s["kind"] == "result" and s["result"]["status"] == "ineligible" and s["result"]["no"] == "175/2026"
    ok = [dict(n) for n in res]
    ok[3] = N("ELIGIBLE", [650, 492, 735, 522])
    ok.append(N("Apply Now", [500, 540, 600, 570]))
    s = json.loads(psc.scan(json.dumps(ok)))
    assert s["result"]["status"] == "eligible" and s["result"]["apply_b"] == [500, 540, 600, 570]


def test_finish_summary_and_new_only():
    psc.reset_for_tests()
    res = [{"no": "180/2026", "title": "PALMGUR INSTRUCTOR", "dept": "Khadi Board", "last": "16th December 2026", "status": "eligible"},
           {"no": "175/2026", "title": "SYSTEMS MANAGER", "status": "ineligible"}]
    t = psc.finish(json.dumps(res))
    assert "Checked 2 posts" in t and "eligible for 1" in t and "180/2026" in t
    t2 = psc.finish(json.dumps(res))
    assert "0 of them new" not in t2
    assert psc.find_result("180")["status"] == "eligible"
    assert "Last check" in psc.last_summary()


# ---------------------------------------------------------------- Telegram: Truecaller lookup + movie bot
import tgbot


def test_tg_commands_route():
    tgbot.reset_for_tests()
    a = H("who is 9876543210")["action"]
    assert a["kind"] == "tg_lookup" and a["number"] == "9876543210"
    assert H("who is this number")["action"]["source"] == "clipboard"
    m = H("download movie premam")["action"]
    assert m["kind"] == "tg_movie" and m["name"] == "premam"


def test_tg_reply_and_name_saved():
    tgbot.reset_for_tests()
    nodes = [N("9876543210", [200, 1500, 600, 1540]), N("Searching...", [40, 1560, 400, 1600]),
             N("Name: Anil Kumar", [40, 1600, 500, 1640]), N("Carrier: Airtel Kerala", [40, 1640, 500, 1680]),
             N("10:42", [500, 1690, 560, 1710]), N("Message", [40, 1800, 700, 1860], "android.widget.EditText", True)]
    rep = json.loads(brain.tg_reply(json.dumps(nodes), "9876543210"))
    assert rep["state"] == "ok" and "Anil Kumar" in rep["text"] and "Message" not in rep["text"]
    say = brain.tg_finish_lookup("9876543210", rep["text"])
    assert "Anil Kumar" in say
    assert "Anil Kumar" in H("who is 9876543210")["say"]
    assert tgbot.known("98765 43210")["name"] == "Anil Kumar"
    assert brain.tg_find_number(json.dumps(nodes)) == "9876543210"


def test_tg_movie_options_and_choice():
    tgbot.reset_for_tests()
    nodes = [N("premam", [300, 900, 500, 940]), N("Choose quality", [40, 960, 400, 1000]),
             N("480p 450 MB", [40, 1010, 340, 1060]), N("720p 1.2 GB", [350, 1010, 650, 1060]), N("1080p 2.4 GB", [40, 1070, 340, 1120])]
    for n in nodes[2:]:
        n["c"] = True
    opts = json.loads(brain.tg_options(json.dumps(nodes)))
    assert [o["q"] for o in opts] == [480, 720, 1080]
    assert brain.tg_default(json.dumps(opts)) == 2
    q = brain.tg_ask(json.dumps(opts))
    assert "1080p" in q and "minute" in q
    a = H("720")["action"]
    assert a["kind"] == "tg_choice" and a["idx"] == 1
    brain.tg_ask(json.dumps(opts))
    assert H("the smallest")["action"]["idx"] == 0


def test_truecaller_real_format():
    import tgbot
    nodes = [N("+91 73563 97516", [515, 1230, 830, 1300]), N("Number: +917356397516", [50, 1520, 520, 1565]),
             N("Carrier: Airtel", [50, 1790, 345, 1835]), N("Name: Sonia Isac Painter Cochin", [50, 2010, 805, 2055]),
             N("11:36 am", [680, 2145, 805, 2175])]
    r = tgbot.reply_after(json.dumps(nodes), "7356397516")
    assert "Sonia Isac" in tgbot.finish_lookup("7356397516", r)
    nf = tgbot.finish_lookup("8317465687", r.replace("Sonia Isac Painter Cochin", "Not Found"))
    assert "no name" in nf and "Airtel" in nf
    assert "not a valid" in tgbot.finish_lookup("1", "Oops! It seems you've entered an invalid number.")


def test_no_junk_name():
    import tgbot
    assert tgbot.parse_name("Going back\nCountry: India") == ""
    assert tgbot.parse_name("Name: Sonia Isac\nCarrier: Airtel") == "Sonia Isac"


def test_options_wrapped_links():
    import tgbot
    nodes = [N("[1021.29 MB] Avengers Age of Ultron (2015)", [30, 100, 900, 140]), N("1080p AV1 Dual Audio (Eng Hin) mkv", [30, 145, 900, 185]),
             N("[1020.00 MB] Avengers Infinity War 1080p", [30, 230, 900, 270]), N("AV1 Dual Audio (Eng Hin) mkv", [30, 275, 900, 315]),
             N("[172.07 MB] Avengers Assemble S01E01 mkv", [30, 400, 900, 440]), N("Pages", [30, 500, 200, 540])]
    o = tgbot.parse_options(json.dumps(nodes))
    assert len(o) == 2 and o[0]["q"] == 1080 and round(o[0]["mb"]) == 1021 and o[0]["b"][1] == 100


def test_photos_and_nav():
    import phototools as p
    assert p.parse_photo("share photo 2 to telegram") == {"kind": "photo_share", "n": 2, "app": "telegram"}
    assert p.parse_photo("open photo three")["n"] == 3
    assert p.parse_nav("navigate to Lulu Mall")["dest"] == "Lulu Mall"
    assert p.parse_nav("walk to the temple")["mode"] == "w"
    assert p.parse_nav("go to youtube") is None
    r = H("open photo 3"); assert r["action"]["kind"] == "photo_open"
    r = H("navigate to Infopark"); assert r["action"]["kind"] == "navigate" and r["action"]["dest"] == "Infopark"


def test_tv():
    import tvremote as v
    assert v.parse("turn on tv")["key"] == "power"
    r = v.parse("tv volume up"); assert r["key"] == "vol_up" and r["n"] == 3
    assert v.parse("increase tv volume by ten")["n"] == 10
    assert v.parse("open youtube on tv")["app"] == "YouTube"
    assert v.parse("open youtube") is None
    assert H("turn off the tv")["action"]["kind"] == "tv"


def test_calc():
    import calc
    assert calc.say("1+3") == "1 plus 3 is 4."
    assert "360" in calc.say("what is 15 percent of 2400")
    assert "12,500" in calc.say("1.5 lakh divided by 12")
    assert calc.say("open youtube") is None and calc.say("remind me to drink water after 5 minutes") is None
    assert "4" in H("what is 1+3")["say"]


def test_tv_cast():
    import tvremote as v
    assert v.parse_cast("play khali bali on tv") == {"kind": "tv_cast", "q": "khali bali"}
    assert v.parse_cast("play the song kesariya on the tv")["q"] == "kesariya"
    assert v.parse_cast("cast kantara trailer to tv")["q"] == "kantara trailer"
    assert v.parse_cast("pause the tv") is None and v.parse_cast("open youtube on tv") is None
    assert H("play khali bali on tv")["action"]["kind"] == "tv_cast"
    assert H("tv volume up")["action"]["kind"] == "tv"
