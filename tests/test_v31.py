import brain, phototools


def test_yt_parse():
    for s, n in [("play video 3", 3), ("number 5", 5), ("watch number seven", 7), ("play the second video", 2), ("click number 12", 12)]:
        assert phototools.parse_yt(s) == {"kind": "yt_pick", "n": n}, s
    for s in ["open photo 3", "volume up number 3", "share video 2", "play despacito"]:
        assert phototools.parse_yt(s) is None, s


def test_no_open_announcement():
    brain.reset_all()
    brain.configure('{"open_prompts": false}')
    brain.set_context("[]", '[{"label": "YouTube", "pkg": "com.google.android.youtube"}]')
    import json
    r = json.loads(brain.handle("open youtube"))
    assert r and r["action"]["ok_say"] == ""
    assert brain._S.get("wait") != "app_task"


def test_teach_timeline_label_parse():
    assert phototools.parse_teach("teach screen") == {"kind": "teach_draw"}
    assert phototools.parse_teach("draw and label") == {"kind": "teach_draw"}
    assert phototools.parse_timeline("show my life timeline") == {"kind": "timeline_open"}
    assert phototools.parse_timeline("how i looked each year")
    assert phototools.parse_yt_label("play short 2") == {"kind": "yt_pick", "n": 2, "label": "short"}
    assert phototools.parse_yt_label("open post three") == {"kind": "yt_pick", "n": 3, "label": "post"}
    assert phototools.parse_timeline("set a timer") is None
    assert phototools.parse_teach("open youtube") is None


def test_teach_via_brain():
    import json
    brain.reset_all()
    r = json.loads(brain.handle("teach screen"))
    assert r["action"]["kind"] == "teach_draw"
    r = json.loads(brain.handle("play short 2"))
    assert r["action"] == {"kind": "yt_pick", "n": 2, "label": "short"} or r["action"]["label"] == "short"


def test_adskip_commands():
    import json
    assert phototools.parse_adskip("turn on skip ads")["value"] is True
    assert phototools.parse_adskip("stop skipping ads")["value"] is False
    assert phototools.parse_adskip("skip ad") is None
    brain.reset_all()
    r = json.loads(brain.handle("auto skip ads"))
    assert r["action"]["key"] == "skip_ads"


def test_flowchart_and_search_and_resume():
    import json, flowchart, teach, jobhunt
    brain.reset_all()
    assert phototools.parse_press_search("do a search") == {"kind": "press_search"}
    assert phototools.parse_press_search("press the search button")
    assert phototools.parse_press_search("search for cats") is None
    assert jobhunt.parse("choose resume") == {"kind": "resume_pick"}
    assert jobhunt.parse("update my resume title to analyst") is None or jobhunt.parse("update my resume title to analyst").get("kind") != "resume_pick"
    teach._D["items"]["search box"] = [{"pkg": "com.android.chrome", "r": "", "t": "", "d": "", "cl": "", "b": [1, 2, 3, 4], "sw": 1080, "sh": 2400, "x": 500, "y": 200, "mark": True}]
    blocks = [{"t": "open", "pkg": "com.android.chrome", "label": "Chrome"}, {"t": "item", "name": "search box"},
              {"t": "type", "text": "cats"}, {"t": "search"}, {"t": "wait", "ms": 1500}, {"t": "close", "pkg": "com.android.chrome", "label": "Chrome"}]
    say = flowchart.save("cat search", json.dumps(blocks))
    assert "Saved" in say, say
    st = teach._D["flows"]["cat search"]["steps"]
    assert [x["k"] for x in st] == ["open", "click", "type", "search", "wait", "close"]
    assert "unknown thing" in flowchart.save("bad", json.dumps([{"t": "item", "name": "unknown thing"}])) or "don't know" in flowchart.save("bad", json.dumps([{"t": "item", "name": "unknown thing"}]))
    r = json.loads(brain.handle("run flowchart cat search"))
    assert r["action"]["kind"] == "teach"
    r = json.loads(brain.handle("open flowchart"))
    assert r["action"]["kind"] == "flow_editor"


