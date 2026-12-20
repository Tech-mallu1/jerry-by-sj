"""Settings for Jerry PC, kept in %APPDATA%/JerryPC/config.json (or ~/.jerrypc on other systems)."""
import json
import os
import secrets


def home():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "JerryPC" if os.environ.get("APPDATA") else ".jerrypc")
    os.makedirs(d, exist_ok=True)
    return d


DEFAULTS = {"name": "Sai", "tg_api_id": "", "tg_api_hash": "", "tg_phone": "", "tg_movie_bot": "PeruchazhiX1bot", "tg_true_bot": "TrueCalleRobot",
            "resume_path": "", "movie_dir": "", "sync_port": 8765, "sync_token": "", "voice_lang": "en-IN", "always_listen": False, "mic_idle_s": 180, "ig_cap": 0, "ig_min": 0, "ig_max": 0, "ig_batch": 0, "ig_rest": 5,
            "jobs_per_site": 8, "modes": {"google_ai": True, "navigation": True, "job_hunt": True, "learning": True, "automation": True}}


def path(name):
    return os.path.join(home(), name)


def load():
    cfg = json.loads(json.dumps(DEFAULTS))
    try:
        with open(path("config.json"), encoding="utf-8") as f:
            d = json.load(f)
        for k, v in d.items():
            if k == "modes" and isinstance(v, dict): cfg["modes"].update(v)
            else: cfg[k] = v
    except Exception:
        pass
    if not cfg["sync_token"]:
        cfg["sync_token"] = secrets.token_hex(4)
        save(cfg)
    if not cfg["movie_dir"]:
        cfg["movie_dir"] = os.path.join(os.path.expanduser("~"), "Downloads", "Jerry Movies")
    return cfg


def save(cfg):
    try:
        with open(path("config.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass
