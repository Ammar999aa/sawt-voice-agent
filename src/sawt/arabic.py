"""Arabic text normalization for matching.

Normalized text is only used for comparison (search, matching names). Original
text is always kept for display and for TTS.
"""

import re

# Harakat, dagger alef, tatweel. The menu has none of these; they are stripped
# for caller text, which comes from STT output and from the LLM's tool arguments.
_TASHKEEL = re.compile(r"[ً-ْٰـ]")
_LETTERS = str.maketrans({
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ة": "ه",
    "ى": "ي",
    "ؤ": "و",
    "ئ": "ي",
})
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
_NON_WORD = re.compile(r"[^\w]+")

# Clitic prefixes stripped from tokens, longest first: "بالجبن" -> "جبن".
_PREFIXES = ("وال", "بال", "فال", "كال", "لل", "ال")


def normalize(text: str) -> str:
    """Fold spelling variants, digits and case so equivalent text compares equal."""
    text = _TASHKEEL.sub("", text)
    text = text.translate(_LETTERS).translate(_DIGITS).lower()
    text = _NON_WORD.sub(" ", text)
    return " ".join(text.split())


def strip_prefix(token: str) -> str:
    for p in _PREFIXES:
        if token.startswith(p) and len(token) - len(p) >= 2:
            return token[len(p):]
    return token


def tokens(text: str) -> list[str]:
    return [strip_prefix(t) for t in normalize(text).split()]


def variants(token: str) -> tuple[str, ...]:
    """Readings of a token to try when matching.

    A leading و is often the conjunction "and" ("كبسة وحمص"), but some words
    start with a real و (ورق، وجبة، وردية). Rather than guess, return both
    readings and let the matcher keep whichever fits better.
    """
    if token.startswith("و") and len(token) >= 3:
        return (token, token[1:])
    return (token,)
