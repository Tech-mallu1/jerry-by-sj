import tempfile
import jyotish as j


def _fresh():
    j.init(tempfile.mktemp())


def test_ephemeris_j2000():
    jd = j.julian_day(2000, 1, 1, 12)
    assert abs(j.tropical("Sun", jd) - 280.46) < 0.2
    assert abs(j.tropical("Moon", jd) - 223.3) < 0.8
    assert abs(j.tropical("Jupiter", jd) - 25.25) < 0.5
    assert abs(j.tropical("Saturn", jd) - 40.4) < 0.5


def test_flow_and_reading():
    _fresh()
    assert "date of birth" in j.handle("I want astrology")
    r = j.handle("12 March 1996, 6:30 am, Thrissur")
    assert "Vrischikam" in r
    assert "Thriketta" in j.handle("what is my star")
    assert "mahadasha" in j.handle("my dasha")
    assert "10th house" in j.handle("career")
    assert j.handle("open youtube") is None


def test_partial_birth_asks_missing():
    _fresh()
    r = j.handle("my date of birth is 5 May 1990")
    assert "time of birth" in r and "place of birth" in r
    assert "Saved" in j.handle("4:15 pm kochi")


def test_panchang_and_match():
    _fresh()
    assert "Rahu kalam" in j.handle("today panchang")
    j.handle("save birth details 12 March 1996, 6:30 am, Thrissur")
    j.handle("birth details for wife 3 June 1998, 9:10 pm, Kochi")
    assert "out of 36" in j.handle("porutham with wife")


def test_jobhunt_parse():
    import jobhunt as h
    assert h.parse("apply for jobs")["apply"] is True
    assert h.parse("update my resume on naukri") == {"kind": "job_hunt", "site": "naukri", "apply": False}
    assert h.parse("apply on linkedin")["site"] == "linkedin"
    assert h.parse("show my resume") is None
    assert h.parse("what is the weather") is None