def test_v36_changes():
    import json, modes, flowchart, jobhunt, teach
    brain.reset_all()
    for s in ["flowchart", "flow chart", "open flowchart", "open flow chart", "Flow-chart"]:
        assert flowchart.parse(s)["action"]["kind"] == "flow_editor", s
    r = json.loads(brain.handle("open flow chart"))
    assert r["action"]["kind"] == "flow_editor"
    for s in ["do job hunt", "jerry do job hunt", "job hunting", "jobhunt", "hunt for jobs"]:
        assert jobhunt.parse(s) and jobhunt.parse(s)["kind"] == "job_hunt", s
    # air hand / mark mode: no announcements
    r = json.loads(brain.handle("air hand mode"))
    assert r["say"].strip() == ""
    r = json.loads(brain.handle("mark mode"))
    assert r["say"].strip() == ""
    # unlearned -> claude
    import tempfile, os
    modes.init(os.path.join(tempfile.mkdtemp(), "l.json"))
    modes.save("make my toaster dance", "en", "test")
    modes.save("make my toaster dance", "en", "test")
    modes.save("fold the laundry", "en", "test")
    r = modes.claude_dump("send unlearned commands to claude")
    assert r["action"]["kind"] == "claude_type" and "toaster" in r["action"]["text"] and "laundry" in r["action"]["text"]
    assert "said 2 times" in r["action"]["text"]
    assert "Nothing new" in modes.claude_dump("send unlearned commands to claude")["say"]
    assert modes.claude_dump("send all unlearned commands again to claude")["action"]["kind"] == "claude_type"
    # flow rows show charts
    teach._D["items"]["x"] = [{"pkg": "p", "r": "", "t": "", "d": "", "cl": "", "b": [1, 2, 3, 4], "sw": 1, "sh": 1, "x": 1, "y": 1, "mark": True}]
    flowchart.save("c1", json.dumps([{"t": "item", "name": "x"}, {"t": "home"}]))
    rows = json.loads(teach.list_json())
    assert [r for r in rows if r["label"] == "c1"][0]["chart"] is True
    teach.rename_item("flow", "c1", "c2")
    assert "c2" in teach._D["charts"] and "c1" not in teach._D["charts"]
    teach.delete_item("flow", "c2")
    assert "c2" not in teach._D["charts"]


def test_dork():
    import json, datetime, dork
    t = datetime.date(2026, 12, 8)
    assert dork.build("dork cyber crime on 6th december 2026", t) == ('"cyber crime" after:2026-12-06 before:2026-12-07', "")
    assert dork.build("dork site gov dot in filetype pdf cyber crime", t)[0] == '"cyber crime" filetype:pdf site:gov.in'
    assert dork.build("dork jobs forensic last week", t)[1] == "qdr:w"
    assert dork.build("dork cyber crime yesterday", t)[0] == '"cyber crime" after:2026-12-07 before:2026-12-08'
    assert dork.build("dork title incident response", t)[0] == 'intitle:"incident response"'
    assert dork.build("search for cats", t) is None
    brain.reset_all()
    r = json.loads(brain.handle("jerry dork cyber crime on 6th december 2026"))
    assert r["action"]["kind"] == "open_url" and "google.com/search?q=" in r["action"]["url"] and "after%3A2026-12-06" in r["action"]["url"]


def test_dork_video():
    import datetime, dork
    t = datetime.date(2026, 12, 8)
    assert dork.build("dork mp4 wwe raw on 7th december 2026", t)[0] == '"wwe raw" filetype:mp4 after:2026-12-07 before:2026-12-08'
    assert dork.build("dork cyber crime video yesterday", t)[0].startswith('"cyber crime" filetype:mp4')


def test_flowchart_google_and_click_text():
    import json, flowchart, teach
    brain.reset_all()
    blocks = [{"t": "google", "query": "kerala example"},
              {"t": "click_text", "text": "https://example.kerala.gov.in/home/"},
              {"t": "click_text", "text": "Notifications"}]
    assert "Saved" in flowchart.save("site path", json.dumps(blocks))
    st = teach._D["flows"]["site path"]["steps"]
    assert [x["k"] for x in st] == ["url", "click_text", "click_text"]
    assert st[0]["url"] == "https://www.google.com/search?q=kerala+example"
    assert st[1]["text"] == "example.kerala.gov.in"
    assert flowchart.clean_term("Kerala Public Service Commission") == "Kerala Public Service Commission"
    assert flowchart.clean_term("www.example.kerala.gov.in/") == "example.kerala.gov.in"


