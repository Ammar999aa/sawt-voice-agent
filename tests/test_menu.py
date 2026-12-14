import csv
from decimal import Decimal

import pytest

from sawt.arabic import normalize, tokens, variants
from sawt.menu import DEFAULT_MENU_PATH, Menu, MenuDataError


@pytest.fixture(scope="module")
def menu():
    return Menu.load()


def top(menu, query, branch=None):
    results = menu.search(query, branch=branch)
    return results[0].item.id if results else None


def ids(menu, query, n=5):
    return {r.item.id for r in menu.search(query, limit=n)}


# --- arabic normalization ----------------------------------------------------

def test_normalize_folds_spelling_variants():
    assert normalize("أَبي إسم آخر") == normalize("ابي اسم اخر")
    assert normalize("كبسة") == normalize("كبسه")
    assert normalize("مندى") == normalize("مندي")
    assert normalize("عصـــير") == normalize("عصير")


def test_normalize_digits_and_case():
    assert normalize("٢ Large") == "2 large"


def test_tokens_strip_clitic_prefixes():
    assert tokens("تميس بالجبن") == ["تميس", "جبن"]
    assert tokens("سلطة سيزر بالدجاج") == ["سلطه", "سيزر", "دجاج"]


def test_variants_try_with_and_without_leading_waw():
    assert variants("وحمص") == ("وحمص", "حمص")
    assert variants("ورق") == ("ورق", "رق")  # real و: the matcher keeps "ورق"
    assert variants("حمص") == ("حمص",)
    assert variants("وش") == ("وش",)  # too short to be و + a word


# --- loading -----------------------------------------------------------------

def test_menu_shape(menu):
    assert len(menu.items) == 144
    assert len({i.category_id for i in menu.items.values()}) == 12
    assert menu.branches == ("ruh_olaya", "ruh_narjis", "ruh_malqa", "jed_rawdah")
    options = sum(len(g.options) for i in menu.items.values() for g in i.option_groups)
    assert options == 1728  # one CSV row per option


def test_item_structure(menu):
    shakshuka = menu.get("breakfast_01")
    assert shakshuka.name_ar == "شكشوكة"
    assert shakshuka.base_price == Decimal("22")
    assert [g.id for g in shakshuka.option_groups] == ["portion", "bread", "extras"]

    portion = shakshuka.group("portion")
    assert portion.required and (portion.min_select, portion.max_select) == (1, 1)
    assert portion.option("large").price_delta == Decimal("8")

    extras = shakshuka.group("extras")
    assert not extras.required and (extras.min_select, extras.max_select) == (0, 3)


def test_branch_availability(menu): # shakshuka not available at the olaya branch
    shakshuka = menu.get("breakfast_01")
    assert not shakshuka.available_at("ruh_olaya") 
    assert shakshuka.available_at("ruh_narjis")


