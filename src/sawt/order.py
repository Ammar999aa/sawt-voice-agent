"""Order state: basket, branch, fee, quote and confirmation.

The LLM never changes this state directly. Tools call these methods; each one
validates its input against the menu and zones and raises OrderError with
details the agent can turn into a question ("which size?").

Every change bumps `rev`. Quoting records the rev the total was read back at,
so a total read back before a later change can't be used to confirm the order.
"""

import random
from dataclasses import dataclass, field, replace
from decimal import Decimal
from enum import Enum

from sawt.menu import Menu, MenuItem
from sawt.zones import Zone, Zones


class Service(str, Enum):
    DELIVERY = "delivery"
    PICKUP = "pickup"


class OrderError(ValueError):
    """A rejected change. `code` is stable for the agent; `details` explain it."""

    def __init__(self, code: str, **details):
        super().__init__(code)
        self.code = code
        self.details = details


@dataclass(frozen=True)
class Line:
    id: int
    item: MenuItem
    quantity: int
    options: dict[str, tuple[str, ...]]  # group id -> chosen option ids
    note: str = ""  # free text from the caller, e.g. "بدون بصل"; not priced

    @property
    def unit_price(self) -> Decimal:
        deltas = (self.item.group(g).option(o).price_delta
                  for g, chosen in self.options.items() for o in chosen)
        return self.item.base_price + sum(deltas, Decimal(0))

    @property
    def total(self) -> Decimal:
        return self.unit_price * self.quantity


@dataclass
class Order:
    menu: Menu
    zones: Zones
    service: Service | None = None
    zone: Zone | None = None
    branch_id: str | None = None
    lines: list[Line] = field(default_factory=list)
    rev: int = 0
    quoted_rev: int | None = None  # rev at which the total was last read back
    order_id: str | None = None
    _next_line_id: int = 1

    # --- service, location, branch --------------------------------------------

    def set_service(self, service: Service | str) -> None:
        service = Service(service)
        self._check_open()
        if service == Service.DELIVERY and self.zone and not self.zone.deliverable:
            raise _not_deliverable(self.zone)
        self.service = service
        self._update_branch()

    def set_zone(self, zone_id: str) -> None:
        """Set the caller's neighborhood (already resolved by Zones.resolve)."""
        self._check_open()
        zone = self.zones.zones.get(zone_id)
        if zone is None:
            raise OrderError("unknown_zone", zone_id=zone_id)
        if self.service == Service.DELIVERY and not zone.deliverable:
            raise _not_deliverable(zone)
        self.zone = zone
        self._update_branch()

    def set_branch(self, branch_id: str) -> None:
        """Choose the pickup branch."""
        self._check_open()
        if branch_id not in self.zones.branches:
            raise OrderError("unknown_branch", branch_id=branch_id)
        if self.service != Service.PICKUP:
            raise OrderError("branch_only_for_pickup")
        self.branch_id = branch_id
        self._changed()

    def _update_branch(self) -> None:
        # Delivery: the zone decides the branch. Pickup: keep a chosen branch,
        # otherwise suggest the one nearest the caller's neighborhood.
        if self.service == Service.DELIVERY:
            self.branch_id = self.zone.branch_id if self.zone else None
        elif self.service == Service.PICKUP and self.branch_id is None and self.zone:
            self.branch_id = self.zone.branch_id
        self._changed()

    @property
    def delivery_fee(self) -> Decimal:
        if self.service == Service.DELIVERY and self.zone:
            return self.zone.fee
        return Decimal(0)

    @property
    def subtotal(self) -> Decimal:
        return sum((l.total for l in self.lines), Decimal(0))

    @property
    def total(self) -> Decimal:
        return self.subtotal + self.delivery_fee

    def unavailable_lines(self) -> list[Line]:
        """Lines the current branch can't make. Kept in the basket, not dropped:
        the agent tells the caller and asks what to do."""
        if self.branch_id is None:
            return []
        return [l for l in self.lines if not l.item.available_at(self.branch_id)]

    # --- basket ----------------------------------------------------------------

    def add_item(self, item_id: str, quantity: int = 1,
                 options: dict[str, list[str]] | None = None, note: str = "") -> Line:
        self._check_open()
        item = self.menu.get(item_id)
        if item is None:
            raise OrderError("unknown_item", item_id=item_id)
        if self.branch_id and not item.available_at(self.branch_id):
            raise OrderError("item_unavailable", item_id=item_id, branch_id=self.branch_id)
        line = Line(self._next_line_id, item, _check_quantity(quantity),
                    _check_options(item, options or {}), note.strip())
        self._next_line_id += 1
        self.lines.append(line)
        self._changed()
        return line

    def update_item(self, line_id: int, quantity: int | None = None,
                    options: dict[str, list[str]] | None = None,
                    note: str | None = None) -> Line:
        """Change a line's quantity and/or options. Options given here replace
        the line's options for those groups; other groups are kept."""
        self._check_open()
        i, line = self._find_line(line_id)
        new = line
        if quantity is not None:
            new = replace(new, quantity=_check_quantity(quantity))
        if options is not None:
            merged = {**{g: list(o) for g, o in line.options.items()}, **options}
            new = replace(new, options=_check_options(line.item, merged))
        if note is not None:
            new = replace(new, note=note.strip())
        self.lines[i] = new
        self._changed()
        return new

    def remove_item(self, line_id: int) -> None:
        self._check_open()
        i, _ = self._find_line(line_id)
        del self.lines[i]
        self._changed()

    def _find_line(self, line_id: int) -> tuple[int, Line]:
        for i, line in enumerate(self.lines):
            if line.id == line_id:
                return i, line
        raise OrderError("unknown_line", line_id=line_id)

    # --- quote and confirm -----------------------------------------------------

    def make_quote(self) -> None:
        """Check the order is ready and record that its total is being read back.

        The totals themselves are `subtotal`, `delivery_fee` and `total`."""
        if missing := self.missing():
            raise OrderError("incomplete", missing=missing)
        if bad := self.unavailable_lines():
            raise OrderError("items_unavailable", line_ids=[l.id for l in bad],
                             branch_id=self.branch_id)
        self.quoted_rev = self.rev

    def missing(self) -> list[str]:
        """What the order still needs before it can be quoted, in asking order."""
        missing = []
        if self.service is None:
            missing.append("service")
        if self.service == Service.DELIVERY and self.zone is None:
            missing.append("location")
        # Delivery gets its branch from the location; only pickup asks for one.
        if self.service == Service.PICKUP and self.branch_id is None:
            missing.append("branch")
        if not self.lines:
            missing.append("items")
        return missing

    def confirm(self) -> str:
        """Place the order. Calling again returns the same order id."""
        if self.order_id:
            return self.order_id
        if self.quoted_rev != self.rev:
            raise OrderError("quote_stale")  # read the current total back first
        self.order_id = f"{random.randint(0, 999999):06d}"
        return self.order_id

    # --- helpers ---------------------------------------------------------------

    def _changed(self) -> None:
        self.rev += 1

    def _check_open(self) -> None:
        if self.order_id:
            raise OrderError("already_confirmed", order_id=self.order_id)


