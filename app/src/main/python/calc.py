"""Spoken maths: "1+3", "what is 15 percent of 2400", "square root of 144", "two hundred times twelve", "1.5 lakh divided by 12"."""
import ast
import math
import operator
import re

_ONES = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
         "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
         "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_BIG = {"hundred": 100, "thousand": 1000, "lakh": 100000, "lakhs": 100000, "lac": 100000, "crore": 10000000, "crores": 10000000,
        "million": 1000000, "billion": 1000000000}
_W = set(_ONES) | set(_TENS) | set(_BIG) | {"and", "point"}

_FILLER = re.compile(r"^(?:jerry\s+|eda\s+)?(?:please\s+)?(?:can you\s+)?(?:calculate|compute|solve|evaluate|work out|find|tell me|what(?:'s|s| is| are)?|how much (?:is|are)|answer|do the maths?|math)\s+(?:the\s+)?(?:value of\s+|result of\s+|answer (?:of|to)\s+|sum of\s+)?", re.I)


def _words_to_numbers(t):
    toks = t.split()
    out, i = [], 0
    while i < len(toks):
        w = toks[i]
        if w in _BIG and out and re.fullmatch(r"[\d.]+", out[-1]):          # "1.5 lakh": keep for the multiplier rule
            out.append(w); i += 1; continue
        if w in _ONES or w in _TENS or w in _BIG:
            j, total, cur, seen = i, 0, 0, False
            while j < len(toks) and (toks[j] in _ONES or toks[j] in _TENS or toks[j] in _BIG or (toks[j] == "and" and j + 1 < len(toks) and (toks[j + 1] in _ONES or toks[j + 1] in _TENS) and seen)):
                x = toks[j]
                if x == "and":
                    j += 1; continue
                if x in _ONES: cur += _ONES[x]
                elif x in _TENS: cur += _TENS[x]
                else:
                    if x == "hundred": cur = max(cur, 1) * 100
                    else: total += max(cur, 1) * _BIG[x]; cur = 0
                seen = True
                j += 1
            val = total + cur
            if j + 1 < len(toks) and toks[j] == "point" and toks[j + 1] in _ONES:      # "two point five"
                k, frac = j + 1, ""
                while k < len(toks) and toks[k] in _ONES and _ONES[toks[k]] < 10:
                    frac += str(_ONES[toks[k]]); k += 1
                out.append(("%d.%s" % (val, frac)) if frac else str(val)); i = k; continue
            out.append(str(val)); i = j
        else:
            out.append(w); i += 1
    return " ".join(out)


_REPL = [
    (r"([\d.]+)\s*(?:lakhs?|lacs?)\b", r"(\1*100000)"), (r"([\d.]+)\s*crores?\b", r"(\1*10000000)"),
    (r"([\d.]+)\s*thousand\b", r"(\1*1000)"), (r"([\d.]+)\s*million\b", r"(\1*1000000)"), (r"([\d.]+)\s*billion\b", r"(\1*1000000000)"),
    (r"\bsquare root of\s+([\d.]+)", r"sqrt(\1)"), (r"\broot of\s+([\d.]+)", r"sqrt(\1)"), (r"\bcube root of\s+([\d.]+)", r"cbrt(\1)"),
    (r"([\d.]+)\s*(?:squared)\b", r"(\1)**2"), (r"([\d.]+)\s*cubed\b", r"(\1)**3"),
    (r"\bfactorial of\s+(\d+)", r"fact(\1)"), (r"(\d+)\s*factorial\b", r"fact(\1)"),
    (r"([\d.]+)\s*(?:percent|per cent|%)\s*of\s*([\d.]+)", r"(\1/100*\2)"),
    (r"\bhalf of\s*([\d.]+)", r"(\1/2)"), (r"\bdouble of\s*([\d.]+)", r"(\1*2)"),
    (r"\bto the power(?: of)?\b|\braised to\b|\bpower\b|\^", "**"),
    (r"\bdivided by\b|\bdivide by\b|\bover\b|÷", "/"),
    (r"\bmultiplied by\b|\bmultiply by\b|\btimes\b|\binto\b|×|(?<=\d)\s*x\s*(?=\d)", "*"),
    (r"\bplus\b|\badd\b|\badded to\b", "+"), (r"\bminus\b|\bsubtract\b|\bless\b|\btake away\b", "-"),
    (r"\bmodulo\b|\bmod\b|\bremainder\b", "%"),
    (r"\bopen bracket\b|\bbracket open\b", "("), (r"\bclose bracket\b|\bbracket close\b", ")"),
]


