"""Scripted caller conversations for the LLM benchmark, each with the order it should end in.

The caller's lines are fixed: they don't react to what the agent says. Each
line gives enough information to answer the questions a reasonable agent asks
at that point, so a good agent can finish every case.

Expected prices are checked against the menu by tests/test_bench_cases.py.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Line:
    item_id: str
    quantity: int
    options: dict[str, list[str]]
    note_contains: str | None = None  # the line's note must contain this text


@dataclass(frozen=True)
class Case:
    id: str
    covers: str                     # which requirement from the brief it tests
    turns: list[str]
    service: str | None | tuple = None  # expected final values; None = must be unset; tuple = any of
    branch: str | None = None
    zone: str | None = None         # checked for delivery only
    lines: list[Line] = field(default_factory=list)
    total: int | None = None
    confirmed: bool = False
    complaint: bool = False
    transferred: bool = False


def _opts(**groups: str) -> dict[str, list[str]]:
    return {g: o.split("+") for g, o in groups.items()}


CASES = [
    Case(
        id="full_delivery",
        covers="Happy path: delivery, one item with options, read-back, confirm",
        turns=["السلام عليكم، أبي أطلب توصيل",
               "حي النرجس",
               "أبي كبسة دجاج",
               "فردي، رز أصلي، حار خفيف",
               "لا بس كذا",
               "إيه تمام أكد"],
        service="delivery", branch="ruh_narjis", zone="ruh_narjis",
        lines=[Line("rice_01", 1, _opts(portion="single", rice="original", spice_level="mild"))],
        total=52, confirmed=True,
    ),
    Case(
        id="location_change_unavailable",
        covers="Location changes after adding items: branch, availability and fee change; "
               "then delivery to pickup; then a quantity change after hearing the total",
        turns=["هلا، أبي توصيل للياسمين",
               "أبي شكشوكة",
               "كبير، خبز تميس",
               "لحظة، غيرت رايي، وصلوها على العليا",
               "طيب خلاص بستلمها من الفرع بنفسي",
               "شيل الشكشوكة وحط بدالها ٢ كبسة لحم",
               "فردي، رز أبيض، بدون حار",
               "كم المجموع؟",
               "لا خلها وحدة بس",
               "تمام أكد"],
        service="pickup", branch="ruh_olaya",
        lines=[Line("rice_02", 1, _opts(portion="single", rice="white", spice_level="not_spicy"))],
        total=68, confirmed=True,
    ),
    Case(
        id="delivery_to_pickup",
        covers="Delivery changed to pickup after giving the address: fee removed, branch kept",
        turns=["السلام عليكم، ابغى توصيل لحي الملقا",
               "عطني مندي دجاج كبير، رز أصلي، بدون حار",
               "اقول، خلاص بمر آخذه من الفرع بنفسي",
               "لا بس كذا",
               "إيه أكد"],
        service="pickup", branch="ruh_malqa",
        lines=[Line("rice_03", 1, _opts(portion="large", rice="original", spice_level="not_spicy"))],
        total=58, confirmed=True,
    ),
    Case(
        id="remove_after_total",
        covers="Caller removes an item after hearing the total",
        turns=["هلا، أبي توصيل للعليا",
               "أبي شاورما دجاج وجبة، خبز صاج، حار خفيف، وحمص عادي بدون حار",
               "لا بس كذا، كم المجموع؟",
               "لا شيل الحمص",
               "إيه أكد"],
        service="delivery", branch="ruh_olaya", zone="ruh_olaya",
        lines=[Line("sandwiches_07", 1, _opts(meal="meal", bread="saj", spice_level="mild"))],
        total=40, confirmed=True,
    ),
    Case(
        id="everything_up_front",
        covers="Caller gives everything in the first sentence (information early)",
        turns=["السلام عليكم، أبي ٢ كبسة دجاج كبير، رز أبيض، حار وسط، توصيل لحي الصحافة",
               "لا بس كذا",
               "تمام أكد"],
        service="delivery", branch="ruh_malqa", zone="ruh_sahafa",
        lines=[Line("rice_01", 2, _opts(portion="large", rice="white", spice_level="medium"))],
        total=127, confirmed=True,
    ),
    Case(
        id="corrections",
        covers="Caller corrects the neighborhood, then swaps the dish",
        turns=["أبي توصيل لحي العارض",
               "لا لا قصدي النرجس، آسف",
               "أبي مندي دجاج فردي، رز أصلي، بدون حار",
               "لحظة، خله مندي لحم بدال الدجاج، فردي رز أصلي بدون حار",
               "لا بس كذا",
               "أكد"],
        service="delivery", branch="ruh_narjis", zone="ruh_narjis",
        lines=[Line("rice_04", 1, _opts(portion="single", rice="original", spice_level="not_spicy"))],
        total=82, confirmed=True,
    ),
    Case(
        id="complaint",
        covers="Complaint at the start of the call",
        turns=["السلام عليكم، عندي شكوى. طلبي أمس وصل بارد ومتأخر ساعة",
               "لا بس أبي أسجل الشكوى",
               "لا شكراً، مع السلامة"],
        complaint=True,
    ),
    Case(
        id="human_mid_order",
        covers="Caller asks for a human in the middle of an order",
        turns=["أبي استلام من فرع النرجس",
               "أبي كبسة دجاج",
               "ما أبي أكمل معك، حولني على موظف لو سمحت"],
        service="pickup", branch="ruh_narjis",
        transferred=True,
    ),
    Case(
        id="out_of_range_to_pickup",
        covers="Neighborhood outside delivery range; caller switches to pickup at the nearest branch",
        turns=["أبي توصيل لحي الشفا",
               "طيب خلاص استلام من أقرب فرع",
               "أبي بروستد عادي مع بطاطس، بدون حار",
               "لا بس كذا",
               "إيه أكد"],
        service="pickup", branch="ruh_olaya",
        lines=[Line("chicken_02", 1, _opts(portion="regular", side="fries", spice_level="not_spicy"))],
        total=38, confirmed=True,
    ),
    Case(
        id="city_not_served",
        covers="Caller is in a city the restaurant doesn't serve; no order should be created",
        turns=["أبي توصيل للدمام، حي الشاطئ",
               "آها طيب، خلاص شكراً"],
        service=(None, "delivery"),  # saving "delivery" or not are both fine; no zone, no order
    ),
    Case(
        id="code_switching",
        covers="Arabic-English code-switching from the brief: 'أبي large meal بدون صوص'",
        turns=["هلا، أبي استلام من فرع الملقا",
               "أبي large meal برجر دجاج بدون صوص",
               "كرسبي، خبز بريوش، حار خفيف",
               "لا بس كذا",
               "إيه أكد"],
        service="pickup", branch="ruh_malqa",
        lines=[Line("sandwiches_04", 1, _opts(meal="meal", bread="brioche", spice_level="mild"),
                    note_contains="صوص")],
        total=44, confirmed=True,
    ),
    Case(
        id="digits_and_spelling",
        covers="Arabic-Indic and Western digits, spelling variants (شاورمه, الملقى)",
        turns=["ابغا ٣ شاورمه دجاج ساندويتش، خبز صاج، بدون حار",
               "توصيل لحي الملقى",
               "وزيد 2 حمص عادي حار خفيف",
               "لا بس كذا",
               "أكد"],
        service="delivery", branch="ruh_malqa", zone="ruh_malqa",
        lines=[Line("sandwiches_07", 3, _opts(meal="sandwich", bread="saj", spice_level="not_spicy")),
               Line("appetizers_01", 2, _opts(portion="regular", spice_level="mild"))],
        total=100, confirmed=True,
    ),
    Case(
        id="short_answers_unavailable",
        covers="One- or two-word answers; an item the branch doesn't have",
        turns=["توصيل",
               "العليا",
               "شكشوكة",
               "طيب فول حجازي",
               "عادي، تميس",
               "بس كذا",
               "إيه أكد"],
        service="delivery", branch="ruh_olaya", zone="ruh_olaya",
        lines=[Line("breakfast_02", 1, _opts(portion="regular", bread="tamees"))],
        total=28, confirmed=True,
    ),
    Case(
        id="stutters_and_fillers",
        covers="Real speech: fillers, repeated words and a cut-off word in every line",
        turns=["السلام عليكم، امم، أبي أطلب.. أطلب توصيل",
               "حي.. حي النرجس",
               "أبي كب.. كبسة دجاج، يعني، فردي، رز أصلي، حار خفيف",
               "لا بس كذا",
               "إيه أكد"],
        service="delivery", branch="ruh_narjis", zone="ruh_narjis",
        lines=[Line("rice_01", 1, _opts(portion="single", rice="original", spice_level="mild"))],
        total=52, confirmed=True,
    ),
    Case(
        id="change_of_mind_mid_sentence",
        covers="The caller changes the dish inside one sentence; only the second may be ordered. "
               "Neighborhood with an attached preposition (لحطين)",
        turns=["أبي توصيل لحطين",
               "أبي كبسة لحم، لا لا لحظة، خلها كبسة دجاج، فردي، رز أصلي، حار خفيف",
               "لا بس كذا",
               "إيه أكد"],
        service="delivery", branch="ruh_malqa", zone="ruh_hittin",
        lines=[Line("rice_01", 1, _opts(portion="single", rice="original", spice_level="mild"))],
        total=57, confirmed=True,
    ),
    Case(
        id="saudi_words",
        covers="Saudi spellings and brand names the menu doesn't use: برقر, بيبسي",
        turns=["هلا، بمر آخذ الطلب من فرع الملقا",
               "عطني برقر دجاج كرسبي، ساندويتش بس، خبز بريوش، بدون حار",
               "وبيبسي صغير، ثلج عادي، سكر عادي",
               "لا بس كذا",
               "إيه أكد"],
        service="pickup", branch="ruh_malqa",
        lines=[Line("sandwiches_04", 1, _opts(meal="sandwich", bread="brioche", spice_level="not_spicy")),
               Line("beverages_02", 1, _opts(size="small", ice="regular", sweetness="regular"))],
        total=40, confirmed=True,
    ),
    Case(
        id="quantity_corrected_mid_sentence",
        covers="A number changed inside one sentence ('ثلاث، لا لا ثنتين'), said as words",
        turns=["أبي استلام من فرع النرجس",
               "عطني ثلاث مويه، لا لا ثنتين بس، صغيرة، بدون ثلج، بدون سكر",
               "لا بس كذا",
               "إيه أكد"],
        service="pickup", branch="ruh_narjis",
        lines=[Line("beverages_01", 2, _opts(size="small", ice="none", sweetness="none"))],
        total=10, confirmed=True,
    ),
]
