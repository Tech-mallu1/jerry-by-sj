"""Vedic astrology (jyotisham) for Jerry: sidereal (Lahiri) chart from date, time and place of birth, nakshatra, vimshottari dasha,
doshas and yogas, transits, panchang, compatibility, and readings written from the classical jyotish approach (Parashara / Jataka Parijata
style house-and-lord reasoning) with Mahabharata and Gita touches.  Pure Python astronomy (Schlyter elements + Meeus Moon terms): planets to
about a few arc-minutes, Moon to about 0.3 degree, plenty for rasi, nakshatra, lagna and dasha."""
import datetime as _dt
import json
import math
import os
import re

_PATH = [None]
D2R = math.pi / 180.0


def init(path):
    _PATH[0] = path


def _load():
    try:
        with open(_PATH[0], "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"profiles": {}, "pending": None}


def _save(d):
    if not _PATH[0]:
        return
    try:
        with open(_PATH[0], "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
    except Exception:
        pass


# ------------------------------------------------------------------ names
RASI = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
RASI_ML = ["Medam", "Idavam", "Mithunam", "Karkidakam", "Chingam", "Kanni", "Thulam", "Vrischikam", "Dhanu", "Makaram", "Kumbham", "Meenam"]
RASI_LORD = ["Mars", "Venus", "Mercury", "Moon", "Sun", "Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Saturn", "Jupiter"]
NAK = ["Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra", "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni",
       "Uttara Phalguni", "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha", "Jyeshtha", "Mula", "Purva Ashadha", "Uttara Ashadha",
       "Shravana", "Dhanishta", "Shatabhisha", "Purva Bhadrapada", "Uttara Bhadrapada", "Revati"]
NAK_ML = ["Aswathi", "Bharani", "Karthika", "Rohini", "Makayiram", "Thiruvathira", "Punartham", "Pooyam", "Aayilyam", "Makam", "Pooram",
          "Uthram", "Atham", "Chithira", "Chothi", "Vishakham", "Anizham", "Thriketta", "Moolam", "Pooradam", "Uthradam", "Thiruvonam",
          "Avittam", "Chathayam", "Pooruruttathi", "Uthruttathi", "Revathi"]
NAK_TRAIT = [
    "quick, energetic, a born starter and healer", "intense, disciplined, able to carry heavy responsibility",
    "sharp, purifying, outspoken and fiery", "charming, creative and fertile in ideas (Sri Krishna's birth star)",
    "curious, gentle, always searching", "stormy, intellectual, changes through upheaval", "optimistic, homely, rebuilds after setbacks",
    "nurturing, wise and the most auspicious star", "perceptive, secretive and magnetic", "regal, proud of lineage and tradition",
    "pleasure-loving, artistic and generous", "dependable, supportive and a good friend (Arjuna's birth star, which is why he is called Phalguna)",
    "skilful with the hands, witty and resourceful", "artistic, glamorous, a designer of things and ideas", "independent, flexible, a natural trader",
    "goal-driven and determined to reach the target", "devoted, organised, loyal in friendship", "protective, leader-like, carries seniority",
    "investigative, goes to the root to find the truth", "persuasive, hard to defeat, cleansing", "principled, with lasting victories",
    "a listener and learner who connects people", "rhythmic, ambitious and good with wealth", "a healer, private and independent-minded",
    "intense, idealistic, burns away the unnecessary", "deep, calm, compassionate", "kind, protective, the guide at journeys' end"]
LORD_SEQ = ["Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury"]
DASHA_YRS = {"Ketu": 7, "Venus": 20, "Sun": 6, "Moon": 10, "Mars": 7, "Rahu": 18, "Jupiter": 16, "Saturn": 19, "Mercury": 17}
PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
EXALT = {"Sun": 0, "Moon": 1, "Mars": 9, "Mercury": 5, "Jupiter": 3, "Venus": 11, "Saturn": 6}
DEBIL = {k: (v + 6) % 12 for k, v in EXALT.items()}
OWN = {"Sun": [4], "Moon": [3], "Mars": [0, 7], "Mercury": [2, 5], "Jupiter": [8, 11], "Venus": [1, 6], "Saturn": [9, 10]}
LAGNA_TRAIT = [
    "bold, direct and energetic; you lead from the front", "steady, practical and comfort-loving; you build slowly and keep what you build",
    "curious, quick and communicative; you learn and adapt fast", "caring, emotional and protective; home and family anchor you",
    "dignified, generous and proud; you are made to be noticed and to lead", "analytical, helpful and exact; you improve everything you touch",
    "balanced, charming and fair-minded; you seek harmony and partnership", "intense, private and determined; you go deep and rarely give up",
    "optimistic, principled and freedom-loving; a seeker and a teacher", "disciplined, patient and ambitious; success comes by steady effort",
    "independent, humane and original; you think ahead of your time", "intuitive, compassionate and imaginative; you feel more than you say"]
HOUSE = ["self, body and personality", "wealth, family and speech", "courage, effort and siblings", "home, mother and inner happiness",
         "children, intelligence and past merit (purva punya)", "enemies, debts, service and health", "spouse and partnerships",
         "longevity, sudden change and research", "fortune, dharma, father and gurus", "career, status and karma",
         "gains, networks and fulfilment of wishes", "losses, foreign lands, sleep and moksha"]
NATURE = {"Sun": "authority and self-respect", "Moon": "emotion and public connection", "Mars": "drive and courage, with a taste for conflict",
          "Mercury": "skill, trade and communication", "Jupiter": "growth, wisdom and grace", "Venus": "comfort, art and relationships",
          "Saturn": "delay first, then durable results", "Rahu": "unconventional, foreign and ambitious turns", "Ketu": "detachment and spiritual depth"}
DASHA_TEXT = {
    "Sun": "a period for status, government or father-figures, confidence and clarity; guard against ego and heat-related health",
    "Moon": "a period of emotions, home, mother, travel and public contact; steady the mind with routine and rest",
    "Mars": "a period of energy, property, brothers and competition; channel the fire into work and sport and avoid haste and quarrels",
    "Rahu": "a period of sudden ambitions, foreign links and technology; stay grounded and avoid shortcuts and illusions",
    "Jupiter": "a period of growth, learning, children, teachers and good fortune; stay generous and keep your dharma",
    "Saturn": "a period of discipline and slow, lasting results, like the Pandavas' long exile that ended in victory; patience and service are rewarded",
    "Mercury": "a period for study, business, speech and skills; keep your word and your accounts clean",
    "Ketu": "a period of detachment, research, spirituality and sudden endings that clear the ground; do not cling",
    "Venus": "a period of relationships, comfort, art, vehicles and wealth; enjoy with moderation"}
REMEDY = {
    "Sun": ("ruby", "Sunday", "Om Suryaya Namah, or the Aditya Hridayam", "offer water to the rising Sun; respect your father and elders"),
    "Moon": ("pearl", "Monday", "Om Chandraya Namah", "serve your mother, keep fasts light, offer milk or rice to Shiva"),
    "Mars": ("red coral", "Tuesday", "Om Mangalaya Namah, or Hanuman Chalisa", "visit Subramanya or Hanuman, donate red lentils, give blood if fit"),
    "Mercury": ("emerald", "Wednesday", "Om Budhaya Namah, or Vishnu Sahasranama from the Mahabharata", "donate to students, keep your speech truthful"),
    "Jupiter": ("yellow sapphire", "Thursday", "Om Gurave Namah, or Guru stotra", "honour teachers, feed the needy, study the Gita"),
    "Venus": ("diamond or white sapphire", "Friday", "Om Shukraya Namah, or Lalita Sahasranama", "respect women, support the arts, keep clean and kind"),
    "Saturn": ("blue sapphire (test it carefully first; amethyst is the gentle choice)", "Saturday", "Om Sham Shanaischaraya Namah, or Sastha mantra",
               "worship Ayyappa or Hanuman, serve workers and the elderly, donate sesame and black cloth"),
    "Rahu": ("hessonite", "Saturday", "Om Rahave Namah, or Durga mantra", "worship Durga or the Nagas, donate to the sick"),
    "Ketu": ("cat's eye", "Tuesday", "Om Ketave Namah, or Ganapati mantra", "worship Ganapati, feed street dogs, meditate")}

# ------------------------------------------------------------------ places: name -> (lat, lon, utc offset hours)
_IN = 5.5
PLACES = {
    "thiruvananthapuram": (8.5241, 76.9366, _IN), "trivandrum": (8.5241, 76.9366, _IN), "kollam": (8.8932, 76.6141, _IN),
    "quilon": (8.8932, 76.6141, _IN), "pathanamthitta": (9.2648, 76.7870, _IN), "alappuzha": (9.4981, 76.3388, _IN), "alleppey": (9.4981, 76.3388, _IN),
    "kottayam": (9.5916, 76.5222, _IN), "idukki": (9.8494, 76.9419, _IN), "thodupuzha": (9.8958, 76.7183, _IN), "kattappana": (9.7500, 77.1167, _IN),
    "kochi": (9.9312, 76.2673, _IN), "cochin": (9.9312, 76.2673, _IN), "ernakulam": (9.9816, 76.2999, _IN), "thrissur": (10.5276, 76.2144, _IN),
    "trichur": (10.5276, 76.2144, _IN), "palakkad": (10.7867, 76.6548, _IN), "palghat": (10.7867, 76.6548, _IN), "malappuram": (11.0510, 76.0711, _IN),
    "kozhikode": (11.2588, 75.7804, _IN), "calicut": (11.2588, 75.7804, _IN), "wayanad": (11.6854, 76.1320, _IN), "kalpetta": (11.6103, 76.0830, _IN),
    "kannur": (11.8745, 75.3704, _IN), "cannanore": (11.8745, 75.3704, _IN), "kasaragod": (12.4996, 74.9869, _IN), "kayamkulam": (9.1748, 76.5013, _IN),
    "chengannur": (9.3159, 76.6151, _IN), "thiruvalla": (9.3843, 76.5741, _IN), "changanassery": (9.4440, 76.5400, _IN), "muvattupuzha": (9.9894, 76.5790, _IN),
    "aluva": (10.1004, 76.3570, _IN), "angamaly": (10.1960, 76.3860, _IN), "irinjalakuda": (10.3420, 76.2110, _IN), "chalakudy": (10.3070, 76.3330, _IN),
    "guruvayur": (10.5942, 76.0407, _IN), "kunnamkulam": (10.6490, 76.0750, _IN), "ottapalam": (10.7700, 76.3760, _IN), "perinthalmanna": (10.9760, 76.2260, _IN),
    "tirur": (10.9140, 75.9230, _IN), "vadakara": (11.6080, 75.5920, _IN), "thalassery": (11.7490, 75.4890, _IN), "payyannur": (12.1030, 75.2060, _IN),
    "attingal": (8.6970, 76.8150, _IN), "neyyattinkara": (8.4000, 77.0830, _IN), "nedumangad": (8.6040, 77.0020, _IN), "varkala": (8.7330, 76.7160, _IN),
    "adoor": (9.1510, 76.7330, _IN), "pala": (9.7100, 76.6830, _IN), "kanjirappally": (9.5580, 76.7900, _IN), "perumbavoor": (10.1130, 76.4780, _IN),
    "chennai": (13.0827, 80.2707, _IN), "madras": (13.0827, 80.2707, _IN), "bengaluru": (12.9716, 77.5946, _IN), "bangalore": (12.9716, 77.5946, _IN),
    "mumbai": (19.0760, 72.8777, _IN), "bombay": (19.0760, 72.8777, _IN), "delhi": (28.6139, 77.2090, _IN), "new delhi": (28.6139, 77.2090, _IN),
    "hyderabad": (17.3850, 78.4867, _IN), "kolkata": (22.5726, 88.3639, _IN), "calcutta": (22.5726, 88.3639, _IN), "pune": (18.5204, 73.8567, _IN),
    "ahmedabad": (23.0225, 72.5714, _IN), "coimbatore": (11.0168, 76.9558, _IN), "madurai": (9.9252, 78.1198, _IN), "mysuru": (12.2958, 76.6394, _IN),
    "mysore": (12.2958, 76.6394, _IN), "mangaluru": (12.9141, 74.8560, _IN), "mangalore": (12.9141, 74.8560, _IN), "visakhapatnam": (17.6868, 83.2185, _IN),
    "jaipur": (26.9124, 75.7873, _IN), "lucknow": (26.8467, 80.9462, _IN), "varanasi": (25.3176, 82.9739, _IN), "bhopal": (23.2599, 77.4126, _IN),
    "patna": (25.5941, 85.1376, _IN), "chandigarh": (30.7333, 76.7794, _IN), "nagpur": (21.1458, 79.0882, _IN), "indore": (22.7196, 75.8577, _IN),
    "surat": (21.1702, 72.8311, _IN), "tiruchirappalli": (10.7905, 78.7047, _IN), "trichy": (10.7905, 78.7047, _IN), "salem": (11.6643, 78.1460, _IN),
    "tirunelveli": (8.7139, 77.7567, _IN), "nagercoil": (8.1833, 77.4119, _IN), "kanyakumari": (8.0883, 77.5385, _IN), "vijayawada": (16.5062, 80.6480, _IN),
    "bhubaneswar": (20.2961, 85.8245, _IN), "guwahati": (26.1445, 91.7362, _IN), "ranchi": (23.3441, 85.3096, _IN), "puducherry": (11.9416, 79.8083, _IN),
    "pondicherry": (11.9416, 79.8083, _IN), "thanjavur": (10.7870, 79.1378, _IN), "tirupati": (13.6288, 79.4192, _IN), "goa": (15.4909, 73.8278, _IN),
    "dubai": (25.2048, 55.2708, 4), "abu dhabi": (24.4539, 54.3773, 4), "sharjah": (25.3463, 55.4209, 4), "doha": (25.2854, 51.5310, 3),
    "riyadh": (24.7136, 46.6753, 3), "kuwait": (29.3759, 47.9774, 3), "muscat": (23.5880, 58.3829, 4), "bahrain": (26.0667, 50.5577, 3),
    "singapore": (1.3521, 103.8198, 8), "london": (51.5074, -0.1278, 0), "new york": (40.7128, -74.0060, -5), "colombo": (6.9271, 79.8612, _IN),
    "kathmandu": (27.7172, 85.3240, 5.75), "dhaka": (23.8103, 90.4125, 6), "kuala lumpur": (3.1390, 101.6869, 8), "sydney": (-33.8688, 151.2093, 10),
    "toronto": (43.6532, -79.3832, -5), "dallas": (32.7767, -96.7970, -6), "san francisco": (37.7749, -122.4194, -8)}


def find_place(text):
    t = (text or "").lower().strip(" .,")
    m = re.search(r"(-?\d{1,2}(?:\.\d+)?)\s*[, ]\s*(-?\d{1,3}(?:\.\d+)?)", t)
    if m and re.search(r"lat|lon|coord", t):
        return t, float(m.group(1)), float(m.group(2)), _IN
    for name in sorted(PLACES, key=len, reverse=True):
        if re.search(r"\b" + re.escape(name) + r"\b", t):
            la, lo, tz = PLACES[name]
            return name.title(), la, lo, tz
    return None


# ------------------------------------------------------------------ astronomy
def julian_day(y, mo, d, hour_ut):
    if mo <= 2:
        y -= 1; mo += 12
    A = y // 100
    B = 2 - A + A // 4
    return int(365.25 * (y + 4716)) + int(30.6001 * (mo + 1)) + d + B - 1524.5 + hour_ut / 24.0


def _kepler(M, e):
    M = math.radians(M % 360)
    E = M + e * math.sin(M) * (1 + e * math.cos(M))
    for _ in range(30):
        dE = (E - e * math.sin(E) - M) / (1 - e * math.cos(E))
        E -= dE
        if abs(dE) < 1e-9:
            break
    return E


def _orbit(N, i, w, a, e, M):
    E = _kepler(M, e)
    xv = a * (math.cos(E) - e)
    yv = a * math.sqrt(1 - e * e) * math.sin(E)
    v = math.atan2(yv, xv)
    r = math.hypot(xv, yv)
    N, i, w = N * D2R, i * D2R, w * D2R
    xh = r * (math.cos(N) * math.cos(v + w) - math.sin(N) * math.sin(v + w) * math.cos(i))
    yh = r * (math.sin(N) * math.cos(v + w) + math.cos(N) * math.sin(v + w) * math.cos(i))
    return xh, yh, v, r, w


def _elements(name, d):
    if name == "Sun": return (0.0, 0.0, 282.9404 + 4.70935e-5 * d, 1.0, 0.016709 - 1.151e-9 * d, 356.0470 + 0.9856002585 * d)
    if name == "Moon": return (125.1228 - 0.0529538083 * d, 5.1454, 318.0634 + 0.1643573223 * d, 60.2666, 0.0549, 115.3654 + 13.0649929509 * d)
    if name == "Mercury": return (48.3313 + 3.24587e-5 * d, 7.0047 + 5.0e-8 * d, 29.1241 + 1.01444e-5 * d, 0.387098, 0.205635 + 5.59e-10 * d, 168.6562 + 4.0923344368 * d)
    if name == "Venus": return (76.6799 + 2.46590e-5 * d, 3.3946 + 2.75e-8 * d, 54.8910 + 1.38374e-5 * d, 0.723330, 0.006773 - 1.302e-9 * d, 48.0052 + 1.6021302244 * d)
    if name == "Mars": return (49.5574 + 2.11081e-5 * d, 1.8497 - 1.78e-8 * d, 286.5016 + 2.92961e-5 * d, 1.523688, 0.093405 + 2.516e-9 * d, 18.6021 + 0.5240207766 * d)
    if name == "Jupiter": return (100.4542 + 2.76854e-5 * d, 1.3030 - 1.557e-7 * d, 273.8777 + 1.64505e-5 * d, 5.20256, 0.048498 + 4.469e-9 * d, 19.8950 + 0.0830853001 * d)
    if name == "Saturn": return (113.6634 + 2.38980e-5 * d, 2.4886 - 1.081e-7 * d, 339.3939 + 2.97661e-5 * d, 9.55475, 0.055546 - 9.499e-9 * d, 316.9670 + 0.0334442282 * d)
    raise ValueError(name)


def tropical(name, jd):
    """Ecliptic longitude (degrees, of date) of a planet at Julian day jd."""
    d = jd - 2451543.5
    if name in ("Rahu", "Ketu"):
        n = (125.1228 - 0.0529538083 * d) % 360
        return n if name == "Rahu" else (n + 180) % 360
    xs, ys, vs, rs, ws = _orbit(*_elements("Sun", d))
    sun_lon = math.degrees(vs + ws) % 360
    if name == "Sun":
        return sun_lon
    if name == "Moon":
        N, i, w, a, e, M = _elements("Moon", d)
        xh, yh, *_ = _orbit(N, i, w, a, e, M)
        lon = math.degrees(math.atan2(yh, xh))
        Ms = (356.0470 + 0.9856002585 * d) % 360
        Mm = M % 360
        Ls = (282.9404 + 4.70935e-5 * d + Ms) % 360
        Lm = (N + w + M) % 360
        D = Lm - Ls
        F = Lm - N
        lon += (-1.274 * math.sin((Mm - 2 * D) * D2R) + 0.658 * math.sin(2 * D * D2R) - 0.186 * math.sin(Ms * D2R)
                - 0.059 * math.sin((2 * Mm - 2 * D) * D2R) - 0.057 * math.sin((Mm - 2 * D + Ms) * D2R) + 0.053 * math.sin((Mm + 2 * D) * D2R)
                + 0.046 * math.sin((2 * D - Ms) * D2R) + 0.041 * math.sin((Mm - Ms) * D2R) - 0.035 * math.sin(D * D2R)
                - 0.031 * math.sin((Mm + Ms) * D2R) - 0.015 * math.sin((2 * F - 2 * D) * D2R) + 0.011 * math.sin((Mm - 4 * D) * D2R))
        return lon % 360
    xh, yh, *_ = _orbit(*_elements(name, d))
    xg = xh + rs * math.cos(vs + ws)
    yg = yh + rs * math.sin(vs + ws)
    lon = math.degrees(math.atan2(yg, xg))
    Mj = (19.8950 + 0.0830853001 * d)
    Ms_ = (316.9670 + 0.0334442282 * d)
    if name == "Jupiter":
        lon += (-0.332 * math.sin((2 * Mj - 5 * Ms_ - 67.6) * D2R) - 0.056 * math.sin((2 * Mj - 2 * Ms_ + 21) * D2R)
                + 0.042 * math.sin((3 * Mj - 5 * Ms_ + 21) * D2R) - 0.036 * math.sin((Mj - 2 * Ms_) * D2R)
                + 0.022 * math.cos((Mj - Ms_) * D2R) + 0.023 * math.sin((2 * Mj - 3 * Ms_ + 52) * D2R) - 0.016 * math.sin((Mj - 5 * Ms_ - 69) * D2R))
    if name == "Saturn":
        lon += (0.812 * math.sin((2 * Mj - 5 * Ms_ - 67.6) * D2R) - 0.229 * math.cos((2 * Mj - 4 * Ms_ - 2) * D2R)
                + 0.119 * math.sin((Mj - 2 * Ms_ - 3) * D2R) + 0.046 * math.sin((2 * Mj - 6 * Ms_ - 69) * D2R) + 0.014 * math.sin((Mj - 3 * Ms_ + 32) * D2R))
    return lon % 360


def ayanamsa(jd):
    """Lahiri (Chitrapaksha) ayanamsa in degrees."""
    return 23.85306 + 0.0139697 * ((jd - 2451545.0) / 365.25)


def sidereal(name, jd):
    return (tropical(name, jd) - ayanamsa(jd)) % 360


def ascendant(jd, lat, lon):
    T = (jd - 2451545.0) / 36525.0
    gmst = (280.46061837 + 360.98564736629 * (jd - 2451545.0)) % 360
    ramc = math.radians((gmst + lon) % 360)
    eps = math.radians(23.4393 - 0.0130042 * T)
    asc = math.degrees(math.atan2(math.cos(ramc), -(math.sin(ramc) * math.cos(eps) + math.tan(math.radians(lat)) * math.sin(eps)))) % 360
    return (asc - ayanamsa(jd)) % 360


def _retro(name, jd):
    if name in ("Sun", "Moon", "Rahu", "Ketu"):
        return name in ("Rahu", "Ketu")
    d = (tropical(name, jd + 0.5) - tropical(name, jd - 0.5) + 540) % 360 - 180
    return d < 0


# ------------------------------------------------------------------ chart
def birth_jd(y, mo, d, hh, mm, tz):
    return julian_day(y, mo, d, hh + mm / 60.0 - tz)


def sign_of(lon): return int(lon // 30) % 12


def nak_of(lon):
    n = lon / (360.0 / 27)
    i = int(n) % 27
    pada = int((n - int(n)) * 4) + 1
    return i, pada


def chart(jd, lat, lon):
    pos = {p: sidereal(p, jd) for p in PLANETS}
    asc = ascendant(jd, lat, lon)
    lag = sign_of(asc)
    c = {"jd": jd, "asc": asc, "lagna": lag, "pos": pos, "retro": {p: _retro(p, jd) for p in PLANETS}}
    c["house"] = {p: (sign_of(pos[p]) - lag) % 12 + 1 for p in PLANETS}
    c["sign"] = {p: sign_of(pos[p]) for p in PLANETS}
    return c


def dignity(planet, sign):
    if planet in EXALT and EXALT[planet] == sign: return "exalted"
    if planet in DEBIL and DEBIL[planet] == sign: return "debilitated"
    if planet in OWN and sign in OWN[planet]: return "in its own sign"
    return ""


def navamsa_sign(lon):
    s = int(lon // 30); part = int((lon % 30) // (30 / 9.0))
    start = {0: 0, 1: 9, 2: 6, 3: 3}[s % 4]
    return (start + part) % 12


# ------------------------------------------------------------------ dasha
def dasha_table(jd_birth, moon_lon, years=120):
    n = moon_lon / (360.0 / 27)
    i = int(n) % 27
    frac = n - int(n)
    lord = LORD_SEQ[i % 9]
    out = []
    t = jd_birth - frac * DASHA_YRS[lord] * 365.25
    k = LORD_SEQ.index(lord)
    for j in range(10):
        L = LORD_SEQ[(k + j) % 9]
        ln = DASHA_YRS[L] * 365.25
        out.append((L, t, t + ln))
        t += ln
        if (t - jd_birth) / 365.25 > years:
            break
    return out


def antardashas(L, start, end):
    k = LORD_SEQ.index(L)
    t = start
    out = []
    for j in range(9):
        A = LORD_SEQ[(k + j) % 9]
        ln = (end - start) * DASHA_YRS[A] / 120.0
        out.append((A, t, t + ln)); t += ln
    return out


def current_dasha(jd_birth, moon_lon, jd_now):
    for L, s, e in dasha_table(jd_birth, moon_lon):
        if s <= jd_now < e:
            for A, s2, e2 in antardashas(L, s, e):
                if s2 <= jd_now < e2:
                    return (L, s, e), (A, s2, e2)
    return None, None


def jd_to_date(jd):
    z = int(jd + 0.5); f = jd + 0.5 - z
    a = z if z < 2299161 else z + 1 + int((z - 1867216.25) / 36524.25) - int(int((z - 1867216.25) / 36524.25) / 4)
    b = a + 1524; c = int((b - 122.1) / 365.25); d = int(365.25 * c); e = int((b - d) / 30.6001)
    day = b - d - int(30.6001 * e)
    mo = e - 1 if e < 14 else e - 13
    y = c - 4716 if mo > 2 else c - 4715
    return _dt.date(y, mo, max(1, day))


def _mon_year(jd):
    return jd_to_date(jd).strftime("%b %Y")


# ------------------------------------------------------------------ doshas and yogas
def doshas(c):
    out = []
    h = c["house"]["Mars"]
    moon_h = (c["sign"]["Mars"] - c["sign"]["Moon"]) % 12 + 1
    if h in (1, 2, 4, 7, 8, 12):
        note = "Mars is in the %s house from the lagna" % _ord(h)
        if c["sign"]["Mars"] in (0, 7, 9) or dignity("Mars", c["sign"]["Mars"]):
            note += ", but it is in a strong sign, which softens it"
        out.append("Kuja (Mangal) dosha: " + note + ". It matters mainly in marriage matching; a partner with a similar placement balances it.")
    elif moon_h in (1, 2, 4, 7, 8, 12):
        out.append("Mild Kuja dosha: Mars is in the %s house from the Moon, a lighter form." % _ord(moon_h))
    r = c["pos"]["Rahu"]
    inside = 0
    for p in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
        if (c["pos"][p] - r) % 360 < 180:
            inside += 1
    if inside in (0, 7):
        out.append("Kala Sarpa yoga: all seven planets lie on one side of the Rahu-Ketu axis. It gives a life of intense effort with late, sudden rises; Naga worship and steady karma are the classical answers.")
    return out


def yogas(c):
    out = []
    s, h = c["sign"], c["house"]
    if (s["Jupiter"] - s["Moon"]) % 12 in (0, 3, 6, 9):
        out.append("Gajakesari yoga: Jupiter is in a kendra from the Moon, giving good name, wisdom and the support of respected people.")
    if s["Sun"] == s["Mercury"]:
        out.append("Budhaditya yoga: Sun and Mercury together sharpen intellect, speech and reputation.")
    if s["Moon"] == s["Mars"]:
        out.append("Chandra-Mangala yoga: Moon with Mars gives earning drive and enterprise.")
    kendra = (1, 4, 7, 10)
    names = {"Mars": "Ruchaka", "Mercury": "Bhadra", "Jupiter": "Hamsa", "Venus": "Malavya", "Saturn": "Sasa"}
    for p, n in names.items():
        if h[p] in kendra and dignity(p, s[p]) in ("exalted", "in its own sign"):
            out.append("%s yoga (one of the Pancha Mahapurusha yogas): %s is strong in a kendra, marking real distinction in its field." % (n, p))
    lords = {i: RASI_LORD[(c["lagna"] + i - 1) % 12] for i in range(1, 13)}
    for kh in (1, 4, 7, 10):
        for th in (5, 9):
            a, b = lords[kh], lords[th]
            if a != b and h[a] == h[b]:
                out.append("Raja yoga: the lord of the %s house (%s) joins the lord of the %s house (%s), a classical combination for rise and authority." % (_ord(kh), a, _ord(th), b))
                return out
    return out


def _ord(n):
    return "%d%s" % (n, "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


# ------------------------------------------------------------------ transits
def transit_note(c, jd_now):
    ms = c["sign"]["Moon"]
    sat = sign_of(sidereal("Saturn", jd_now))
    jup = sign_of(sidereal("Jupiter", jd_now))
    rel = (sat - ms) % 12
    lines = []
    if rel in (11, 0, 1):
        phase = {11: "the first phase (Saturn in the 12th from your Moon)", 0: "the middle phase (Saturn over your Moon)", 1: "the last phase (Saturn in the 2nd from your Moon)"}[rel]
        lines.append("Sade Sati is running, %s: a testing seven-and-a-half-year stretch for health, money and patience, remembered as the time Saturn teaches discipline." % phase)
    elif rel == 7:
        lines.append("Ashtama Shani: Saturn is in the 8th from your Moon, so go slowly on risks and health.")
    elif rel == 3:
        lines.append("Kantaka Shani: Saturn is in the 4th from your Moon; home, vehicles and peace of mind need care.")
    else:
        lines.append("Saturn is in %s, the %s from your Moon, with no Sade Sati right now." % (RASI[sat], _ord(rel + 1)))
    jr = (jup - ms) % 12 + 1
    good = jr in (2, 5, 7, 9, 11)
    lines.append("Jupiter is in %s, the %s from your Moon, which is %s." % (RASI[jup], _ord(jr), "a favourable transit that supports growth and luck" if good else "a neutral-to-testing transit; keep expectations steady"))
    return lines


# ------------------------------------------------------------------ readings
def _planet_line(c, p):
    s = c["sign"][p]
    d = dignity(p, s)
    return "%s in %s (%s) in the %s house%s%s" % (p, RASI[s], RASI_ML[s], _ord(c["house"][p]), " and retrograde" if c["retro"][p] and p not in ("Rahu", "Ketu") else "", (", " + d) if d else "")


def topic_reading(c, houses, topic, karaka=None):
    parts = []
    for hn in houses:
        sg = (c["lagna"] + hn - 1) % 12
        lord = RASI_LORD[sg]
        lh = c["house"][lord]
        d = dignity(lord, c["sign"][lord])
        occ = [p for p in PLANETS if c["house"][p] == hn]
        txt = "Your %s house (%s) is %s, ruled by %s, which sits in the %s house%s, so %s gets tied to %s." % (
            _ord(hn), HOUSE[hn - 1].split(",")[0], RASI[sg], lord, _ord(lh), (", " + d) if d else "", topic, HOUSE[lh - 1])
        if occ:
            txt += " %s there brings %s." % (" and ".join(occ), "; ".join(NATURE[p] for p in occ))
        if hn in (3, 6, 8, 12) and lh in (6, 8, 12) and False:
            pass
        parts.append(txt)
    if karaka:
        parts.append("The natural significator %s is %s." % (karaka, _planet_line(c, karaka).replace(karaka + " in ", "in ", 1)))
    return " ".join(parts)


TOPICS = {
    "career": ([10, 6], "career and status", "Saturn"), "marriage": ([7], "marriage and partnership", "Venus"),
    "wealth": ([2, 11], "money and savings", "Jupiter"), "health": ([1, 6], "health and vitality", "Sun"),
    "education": ([4, 5], "studies and learning", "Mercury"), "children": ([5], "children", "Jupiter"),
    "property": ([4], "property and home", "Mars"), "foreign": ([12, 9], "foreign travel and settling abroad", "Rahu"),
    "spiritual": ([9, 12], "spiritual growth", "Ketu"), "luck": ([9], "fortune and dharma", "Jupiter")}


def gita_line(L):
    return {"Saturn": "As the Gita teaches, do your duty without clinging to the result (karma yoga).",
            "Rahu": "Remember Krishna's counsel to Arjuna: clear the confusion with steady knowledge before acting.",
            "Ketu": "The Gita's advice of letting go of attachment fits this period.",
            "Mars": "Turn the fire into dharma-led action, as Arjuna did once his doubt was cleared.",
            "Jupiter": "Honour your teachers, as Arjuna honoured Krishna and Drona.",
            "Sun": "Lead with duty, not ego.", "Moon": "Keep the mind steady; the Gita calls the mind both friend and foe.",
            "Mercury": "Let speech be truthful, pleasant and beneficial.", "Venus": "Enjoy, but keep the middle path."}[L]


# ------------------------------------------------------------------ parsing birth details
MONTHS = {m: i + 1 for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
MONTHS.update({"jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12})


def parse_date(t):
    t = t.lower()
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]+(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")[a-z]*[\s\-/.,]+(\d{4})\b", t)
    if m: return int(m.group(3)), MONTHS[m.group(2)], int(m.group(1))
    m = re.search(r"\b(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")[a-z]*[\s\-/.,]+(\d{1,2})(?:st|nd|rd|th)?[\s\-/.,]+(\d{4})\b", t)
    if m: return int(m.group(3)), MONTHS[m.group(1)], int(m.group(2))
    m = re.search(r"\b(\d{1,2})[\-/.](\d{1,2})[\-/.](\d{4})\b", t)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if b > 12 and a <= 12: a, b = b, a
        return y, b, a
    m = re.search(r"\b(\d{4})[\-/.](\d{1,2})[\-/.](\d{1,2})\b", t)
    if m: return int(m.group(1)), int(m.group(2)), int(m.group(3))
    return None


def parse_time(t):
    t = t.lower()
    m = re.search(r"\b(\d{1,2})\s*[:.]\s*(\d{2})\s*(a\.?m\.?|p\.?m\.?)?", t)
    if m:
        h, mi, ap = int(m.group(1)), int(m.group(2)), (m.group(3) or "")
    else:
        m = re.search(r"\b(\d{1,2})\s*(a\.?m\.?|p\.?m\.?|o'?clock)", t)
        if not m: return None
        h, mi, ap = int(m.group(1)), 0, m.group(2)
    if ap.startswith("p") and h < 12: h += 12
    if ap.startswith("a") and h == 12: h = 0
    if re.search(r"\b(?:night|midnight)\b", t) and not ap and h == 12: h = 0
    if re.search(r"\b(?:evening|afternoon)\b", t) and not ap and h < 12: h += 12
    if 0 <= h < 24 and 0 <= mi < 60: return h, mi
    return None


def parse_birth(raw):
    """Pick whatever of date / time / place is in the sentence."""
    out = {}
    d = parse_date(raw)
    if d: out["date"] = list(d)
    rest = re.sub(r"\b\d{1,2}(?:st|nd|rd|th)?[\s\-/.,]+[a-z]+[\s\-/.,]+\d{4}\b|\b\d{1,2}[\-/.]\d{1,2}[\-/.]\d{4}\b", " ", raw.lower())
    t = parse_time(rest)
    if t: out["time"] = list(t)
    p = find_place(raw)
    if p: out["place"] = [p[0], p[1], p[2], p[3]]
    return out


def _fields_missing(b):
    miss = []
    if "date" not in b: miss.append("date of birth")
    if "time" not in b: miss.append("time of birth")
    if "place" not in b: miss.append("place of birth")
    return miss


def _name_from(raw):
    m = re.search(r"\b(?:for|of|with|and)\s+(?:my\s+)?(wife|husband|son|daughter|mother|father|brother|sister|friend|girlfriend|boyfriend|partner|[a-z]{3,12})\b(?!\s+(?:today|now|this|time|place|birth|star))", raw.lower())
    if m and m.group(1) not in ("me", "my", "birth", "the", "date", "time", "place", "today", "this", "next", "year"):
        return m.group(1)
    m = re.search(r"\bmy\s+(wife|husband|son|daughter|mother|father|brother|sister|friend|girlfriend|boyfriend|partner)(?:'s|s)?\b", raw.lower())
    return m.group(1) if m else "me"


# ------------------------------------------------------------------ intents
_TRIG = re.compile(r"\b(astrolog\w*|jyoti?s\w*|jyothi?s\w*|jathak\w*|jaatak\w*|horoscope|kundali|kundli|janma ?kundali|rasi|raasi|nakshatra\w*|nakshathra\w*|my star|lagna\w*|dasha|dosham?|"
                   r"graha\w*|panchang\w*|panchangam|birth details|birth chart|natal|zodiac|sade ?sati|sadesati|mangal\w*|kuja\w*|porutham|matching|gemstone|rahu ?kal\w*|tithi|"
                   r"gulika|yamagand\w*|muhurt\w*|navamsa|janma|jenma|vedic|my future|chart say)\b", re.I)


def is_astro(raw):
    t = raw.lower()
    if _TRIG.search(t): return True
    if parse_date(t) and re.search(r"\b(?:born|birth|dob)\b", t): return True
    if _profile("me") and len(t.split()) <= 9 and (_topic_of(t) or re.search(r"\b(?:remed\w*|this year|next year|my chart|my future|my luck|my fate)\b", t)) \
            and re.search(r"\b(?:my|will i|when will|should i|for me|about me)\b|^(?:career|marriage|wealth|health|education|remedy|remedies|this year|next year)\b", t):
        return True
    return False


def _topic_of(t):
    t = t.lower()
    for key, rx in (("career", r"career|job|work|profession|promotion|business"), ("marriage", r"marri|wedding|spouse|wife|husband|love|relationship|partner"),
                    ("wealth", r"wealth|money|finance|income|rich|savings|earn"), ("health", r"health|illness|disease|fit"),
                    ("education", r"educat|study|studies|exam|college|learning"), ("children", r"child|kids|baby|son|daughter"),
                    ("property", r"property|house|home|land|vehicle|flat"), ("foreign", r"foreign|abroad|overseas|gulf|settle|visa"),
                    ("spiritual", r"spiritual|moksha|meditat|dharma"), ("luck", r"luck|fortune|destiny|fate")):
        if re.search(r"\b(?:" + rx + r")", t): return key
    return None


def parse(raw):
    t = " ".join(raw.lower().replace("?", " ").replace("!", " ").split())
    st = _load()
    if st.get("pending") and not re.match(r"^(?:cancel|stop|never ?mind|forget it)\b", t):
        b = parse_birth(raw)
        if b:
            return {"kind": "jy_birth", "fields": b, "name": st["pending"].get("name", "me")}
    if not is_astro(raw): return None
    b = parse_birth(raw)
    nm = _name_from(raw)
    if b and re.search(r"\b(?:birth details|my birth|born|dob|date of birth|save|store|remember|set)\b", t):
        return {"kind": "jy_birth", "fields": b, "name": nm}
    if re.search(r"\b(?:porutham|matching|compatib|match)\b", t):
        return {"kind": "jy_match", "name": nm if nm != "me" else "", "fields": b}
    if re.search(r"\b(?:birth details|my birth|date of birth|enter.*birth|add.*birth|astrology)\b", t) and not re.search(r"\b(?:what|tell|predict|read|rasi|star|chart)\b", t):
        return {"kind": "jy_ask", "name": nm}
    topic = _topic_of(t)
    if re.search(r"\b(?:panchang\w*|tithi|rahu ?kal\w*|today.*(?:star|nakshatra|day)|gulika|yamagand\w*)\b", t) and not re.search(r"\bmy (?:star|rasi)\b", t):
        return {"kind": "jy_panchang"}
    for key, rx in (("rasi", r"\b(?:rasi|raasi|moon sign|zodiac|sun sign)\b"), ("nakshatra", r"\b(?:nakshatra\w*|nakshathra\w*|my star|janma nakshatra|birth star)\b"),
                    ("lagna", r"\b(?:lagna\w*|ascendant|rising sign)\b"), ("dasha", r"\b(?:dasha|dasa|mahadasha|antardasha|bhukti|running period)\b"),
                    ("dosha", r"\b(?:dosh\w*|mangal\w*|kuja\w*|kala ?sarpa|sade ?sati|sadesati|yoga\w*)\b"), ("remedy", r"\b(?:gemstone|remed\w*|mantra|stone|parihara\w*)\b"),
                    ("today", r"\b(?:today|this week|this month|now|transit|gochar\w*)\b"), ("year", r"\b(?:this year|next year|coming year|2027|2026|yearly|annual)\b"),
                    ("chart", r"\b(?:chart|kundali|kundli|horoscope|jathakam|jaatakam|planet positions|grahanila|graha nila)\b"),
                    ("full", r"\b(?:full reading|complete|everything|all about|tell me all|my future|life)\b")):
        if re.search(rx, t):
            if key in ("today", "year") and topic: break
            return {"kind": "jy_read", "what": key, "name": nm, "topic": topic}
    if topic:
        return {"kind": "jy_read", "what": "topic", "topic": topic, "name": nm}
    return {"kind": "jy_read", "what": "full", "name": nm, "topic": None}


# ------------------------------------------------------------------ high level
def _profile(name):
    st = _load()
    return st.get("profiles", {}).get(name) or (st.get("profiles", {}).get("me") if name == "me" else None)


def _chart_for(p, now=None):
    y, mo, d = p["date"]; hh, mm = p["time"]; _, lat, lon, tz = p["place"]
    jd = birth_jd(y, mo, d, hh, mm, tz)
    return chart(jd, lat, lon), jd


def _now_jd(now=None):
    n = now or _dt.datetime.utcnow()
    return julian_day(n.year, n.month, n.day, n.hour + n.minute / 60.0)


def store_birth(fields, name):
    st = _load()
    pend = st.get("pending")
    prof = dict(st.get("profiles", {}).get(name) or {})
    if pend and pend.get("name") == name: prof.update(pend.get("have", {}))
    prof.update(fields)
    miss = _fields_missing(prof)
    if miss:
        st["pending"] = {"name": name, "have": prof}
        _save(st)
        return "Got it. I still need your " + " and ".join(miss) + ".", False
    st.setdefault("profiles", {})[name] = prof
    st["pending"] = None
    _save(st)
    return None, True


def _hello(prof, name):
    c, jd = _chart_for(prof)
    ms, mn = c["sign"]["Moon"], nak_of(c["pos"]["Moon"])
    who = "your" if name == "me" else "%s's" % name
    return ("Saved. %s moon sign is %s (%s), birth star %s (%s) pada %d, and the rising sign is %s (%s). Ask me about career, marriage, dasha, doshas, remedies, today, or a full reading." % (
        who.capitalize(), RASI_ML[ms], RASI[ms], NAK_ML[mn[0]], NAK[mn[0]], mn[1], RASI_ML[c["lagna"]], RASI[c["lagna"]]))


def reading(what, name="me", topic=None, now=None):
    p = _profile(name)
    if not p:
        st = _load(); st["pending"] = {"name": name, "have": {}}; _save(st)
        return "I need the birth details first. Tell me the date of birth, time of birth and place of birth."
    c, jd = _chart_for(p)
    jdn = _now_jd(now)
    ms = c["sign"]["Moon"]; ni, npd = nak_of(c["pos"]["Moon"]); lg = c["lagna"]
    (mdL, mds, mde), (adL, ads, ade) = current_dasha(jd, c["pos"]["Moon"], jdn)
    pre = "" if name == "me" else "For %s. " % name

    if what == "rasi":
        return pre + "Your Moon sign (rasi) is %s, %s, ruled by %s. %s" % (RASI_ML[ms], RASI[ms], RASI_LORD[ms], "The Moon is %s." % dignity("Moon", ms) if dignity("Moon", ms) else "")
    if what == "nakshatra":
        return pre + "Your birth star is %s, %s, pada %d, ruled by %s: %s." % (NAK_ML[ni], NAK[ni], npd, LORD_SEQ[ni % 9], NAK_TRAIT[ni])
    if what == "lagna":
        return pre + "Your lagna (ascendant) is %s, %s, ruled by %s: %s." % (RASI_ML[lg], RASI[lg], RASI_LORD[lg], LAGNA_TRAIT[lg])
    if what == "dasha":
        if not mdL: return "I couldn't work out the running dasha."
        nxt = [x for x in dasha_table(jd, c["pos"]["Moon"]) if x[1] >= mde][:1]
        return pre + "You are in the %s mahadasha until %s, and the %s antardasha until %s. The %s dasha is %s. %s%s" % (
            mdL, _mon_year(mde), adL, _mon_year(ade), mdL, DASHA_TEXT[mdL], gita_line(mdL),
            (" Next comes %s from %s." % (nxt[0][0], _mon_year(nxt[0][1]))) if nxt else "")
    if what == "dosha":
        ds, ys = doshas(c), yogas(c)
        tn = transit_note(c, jdn)
        out = (ds or ["No major dosha shows in the chart."]) + ys[:3] + tn[:1]
        return pre + " ".join(out)
    if what == "remedy":
        lord = RASI_LORD[lg]
        g = REMEDY[lord]
        extra = REMEDY[mdL] if mdL and mdL != lord else None
        s = "For your %s lagna the classical stone is for its lord %s: %s, worn on %s, with the mantra %s. Also %s." % (RASI[lg], lord, g[0], g[1], g[2], g[3])
        if extra: s += " For the running %s dasha: %s, and %s." % (mdL, extra[2], extra[3])
        return pre + s + " Please consult a trusted astrologer before wearing any stone."
    if what in ("today", "year"):
        tn = transit_note(c, jdn)
        s = " ".join(tn)
        if mdL: s += " You are running %s-%s: %s." % (mdL, adL, DASHA_TEXT[adL])
        return pre + s
    if what == "chart":
        bits = ["%s %s" % (pl, RASI_ML[c["sign"][pl]]) for pl in PLANETS]
        return pre + "Lagna %s. " % RASI_ML[lg] + ", ".join(bits) + ". The planets sit in the houses " + ", ".join("%s %d" % (pl, c["house"][pl]) for pl in PLANETS) + "."
    if what == "topic" and topic:
        hs, nm, kar = TOPICS[topic]
        s = topic_reading(c, hs, nm, kar)
        if mdL: s += " Timing: the %s-%s period is %s." % (mdL, adL, DASHA_TEXT[adL])
        return pre + s
    # full reading
    mn = nak_of(c["pos"]["Moon"])
    parts = ["Lagna %s (%s): %s." % (RASI_ML[lg], RASI[lg], LAGNA_TRAIT[lg]),
             "Moon in %s (%s), star %s pada %d: %s." % (RASI_ML[ms], RASI[ms], NAK_ML[mn[0]], mn[1], NAK_TRAIT[mn[0]])]
    s10 = topic_reading(c, [10], "career")
    parts.append(s10)
    parts.append(topic_reading(c, [7], "marriage"))
    if mdL: parts.append("Running period %s-%s until %s: %s. %s" % (mdL, adL, _mon_year(ade), DASHA_TEXT[mdL], gita_line(mdL)))
    ds = doshas(c) + yogas(c)[:2]
    if ds: parts.append(" ".join(ds))
    parts.append(transit_note(c, jdn)[0])
    return pre + " ".join(parts)


# ------------------------------------------------------------------ panchang (today)
TITHI = ["Pratipada", "Dwitiya", "Tritiya", "Chaturthi", "Panchami", "Shashthi", "Saptami", "Ashtami", "Navami", "Dashami", "Ekadashi", "Dwadashi",
         "Trayodashi", "Chaturdashi", "Purnima"]
VARA = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
RAHU_SLOT = {"Monday": 2, "Tuesday": 7, "Wednesday": 5, "Thursday": 6, "Friday": 4, "Saturday": 3, "Sunday": 8}
YAMA_SLOT = {"Monday": 4, "Tuesday": 3, "Wednesday": 2, "Thursday": 1, "Friday": 7, "Saturday": 6, "Sunday": 5}


def tithi_info(jd):
    el = (tropical("Moon", jd) - tropical("Sun", jd)) % 360
    n = int(el // 12)
    paksha = "Shukla" if n < 15 else "Krishna"
    idx = n % 15
    name = "Amavasya" if n == 29 else TITHI[idx]
    return paksha, name


def sunrise_sunset(lat, lon, tz, date):
    n = date.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = 0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g) + 0.000907 * math.sin(2 * g)
    ha = math.degrees(math.acos(max(-1, min(1, math.cos(math.radians(90.833)) / (math.cos(lat * D2R) * math.cos(decl)) - math.tan(lat * D2R) * math.tan(decl)))))
    rise = 720 - 4 * (lon + ha) - eqt + tz * 60
    sett = 720 - 4 * (lon - ha) - eqt + tz * 60
    return rise, sett


def _hm(mins):
    mins = int(round(mins)) % 1440
    h, m = divmod(mins, 60)
    return "%d:%02d %s" % (h % 12 or 12, m, "am" if h < 12 else "pm")


def panchang(place=None, now=None):
    pl = place or (3.0,)
    lat, lon, tz = 10.5276, 76.2144, 5.5
    pname = "Thrissur"
    p = _profile("me")
    if p: pname, lat, lon, tz = p["place"][0].title(), p["place"][1], p["place"][2], p["place"][3]
    n = now or (_dt.datetime.utcnow() + _dt.timedelta(hours=tz))
    jd = julian_day(n.year, n.month, n.day, n.hour + n.minute / 60.0 - tz)
    paksha, tith = tithi_info(jd)
    ni, pada = nak_of(sidereal("Moon", jd))
    vara = VARA[n.weekday()]
    rise, sett = sunrise_sunset(lat, lon, tz, n.date())
    slot = (sett - rise) / 8.0
    r0 = rise + (RAHU_SLOT[vara] - 1) * slot
    y0 = rise + (YAMA_SLOT[vara] - 1) * slot
    return "Today, %s: tithi %s %s, star %s (%s). Sunrise about %s, sunset %s. Rahu kalam %s to %s, Yamagandam %s to %s. Times are for %s." % (
        vara, paksha, tith, NAK_ML[ni], NAK[ni], _hm(rise), _hm(sett), _hm(r0), _hm(r0 + slot), _hm(y0), _hm(y0 + slot), pname)


# ------------------------------------------------------------------ compatibility (Ashtakoota, 36 points)
_VARNA = [1, 2, 3, 0, 1, 2, 3, 0, 1, 2, 3, 0]  # rasi -> varna rank (higher = better)  Brahmin=3 .. Shudra=0
_VASHYA = ["chatushpada", "chatushpada", "manava", "jalachara", "vanachara", "manava", "manava", "keeta", "manava", "chatushpada", "manava", "jalachara"]
_GANA = ["deva", "manushya", "rakshasa", "manushya", "deva", "manushya", "deva", "deva", "rakshasa", "rakshasa", "manushya", "manushya", "deva", "rakshasa",
         "deva", "rakshasa", "deva", "rakshasa", "rakshasa", "manushya", "manushya", "deva", "rakshasa", "rakshasa", "manushya", "manushya", "deva"]
_NADI = ["adi", "madhya", "antya", "antya", "madhya", "adi", "adi", "madhya", "antya", "antya", "madhya", "adi", "adi", "madhya", "antya", "antya", "madhya", "adi",
         "adi", "madhya", "antya", "antya", "madhya", "adi", "adi", "madhya", "antya"]
_YONI = ["horse", "elephant", "sheep", "serpent", "serpent", "dog", "cat", "sheep", "cat", "rat", "rat", "cow", "buffalo", "tiger", "buffalo", "tiger", "deer",
         "deer", "dog", "monkey", "mongoose", "monkey", "lion", "horse", "lion", "cow", "elephant"]
_ENEMY_YONI = {frozenset(x) for x in (("cow", "tiger"), ("elephant", "lion"), ("horse", "buffalo"), ("dog", "deer"), ("serpent", "mongoose"), ("monkey", "sheep"), ("cat", "rat"))}
_FRIEND = {"Sun": ("Moon", "Mars", "Jupiter"), "Moon": ("Sun", "Mercury"), "Mars": ("Sun", "Moon", "Jupiter"), "Mercury": ("Sun", "Venus"),
           "Jupiter": ("Sun", "Moon", "Mars"), "Venus": ("Mercury", "Saturn"), "Saturn": ("Mercury", "Venus")}
_ENEMY = {"Sun": ("Venus", "Saturn"), "Moon": (), "Mars": ("Mercury",), "Mercury": ("Moon",), "Jupiter": ("Mercury", "Venus"), "Venus": ("Sun", "Moon"), "Saturn": ("Sun", "Moon", "Mars")}


def _maitri(a, b):
    la, lb = RASI_LORD[a], RASI_LORD[b]
    if la == lb: return 5
    fa, fb = lb in _FRIEND[la], la in _FRIEND[lb]
    ea, eb = lb in _ENEMY[la], la in _ENEMY[lb]
    if fa and fb: return 5
    if (fa and not ea and not eb) or (fb and not ea and not eb): return 4
    if not ea and not eb: return 3
    if (fa or fb): return 1.5
    if ea and eb: return 0
    return 0.5


def ashtakoota(moon_a, moon_b):
    """moon_a is the groom (or first person), moon_b the bride. Returns (points, notes)."""
    ra, rb = sign_of(moon_a), sign_of(moon_b)
    na, nb = nak_of(moon_a)[0], nak_of(moon_b)[0]
    pts, notes = 0.0, []
    v = 1 if _VARNA[ra] >= _VARNA[rb] else 0; pts += v
    va = {"chatushpada": 0, "manava": 1, "jalachara": 2, "vanachara": 3, "keeta": 4}
    s = 2 if _VASHYA[ra] == _VASHYA[rb] else 1 if abs(va[_VASHYA[ra]] - va[_VASHYA[rb]]) == 1 else 0; pts += s
    t1 = (nb - na) % 27 % 9 + 1; t2 = (na - nb) % 27 % 9 + 1
    tara = (1.5 if t1 not in (3, 5, 7) else 0) + (1.5 if t2 not in (3, 5, 7) else 0); pts += tara
    ya, yb = _YONI[na], _YONI[nb]
    y = 4 if ya == yb else 0 if frozenset((ya, yb)) in _ENEMY_YONI else 2; pts += y
    gm = _maitri(ra, rb); pts += gm
    ga, gb = _GANA[na], _GANA[nb]
    g = 6 if ga == gb else 5 if {ga, gb} == {"deva", "manushya"} else 1 if "rakshasa" in (ga, gb) and "deva" in (ga, gb) and False else 0 if "rakshasa" in (ga, gb) else 6
    pts += g
    d = (rb - ra) % 12 + 1
    bh = 0 if d in (2, 12, 5, 9, 6, 8) else 7; pts += bh
    nd = 0 if _NADI[na] == _NADI[nb] else 8; pts += nd
    notes.append("Nadi %s" % ("clash (same nadi), a classical concern" if nd == 0 else "agrees (different nadi)"))
    notes.append("Gana %s and %s" % (ga, gb))
    notes.append("Bhakoot %s" % ("is unfavourable" if bh == 0 else "is good"))
    notes.append("Graha maitri %s" % ("is strong" if gm >= 4 else "is average" if gm >= 3 else "is weak"))
    return pts, notes


def match(name_a, name_b):
    pa, pb = _profile(name_a or "me"), _profile(name_b)
    if not pa or not pb:
        missing = [n for n, p in ((name_a or "me", pa), (name_b, pb)) if not p]
        return "I need the birth details of %s first. Say for example: save birth details for wife, 12 March 1996, 6:30 am, Thrissur." % " and ".join(missing)
    ca, _ = _chart_for(pa); cb, _ = _chart_for(pb)
    pts, notes = ashtakoota(ca["pos"]["Moon"], cb["pos"]["Moon"])
    verdict = "excellent" if pts >= 28 else "good" if pts >= 21 else "acceptable" if pts >= 18 else "weak"
    ma = [d for d in doshas(ca) if d.startswith("Kuja")]; mb = [d for d in doshas(cb) if d.startswith("Kuja")]
    kuja = " Both charts carry Kuja dosha, which balances out." if ma and mb else (" One chart has Kuja dosha and the other does not; classical advice is to look at this closely." if ma or mb else " Neither chart has Kuja dosha.")
    return "Compatibility by the 36-point ashtakoota method: %s out of 36, which is %s. %s.%s Traditional matching is one input; character, values and understanding count for more." % (
        ("%g" % pts), verdict, ". ".join(notes), kuja)


NOTE = "(Jyotisham is a traditional belief system, not a science; treat this as guidance for reflection.)"


def handle(raw):
    """Entry point for brain.py: returns text to say, or None when the sentence is not about astrology."""
    try:
        a = parse(raw)
    except Exception:
        return None
    if not a:
        return None
    try:
        k = a["kind"]
        if k == "jy_birth":
            nm = a.get("name") or "me"
            msg, done = store_birth(a["fields"], nm)
            if not done:
                return msg
            return _hello(_profile(nm), nm) + " " + NOTE
        if k == "jy_ask":
            st = _load(); st["pending"] = {"name": a.get("name") or "me", "have": {}}; _save(st)
            return "Tell me the date of birth, time of birth and place of birth, for example: 12 March 1996, 6:30 am, Thrissur."
        if k == "jy_panchang":
            return panchang()
        if k == "jy_match":
            nm = a.get("name") or ""
            if not nm:
                return "Whose compatibility? Say for example: porutham with wife, after saving her birth details."
            return match("me", nm)
        if k == "jy_read":
            return reading(a["what"], a.get("name") or "me", a.get("topic")) + (" " + NOTE if a["what"] in ("full", "topic") else "")
    except Exception:
        return "I couldn't work that chart out. Please repeat the date, time and place of birth."
    return None
