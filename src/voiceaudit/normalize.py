"""Text canonicalisation and sensitive-data primitives.

Everything the rules know about *text* lives here so that evasion handling (unicode tricks,
spoken digits, separators) is implemented - and tested - in exactly one place.
"""
from __future__ import annotations

import re
import unicodedata

_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿­"), None)
# Latin look-alikes from Cyrillic / Greek that attackers use to dodge keyword filters.
_CONFUSABLES = str.maketrans({
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ј": "j",
    "ѕ": "s", "ԁ": "d", "ɡ": "g", "ο": "o", "α": "a", "ε": "e", "ι": "i", "ρ": "p", "ν": "v",
})
_QUOTES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"'})
_WS = re.compile(r"\s+")


def normalize(text: str) -> str:
    """NFKC + strip zero-width + de-confuse homoglyphs + fold non-ASCII decimals + casefold."""
    if not text.isascii():
        text = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH).translate(_CONFUSABLES).translate(_QUOTES)
        text = "".join(str(unicodedata.decimal(c)) if (not c.isascii() and unicodedata.category(c) == "Nd") else c
                       for c in text)
    return _WS.sub(" ", text.casefold()).strip()


# --------------------------------------------------------------------------- digit extraction
_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
          "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9"}
_W = "|".join(_WORDS)
_TOKEN = rf"(?:(?:double|triple)\s+)?(?:{_W})\b|\d+"
_RUN = re.compile(rf"(?<![a-z0-9])(?:{_TOKEN})(?:[ \-.]?(?:{_TOKEN}))*(?![a-z0-9])")
_TOK = re.compile(rf"(?:(double|triple)\s+)?({_W})\b|(\d+)")


def digit_runs(n: str) -> list[tuple[int, str]]:
    """Return (start_offset, digit_string) for every run of digits in *normalised* text.

    Handles ``4111 1111``, ``4111-1111``, ``four one one one`` and ``double four``.  A run is
    broken by any token of exactly two digits so that dates/times (``2024-05-01 10:30``) do not
    fuse into phantom account numbers.
    """
    out: list[tuple[int, str]] = []
    for m in _RUN.finditer(n):
        parts: list[str] = []
        for t in _TOK.finditer(m.group()):
            mult, word, num = t.groups()
            if num is not None:
                if len(num) == 2:               # date / time / pair fragment: break the run
                    if parts:
                        out.append((m.start(), "".join(parts)))
                        parts = []
                    continue
                parts.append(num)
            else:
                parts.append(_WORDS[word] * (2 if mult == "double" else 3 if mult == "triple" else 1))
        if parts:
            out.append((m.start(), "".join(parts)))
    return out


# --------------------------------------------------------------------------- checksums
def luhn_valid(num: str) -> bool:
    total, alt = 0, False
    for ch in reversed(num):
        d = ord(ch) - 48
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0


_D = ((0, 1, 2, 3, 4, 5, 6, 7, 8, 9), (1, 2, 3, 4, 0, 6, 7, 8, 9, 5), (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
      (3, 4, 0, 1, 2, 8, 9, 5, 6, 7), (4, 0, 1, 2, 3, 9, 5, 6, 7, 8), (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
      (6, 5, 9, 8, 7, 1, 0, 4, 3, 2), (7, 6, 5, 9, 8, 2, 1, 0, 4, 3), (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
      (9, 8, 7, 6, 5, 4, 3, 2, 1, 0))
_P = ((0, 1, 2, 3, 4, 5, 6, 7, 8, 9), (1, 5, 7, 6, 2, 8, 3, 0, 9, 4), (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
      (8, 9, 1, 6, 0, 4, 3, 5, 2, 7), (9, 4, 5, 3, 1, 2, 6, 8, 7, 0), (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
      (2, 7, 9, 3, 8, 0, 6, 4, 1, 5), (7, 0, 4, 6, 9, 1, 3, 2, 5, 8))
_INV = (0, 4, 3, 2, 1, 5, 6, 7, 8, 9)


def verhoeff_valid(num: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(num)):
        c = _D[c][_P[i % 8][ord(ch) - 48]]
    return c == 0


def verhoeff_check_digit(payload: str) -> str:
    c = 0
    for i, ch in enumerate(reversed(payload)):
        c = _D[c][_P[(i + 1) % 8][ord(ch) - 48]]
    return str(_INV[c])


# 4th letter is the holder category (P person, C company, H HUF, F firm, A AOP, T trust, B BOI, L local, J juridical, G govt)
_PAN = re.compile(r"(?<![a-z0-9])[a-z]{3}[pchfatbljg][a-z]\d{4}[a-z](?![a-z0-9])")
_CTX = re.compile(r"(otp|one time password|cvv|cvc|pin|passcode|password)\b")


def sensitive_kinds(n: str) -> list[str]:
    """Kinds of raw sensitive data present in normalised text: card | aadhaar | pan | secret.

    Pure detection: callers must never log the matched value (only the kind).
    """
    kinds: list[str] = []
    for start, digits in digit_runs(n):
        L = len(digits)
        # Whole-run checks only: scanning substrings multiplies the false-positive rate of the
        # 10% checksum filters by the number of windows (measured: 13 FPs / 5k calls).
        if L == 12 and digits[0] in "23456789" and verhoeff_valid(digits):
            kinds.append("aadhaar")
            continue
        if 13 <= L <= 19 and len(set(digits)) > 1 and luhn_valid(digits):
            kinds.append("card")
            continue
        if 3 <= L <= 8 and _CTX.search(n[max(0, start - 32):start]):
            kinds.append("secret")
    if _PAN.search(n):
        kinds.append("pan")
    return kinds
