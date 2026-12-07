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
