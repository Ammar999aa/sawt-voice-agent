"""Tool layer, no LLM: the journeys from the brief replayed as tool calls."""

import json

import pytest

from sawt.menu import Menu
from sawt.tools import Session, call_tool, to_json, tool_schemas
from sawt.zones import Zones

MENU = Menu.load()
ZONES = Zones.load(branch_ids=MENU.branches)

KABSA = {"item_id": "rice_01", "quantity": 1,
         "options": {"portion": ["single"], "rice": ["original"], "spice_level": ["mild"]}}
SHAKSHUKA = {"item_id": "breakfast_01", "options": {"portion": ["regular"], "bread": ["tamees"]}}


@pytest.fixture
def s():
    return Session(MENU, ZONES)


def call(session, name, **args):
    result = call_tool(session, name, json.dumps(args, ensure_ascii=False))
    json.loads(to_json(result))  # every result must be JSON-serializable
    return result


def test_schemas_are_valid_openai_tools():
    schemas = tool_schemas()
    assert len(schemas) == 12
    for t in schemas:
        assert t["type"] == "function"
        assert t["function"]["description"]
        assert t["function"]["parameters"]["type"] == "object"


# --- the tool layer never raises, and failures change nothing ---------------------

@pytest.mark.parametrize("name, raw, error", [
    ("add_item", "{not json", "bad_arguments"),
    ("add_item", '{"quantity": 2}', "bad_arguments"),            # item_id missing
    ("set_service", '{"service": "drive-thru"}', "bad_arguments"),
    ("add_item", '{"item_id": "rice_01", "quantity": "lots"}', "bad_arguments"),
    ("make_pizza", "{}", "unknown_tool"),
])
def test_bad_calls_return_errors(s, name, raw, error):
    result = call_tool(s, name, raw)
    assert result == {**result, "ok": False, "error": error}
    assert s.order.rev == 0


def test_rejected_change_returns_details_and_changes_nothing(s):
    r = call(s, "add_item", item_id="rice_01", options={"portion": ["single"]})
    assert r["error"] == "missing_options"
    assert [m["group_id"] for m in r["missing"]] == ["rice", "spice_level"]
    assert s.order.lines == []


@pytest.mark.parametrize("text, error", [
    ("العليا والنرجس", "ambiguous_location"),
    ("أنا في الدمام", "city_not_served"),
    ("عند المسجد", "unknown_location"),
])
def test_unresolved_location_changes_nothing(s, text, error):
    assert call(s, "set_location", text=text)["error"] == error
    assert s.order.zone is None


def test_search_and_get_item_read_only(s):
    r = call(s, "search_menu", query="كبسة لحم")
    assert r["results"][0]["name_ar"] == "كبسة لحم"
    assert "order" not in r
    item = call(s, "get_item", item_id="rice_01")
    assert {g["group_id"] for g in item["option_groups"]} >= {"portion", "rice", "spice_level"}


# --- journeys from the brief ------------------------------------------------------------

def test_full_order(s):
    assert call(s, "set_service", service="delivery")["ok"]
    r = call(s, "set_location", text="أنا في حي النرجس")
    assert r["order"]["branch"]["id"] == "ruh_narjis"
    r = call(s, "add_item", **{**KABSA, "quantity": 2, "note": "بدون بصل"})
    assert r["line"]["note"] == "بدون بصل"
    assert call(s, "confirm_order")["error"] == "quote_stale"   # total not read back yet
    q = call(s, "get_quote")
    assert (q["subtotal"], q["delivery_fee"], q["total"]) == (84, 10, 94)
    order_id = call(s, "confirm_order")["order_id"]
    assert call(s, "confirm_order")["order_id"] == order_id      # no duplicate order


def test_delivery_to_pickup_after_address(s):
    call(s, "set_service", service="delivery")
    call(s, "set_location", text="الياسمين")
    call(s, "add_item", **KABSA)
    r = call(s, "set_service", service="pickup")
    assert r["order"]["delivery_fee"] == 0
    assert r["order"]["branch"]["id"] == "ruh_narjis"
    assert call(s, "get_quote")["total"] == 42


def test_location_change_flags_unavailable_item(s):
    call(s, "set_service", service="delivery")
    call(s, "set_location", text="النرجس")
    call(s, "add_item", **SHAKSHUKA)
    r = call(s, "set_location", text="العليا")
    assert r["order"]["branch"]["id"] == "ruh_olaya"
    assert r["order"]["lines"][0]["available"] is False
    assert call(s, "get_quote")["error"] == "items_unavailable"
    call(s, "remove_item", line_id=1)
    call(s, "add_item", **KABSA)
    assert call(s, "get_quote")["ok"]