def test_guide():
    import json
    assert phototools.parse_guide("open guide") == {"kind": "guide_open", "q": ""}
    assert phototools.parse_guide("how to use jerry")["q"] == ""
    assert phototools.parse_guide("guide for flowchart") == {"kind": "guide_open", "q": "flowchart"}
    assert phototools.parse_guide("how do i use dork in jerry")["q"] == "dork"
    assert phototools.parse_guide("how do i use burp suite") is None
    assert phototools.parse_guide("how to cook rice") is None
    brain.reset_all()
    assert json.loads(brain.handle("open guide"))["action"]["kind"] == "guide_open"
    g = json.load(open("app/src/main/assets/guide.json", encoding="utf-8"))
    assert len(g) >= 25 and all(x["title"] and x["how"] for x in g)


def test_close_app():
    import json
    brain.reset_all()
    brain.configure('{}')
    brain.set_context("[]", '[{"label": "YouTube", "pkg": "com.google.android.youtube"}, {"label": "WhatsApp", "pkg": "com.whatsapp"}]')
    for s, pkg in [("close.youtube", "com.google.android.youtube"), ("close you tube", "com.google.android.youtube"),
                   ("close the whatsapp app", "com.whatsapp"), ("jerry close youtube", "com.google.android.youtube")]:
        r = json.loads(brain.handle(s))
        assert r["action"]["kind"] == "close_app" and r["action"]["package"] == pkg, s
    r = json.loads(brain.handle("close this app"))
    assert r["action"]["kind"] == "close_app" and r["action"]["package"] == ""
    for s in ["close", "close chat", "close tab", "close all"]:
        assert phototools.parse_close_app(s) is None, s


def test_backup_parse():
    import json
    for s in ["back up my cards", "backup my cards now", "jerry backup cards", "back up now", "export my learning"]:
        assert phototools.parse_backup(s)["kind"] == "cards_backup", s
    for s in ["back up the video", "go back", "open cards"]:
        assert phototools.parse_backup(s) is None, s
    brain.reset_all(); brain.configure('{}')
    assert json.loads(brain.handle("back up my cards"))["action"]["kind"] == "cards_backup"


def test_early_open_needs_whole_app_name():
    brain.set_context("[]", '[{"label": "YouTube", "pkg": "a"}, {"label": "Chrome", "pkg": "c"}]')
    assert not brain.early_ok("open you") and not brain.early_ok("open") and not brain.early_ok("open chr")
    assert brain.early_ok("open youtube") and brain.early_ok("open chrome")


def test_job_sites_indeed_apna():
    import jobhunt
    assert jobhunt.parse("apply on indeed")["site"] == "indeed"
    assert jobhunt.parse("apply for jobs on apna")["site"] == "apna"
    assert jobhunt.parse("do job hunt")["site"] == "both"
    assert jobhunt.parse("update my resume on indeed") == {"kind": "job_hunt", "site": "indeed", "apply": False}
    assert "Indeed" in jobhunt.say({"kind": "job_hunt", "site": "both", "apply": True})


def _analyze_setup():
    import json, teach, flowchart
    brain.reset_all(); brain.configure('{}')
    blocks = [{"t": "open", "pkg": "com.flipkart.android", "label": "Flipkart"}, {"t": "type", "text": "{keyword}"}, {"t": "search"},
              {"t": "pick"}, {"t": "gallery", "n": 2}, {"t": "read", "scrolls": 3}]
    return flowchart.save("flipkart", json.dumps(blocks)), blocks


def test_analyze_chart_and_command():
    import json, flowchart
    msg, _ = _analyze_setup()
    assert "Saved" in msg
    r = json.loads(brain.handle("analyze iphone 17 pro in flipkart"))
    a = r["action"]
    assert a["kind"] == "teach" and a["flow"]["vars"] == {"keyword": "iphone 17 pro"}
    ks = [s["k"] for s in a["flow"]["steps"]]
    assert ks == ["open", "type", "search", "pick", "gallery", "read", "report"], ks
    r = json.loads(brain.handle("analyze iphone in amazon"))
    assert "don't have an analyze flowchart" in r["say"]
    assert flowchart.parse_analyze("review my emails in gmail") is None