def _write_modified_csv(tmp_path, modify):
    with open(DEFAULT_MENU_PATH, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    modify(rows)
    path = tmp_path / "menu.csv"
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    return path


@pytest.mark.parametrize("modify, message", [
    (lambda rows: rows[1].update(item_price_with_option_sar="999"), r"base \+ delta"),
    (lambda rows: rows[1].update(base_price_sar="23"), "differs between rows"),
    (lambda rows: rows[0].update(option_group_min_select="0"), "differs between rows"),
    (lambda rows: rows[0].update(available_ruh_olaya="yes"), "differs between rows"),
])
def test_bad_data_fails_loudly(tmp_path, modify, message):
    path = _write_modified_csv(tmp_path, modify)
    with pytest.raises(MenuDataError, match=message):
        Menu.load(path)


def test_required_must_match_min_select(tmp_path):
    def make_portion_optional(rows):
        for r in rows:
            if r["item_id"] == "breakfast_01" and r["option_group_id"] == "portion":
                r["option_group_min_select"] = "0"
    with pytest.raises(MenuDataError, match="required=True but min_select=0"):
        Menu.load(_write_modified_csv(tmp_path, make_portion_optional))


# --- search ------------------------------------------------------------------

@pytest.mark.parametrize("query, expected", [
    ("كبسة لحم", "rice_02"),
    ("كبسه لحم", "rice_02"),                  # ة / ه
    ("كَبْسَة لَحْم", "rice_02"),                  # tashkeel, as an LLM or STT may add
    ("شاورمه دجاج", "sandwiches_07"),         # common misspelling
    ("مكرونه بالجبن", "pasta_11"),
    ("تميس جبن", "breakfast_04"),             # without the بال prefix
    ("مشاوي عائليه", "grills_09"),
    ("family grill", "grills_09"),            # English
    ("chicken shawarma", "sandwiches_07"),
])
def test_search_finds_item(menu, query, expected):
    assert top(menu, query) == expected


def test_search_tolerates_a_full_utterance(menu):
    # The agent normally sends a short dish query; this covers the whole caller
    # sentence reaching search. Code-switched option words (large, meal) and
    # modifiers (بدون صوص) must not push a different dish ahead of the one named.
    assert ids(menu, "أبي large meal بدون صوص برجر دجاج", n=2) == {"sandwiches_04", "sandwiches_05"}


@pytest.mark.parametrize("sentence", [
    "ابي كبسة دجاج لو سمحت",       # polite padding
    "امم يعني كبسة دجاج",          # fillers
    "كب كبسة دجاج",                # a stutter
    "كبسة دجاج حار خفيف فردي",     # options in the same breath
])
def test_extra_words_do_not_lower_the_score(menu, sentence):
    [short] = menu.search("كبسة دجاج", limit=1)
    [long] = menu.search(sentence, limit=1)
    assert long.item.id == short.item.id == "rice_01"
    assert long.score == short.score == 1.0


def test_search_ties_go_to_the_name_that_explains_more_of_the_query(menu):
    # حمص and حمص باللحم both contain all their name words; the second also explains "لحم"
    assert [r.item.id for r in menu.search("حمص لحم", limit=2)] == ["appetizers_02", "appetizers_01"]


def test_a_change_of_mind_mid_sentence_returns_both_dishes(menu):
    # Which one the caller wants is the LLM's call; search must offer both.
    assert ids(menu, "كبسة لحم لا لا دجاج", n=2) == {"rice_01", "rice_02"}


@pytest.mark.parametrize("query, expected", [
    ("برقر دجاج كرسبي", "sandwiches_04"),   # ق for ج, as Saudis write it
    ("جمبري مشوي", "seafood_04"),           # جمبري = روبيان
    ("شاهي كرك", "beverages_09"),
    ("مويه معدنية", "beverages_01"),
    ("بطاطا مقلية", "appetizers_09"),
    ("بيبسي", "beverages_02"),              # brand -> the menu's "مشروب غازي"
    ("وبيبسي", "beverages_02"),             # with "and" attached
])
def test_search_understands_saudi_words_and_brands(menu, query, expected):
    assert top(menu, query) == expected


def test_two_dishes_in_one_sentence_both_come_first(menu):
    assert ids(menu, "ابي كبسة دجاج و٢ بيبسي", n=2) == {"rice_01", "beverages_02"}


def test_search_ignores_quantities_in_both_digit_systems(menu):
    assert ids(menu, "عطني ٢ شاورما دجاج", n=1) == {"sandwiches_07"}
    assert ids(menu, "عطني 2 شاورما دجاج", n=1) == {"sandwiches_07"}


def test_search_conjunction_waw(menu):
    # "و" (and) attached to a dish name, as callers list items
    assert top(menu, "وحمص") == "appetizers_01"
    assert "appetizers_01" in ids(menu, "ابي كبسة لحم وحمص")


@pytest.mark.parametrize("query, expected", [
    ("ورق عنب", "appetizers_05"),
    ("وجبة دجاج عائلية", "chicken_12"),
    ("مكرونة وردية", "pasta_10"),
])
def test_search_keeps_words_that_start_with_a_real_waw(menu, query, expected):
    assert top(menu, query) == expected


def test_search_ambiguous_query_returns_all_candidates(menu):
    assert ids(menu, "كبسة") == {"rice_01", "rice_02"}


@pytest.mark.parametrize("query", ["xyzzy", "ابي", "لو سمحت", "صوص", "", "١٢٣"])
def test_search_returns_nothing_for_non_dish_queries(menu, query):
    assert menu.search(query) == []


def test_search_flags_unavailable_items_instead_of_hiding_them(menu):
    [result] = menu.search("شكشوكة", branch="ruh_olaya", limit=1)
    assert result.item.id == "breakfast_01"
    assert result.available is False
    [result] = menu.search("شكشوكة", branch="ruh_narjis", limit=1)
    assert result.available is True


def test_search_without_branch_has_no_availability(menu):
    assert menu.search("حمص", limit=1)[0].available is None
