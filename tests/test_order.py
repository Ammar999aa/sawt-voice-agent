from decimal import Decimal

import pytest

from sawt.menu import Menu
from sawt.order import Order, OrderError, Service
from sawt.zones import Zones

MENU = Menu.load()
ZONES = Zones.load(branch_ids=MENU.branches)

SHAKSHUKA = "breakfast_01"  # 22 SAR, not available at ruh_olaya
SHAKSHUKA_OPTS = {"portion": ["large"], "bread": ["brown"]}  # 22 + 8 + 2 = 32
KABSA = "rice_01"           # كبسة دجاج, 42 SAR
KABSA_OPTS = {"portion": ["single"], "rice": ["original"], "spice_level": ["mild"]}


@pytest.fixture
def order():
    return Order(MENU, ZONES)


def delivery_to(order, zone_id):
    order.set_service(Service.DELIVERY)
    order.set_zone(zone_id)
    return order


def error(fn, *args, **kwargs) -> OrderError:
    with pytest.raises(OrderError) as e:
        fn(*args, **kwargs)
    return e.value


# --- options and prices ---------------------------------------------------------

def test_line_price_is_base_plus_options_times_quantity(order):
    line = order.add_item(SHAKSHUKA, 2, {**SHAKSHUKA_OPTS, "extras": ["cheese", "honey"]})
    assert line.unit_price == Decimal("39")  # 22 + 8 + 2 + 4 + 3
    assert line.total == Decimal("78")


def test_missing_required_options_are_reported_together(order):
    e = error(order.add_item, KABSA, 1, {"portion": ["single"]})
    assert e.code == "missing_options"
    groups = [m["group_id"] for m in e.details["missing"]]
    assert groups == ["rice", "spice_level"]
    assert {c["id"] for c in e.details["missing"][0]["choices"]} == {"original", "white", "brown"}
    assert order.lines == [] and order.rev == 0  # nothing changed


@pytest.mark.parametrize("options, code", [
    ({**KABSA_OPTS, "sauce": ["x"]}, "unknown_option_group"),
    ({**KABSA_OPTS, "rice": ["purple"]}, "unknown_option"),
    ({**KABSA_OPTS, "portion": ["single", "large"]}, "too_many_options"),
    ({**KABSA_OPTS, "extras": ["nuts", "nuts"]}, "duplicate_option"),
    ({**KABSA_OPTS, "extras": ["nuts", "raisins", "dagoos", "salad"]}, "too_many_options"),
])
def test_bad_options_are_rejected(order, options, code):
    assert error(order.add_item, KABSA, 1, options).code == code


@pytest.mark.parametrize("quantity", [0, -1, 1.5, True])
def test_bad_quantity_is_rejected(order, quantity):
    assert error(order.add_item, KABSA, quantity, KABSA_OPTS).code == "bad_quantity"


def test_unknown_item(order):
    assert error(order.add_item, "nope", 1, {}).code == "unknown_item"


def test_update_replaces_only_the_given_groups(order):
    line = order.add_item(KABSA, 1, KABSA_OPTS)
    updated = order.update_item(line.id, quantity=3, options={"portion": ["large"]})
    assert updated.options["rice"] == ("original",)
    assert updated.unit_price == Decimal("56")
    assert updated.total == Decimal("168")


def test_remove_item(order):
    line = order.add_item(KABSA, 1, KABSA_OPTS)
    order.remove_item(line.id)
    assert order.lines == []
    assert error(order.remove_item, line.id).code == "unknown_line"


# --- branch and availability ------------------------------------------------------

def test_delivery_zone_sets_branch_and_fee(order):
    delivery_to(order, "ruh_yasmin")
    assert order.branch_id == "ruh_narjis"
    assert order.delivery_fee == Decimal("15")


def test_unavailable_item_is_rejected_at_that_branch(order):
    delivery_to(order, "ruh_olaya")
    e = error(order.add_item, SHAKSHUKA, 1, SHAKSHUKA_OPTS)
    assert e.code == "item_unavailable"


def test_moving_to_a_branch_without_the_item_flags_it(order):
    delivery_to(order, "ruh_yasmin")
    line = order.add_item(SHAKSHUKA, 1, SHAKSHUKA_OPTS)
    order.set_zone("ruh_sulaimaniyah")  # served by Olaya
    assert order.branch_id == "ruh_olaya"
    assert order.unavailable_lines() == [line]
    assert order.lines == [line]  # kept, not dropped
    assert error(order.make_quote).code == "items_unavailable"


def test_out_of_range_zone_cannot_be_delivered(order):
    order.set_service(Service.DELIVERY)
    e = error(order.set_zone, "ruh_shifa")
    assert e.code == "not_deliverable"
    assert e.details["nearest_branch"] == "ruh_olaya"


def test_switching_to_delivery_from_out_of_range_zone_is_rejected(order):
    order.set_service(Service.PICKUP)
    order.set_zone("ruh_shifa")
    assert order.branch_id == "ruh_olaya"  # pickup suggestion: nearest branch
    assert error(order.set_service, Service.DELIVERY).code == "not_deliverable"


def test_delivery_to_pickup_drops_the_fee_and_keeps_the_branch(order):
    delivery_to(order, "ruh_yasmin")
    order.set_service(Service.PICKUP)
    assert order.delivery_fee == Decimal(0)
    assert order.branch_id == "ruh_narjis"
    order.set_branch("ruh_malqa")
    assert order.branch_id == "ruh_malqa"


def test_branch_can_only_be_chosen_for_pickup(order):
    delivery_to(order, "ruh_yasmin")
    assert error(order.set_branch, "ruh_malqa").code == "branch_only_for_pickup"


# --- quote and confirm --------------------------------------------------------------

def test_quote_totals_delivery(order):
    delivery_to(order, "ruh_narjis")
    order.add_item(KABSA, 2, KABSA_OPTS)
    order.make_quote()
    assert (order.subtotal, order.delivery_fee, order.total) == (Decimal(84), Decimal(10), Decimal(94))


def test_quote_totals_pickup(order):
    order.set_service(Service.PICKUP)
    order.set_branch("ruh_malqa")
    order.add_item(KABSA, 2, KABSA_OPTS)
    order.make_quote()
    assert order.total == Decimal(84)


def test_quote_lists_what_is_missing(order):
    e = error(order.make_quote)
    assert e.details["missing"] == ["service", "items"]
    order.set_service(Service.PICKUP)
    assert error(order.make_quote).details["missing"] == ["branch", "items"]


def test_confirm_needs_a_current_quote(order):
    delivery_to(order, "ruh_narjis")
    line = order.add_item(KABSA, 1, KABSA_OPTS)
    assert error(order.confirm).code == "quote_stale"   # never quoted
    order.make_quote()
    order.update_item(line.id, quantity=2)
    assert error(order.confirm).code == "quote_stale"   # changed after the quote
    order.make_quote()
    assert order.confirm()


def test_confirm_twice_returns_the_same_id(order):
    delivery_to(order, "ruh_narjis")
    order.add_item(KABSA, 1, KABSA_OPTS)
    order.make_quote()
    first = order.confirm()
    assert order.confirm() == first
    assert len(first) == 6 and first.isdigit()


def test_confirmed_order_cannot_change(order):
    delivery_to(order, "ruh_narjis")
    order.add_item(KABSA, 1, KABSA_OPTS)
    order.make_quote()
    order.confirm()
    assert error(order.add_item, KABSA, 1, KABSA_OPTS).code == "already_confirmed"
    assert error(order.set_service, Service.PICKUP).code == "already_confirmed"