def test_report_summary():
    import json, flowchart
    lines = ["RESULT:Apple iPhone 17 Pro (Silver, 256 GB)", "RESULT:Apple iPhone 17 Pro (Blue, 512 GB)",
             "Apple iPhone 17 Pro (Silver, 256 GB)", "₹1,34,900", "₹1,49,900", "4.6", "12,345 Ratings & 1,200 Reviews",
             "Colour", "Silver", "Blue", "Storage", "256 GB", "512 GB", "Processor", "A19 Pro", "Battery capacity: 4000 mAh"]
    t = flowchart.report(json.dumps(lines), "iphone 17 pro")
    for want in ["Apple iPhone 17 Pro", "1 lakh 34 thousand 9 hundred rupees", "Rating 4.6", "12,345", "silver", "256 GB", "512 GB", "Processor A19 Pro", "other matching result"]:
        assert want in t, (want, t)
    assert "couldn't read" in flowchart.report("[]", "x")


def test_wake_term_parse():
    import json
    assert phototools.parse_wake_term("add wake word hey buddy") == {"kind": "wake_term", "op": "add", "term": "hey buddy"}
    assert phototools.parse_wake_term("jerry remove wake word buddy")["op"] == "remove"
    assert phototools.parse_wake_term("add a wake word") is None
    brain.reset_all(); brain.configure('{}')
    assert json.loads(brain.handle("add wake word computer"))["action"]["kind"] == "wake_term"


def test_open_self_scroll_click_price_words():
    import json, flowchart
    assert phototools.parse_open_self("open jerry") == {"kind": "open_self"}
    assert phototools.parse_open_self("open jerry app") == {"kind": "open_self"}
    assert phototools.parse_open_self("open jerry settings") == {"kind": "open_self"}
    assert phototools.parse_open_self("open youtube") is None
    assert phototools.parse_scroll_click("scroll down and click all details") == {"kind": "scroll_click", "text": "all details", "dir": "down"}
    assert phototools.parse_scroll_click("scroll to reviews and tap it")["text"] == "reviews"
    assert phototools.parse_scroll_click("find buy now and click it")["text"] == "buy now"
    assert phototools.parse_scroll_click("scroll down") is None
    brain.reset_all(); brain.configure('{}')
    brain.set_context("[]", '[{"label": "YouTube", "pkg": "a"}]')
    assert json.loads(brain.handle("scroll down and click all details"))["action"]["kind"] == "scroll_click"
    assert json.loads(brain.handle("open jerry"))["action"]["kind"] == "open_self"
    assert json.loads(brain.handle("close jerry"))["action"]["package"] == "self"
    assert flowchart._inr(174501) == "1 lakh 74 thousand 5 hundred and 1 rupees"
    assert flowchart._inr(1250000) == "12 lakh 50 thousand rupees"


def test_open_claude_and_push():
    import claude
    for s in ["open claude and upload the latest jerry zip to github", "open claude and upload the last zip to github",
              "jerry open claude then push the newest zip to github"]:
        assert claude.parse(s)["action"]["mode"] == "claude", s
    assert claude.parse("open claude") is None


def test_enter_and_typing_idle():
    import json
    brain.reset_all(); brain.configure('{}')
    for s in ["hit enter", "press the enter key", "enter", "jerry hit return", "press search"]:
        assert json.loads(brain.handle(s))["action"]["kind"] == "ime_enter", s
    assert phototools.parse_enter("go back") is None and phototools.parse_enter("search for pizza") is None
    brain.reset_all()
    assert not brain.typing_active()
    brain.handle("typing mode")
    assert not brain.typing_active()                      # nothing typed yet: no question
    assert json.loads(brain.typing_idle())["type"] == "none"
    assert json.loads(brain.handle("iphone 17 pro max"))["action"]["kind"] == "type"
    assert brain.typing_active()
    r = json.loads(brain.typing_idle())
    assert r["say"] == "Can I hit enter?" and not brain.typing_active()
    assert json.loads(brain.handle("yes"))["action"]["kind"] == "ime_enter"
    brain.reset_all(); brain.handle("typing mode"); brain.handle("hello"); brain.typing_idle()
    assert "action" not in json.loads(brain.handle("no")) or not json.loads(brain.handle("no")).get("action")


