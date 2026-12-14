"""Delivery zones: what the caller says about their location -> branch, fee, ETA.

Locations are resolved by neighborhood name, not by address or coordinates.
Street and building details are kept as free-text delivery notes elsewhere.
"""

import json
from dataclasses import dataclass
from decimal import Decimal
from enum import Enum
from pathlib import Path

from rapidfuzz import fuzz

from sawt.arabic import strip_prefix, tokens

DEFAULT_ZONES_PATH = Path(__file__).resolve().parents[2] / "data" / "zones.json"

# Place names are short and differ by a letter or two, so fuzzy matching is
# stricter than menu search and only used for longer words.
_FUZZY_THRESHOLD = 90
_FUZZY_MIN_LEN = 5


class ZoneDataError(ValueError):
    pass


@dataclass(frozen=True)
class Branch:
    id: str
    name_ar: str
    city: str
    address_ar: str


@dataclass(frozen=True)
class Zone:
    id: str
    name_ar: str
    city: str
    branch_id: str  # serving branch, or nearest branch for pickup when not deliverable
    deliverable: bool
    fee: Decimal | None
    eta_min: int | None
    eta_max: int | None


class Status(str, Enum):
    FOUND = "found"
    AMBIGUOUS = "ambiguous"
    CITY_NOT_SERVED = "city_not_served"
    UNKNOWN = "unknown"

# Ambiguous: the caller named more than one neighborhood.
# The difference between the last two is that city-not-served has to match the list of common cities in zones.json
# whereas UNKNOWN is any other response

@dataclass(frozen=True)
class LocationResult:
    status: Status
    zone: Zone | None = None
    candidates: tuple[Zone, ...] = ()
    city_mentioned: str | None = None  # a not-served city's name, for the reply


class Zones:
    def __init__(self, branches: dict[str, Branch], zones: list[Zone],
                 names: dict[str, list[tuple[str, ...]]],
                 not_served: dict[tuple[str, ...], str]):
        self.branches = branches
        self.zones = {z.id: z for z in zones}
        self._names = names            # zone id -> normalized name variants
        self._not_served = not_served  # normalized name -> display name

    @classmethod
    def load(cls, path: Path | str = DEFAULT_ZONES_PATH,
             branch_ids: tuple[str, ...] | None = None) -> "Zones":
        """Load and validate. Pass the menu's branch ids to check both files agree."""
        with open(path, encoding="utf-8") as f:
            data = json.load(f)

        branches = {bid: Branch(bid, b["name_ar"], b["city"], b["address_ar"])
                    for bid, b in data["branches"].items()}
        if branch_ids is not None and set(branches) != set(branch_ids):
            raise ZoneDataError(f"branches {sorted(branches)} != menu branches {sorted(branch_ids)}")

        cities = set(data["cities"])
        not_served = {tuple(tokens(n)): n for n in data["cities_not_served"]}
        tiers = data["tiers"]

        zones, names, seen = [], {}, {}
        for z in data["zones"]:
            zid = z["id"]
            if zid in names:
                raise ZoneDataError(f"duplicate zone id {zid}")
            if z["branch"] not in branches:
                raise ZoneDataError(f"{zid}: unknown branch {z['branch']}")
            if z["city"] not in cities:
                raise ZoneDataError(f"{zid}: unknown city {z['city']}")
            if branches[z["branch"]].city != z["city"]:
                raise ZoneDataError(f"{zid}: branch {z['branch']} is in another city")
            tier = z["tier"]
            if tier is not None and tier not in tiers:
                raise ZoneDataError(f"{zid}: unknown tier {tier}")

            variants = [tuple(tokens(n)) for n in [z["name_ar"], *z["aliases"]]]
            for v in variants:
                # Names must be unique across all cities: the same neighborhood
                # name in two cities is not supported yet.
                other = seen.setdefault(v, zid)
                if other != zid:
                    raise ZoneDataError(f"{zid} and {other} share the name {' '.join(v)}")
            names[zid] = variants

            t = tiers[tier] if tier else None
            zones.append(Zone(
                id=zid, name_ar=z["name_ar"], city=z["city"], branch_id=z["branch"],
                deliverable=t is not None,
                fee=Decimal(str(t["fee_sar"])) if t else None,
                eta_min=t["eta_min"] if t else None,
                eta_max=t["eta_max"] if t else None,
            ))
        return cls(branches, zones, names, not_served)

    def resolve(self, text: str) -> LocationResult:
        """Find the neighborhood the caller named, anywhere in what they said."""
        words = tokens(text)

        other_city = next((name for v, name in self._not_served.items() if _contains(words, v)), None)
        if other_city:
            return LocationResult(Status.CITY_NOT_SERVED, city_mentioned=other_city)

        # Also read each word without an attached ب / ل / و: "بحطين" (in Hittin), "لأبحر".
        readings = (words, [_drop_preposition(w) for w in words])
        matches = [self.zones[zid] for zid, variants in self._names.items()
                   if any(_contains(ws, v) for v in variants for ws in readings)]

        if len(matches) == 1:
            return LocationResult(Status.FOUND, zone=matches[0])
        if len(matches) > 1:
            return LocationResult(Status.AMBIGUOUS, candidates=tuple(matches))
        return LocationResult(Status.UNKNOWN)


def _drop_preposition(word: str) -> str:
    """"بحطين" -> "حطين". Only an extra reading: the original word is always tried too."""
    if word[:1] in ("ب", "ل", "و") and len(word) >= 4:
        return strip_prefix(word[1:])  # "بالروضة" is already handled; "بأبحر" -> "ابحر"
    return word


def _contains(words: list[str], name: tuple[str, ...]) -> bool:
    """True if the name's words appear in order in `words`.

    Single long words may also match with a small spelling difference.
    """
    n = len(name)
    if any(tuple(words[i:i + n]) == name for i in range(len(words) - n + 1)):
        return True
    if n == 1 and len(name[0]) >= _FUZZY_MIN_LEN:
        return any(len(w) >= _FUZZY_MIN_LEN and fuzz.ratio(w, name[0]) >= _FUZZY_THRESHOLD
                   for w in words)
    return False
