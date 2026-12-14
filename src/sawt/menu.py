"""Menu loading, validation and search.

The CSV has one row per (item, option). Item fields repeat on every row of the
item; the loader rebuilds item -> option groups -> options and checks the data
is consistent before anything uses it.
"""

import csv
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from rapidfuzz import fuzz

from sawt.arabic import normalize, tokens, variants

DEFAULT_MENU_PATH = Path(__file__).resolve().parents[2] / "data" / "restaurant-menu-complex.csv"

_AVAIL_PREFIX = "available_"


class MenuDataError(ValueError):
    pass


@dataclass(frozen=True)
class Option:
    id: str
    name_ar: str
    name_en: str
    price_delta: Decimal


@dataclass(frozen=True)
class OptionGroup:
    id: str
    name_ar: str
    required: bool
    min_select: int
    max_select: int
    options: tuple[Option, ...]

    def option(self, option_id: str) -> Option | None:
        return next((o for o in self.options if o.id == option_id), None)


@dataclass(frozen=True)
class MenuItem:
    id: str
    name_ar: str
    name_en: str
    category_id: str
    category_ar: str
    base_price: Decimal
    branches: frozenset[str]
    option_groups: tuple[OptionGroup, ...]

    def group(self, group_id: str) -> OptionGroup | None:
        return next((g for g in self.option_groups if g.id == group_id), None)

    def available_at(self, branch_id: str) -> bool:
        return branch_id in self.branches


@dataclass(frozen=True)
class SearchResult:
    item: MenuItem
    score: float
    available: bool | None  # None when no branch was given


# --- search ------------------------------------------------------------------

_MATCH_THRESHOLD = 80  # rapidfuzz ratio (0-100) for two tokens to count as the same word
_MIN_SCORE = 0.5

# Words callers say that the menu spells differently: Saudi spellings and brand names.
# Each maps to the menu's own words, so the normal scoring does the rest.
_ALIASES = {
    "برقر": "برجر", "برغر": "برجر",
    "جمبري": "روبيان",
    "شاهي": "شاي",
    "مويه": "مياه", "ماي": "مياه",
    "بطاطا": "بطاطس",
    "بيبسي": "مشروب غازي", "ببسي": "مشروب غازي", "كولا": "مشروب غازي",
    "سفن": "مشروب غازي", "ميرندا": "مشروب غازي",
}
_ALIAS_TOKENS = {tokens(k)[0]: tuple(tokens(v)) for k, v in _ALIASES.items()}


def _expand(words: list[str]) -> list[str]:
    """Replace alias words with the menu's words: "بيبسي" and "وبيبسي" -> "مشروب", "غازي"."""
    out = []
    for w in words:
        alias = next((_ALIAS_TOKENS[r] for r in variants(w) if r in _ALIAS_TOKENS), None)
        out.extend(alias or (w,))
    return out


def _token_similarity(a: str, b: str) -> float:
    """0..1 similarity between two normalized tokens."""
    if a == b:
        return 1.0
    if min(len(a), len(b)) <= 3:  # short words: fuzzy matching is too loose
        return 0.0
    best = fuzz.ratio(a, b)
    return best / 100 if best >= _MATCH_THRESHOLD else 0.0


def _best(token: str, candidates: list[str]) -> float:
    return max((_token_similarity(token, c) for c in candidates), default=0.0)


# --- menu --------------------------------------------------------------------