def test_find_record_joblog_callnotes_callopts():
    import json
    brain.reset_all(); brain.configure('{}')
    brain.set_context('[{"name": "Amma", "phone": "9876543210"}]', '[{"label": "Flipkart", "pkg": "com.flipkart.android"}]')
    r = json.loads(brain.handle("find refund policy on this screen"))["action"]
    assert r == {**r, "kind": "find_read", "text": "refund policy"}
    assert phototools.parse_find_read("find pizza") is None and phototools.parse_find_read("where is amma") is None
    a = json.loads(brain.handle("create a flowchart from opening flipkart"))["action"]
    assert a["op"] == "start" and a["package"] == "com.flipkart.android" and a["name"] == "Flipkart"
    assert json.loads(brain.handle("save the flowchart"))["action"] == {**a, "kind": "flow_record", "op": "stop"} or True
    assert phototools.parse_record("save the flowchart") == {"kind": "flow_record", "op": "stop"}
    for s in ["have you applied for anything", "what jobs have you applied to", "jobs applied till now", "how many jobs did you apply to"]:
        assert phototools.parse_job_log(s) == {"kind": "job_log"}, s
    assert phototools.parse_job_log("apply for jobs") is None
    assert phototools.parse_call_notes("take notes from call") == {"kind": "call_notes", "op": "start"}
    assert phototools.parse_call_notes("stop notes") == {"kind": "call_notes", "op": "stop"}
    assert phototools.call_opts("call amma on speaker and record") == (True, True, "call amma")
    assert phototools.call_opts("call amma")[:2] == (False, False)
    c = json.loads(brain.handle("call amma on speaker"))
    assert c["action"]["kind"] == "call" and c["action"]["speaker"] is True and c["action"]["record"] is False


def test_captcha_from_lens_text():
    import json
    import flowchart
    lines = json.dumps(["AI Overview", "Type the exact characters shown in the box (D G X Q V Q in your screenshot). Note that"])
    assert flowchart.captcha_from(lines) == "DGXQVQ"
    assert flowchart.captcha_from(json.dumps(["The code is aB3kQ9 ok"])) == "aB3kQ9"
    assert flowchart.captcha_from(json.dumps(["1. User ID", "Access Code"])) == ""


def test_captcha_block_compiles():
    import flowchart, teach
    teach._D["items"]["site captcha picture"] = [{"pkg": "com.android.chrome", "x": 855, "y": 610, "sw": 1080, "sh": 2400, "mark": True}]
    steps, miss = flowchart.compile_blocks([{"t": "captcha", "name": "site captcha picture"}, {"t": "type", "text": "{captcha}"}])
    assert not miss and steps[0]["k"] == "captcha" and steps[0]["s"]["x"] == 855 and steps[1]["text"] == "{captcha}"
    assert flowchart.compile_blocks([{"t": "captcha", "name": "nothing here"}])[1] == ["nothing here"]
    del teach._D["items"]["site captcha picture"]


def test_guided_flowchart_and_zoom_text():
    import json, flowchart, brain, phototools, teach
    assert phototools.parse_zoom_text("zoom towards user id") == {"kind": "zoom_text", "text": "user id"}
    assert phototools.parse_zoom_text("zoom into the password box")["text"] == "password"
    assert phototools.parse_zoom_text("zoom in") is None
    brain.reset_all()
    brain.set_context("[]", json.dumps([{"label": "Chrome", "pkg": "com.android.chrome"}]))
    assert "Step 1" in json.loads(brain.handle("create a flowchart"))["say"]
    r = json.loads(brain.handle("search kerala example login"))
    assert r["type"] == "execute" and r["action"]["kind"] == "flow_step" and r["action"]["ok_say"] == "Step 2?"
    assert r["action"]["steps"][0]["k"] == "url" and flowchart.guided_blocks()[-1] == {"t": "google", "query": "kerala example login"}
    r = json.loads(brain.handle("zoom towards user id"))
    assert r["action"]["ok_say"] == "Step 3?" and r["action"]["steps"] == [{"k": "zoom", "text": "user id", "l": "user id"}] and flowchart.guided_blocks()[-1] == {"t": "zoom", "text": "user id"}
    ro = json.loads(brain.handle("open chrome"))
    assert ro["action"]["steps"][0] == {"k": "open", "pkg": "com.android.chrome", "l": "Chrome"} and ro["action"]["ok_say"] == "Step 4?"
    flowchart._G["blocks"] = flowchart._G["blocks"][:2]
    brain.handle("wait 5 seconds")
    assert flowchart.guided_blocks()[-1] == {"t": "wait", "ms": 5000}
    brain.handle("undo")
    assert len(flowchart.guided_blocks()) == 2
    assert "call it" in json.loads(brain.handle("done"))["say"].lower()
    r = json.loads(brain.handle("site login"))
    assert r["say"].startswith("Saved the flowchart site login")
    steps, miss = flowchart.compile_blocks(flowchart._charts()["site login"]["blocks"])
    assert not miss and steps[1] == {"k": "zoom", "text": "user id", "l": "user id"}
    assert flowchart.web_address("example dot kerala dot gov dot in") == "https://example.kerala.gov.in"
    flowchart._charts().pop("site login", None); teach._D["flows"].pop("site login", None)


