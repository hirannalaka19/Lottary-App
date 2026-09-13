"""Zodiac signs: canonical order, Sinhala names, and icon extraction.

NLB names the sign in English inside the results table ("LEO").
DLB only shows a picture, so the sign has to be read from the image
file name (".../1483600391vushchika.png" -> Scorpio).

Anything that cannot be recognised raises, so a wrong sign can never be
printed silently.
"""
from __future__ import annotations

import re
import unicodedata

# Canonical order, matching the 12 cells of the NLB sprite images/zodiacs.png.
ORDER = [
    "ARIES", "TAURUS", "GEMINI", "CANCER", "LEO", "VIRGO",
    "LIBRA", "SCORPIO", "SAGITTARIUS", "CAPRICORN", "AQUARIUS", "PISCES",
]

# Sinhala names, as printed on the sheet (they also appear on the NLB sprite).
SINHALA = {
    "ARIES": "මේෂ",
    "TAURUS": "වෘෂභ",
    "GEMINI": "මිථුන",
    "CANCER": "කටක",
    "LEO": "සිංහ",
    "VIRGO": "කන්‍යා",
    "LIBRA": "තුලා",
    "SCORPIO": "වෘශ්චික",
    "SAGITTARIUS": "ධනු",
    "CAPRICORN": "මකර",
    "AQUARIUS": "කුම්භ",
    "PISCES": "මීන",
}

SYMBOL = dict(zip(ORDER, "♈♉♊♋♌♍♎♏♐♑♒♓"))

# Romanised Sinhala spellings used in DLB image file names, plus the
# usual English spellings.  Keys are already normalised (lowercase, no
# separators).
_ALIASES: dict[str, str] = {}


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text)
    return re.sub(r"[^a-z]", "", text.lower())


def _alias(sign: str, *spellings: str) -> None:
    for sp in spellings:
        _ALIASES[_norm(sp)] = sign


_alias("ARIES", "aries", "mesha", "mesa", "meshaya", "mes")
_alias("TAURUS", "taurus", "vrushabha", "vushabha", "vrishabha", "vurshabha",
       "vrushaba", "wrushabha", "vrusabha", "wushaba")
_alias("GEMINI", "gemini", "mithuna", "mithun", "mituna")
_alias("CANCER", "cancer", "kataka", "katak", "kataka")
_alias("LEO", "leo", "sinha", "sinhaya", "singha")
_alias("VIRGO", "virgo", "kanya", "kanya", "kanyawa", "kanyaa")
_alias("LIBRA", "libra", "thula", "thulaa", "tula", "thulawa")
_alias("SCORPIO", "scorpio", "scorpion", "vushchika", "vrushchika", "wrushchika",
       "vrishchika", "vushchik", "vruschika")
_alias("SAGITTARIUS", "sagittarius", "dhanu", "danu", "dhanus")
_alias("CAPRICORN", "capricorn", "makara", "makar", "makaraya")
_alias("AQUARIUS", "aquarius", "kumbha", "kumba", "kumbhaya")
_alias("PISCES", "pisces", "meena", "meen", "mina", "meenaya")


class UnknownZodiac(ValueError):
    pass


def canonical(text: str) -> str:
    """Turn any English or romanised-Sinhala spelling into a canonical sign."""
    key = _norm(text or "")
    if key in _ALIASES:
        return _ALIASES[key]
    # DLB file names look like "1483600391vushchika.png": strip digits/extension.
    stem = re.sub(r"\.[a-z]+$", "", (text or "").strip().lower())
    stem = re.sub(r"^\d+", "", stem)
    key = _norm(stem)
    if key in _ALIASES:
        return _ALIASES[key]
    for alias, sign in _ALIASES.items():
        if len(alias) >= 4 and alias in key:
            return sign
    raise UnknownZodiac(
        f"Unrecognised zodiac sign {text!r}. Add the spelling to _ALIASES in lotto/zodiac.py."
    )


def from_image_url(url: str) -> str:
    """Canonical sign from a DLB zodiac image URL."""
    return canonical(url.rsplit("/", 1)[-1])


def sinhala(sign: str) -> str:
    return SINHALA[sign]


def index(sign: str) -> int:
    return ORDER.index(sign)
