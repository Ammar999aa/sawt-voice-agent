"""The tools the LLM can call, and the order summary it sees each turn.

Each tool has a pydantic model for its arguments (also used to build the JSON
schema sent to the LLM) and a handler. `call_tool` never raises: bad JSON, bad
arguments and rejected changes all come back as {"ok": false, "error": ...},
and in every one of those cases the order is left unchanged.
"""

import json
import random
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from sawt.arabic import tokens
from sawt.menu import Menu
from sawt.order import Line, Order, OrderError, Service
from sawt.zones import Status, Zones

_SEARCH_LIMIT = 5


@dataclass
class Session:
    """Everything one call needs: the order plus complaint/handoff outcomes."""
    menu: Menu
    zones: Zones
    order: Order | None = None  # created from menu and zones when not given
    complaint_id: str | None = None
    transferred: bool = False
    notes: list[str] = field(default_factory=list)
    # From a location we can't deliver to: the branch to offer for pickup. Kept here
    # because tool results leave the context after the turn; the summary shows it.
    nearest_branch: str | None = None

    def __post_init__(self):
        if self.order is None:
            self.order = Order(self.menu, self.zones)


# --- argument models -----------------------------------------------------------

class SetService(BaseModel):
    """Set delivery or pickup. Can be changed at any time."""
    service: Literal["delivery", "pickup"]


class SetLocation(BaseModel):
    """Set the caller's neighborhood from their words. Returns branch, fee and ETA."""
    text: str = Field(description="What the caller said about where they are, in Arabic")


class ChooseBranch(BaseModel):
    """Choose the pickup branch (pickup only)."""
    branch: str = Field(description="Branch id or its Arabic name, e.g. 'ruh_narjis' or 'فرع النرجس'")


class SearchMenu(BaseModel):
    """Search the menu by dish name. Use only the dish words, e.g. 'كبسة لحم'."""
    query: str


class GetItem(BaseModel):
    """Get one item's option groups (sizes, choices, extras) with their ids and prices."""
    item_id: str


class AddItem(BaseModel):
    """Add an item. Options map option group id -> list of option ids, from get_item."""
    item_id: str
    quantity: int = 1
    options: dict[str, list[str] | str] = Field(default_factory=dict)
    note: str = Field("", description="Free-text request that is not an option, e.g. 'بدون بصل'")


class UpdateItem(BaseModel):
    """Change a basket line. Only the option groups given are replaced."""
    line_id: int
    quantity: int | None = None
    options: dict[str, list[str] | str] | None = None
    note: str | None = None


class RemoveItem(BaseModel):
    """Remove a basket line."""
    line_id: int


class GetQuote(BaseModel):
    """Get the items, fee and total to read back. Needed again after any change, before confirming."""


class ConfirmOrder(BaseModel):
    """Place the order. Only after the caller clearly said yes to the total just read back."""


class OpenComplaint(BaseModel):
    """Record a complaint. Returns a ticket number."""
    summary: str


class TransferToHuman(BaseModel):
    """Transfer the call to a human agent."""
    reason: str


# --- handlers ------------------------------------------------------------------

def _set_service(s: Session, a: SetService) -> dict:
    s.order.set_service(Service(a.service))
    return {}


def _set_location(s: Session, a: SetLocation) -> dict:
    found = s.zones.resolve(a.text)
    if found.status == Status.AMBIGUOUS:
        return _fail("ambiguous_location", candidates=[z.name_ar for z in found.candidates])
    if found.status == Status.CITY_NOT_SERVED:
        return _fail("city_not_served", city=found.city_mentioned)
    if found.status == Status.UNKNOWN:
        return _fail("unknown_location")
    try:
        s.order.set_zone(found.zone.id)
    except OrderError as e:
        if e.code != "not_deliverable":
            raise
        nearest = s.zones.branches[found.zone.branch_id]
        s.nearest_branch = nearest.id
        return _fail("not_deliverable", location=found.zone.name_ar,
                     nearest_branch={"id": nearest.id, "name_ar": nearest.name_ar},
                     hint="offer pickup from this branch; if the caller agrees, call "
                          f"set_service('pickup') then choose_branch('{nearest.id}')")
    return {}


