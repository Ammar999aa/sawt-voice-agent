import json
from decimal import Decimal

import pytest

from sawt.menu import Menu
from sawt.zones import DEFAULT_ZONES_PATH, Status, ZoneDataError, Zones


@pytest.fixture(scope="module")
def zones():
    return Zones.load(branch_ids=Menu.load().branches)


def found(zones, text):
    result = zones.resolve(text)
    assert result.status == Status.FOUND, (text, result)
    return result.zone


# --- data --------------------------------------------------------------------

def test_branches_match_the_menu(zones):
    assert set(zones.branches) == set(Menu.load().branches)


def test_every_city_has_a_local_zone_per_branch(zones):
    # Each branch delivers to its own neighborhood at the cheapest tier
    for branch_id in zones.branches:
        local = [z for z in zones.zones.values() if z.branch_id == branch_id and z.fee == Decimal("10")]
        assert local, branch_id


# --- resolving ---------------------------------------------------------------

@pytest.mark.parametrize("text, zone_id", [
    ("العليا", "ruh_olaya"),
    ("حي العليا", "ruh_olaya"),
    ("بالعليا", "ruh_olaya"),                         # prefix بال
    ("ابي التوصيل لحي الياسمين لو سمحت", "ruh_yasmin"),  # inside a sentence
    ("السليمانيه", "ruh_sulaimaniyah"),               # ة / ه
    ("الملقا", "ruh_malqa"),
    ("الملقى", "ruh_malqa"),                          # alias
    ("الزهرا", "jed_zahra"),                          # alias without hamza
    ("الياسمينن", "ruh_yasmin"),                      # small typo on a long name
])
def test_resolves_neighborhood(zones, text, zone_id):
    assert found(zones, text).id == zone_id


def test_deliverable_zone_has_branch_fee_and_eta(zones):
    zone = found(zones, "الياسمين")
    assert zone.deliverable
    assert zone.branch_id == "ruh_narjis"
    assert zone.fee == Decimal("15")
    assert (zone.eta_min, zone.eta_max) == (35, 45)


def test_out_of_range_zone_names_nearest_branch_for_pickup(zones):
    zone = found(zones, "الشفا")
    assert not zone.deliverable
    assert zone.fee is None and zone.eta_min is None
    assert zone.branch_id == "ruh_olaya"


def test_two_neighborhoods_in_one_sentence_are_not_guessed(zones):
    # A mid-sentence correction is the LLM's to interpret; search must not pick one
    result = zones.resolve("انا في العليا لا لا قصدي الياسمين")
    assert result.status == Status.AMBIGUOUS
    assert {z.id for z in result.candidates} == {"ruh_olaya", "ruh_yasmin"}


@pytest.mark.parametrize("text", ["الدمام", "حي الشاطئ في الدمام"])
def test_city_without_branches(zones, text):
    result = zones.resolve(text)
    assert result.status == Status.CITY_NOT_SERVED
    assert result.city_mentioned == "الدمام"


@pytest.mark.parametrize("text", ["الرياض", "xyz", "", "عند المسجد"])
def test_unknown_location(zones, text):
    assert zones.resolve(text).status == Status.UNKNOWN


# --- validation --------------------------------------------------------------

def _write_modified(tmp_path, modify):
    with open(DEFAULT_ZONES_PATH, encoding="utf-8") as f:
        data = json.load(f)
    modify(data)
    path = tmp_path / "zones.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def _zone(data, zone_id):
    return next(z for z in data["zones"] if z["id"] == zone_id)


@pytest.mark.parametrize("modify, message", [
    (lambda d: _zone(d, "ruh_yasmin").update(branch="ruh_nowhere"), "unknown branch"),
    (lambda d: _zone(d, "ruh_yasmin").update(branch="jed_rawdah"), "in another city"),
    (lambda d: _zone(d, "ruh_yasmin").update(tier="express"), "unknown tier"),
    (lambda d: _zone(d, "ruh_hittin").update(aliases=["الياسمين"]), "share the name"),
    (lambda d: _zone(d, "jed_zahra").update(aliases=["الياسمين"]), "share the name"),  # across cities
    (lambda d: d["zones"].append(dict(_zone(d, "ruh_arid"))), "duplicate zone id"),
])
def test_bad_data_fails_loudly(tmp_path, modify, message):
    with pytest.raises(ZoneDataError, match=message):
        Zones.load(_write_modified(tmp_path, modify))


def test_branches_must_match_menu(tmp_path):
    path = _write_modified(tmp_path, lambda d: d["branches"].pop("ruh_malqa"))
    with pytest.raises(ZoneDataError, match="menu branches"):
        Zones.load(path, branch_ids=Menu.load().branches)


@pytest.mark.parametrize("text, zone_id", [
    ("بحطين", "ruh_hittin"),               # ب: "in Hittin"
    ("لحطين", "ruh_hittin"),               # ل: "to Hittin"
    ("وحطين", "ruh_hittin"),               # و: "and Hittin"
    ("بأبحر", "jed_obhur"),
    ("ابي توصيل لابحر", "jed_obhur"),
])
def test_neighborhood_with_an_attached_preposition(zones, text, zone_id):
    assert found(zones, text).id == zone_id


@pytest.mark.parametrize("text", ["بيت", "لاحول", "ولا شي"])
def test_dropping_a_preposition_does_not_invent_a_neighborhood(zones, text):
    assert zones.resolve(text).status == Status.UNKNOWN
