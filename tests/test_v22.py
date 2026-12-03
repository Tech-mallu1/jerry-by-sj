import json
import brain, gemini, memory, qa


def setup_function(_):
    memory.reset_for_tests(); brain.reset_all(); gemini.reset()
    brain.configure(json.dumps({"ai": True, "ai_search": True, "store": ""}))
    memory.reset_for_tests()


def test_request_has_search_and_context():
    r = json.loads(gemini.request_json("how to use burp suite", search=True, context="He asked: x. You answered: y"))
    assert r["body"]["tools"] == [{"google_search": {}}]
    assert r["body"]["generationConfig"]["maxOutputTokens"] == 1500
    assert "Notes from earlier chats" in r["body"]["systemInstruction"]["parts"][0]["text"]
    r2 = json.loads(gemini.request_json("hello there friend"))
    assert "tools" not in r2["body"] and r2["body"]["generationConfig"]["maxOutputTokens"] == 700


def test_parse_full_show_and_say_and_saved():
    raw = json.dumps({"candidates": [{"content": {"parts": [{"text": "**Burp Suite** is a proxy.\n- Open it\n- Set proxy\n```\nrun\n```"}]}}]})
    j = json.loads(gemini.parse_full(raw, "how to use burp suite", remember=qa.remember))
    assert j["ok"] and "• Open it" in j["show"] and "**" not in j["show"] and "run" in j["show"]
    assert "the code is on the screen" in j["say"] and "run" not in j["say"]
    assert qa.find("how to use burp suite")["n"] == 1


def test_parse_full_errors_not_saved():
    j = json.loads(gemini.parse_full(json.dumps({"error": {"code": 429}}), "q", remember=qa.remember))
    assert not j["ok"] and j["show"] == "" and not memory._db["qa"]


def test_repeat_answered_from_notes_and_fresh():
    qa.remember("how to use burp suite", "SHOW", "SAY")
    r = brain._ask_ai("how do I use burp suite", "en")
    assert (json.loads(r) if isinstance(r, str) else r)["action"]["kind"] == "chat_show"
    r = brain._ask_ai("how to use burp suite", "en", fresh=True)
    assert (json.loads(r) if isinstance(r, str) else r)["action"]["kind"] == "ask_ai"


def test_timely_and_old_not_reused():
    qa.remember("weather today in kochi", "a", "s")
    assert qa.find("weather today in kochi") is None
    qa.remember("what is nmap", "a", "s", now=1000)
    assert qa.find("what is nmap") is None


def test_related_context_and_recall():
    qa.remember("what is sql injection", "A", "SQL injection means bad input reaches the database.")
    assert "sql injection" in qa.context("how to prevent sql injection").lower()
    assert "SQL injection means" in qa.recall_say("sql injection")
    assert qa.recall_say("quantum") == "I have no notes on that yet."
    assert "sql injection" in qa.last_say()


def test_commands():
    assert qa.parse("close chat")["action"]["kind"] == "chat_close"
    assert qa.parse("new chat")["reset"]
    assert qa.parse("that's all")["action"]["kind"] == "chat_close"
    assert qa.parse("what did you tell me about sql injection")["say"]
    assert qa.parse("what did I ask") ["say"]
    assert qa.parse("call amma") is None


def test_brain_routes_close_chat():
    r = json.loads(brain.handle("close chat"))
    assert r["action"]["kind"] == "chat_close"