def _choose_branch(s: Session, a: ChooseBranch) -> dict:
    branch_id = _find_branch(s, a.branch)
    if branch_id is None:
        return _fail("unknown_branch", given=a.branch,
                     branches=[{"id": b.id, "name_ar": b.name_ar} for b in s.zones.branches.values()])
    s.order.set_branch(branch_id)
    return {}


def _find_branch(s: Session, text: str) -> str | None:
    """A branch id, or a branch named in the text ("فرع النرجس", "النرجس")."""
    if text in s.zones.branches:
        return text
    words = set(tokens(text)) - {"فرع"}
    for b in s.zones.branches.values():
        if set(tokens(b.name_ar)) - {"فرع"} <= words:
            return b.id
    return None


def _search_menu(s: Session, a: SearchMenu) -> dict:
    results = s.menu.search(a.query, branch=s.order.branch_id, limit=_SEARCH_LIMIT)
    return {"results": [{"item_id": r.item.id, "name_ar": r.item.name_ar,
                         "base_price": r.item.base_price, "available": r.available}
                        for r in results]}


def _get_item(s: Session, a: GetItem) -> dict:
    item = s.menu.get(a.item_id)
    if item is None:
        return _fail("unknown_item", item_id=a.item_id)
    return {"item_id": item.id, "name_ar": item.name_ar, "base_price": item.base_price,
            "available": item.available_at(s.order.branch_id) if s.order.branch_id else None,
            "option_groups": [{"group_id": g.id, "name_ar": g.name_ar, "required": g.required,
                               "min": g.min_select, "max": g.max_select,
                               "options": [{"id": o.id, "name_ar": o.name_ar,
                                            "price_delta": o.price_delta} for o in g.options]}
                              for g in item.option_groups]}


def _add_item(s: Session, a: AddItem) -> dict:
    options = _option_ids(s.menu.get(a.item_id), a.options)
    return {"line": _line(s.order.add_item(a.item_id, a.quantity, options, a.note))}


def _update_item(s: Session, a: UpdateItem) -> dict:
    line = next((l for l in s.order.lines if l.id == a.line_id), None)
    options = _option_ids(line.item if line else None, a.options) if a.options is not None else None
    return {"line": _line(s.order.update_item(a.line_id, a.quantity, options, a.note))}


def _option_ids(item, chosen: dict[str, list[str] | str]) -> dict[str, list[str]]:
    """Accept option groups and options by id or by name, and one option without a list.

    The order only takes ids ({"portion": ["large"]}). Models also send what the caller
    said: {"الحجم": "كبير"}, {"portion": "Large"}, {"spice_level": ["حار خفيف"]}.
    Names are matched exactly after normalization; anything unmatched is passed on
    unchanged, so the order rejects it with the usual error.
    """
    if item is None:
        return {g: [v] if isinstance(v, str) else v for g, v in chosen.items()}
    out = {}
    for group_key, values in chosen.items():
        group = _match(group_key, item.option_groups, lambda g: (g.id, g.name_ar))
        values = [values] if isinstance(values, str) else values
        if group is None:
            out[group_key] = values
            continue
        out[group.id] = [getattr(_match(v, group.options, lambda o: (o.id, o.name_ar, o.name_en)),
                                 "id", v) for v in values]
    return out


def _match(text: str, things, names):
    """The one thing whose id or name is `text` after normalization, else None.

    An exact match wins. Otherwise a name containing all of the words counts
    ("أصلي" -> "الأرز الأصلي"), but only if exactly one name does.
    """
    words = tokens(text)
    if not words:
        return None
    named = [(t, [tokens(n) for n in names(t)]) for t in things]
    for fits in (lambda n: n == words, lambda n: set(words) <= set(n)):
        found = [t for t, ns in named if any(fits(n) for n in ns)]
        if found:
            return found[0] if len(found) == 1 else None
    return None


def _remove_item(s: Session, a: RemoveItem) -> dict:
    s.order.remove_item(a.line_id)
    return {}


def _get_quote(s: Session, a: GetQuote) -> dict:
    s.order.make_quote()
    o = s.order
    return {"lines": [_line(l) for l in o.lines], "subtotal": o.subtotal,
            "delivery_fee": o.delivery_fee, "total": o.total}


def _confirm_order(s: Session, a: ConfirmOrder) -> dict:
    return {"order_id": s.order.confirm()}