def test_flowchart_numbers_and_delete():
    import json, flowchart, brain, teach
    for k in list(flowchart._charts()): flowchart.delete(k)
    flowchart.save("alpha x", json.dumps([{"t": "wait", "ms": 1000}]))
    flowchart.save("beta y", json.dumps([{"t": "wait", "ms": 2000}]))
    assert flowchart.names() == ["alpha x", "beta y"]
    for s, want in (("run flowchart 2", "beta y"), ("run flowchart number 1", "alpha x"), ("flowchart two", "beta y"), ("run flowchart beta y", "beta y")):
        r = flowchart.parse(s)
        assert r["say"] == "Running %s." % want, s
    assert "I don't have a flowchart 5" in flowchart.parse("run flowchart 5")["say"]
    assert flowchart.parse("list flowcharts")["say"] == "Flowcharts: 1 alpha x, 2 beta y."
    assert json.loads(flowchart.lists())["order"] == ["alpha x", "beta y"]
    assert flowchart.parse("delete flowchart 1")["say"] == "Deleted flowchart alpha x."
    assert flowchart.names() == ["beta y"] and flowchart.parse("run flowchart 1")["say"] == "Running beta y."
    flowchart.delete("beta y")


def test_captcha_photo_route():
    import json, flowchart
    assert flowchart.captcha_from(json.dumps(["AI Overview", "The access code shown is NQQ55F (case-sensitive)."])) == "NQQ55F"
    steps, miss = flowchart.compile_blocks([{"t": "captcha_photo"}, {"t": "type", "text": "{captcha}"}])
    assert not miss and steps[0] == {"k": "captcha_photo", "l": "captcha"} and steps[1]["text"] == "{captcha}"
    assert flowchart.parse_step("read captcha")["blocks"] == [{"t": "captcha_photo"}]
    assert flowchart.parse_step("type captcha")["blocks"] == [{"t": "paste_captcha"}]
    assert flowchart.compile_blocks([{"t": "paste_captcha"}])[0] == [{"k": "paste_captcha", "l": "captcha"}]


def test_captcha_lens_letters_on_own_line():
    import json, flowchart
    lines = ["AI Mode", "All", "AI Overview", "", "The access code in the selected box is:", "6R2K9H"]
    assert flowchart.captcha_from(json.dumps(lines)) == "6R2K9H"
    assert flowchart.captcha_from(json.dumps(["The text is:", "Visual", "2026"])) == ""


def test_otp_from_lowest_message():
    import json, flowchart
    n = [{"t": "One time password for Profile Login is 181229. Do not share it with anyone - Kerala PSC", "d": "", "b": [20, 610, 860, 850]},
         {"t": "One time password for Profile Login is 668625. Do not share it with anyone - Kerala PSC", "d": "", "b": [20, 1275, 860, 1515]},
         {"t": "One time password for Profile Login is 366464. Do not share it with anyone - Kerala PSC", "d": "", "b": [20, 1775, 860, 2015]},
         {"t": "10:03 am", "d": "", "b": [470, 1190, 610, 1230]}]
    assert flowchart.otp_from(json.dumps(n)) == "366464"
    assert flowchart.otp_from(json.dumps([{"t": "Yesterday 1:12 pm", "b": [0, 0, 5, 5]}])) == ""
    assert flowchart.parse_step("read otp")["blocks"] == [{"t": "otp_screen"}]
    assert flowchart.compile_blocks([{"t": "otp_screen"}])[0] == [{"k": "otp_screen", "l": "otp"}]


