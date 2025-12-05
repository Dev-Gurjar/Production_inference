import re
from typing import List

URGENT_PATTERNS = [
    re.compile(r"\boutage\b", re.I),
    re.compile(r"\bno (?:internet|service)\b", re.I),
    re.compile(r"\b(emergency|fraud|fraudulent)\b", re.I)
]

def keyword_fallback(texts: List[str]):
    res = []
    for t in texts:
        urgent = any(p.search(t) for p in URGENT_PATTERNS)
        if urgent:
            res.append({"label": 1, "score": 0.9, "fallback": True})
        else:
            res.append({"label": 0, "score": 0.5, "fallback": True})
    return res