def _open_complaint(s: Session, a: OpenComplaint) -> dict:
    if s.complaint_id is None:
        s.complaint_id = f"C{random.randint(0, 99999):05d}"
    s.notes.append(a.summary)
    return {"ticket_id": s.complaint_id}


def _transfer_to_human(s: Session, a: TransferToHuman) -> dict:
    s.transferred = True
    s.notes.append(a.reason)
    return {"transferred": True}


TOOLS = {
    "set_service": (SetService, _set_service),
    "set_location": (SetLocation, _set_location),
    "choose_branch": (ChooseBranch, _choose_branch),
    "search_menu": (SearchMenu, _search_menu),
    "get_item": (GetItem, _get_item),
    "add_item": (AddItem, _add_item),
    "update_item": (UpdateItem, _update_item),
    "remove_item": (RemoveItem, _remove_item),
    "get_quote": (GetQuote, _get_quote),
    "confirm_order": (ConfirmOrder, _confirm_order),
    "open_complaint": (OpenComplaint, _open_complaint),
    "transfer_to_human": (TransferToHuman, _transfer_to_human),
}

# Tools that only read; everything else changes the session.
READ_ONLY = {"search_menu", "get_item"}


def tool_schemas() -> list[dict]:
    """Tool definitions in the OpenAI chat-completions format."""
    return [{"type": "function",
             "function": {"name": name, "description": model.__doc__.strip(),
                          "parameters": model.model_json_schema()}}
            for name, (model, _) in TOOLS.items()]


def call_tool(session: Session, name: str, arguments: str) -> dict:
    """Run one tool call from the LLM. Always returns a JSON-ready dict."""
    if name not in TOOLS:
        return _fail("unknown_tool", tool=name)
    model, handler = TOOLS[name]
    try:
        args = model.model_validate_json(arguments or "{}")
    except ValidationError as e:
        return _fail("bad_arguments", problems=[f"{'.'.join(map(str, p['loc']))}: {p['msg']}"
                                                for p in e.errors()])
    try:
        result = handler(session, args)
    except OrderError as e:
        return _fail(e.code, **e.details)
    if result.get("ok") is False:
        return result
    out = {"ok": True, **result}
    if name not in READ_ONLY:
        out["order"] = summary(session)
    return out


def to_json(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, default=_json_default)


# --- the order as the LLM sees it ----------------------------------------------

def summary(session: Session) -> dict:
    """A compact view of the order, rebuilt from state every time."""
    o = session.order
    branch = session.zones.branches.get(o.branch_id) if o.branch_id else None
    zone = o.zone
    unavailable = {l.id for l in o.unavailable_lines()}
    out = {
        "service": o.service.value if o.service else None,
        "location": zone.name_ar if zone else None,
        "deliverable": zone.deliverable if zone else None,
        "branch": {"id": branch.id, "name_ar": branch.name_ar} if branch else None,
        "delivery_fee": o.delivery_fee,
        "eta_minutes": [zone.eta_min, zone.eta_max] if zone and o.service == Service.DELIVERY else None,
        "lines": [{**_line(l), "available": l.id not in unavailable} for l in o.lines],
        "subtotal": o.subtotal,
        "total": o.total,
        "missing": o.missing(),
        "total_read_back": o.quoted_rev == o.rev,
        "order_id": o.order_id,
    }
    if session.nearest_branch and o.branch_id is None:
        near = session.zones.branches[session.nearest_branch]
        out["nearest_branch_for_pickup"] = {"id": near.id, "name_ar": near.name_ar}
    if session.complaint_id:
        out["complaint_ticket"] = session.complaint_id
    if session.transferred:
        out["transferred_to_human"] = True
    return out


def _line(line: Line) -> dict:
    item = line.item
    options = [item.group(g).option(o).name_ar for g, chosen in line.options.items() for o in chosen]
    return {"line_id": line.id, "item_id": item.id, "name_ar": item.name_ar,
            "quantity": line.quantity, "options": options, "note": line.note or None,
            "unit_price": line.unit_price, "line_total": line.total}


def _fail(code: str, **details) -> dict:
    return {"ok": False, "error": code, **details}


def _json_default(value):
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"not JSON serializable: {type(value).__name__}")