class Menu:
    def __init__(self, items: dict[str, MenuItem], branches: tuple[str, ...]):
        self.items = items
        self.branches = branches
        self._names = {
            item.id: [tokens(item.name_ar), tokens(item.name_en)]
            for item in items.values()
        }

    @classmethod
    def load(cls, path: Path | str = DEFAULT_MENU_PATH) -> "Menu":
        with open(path, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        if not rows:
            raise MenuDataError(f"{path}: no rows")
        branches = tuple(
            c.removeprefix(_AVAIL_PREFIX) for c in rows[0] if c.startswith(_AVAIL_PREFIX)
        )
        return cls(_build_items(rows, branches), branches)

    def get(self, item_id: str) -> MenuItem | None:
        return self.items.get(item_id)

    def search(self, query: str, branch: str | None = None, limit: int = 5) -> list[SearchResult]:
        """Rank items by how much of their name the query contains.

        Score = share of the item's name words found in the query (best of its
        Arabic and English names). Extra words in the query (ابي، لو سمحت، large,
        a stutter) don't lower it, so a whole caller sentence finds the same dish
        as a short query. Ties are broken by how many query words the name
        explains: "حمص لحم" puts حمص باللحم ahead of حمص.
        Unavailable items are still returned (flagged) so the agent can say so.
        """
        # Each query word with its possible readings, e.g. "وحمص" -> ("وحمص", "حمص")
        q = [variants(t) for t in _expand(tokens(query)) if not t.isdigit()]
        if not q:
            return []
        q_flat = [v for readings in q for v in readings]
        results = []
        for item in self.items.values():
            names = self._names[item.id]
            all_tokens = [t for name in names for t in name]
            item_cov = max(sum(_best(t, q_flat) for t in name) / len(name) for name in names)
            # A query word counts once, by its best-matching reading
            query_cov = sum(max(_best(v, all_tokens) for v in readings) for readings in q) / len(q)
            if item_cov >= _MIN_SCORE:
                available = item.available_at(branch) if branch else None
                results.append((query_cov, SearchResult(item, round(item_cov, 3), available)))
        results.sort(key=lambda r: (-r[1].score, -r[0], r[1].item.id))
        return [r for _, r in results[:limit]]


def _build_items(rows: list[dict], branches: tuple[str, ...]) -> dict[str, MenuItem]:
    item_rows: dict[str, list[dict]] = {}
    for row in rows:
        item_rows.setdefault(row["item_id"], []).append(row)

    item_fields = ("item_name_ar", "item_name_en", "category_id", "category_ar", "base_price_sar",
                   *(_AVAIL_PREFIX + b for b in branches))
    group_fields = ("option_group_name_ar", "option_group_required",
                    "option_group_min_select", "option_group_max_select")

    items = {}
    for item_id, rs in item_rows.items():
        first = rs[0]
        for r in rs:
            for f in item_fields:
                if r[f] != first[f]:
                    raise MenuDataError(f"{item_id}: '{f}' differs between rows")
        base = Decimal(first["base_price_sar"])

        groups: dict[str, list[dict]] = {}
        for r in rs:
            groups.setdefault(r["option_group_id"], []).append(r)

        option_groups = []
        for group_id, grs in groups.items():
            g0 = grs[0]
            for r in grs:
                for f in group_fields:
                    if r[f] != g0[f]:
                        raise MenuDataError(f"{item_id}/{group_id}: '{f}' differs between rows")
            options = []
            for r in grs:
                delta = Decimal(r["option_price_delta_sar"])
                if base + delta != Decimal(r["item_price_with_option_sar"]):
                    raise MenuDataError(
                        f"{item_id}/{group_id}/{r['option_id']}: base + delta != item_price_with_option"
                    )
                options.append(Option(r["option_id"], r["option_name_ar"], r["option_name_en"], delta))
            ids = [o.id for o in options]
            if len(ids) != len(set(ids)):
                raise MenuDataError(f"{item_id}/{group_id}: duplicate option ids")

            required = _parse_bool(g0["option_group_required"], f"{item_id}/{group_id}")
            lo, hi = int(g0["option_group_min_select"]), int(g0["option_group_max_select"])
            if not (0 <= lo <= hi <= len(options)) or hi < 1:
                raise MenuDataError(f"{item_id}/{group_id}: bad min/max {lo}/{hi} for {len(options)} options")
            if required != (lo >= 1):
                raise MenuDataError(f"{item_id}/{group_id}: required={required} but min_select={lo}")
            option_groups.append(
                OptionGroup(group_id, g0["option_group_name_ar"], required, lo, hi, tuple(options))
            )

        items[item_id] = MenuItem(
            id=item_id,
            name_ar=first["item_name_ar"],
            name_en=first["item_name_en"],
            category_id=first["category_id"],
            category_ar=first["category_ar"],
            base_price=base,
            branches=frozenset(
                b for b in branches if _parse_bool(first[_AVAIL_PREFIX + b], f"{item_id}/{b}")
            ),
            option_groups=tuple(option_groups),
        )
    return items


def _parse_bool(value: str, where: str) -> bool:
    if value == "true":
        return True
    if value == "false":
        return False
    raise MenuDataError(f"{where}: expected true/false, got {value!r}")