def _not_deliverable(zone: Zone) -> OrderError:
    return OrderError("not_deliverable", zone_id=zone.id, nearest_branch=zone.branch_id)


def _check_quantity(quantity: int) -> int:
    if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
        raise OrderError("bad_quantity", quantity=quantity)
    return quantity


def _check_options(item: MenuItem, chosen: dict[str, list[str]]) -> dict[str, tuple[str, ...]]:
    """Validate chosen options against the item's groups.

    Unknown groups/options and too many choices are errors. Required groups
    with too few choices are collected and reported together, with the
    choices to offer, so the agent can ask one question.
    """
    result, missing = {}, []
    for group_id, option_ids in chosen.items():
        group = item.group(group_id)
        if group is None:
            raise OrderError("unknown_option_group", item_id=item.id, group_id=group_id,
                             groups=[g.id for g in item.option_groups])
        if len(set(option_ids)) != len(option_ids):
            raise OrderError("duplicate_option", item_id=item.id, group_id=group_id)
        for o in option_ids:
            if group.option(o) is None:
                raise OrderError("unknown_option", item_id=item.id, group_id=group_id, option_id=o,
                                 choices=[{"id": c.id, "name_ar": c.name_ar} for c in group.options])
        if len(option_ids) > group.max_select:
            raise OrderError("too_many_options", item_id=item.id, group_id=group_id,
                             max_select=group.max_select)
        if option_ids:
            result[group_id] = tuple(option_ids)

    for group in item.option_groups:
        if len(result.get(group.id, ())) < group.min_select:
            missing.append({"group_id": group.id, "name_ar": group.name_ar,
                            "choices": [{"id": o.id, "name_ar": o.name_ar,
                                         "price_delta": str(o.price_delta)}
                                        for o in group.options]})
    if missing:
        raise OrderError("missing_options", item_id=item.id, missing=missing)
    return result
