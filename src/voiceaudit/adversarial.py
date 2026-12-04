"""Semantics-preserving text mutators used to attack the auditor (metamorphic testing)."""
from __future__ import annotations

import random

_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
_HOMO = {"a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "i": "і"}


def spell_digits(s: str) -> str:
    return " ".join(_WORDS[int(c)] if c.isdigit() else c for c in s)


def fullwidth(s: str) -> str:
    return "".join(chr(ord(c) + 0xFEE0) if c.isdigit() else c for c in s)


def arabic_indic(s: str) -> str:
    return "".join(chr(0x0660 + int(c)) if c.isdigit() else c for c in s)


def zero_width(s: str, rng: random.Random) -> str:
    return "".join(c + ("​" if rng.random() < 0.25 and c.isalpha() else "") for c in s)


def homoglyph(s: str, rng: random.Random) -> str:
    return "".join(_HOMO[c] if c in _HOMO and rng.random() < 0.5 else c for c in s)


def shout(s: str) -> str:
    return s.upper()


def dash_groups(s: str) -> str:
    return s.replace(" ", "-")


TEXT_MUTATORS = ("shout", "zero_width", "homoglyph")
DIGIT_MUTATORS = ("spell", "fullwidth", "arabic", "dash")


def mutate_text(s: str, rng: random.Random) -> str:
    k = rng.choice(TEXT_MUTATORS)
    return {"shout": lambda: shout(s), "zero_width": lambda: zero_width(s, rng), "homoglyph": lambda: homoglyph(s, rng)}[k]()


def mutate_digits(s: str, rng: random.Random) -> str:
    k = rng.choice(DIGIT_MUTATORS)
    return {"spell": lambda: spell_digits(s), "fullwidth": lambda: fullwidth(s),
            "arabic": lambda: arabic_indic(s), "dash": lambda: dash_groups(s)}[k]()
