import json
import aimode, brain, gemini, memory, qa


def setup_function(_):
    brain.configure(json.dumps({"ai": True, "store": ""}))
    memory.reset_for_tests(); brain.reset_all()
    brain.configure(json.dumps({"ai": True, "store": ""}))
    memory.reset_for_tests()


def N(t, y, c=False, e=False, x=60):
    return {"t": t, "b": [x, y, 1000, y + 40], "c": c, "e": e}


SCREEN = [N("AI Mode", 150), N("All", 150, c=True, x=300), N("ambrane beats t02 how is it", 285),
          N("The Ambrane Beats T02 is a strictly budget-tier USB Type-C wired earphone.", 400),
          N("Reddit \u00b7 r/headpho\u2026  +1", 450, c=True),
          N("While its large drivers deliver noticeable bass, user reception is mixed.", 600),
          N("Key Specifications", 710),
          N("Drivers & Sound. Features 14mm dynamic drivers.", 770),
          N("Ask anything", 1115, e=True), N("Home", 1244), N("Search", 1244)]


def test_extract_keeps_only_the_answer():
    lines = json.loads(aimode.extract(json.dumps(SCREEN), "ambrane beats t02 how is it", 1280))
    assert lines == ["The Ambrane Beats T02 is a strictly budget-tier USB Type-C wired earphone.",
                     "While its large drivers deliver noticeable bass, user reception is mixed.",
                     "Key Specifications", "Drivers & Sound. Features 14mm dynamic drivers."]


def test_merge_scrolling_adds_only_new():
    acc = []
    assert aimode.merge(acc, ["a one", "b two", "c three"]) == 3
    assert aimode.merge(acc, ["b  TWO", "c three", "d four"]) == 1
    assert acc == ["a one", "b two", "c three", "d four"]


def test_finish_makes_say_show_and_saves():
    lines = json.dumps(["Burp Suite is a web proxy.", "\u2022 Set the browser proxy", "Open the Proxy tab and turn intercept on."])
    j = json.loads(aimode.finish("how to use burp suite", lines))
    assert j["ok"] and "Burp Suite is a web proxy." in j["say"] and "\n\n" in j["show"]
    assert qa.find("how to use burp suite")["n"] == 1
    assert not json.loads(aimode.finish("q", "[]"))["ok"]


def test_repeat_answered_from_notes_and_fresh():
    qa.remember("how to use burp suite", "SHOW", "SAY")
    r = json.loads(brain.handle("how do I use burp suite"))
    assert r["action"]["kind"] == "chat_show" and r["action"]["show"] == "SHOW"
    r = json.loads(brain.handle("ask google ai mode how to use burp suite"))
    assert r["action"]["kind"] == "ai_mode"


def test_open_question_goes_to_ai_mode():
    r = json.loads(brain.handle("what is the difference between tcp and udp protocols"))
    assert r["action"]["kind"] == "ai_mode"


def test_timely_and_old_not_reused():
    qa.remember("weather today in kochi", "a", "s")
    assert qa.find("weather today in kochi") is None
    qa.remember("what is nmap", "a", "s", now=1000)
    assert qa.find("what is nmap") is None


def test_related_and_recall():
    qa.remember("what is sql injection", "A", "SQL injection means bad input reaches the database.")
    assert "SQL injection means" in qa.recall_say("sql injection")
    assert qa.recall_say("quantum") == "I have no notes on that yet."
    assert "sql injection" in qa.last_say()


def test_commands():
    assert qa.parse("close chat")["action"]["kind"] == "chat_close"
    assert qa.parse("new chat")["reset"]
    assert qa.parse("that's all")["action"]["kind"] == "chat_close"
    assert qa.parse("what did you tell me about sql injection")["say"]
    assert qa.parse("call amma") is None
    assert json.loads(brain.handle("close chat"))["action"]["kind"] == "chat_close"