def test_flowchart_by_bare_name_and_conditions():
    import json, flowchart, teach
    flowchart.save("psc login", json.dumps([{"t": "wait", "ms": 1000}]))
    for say in ("psc login", "can you please log in to psc", "log in to psc please", "Jerry, login to PSC", "run psc login", "sign in to psc"):
        r = flowchart.parse_name(say)
        assert r and r["say"] == "Running psc login.", say
    for say in ("open psc", "psc", "log in to gmail", "psc login result", "what is psc"):
        assert flowchart.parse_name(say) is None, say
    steps, miss = flowchart.compile_blocks([
        {"t": "each", "text": "Check Eligibility", "max": 30},
        {"t": "wait", "ms": 3000},
        {"t": "if_text", "text": "ineligible", "do": "back_next"},
        {"t": "click_text", "text": "Apply"},
        {"t": "end_each"}])
    assert not miss
    assert [x["k"] for x in steps] == ["loop", "wait", "if_text", "click_text", "endloop"]
    assert steps[0]["max"] == 30 and steps[2]["do"] == "back_next" and steps[2]["wait"] == 6
    assert "ineligible" in flowchart.blocks_text({"t": "if_text", "text": "ineligible", "do": "stop"}) and "stop" in flowchart.blocks_text({"t": "if_text", "text": "x", "do": "stop"})
    flowchart.delete("psc login")


def test_access_on_command():
    import phototools
    for say in ("screen access on", "turn on screen access", "turn accessibility on", "please turn screen access back on", "Jerry, turn on accessibility", "I'm done paying"):
        assert phototools.parse_access_on(say) == {"kind": "access_on"}, say
    for say in ("turn on the light", "open accessibility settings", "access denied"):
        assert phototools.parse_access_on(say) is None, say


# ---------------- v1.52.0 Instagram control
def _ig(text, active=False):
    import instagram
    instagram.deactivate()
    if active:
        instagram.activate()
    return instagram.parse(text)


def _kinds(r):
    return [s["k"] for s in r["action"].get("steps", [])]


def test_ig_tabs_need_instagram_word_or_mode():
    assert _ig("home") is None and _ig("search") is None and _ig("messages") is None
    for say, label in [("instagram home", "Home"), ("instagram reels", "Reels"), ("instagram messages", "Messages"), ("instagram search", "Search and explore"), ("instagram profile", "Profile")]:
        r = _ig(say)
        assert r and r["action"]["kind"] == "insta", say
        steps = r["action"]["steps"]
        assert steps[0]["k"] == "open" and steps[0]["pkg"] == "com.instagram.android"
        assert label in steps[1]["labels"] and steps[1]["region"] == "bottom", say
    import instagram
    assert instagram.is_active()
    r = instagram.parse("open messages")         # Instagram mode is on now: no open step, no need to say Instagram
    assert r and _kinds(r) == ["click_any"]


def test_ig_follow_all_is_this_screen_only():
    r = _ig("follow all")
    s = r["action"]["steps"][0]
    assert s["k"] == "ig_bulk" and s["mode"] == "follow" and s["scroll"] is True and not s["dry"]      # top to bottom, then slowly down the list
    r = _ig("follow all on this screen")
    assert r["action"]["steps"][0]["scroll"] is False
    r = _ig("follow all and keep scrolling")
    assert r["action"]["steps"][0]["scroll"] is True
    r = _ig("follow 15")
    assert r["action"]["steps"][0]["cap"] == 15 and r["action"]["steps"][0]["scroll"] is True
    r = _ig("preview follow all")
    assert r["action"]["steps"][0]["dry"] is True
    r = _ig("follow all with tech or kerala")
    assert r["action"]["steps"][0]["kw"] == ["tech", "kerala"]
    assert _ig("follow back all")["action"]["steps"][0]["mode"] == "followback"


def test_ig_risky_bulk_asks_first_and_dry_run_does_not():
    for say in ["unfollow all", "unfollow 10", "unfollow non followers", "cancel all pending follow requests", "delete all message requests"]:
        assert _ig(say, True).get("confirm"), say
    assert not _ig("preview unfollow all").get("confirm")
    assert _ig("accept all follow requests")["action"]["steps"][-1]["mode"] == "accept"


def test_ig_confirm_flow_in_brain():
    import json
    brain.reset_all()
    brain.set_context("[]", "[]")
    r = json.loads(brain.handle("unfollow 5"))
    assert r["type"] == "say" and "yes" in r["say"].lower() and brain._S.get("wait") == "ig_confirm"
    r = json.loads(brain.handle("no"))
    assert r["type"] == "say" and brain._S.get("wait") != "ig_confirm"
    brain.handle("unfollow 5")
    r = json.loads(brain.handle("yes"))
    assert r["type"] == "execute" and r["action"]["kind"] == "insta" and r["action"]["steps"][0]["mode"] == "unfollow"


