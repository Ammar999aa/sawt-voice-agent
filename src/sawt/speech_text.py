"""Turn the agent's reply into text for TTS: numbers become spoken Saudi Arabic.

The LLM writes numbers as digits (the prompt asks for that) and this code says
them, so a price or order ID can't be misread by the LLM or the TTS model:

    "المجموع 52 ريال"        -> "المجموع اثنين وخمسين ريال"
    "رقم الطلب 198328"       -> "رقم الطلب واحد تسعة ثمانية ثلاثة اثنين ثمانية"
    "التوصيل 10 ريال"        -> "التوصيل عشرة ريالات"

Rules:
- 5 or more digits (order IDs, phone numbers) are read digit by digit.
- Other numbers become words in the form used in Saudi speech ("اثنين وخمسين").
- Riyals and minutes take the counted form: 1 ريال واحد, 2 ريالين, 3-10 ريالات, 11+ ريال.

The word forms (especially the teens) are a choice to check by ear in the TTS
test: some TTS models may read the formal forms better.
"""

import re

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

_ONES = ["صفر", "واحد", "اثنين", "ثلاثة", "أربعة", "خمسة", "ستة", "سبعة", "ثمانية", "تسعة", "عشرة",
         "احدعش", "اثنعش", "ثلاثطعش", "اربعطعش", "خمسطعش", "ستطعش", "سبعطعش", "ثمانطعش", "تسعطعش"]
_TENS = {2: "عشرين", 3: "ثلاثين", 4: "أربعين", 5: "خمسين", 6: "ستين", 7: "سبعين", 8: "ثمانين", 9: "تسعين"}
_HUNDREDS = {1: "مية", 2: "ميتين", 3: "ثلاثمية", 4: "أربعمية", 5: "خمسمية",
             6: "ستمية", 7: "سبعمية", 8: "ثمانمية", 9: "تسعمية"}
# Counted thousands use the short form: ثلاث آلاف, not ثلاثة آلاف.
_SHORT = {3: "ثلاث", 4: "أربع", 5: "خمس", 6: "ست", 7: "سبع", 8: "ثمان", 9: "تسع", 10: "عشر"}

_DIGIT_BY_DIGIT_FROM = 5  # numbers with this many digits or more are IDs

# Counted forms: (one, two, three to ten, eleven and up)
_UNITS = {
    "riyal": ("ريال واحد", "ريالين", "ريالات", "ريال"),
    "minute": ("دقيقة وحدة", "دقيقتين", "دقايق", "دقيقة"),
}
_UNIT_WORDS = re.compile(r"(\d+)\s*(?:(ريال(?:ات|اً|ا)?|ر\.س)|(دقيقة|دقيقه|دقايق|دقائق))")
_LONG = re.compile(rf"\d{{{_DIGIT_BY_DIGIT_FROM},}}")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def to_speech(text: str) -> str:
    text = text.translate(_AR_DIGITS)
    text = _LONG.sub(lambda m: " ".join(_ONES[int(d)] for d in m.group()), text)
    text = _UNIT_WORDS.sub(_counted, text)
    return _NUMBER.sub(lambda m: _decimal_words(m.group()), text)


def number_words(n: int) -> str:
    """0 <= n < 1,000,000 in words, e.g. 136 -> "مية وستة وثلاثين"."""
    if not 0 <= n < 1_000_000:
        raise ValueError(f"out of range: {n}")
    if n < 20:
        return _ONES[n]
    parts = []
    thousands, n = divmod(n, 1000)
    if thousands:
        parts.append(_thousands(thousands))
    hundreds, n = divmod(n, 100)
    if hundreds:
        parts.append(_HUNDREDS[hundreds])
    if n:
        parts.append(_below_100(n))
    return " و".join(parts)


def _below_100(n: int) -> str:
    if n < 20:
        return _ONES[n]
    tens, ones = divmod(n, 10)
    return f"{_ONES[ones]} و{_TENS[tens]}" if ones else _TENS[tens]


def _thousands(k: int) -> str:
    if k == 1:
        return "ألف"
    if k == 2:
        return "ألفين"
    if k <= 10:
        return f"{_SHORT[k]} آلاف"
    return f"{number_words(k)} ألف"


def _counted(m: re.Match) -> str:
    n = int(m.group(1))
    one, two, few, many = _UNITS["riyal" if m.group(2) else "minute"]
    if n == 1:
        return one
    if n == 2:
        return two
    return f"{number_words(n)} {few if 3 <= n <= 10 else many}"


def _decimal_words(text: str) -> str:
    whole, _, fraction = text.partition(".")
    words = number_words(int(whole))
    if fraction:
        words += " فاصلة " + " ".join(_ONES[int(d)] for d in fraction)
    return words