def _pct_adjust(e):
    """'200 + 10%' -> 200 * (1 + 10/100), like a pocket calculator."""
    e = re.sub(r"([\d.)]+)\s*\+\s*([\d.]+)\s*%", r"\1*(1+\2/100)", e)
    e = re.sub(r"([\d.)]+)\s*-\s*([\d.]+)\s*%", r"\1*(1-\2/100)", e)
    return re.sub(r"([\d.]+)\s*%(?!\s*[\d(])", r"(\1/100)", e)


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow,
        ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv, ast.USub: operator.neg, ast.UAdd: operator.pos}
_FN = {"sqrt": math.sqrt, "cbrt": lambda x: math.copysign(abs(x) ** (1 / 3), x), "fact": lambda x: math.factorial(int(x))}


def _ev(n):
    if isinstance(n, ast.Expression): return _ev(n.body)
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)): return n.value
    if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
        a, b = _ev(n.left), _ev(n.right)
        if isinstance(n.op, ast.Pow) and (abs(b) > 1000 or abs(a) > 1e12): raise ValueError("too big")
        return _OPS[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS: return _OPS[type(n.op)](_ev(n.operand))
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FN and len(n.args) == 1:
        a = _ev(n.args[0])
        if n.func.id == "fact" and not 0 <= a <= 170: raise ValueError("too big")
        return _FN[n.func.id](a)
    raise ValueError("no")


def fmt(v):
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")): return None
        if abs(v - round(v)) < 1e-9 and abs(v) < 1e15: v = int(round(v))
        else:
            s = ("%.6f" % v).rstrip("0").rstrip(".")
            return s
    return "{:,}".format(v) if abs(v) >= 10000 else str(v)


def solve(raw):
    """(spoken question, answer) or None when it isn't maths."""
    t = " ".join((raw or "").lower().replace(",", " ").split()) if not re.search(r"\d,\d{3}", raw or "") else re.sub(r"(?<=\d),(?=\d{3})", "", (raw or "").lower())
    t = " ".join(t.split()).strip(" ?.!=")
    if not t or re.search(r"\d{1,4}[/-]\d{1,2}[/-]\d{1,4}|\d:\d\d|\b\d{8,}\b", t):
        return None
    had_filler = bool(_FILLER.match(t))
    t = _FILLER.sub("", t)
    t = re.sub(r"\b(?:equals?|is equal to|equal to)\b.*$", "", t).strip()
    q = t
    t = _words_to_numbers(t)
    for rx, rep in _REPL:
        t = re.sub(rx, rep, t)
    t = t.replace("=", "").replace(" and ", " + ") if re.search(r"\d\s+and\s+\d", t) else t.replace("=", "")
    t = _pct_adjust(t)
    if re.search(r"[a-z]", re.sub(r"\b(?:sqrt|cbrt|fact)\b", "", t)):
        return None
    if not re.search(r"\d", t) or not re.search(r"[-+*/%]|sqrt|cbrt|fact", t):
        return None
    if re.fullmatch(r"[\d\s.]+", t) or re.fullmatch(r"-?\d[\d.]*", t.strip()):
        return None
    if not had_filler and not re.search(r"[+\-*/^%]|\*\*", raw or "") and not re.search(r"\d", raw or "") and False:
        return None
    t = re.sub(r"(?<=\d)\s+(?=\()", "*", t)
    t = re.sub(r"(?<=\))\s*(?=\d)", "*", t)
    try:
        v = _ev(ast.parse(t.strip(), mode="eval"))
    except ZeroDivisionError:
        return (q, "ZERO")
    except Exception:
        return None
    s = fmt(v)
    return (q, s) if s is not None else None


def say(raw, ml=False):
    r = solve(raw)
    if not r:
        return None
    q, a = r
    if a == "ZERO":
        return "നൂൽ കൊണ്ട് ഹരിക്കാൻ കഴിയില്ല." if False else ("പൂജ്യം കൊണ്ട് ഹരിക്കാൻ കഴിയില്ല." if ml else "You can't divide by zero.")
    q = re.sub(r"\s*\*\s*", " times ", q); q = re.sub(r"\s*/\s*", " divided by ", q)
    q = re.sub(r"\s*\+\s*", " plus ", q); q = re.sub(r"(?<=\d)\s*-\s*(?=\d)", " minus ", q)
    return ("ഉത്തരം %s" % a) if ml else ("%s is %s." % (q.strip(), a))