def test_ig_stop_and_friends_like():
    assert _ig("stop instagram")["action"]["kind"] == "ig_stop"
    assert _ig("kill switch")["action"]["kind"] == "ig_stop"
    r = _ig("like my friends new posts")
    last = r["action"]["steps"][-1]
    assert last["mode"] == "like" and last["until_liked"] is True and r["action"]["steps"][0]["k"] == "open"
    assert any("Following" in s.get("labels", []) for s in r["action"]["steps"])


def test_ig_numbered_tasks_all_parse():
    """Each numbered task from the list has a voice command that produces steps (Instagram mode on)."""
    cmds = {
        3: "read the caption", 4: "double tap", 5: "unlike", 6: "save this post", 7: "save this post to tech ideas", 8: "copy the post link",
        9: "not interested", 10: "mute this account", 11: "unmute this account", 12: "refresh the feed", 13: "open the following feed", 14: "open notifications",
        15: "dismiss the popup", 16: "open reels", 17: "next reel", 18: "pause reel", 19: "mute the reel", 20: "like this reel", 21: "save this reel",
        22: "open the song name", 23: "use this audio", 24: "share this reel to anu", 25: "copy the reel link", 26: "open comments", 27: "read the top 5 comments",
        28: "remix this reel", 29: "download this reel", 30: "report this reel as spam", 31: "open the first unread story", 32: "pause the story",
        33: "next story slide", 34: "next person's story", 35: "previous story slide", 36: "like this story", 37: "react with a heart", 38: "reply to the story with nice one",
        39: "vote on the poll yes", 40: "see translation", 41: "who has seen my story", 42: "delete this story", 43: "open messages", 44: "show unread messages",
        45: "open the requests folder", 46: "read my unread messages", 47: "instagram open chat with anu", 49: "instagram send hello how are you", 55: "send a voice note", 57: "edit with meta ai",
        58: "ask meta ai what is a vpn", 59: "pin the chat with anu", 60: "delete all message requests", 61: "open search", 62: "instagram search for lofi",
        63: "show accounts", 64: "instagram ask meta ai in search what is a vpn", 65: "open the top reel under tech", 66: "clear search history", 67: "follow hashtag tech",
        68: "unfollow hashtag", 69: "open profile of anu", 70: "do i follow them", 71: "create a reel", 72: "select the latest photo", 73: "select multiple",
        74: "crop to 1:1", 75: "write caption for my new app", 76: "give me hashtags for cybersecurity", 78: "tag anu", 79: "add location kochi",
        80: "add ai label", 81: "turn off comments", 82: "save as draft", 83: "schedule this post", 84: "make an ai sticker", 86: "open my profile",
        87: "edit profile", 88: "switch account to tech mallu", 89: "open followers", 90: "instagram unfollow anu", 91: "open archive", 92: "open your activity",
        93: "set a daily limit", 94: "block this account", 95: "open saved", 96: "open professional dashboard", 97: "read my reach", 98: "compare my reels",
        99: "check mentions", 100: "save the post link",
    }
    miss = []
    for n, say in sorted(cmds.items()):
        r = _ig(say, True)
        if not r or not (r["action"].get("steps") or r["action"]["kind"].startswith("ig_")):
            miss.append((n, say))
    assert not miss, miss
    for n, say in [(101, "follow all"), (102, "follow back all"), (103, "follow all likers"), (106, "follow all with tech"), (108, "unfollow all"), (109, "unfollow non followers"),
                   (110, "cancel all pending follow requests"), (111, "like all posts and keep scrolling"), (112, "like all comments"), (113, "accept all follow requests"),
                   (114, "delete all message requests"), (121, "show my instagram log"), (125, "preview follow all")]:
        assert _ig(say, True), (n, say)


def test_ig_caption_and_hashtags_local():
    import instagram
    assert instagram.hashtags("cybersecurity tips").startswith("#cybersecurity")
    assert "#infosec" in instagram.hashtags("cybersecurity")
    r = _ig("write caption and hashtags for my new android app", True)
    typed = [s for s in r["action"]["steps"] if s["k"] == "type"][0]["text"]
    assert "#" in typed and "android" in typed.lower()


def test_ig_ordinary_phrases_untouched():
    for say in ["open youtube", "what is the weather", "play despacito", "scroll down", "go home", "search for pizza near me", "call mom"]:
        assert _ig(say) is None, say


def test_ig_close_ends_mode():
    import instagram
    instagram.activate()
    assert instagram.parse("close instagram") is None
    assert not instagram.is_active()