def test_change_after_hearing_total(s):
    call(s, "set_service", service="pickup")
    call(s, "choose_branch", branch="ruh_malqa")
    call(s, "add_item", **KABSA)
    assert call(s, "get_quote")["total"] == 42
    r = call(s, "update_item", line_id=1, options={"portion": ["large"]})
    assert r["order"]["total_read_back"] is False
    assert call(s, "confirm_order")["error"] == "quote_stale"
    assert call(s, "get_quote")["total"] == 56
    assert call(s, "confirm_order")["ok"]


def test_info_given_early_items_before_service(s):
    call(s, "add_item", **KABSA)
    r = call(s, "set_location", text="حطين")
    assert r["order"]["missing"] == ["service"]
    r = call(s, "set_service", service="delivery")
    assert r["order"]["missing"] == []
    assert call(s, "get_quote")["total"] == 57   # 42 + near fee 15


def test_out_of_range_names_the_nearest_branch(s):
    call(s, "set_service", service="delivery")
    r = call(s, "set_location", text="الشفا")
    assert r["error"] == "not_deliverable"
    assert r["nearest_branch"] == {"id": "ruh_olaya", "name_ar": "فرع العليا"}
    assert "choose_branch('ruh_olaya')" in r["hint"]
    assert s.order.zone is None


def test_nearest_branch_stays_in_the_summary_until_a_branch_is_chosen(s):
    # Found by the benchmark: the caller says "pickup from the nearest branch" a turn later,
    # when the not_deliverable result has already left the model's context.
    call(s, "set_service", service="delivery")
    call(s, "set_location", text="الشفا")
    r = call(s, "set_service", service="pickup")
    assert r["order"]["nearest_branch_for_pickup"] == {"id": "ruh_olaya", "name_ar": "فرع العليا"}
    r = call(s, "choose_branch", branch="ruh_olaya")
    assert "nearest_branch_for_pickup" not in r["order"]


def test_no_nearest_branch_without_an_out_of_range_location(s):
    r = call(s, "set_service", service="pickup")
    assert "nearest_branch_for_pickup" not in r["order"]


@pytest.mark.parametrize("branch", ["ruh_narjis", "فرع النرجس", "النرجس", "نرجس"])
def test_choose_branch_by_id_or_arabic_name(s, branch):
    call(s, "set_service", service="pickup")
    assert call(s, "choose_branch", branch=branch)["ok"]
    assert s.order.branch_id == "ruh_narjis"


def test_unknown_branch_lists_the_branches(s):
    call(s, "set_service", service="pickup")
    r = call(s, "choose_branch", branch="فرع الدمام")
    assert r["error"] == "unknown_branch"
    assert {"id": "ruh_olaya", "name_ar": "فرع العليا"} in r["branches"]
    assert s.order.branch_id is None


def test_complaint_and_human_any_time(s):
    call(s, "add_item", **KABSA)
    r = call(s, "open_complaint", summary="الطلب السابق وصل بارد")
    assert r["ticket_id"].startswith("C")
    assert call(s, "open_complaint", summary="again")["ticket_id"] == r["ticket_id"]
    assert call(s, "transfer_to_human", reason="يبي موظف")["order"]["transferred_to_human"]
    assert s.transferred


# --- options can be given by name, the way the caller said them -------------------

@pytest.mark.parametrize("options", [
    {"portion": ["single"], "rice": ["original"], "spice_level": ["mild"]},          # ids
    {"portion": "single", "rice": "original", "spice_level": "mild"},                # no list
    {"الحجم": ["فردي"], "rice": ["الأرز الأصلي"], "spice_level": ["حار خفيف"]},       # Arabic names
    {"portion": ["Single"], "rice": ["Original rice"], "spice_level": ["Mild"]},     # English names
    {"portion": ["فردي"], "rice": ["أصلي"], "spice_level": ["خفيف"]},                # part of a name
])
def test_add_item_accepts_option_names(s, options):
    r = call(s, "add_item", item_id="rice_01", options=options)
    assert r["ok"], r
    assert s.order.lines[0].options == {"portion": ("single",), "rice": ("original",),
                                        "spice_level": ("mild",)}


def test_exact_option_name_wins_over_partial(s):
    # "حار" is exactly "hot"; it is also part of "حار خفيف" and "حار وسط"
    call(s, "add_item", item_id="rice_01",
         options={"portion": "single", "rice": "original", "spice_level": "حار"})
    assert s.order.lines[0].options["spice_level"] == ("hot",)


def test_ambiguous_or_unknown_option_name_is_rejected_with_the_choices(s):
    # "أرز" is in all three rice options: no guess
    r = call(s, "add_item", item_id="rice_01",
             options={"portion": "single", "rice": "أرز", "spice_level": "mild"})
    assert r["error"] == "unknown_option"
    assert {c["id"] for c in r["choices"]} == {"original", "white", "brown"}
    assert s.order.lines == []


def test_update_item_accepts_option_names(s):
    call(s, "add_item", **KABSA)
    r = call(s, "update_item", line_id=s.order.lines[0].id, options={"الحجم": "كبير"})
    assert r["ok"], r
    assert s.order.lines[0].options["portion"] == ("large",)
