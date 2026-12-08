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