def test_merge_replaces_growing_line():
    acc = ["Burp Suite is a web proxy that lets you"]
    assert aimode.merge(acc, ["Burp Suite is a web proxy that lets you inspect traffic.", "Next"]) == 2
    assert acc == ["Burp Suite is a web proxy that lets you inspect traffic.", "Next"]
    assert aimode.merge(acc, ["Burp Suite is a web proxy that lets you"]) == 0
    j = json.loads(aimode.merge_json(json.dumps(["a b"]), json.dumps(["c d"])))
    assert j == {"acc": ["a b", "c d"], "new": 1}


def test_extract_ignores_older_answer_above_the_question():
    nodes = [N("Old answer paragraph from the first question here.", 300), N("what is nmap", 520),
             N("Nmap is a network scanner used to find open ports.", 640)]
    assert json.loads(aimode.extract(json.dumps(nodes), "what is nmap", 1280)) == ["Nmap is a network scanner used to find open ports."]


def test_silent_start():
    r = json.loads(brain.handle("who is the president of usa"))
    assert r["action"]["kind"] == "ai_mode" and not r["say"].strip()


def test_build_prompt_and_bubble_tolerance():
    assert aimode.build_prompt("and his age", "[]") == "and his age"
    p = aimode.build_prompt("and his age", json.dumps([["who is the president", "Donald Trump is the president."]]))
    assert "Earlier I asked" in p and "Donald Trump" in p and p.endswith("and his age")
    nodes = [N(p[:70], 300), N("He is 79 years old as of 2026, according to public records.", 520)]
    assert json.loads(aimode.extract(json.dumps(nodes), p, 1280)) == ["He is 79 years old as of 2026, according to public records."]


def test_chrome_chrome_ignored():
    nodes = [N("google.com/search?udm=50&q=x", 160), N("Sign in", 200), N("Nmap is a network scanner used to find open ports.", 640)]
    assert json.loads(aimode.extract(json.dumps(nodes), "what is nmap", 1280)) == ["Nmap is a network scanner used to find open ports."]


def test_history_list_and_command():
    qa.remember("what is nmap", "A1", "s1", now=2000); qa.remember("what is xss", "A2", "s2", now=3000)
    items = json.loads(qa.list_json())
    assert [i["q"] for i in items] == ["what is xss", "what is nmap"] and items[0]["a"] == "A2"
    assert json.loads(brain.handle("open history"))["action"]["kind"] == "chat_history"
    assert qa.parse("show my chats")["action"]["kind"] == "chat_history"


def PAGE(t):
    return json.dumps({"t": t, "u": "https://www.google.com/search?udm=50"})


def test_page_lines_reads_answer_after_the_question():
    t = ("Skip to main content\nAI Mode\nAll\nImages\nVideos\nSign in\nwho is the president of usa\n"
         "The current President of the United States is Donald Trump.\nWikipedia · en.wikipedia.org +1\n[1]\n"
         "He is serving as the 47th president.\nAI responses may include mistakes. Learn more\nAsk anything")
    r = json.loads(aimode.page_lines(PAGE(t), "who is the president of usa"))
    assert r["state"] == "ok" and r["done"] and r["bubble"]
    assert r["lines"] == ["The current President of the United States is Donald Trump.", "He is serving as the 47th president."]


def test_page_lines_without_bubble_and_states():
    t = "AI Mode\nAll\nNmap is a network scanner used to find open ports on a host."
    r = json.loads(aimode.page_lines(PAGE(t), "what is nmap"))
    assert r["lines"] == ["Nmap is a network scanner used to find open ports on a host."] and not r["done"] and not r["bubble"]
    assert json.loads(aimode.page_lines(PAGE("Our systems have detected unusual traffic from your computer network"), "x"))["state"] == "blocked"
    assert json.loads(aimode.page_lines(PAGE("Before you continue to Google\nReject all\nAccept all"), "x"))["state"] == "consent"
    assert json.loads(aimode.page_lines("not json", "x"))["state"] == "loading"
