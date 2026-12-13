"""The benchmark's expected orders must be valid and correctly priced."""

from decimal import Decimal

import pytest

from bench.cases import CASES
from sawt.menu import Menu
from sawt.order import Order
from sawt.zones import Zones

MENU = Menu.load()
ZONES = Zones.load(branch_ids=MENU.branches)


@pytest.mark.parametrize("case", [c for c in CASES if c.lines], ids=lambda c: c.id)
def test_expected_order_is_valid_and_total_is_right(case):
    order = Order(MENU, ZONES)
    order.set_service(case.service)
    if case.service == "delivery":
        order.set_zone(case.zone)
    else:
        order.set_branch(case.branch)
    for line in case.lines:
        order.add_item(line.item_id, line.quantity, line.options)
    order.make_quote()
    assert order.branch_id == case.branch
    assert order.total == Decimal(case.total)


def test_delivery_cases_name_their_zone():
    for case in CASES:
        if case.lines:
            assert (case.zone is not None) == (case.service == "delivery"), case.id


def test_case_ids_are_unique():
    assert len({c.id for c in CASES}) == len(CASES)
