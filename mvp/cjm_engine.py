"""Движок оценки пути гостя (CJM), аспектно-тонального анализа (ABSA) и рисков (CRI v2, GFS).

Реализует:
- модели `DialogueTurn`, `RiskAssessment`, `CJMState` (MDP без циклического CRI);
- формулы `compute_cri_v1`, `compute_cri_v2`, `route_zone`, `compute_gfs`;
- быстрый русскоязычный лексико-морфологический ABSA-классификатор по 6 аспектам
  с учетом отрицаний и усилителей, а также детектор критичности `severity_floor`;
- пороговую политику маршрутизации Human-in-the-Loop (`select_mdp_action`).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

ASPECTS: tuple[str, ...] = (
    "emergency_safety",
    "hvac_comfort",
    "housekeeping",
    "checkin_access",
    "f_and_b_allergy",
    "general_info",
)

CJM_PHASES: dict[int, str] = {
    1: "Pre-Arrival",
    2: "Arrival & Lobby",
    3: "In-Stay",
    4: "Check-Out",
    5: "Post-Stay",
}

ACTION_AUTONOMOUS = "autonomous_response"
ACTION_SUPERVISOR_DRAFT = "supervisor_draft"
ACTION_DUTY_MANAGER_ESCALATION = "duty_manager_escalation"

_SEVERITY_CRITICAL = 0.85
_SEVERITY_MODERATE = 0.50
_SEVERITY_ROUTINE = 0.0

_ZONE_1_THRESHOLD = 0.40
_ZONE_2_THRESHOLD = 0.70

_ASPECT_TIE_PRIORITY: tuple[str, ...] = (
    "emergency_safety",
    "f_and_b_allergy",
    "hvac_comfort",
    "housekeeping",
    "checkin_access",
    "general_info",
)

_TOKEN_RE = re.compile(r"[а-яa-z0-9%]+(?:-[а-яa-z0-9]+)*", re.IGNORECASE)
_CLAUSE_SPLIT_RE = re.compile(r"[.!?;—–]+|\s-\s|,\s*(?=(?:но|однако|хотя|правда|при\s+этом|а\s+у\s+нас)\b)")

_NEGATION_WORDS: frozenset[str] = frozenset(
    {"не", "нет", "ни", "никак", "никакого", "никакой", "никаких", "ничего", "без"}
)

_INTENSIFIER_STEMS: tuple[str, ...] = (
    "очень",
    "крайн",
    "ужасн",
    "кошмар",
    "абсолютн",
    "совершенн",
    "дико",
    "страшн",
    "срочн",
    "немедлен",
    "невыносим",
    "невозможн",
    "вообще",
    "совсем",
    "жутко",
    "безобразн",
    "критичн",
    "повторн",
    "снова",
    "опять",
)

_CHRONIC_COMPLAINT_PHRASES: tuple[tuple[str, float], ...] = (
    ("до сих пор", -0.20),
    ("больше часа", -0.30),
    ("почти час", -0.30),
    ("толку ноль", -0.35),
    ("третий раз", -0.25),
    ("четвертый раз", -0.25),
)

_POSITIVE_STEMS: tuple[tuple[str, float], ...] = (
    ("великолепн", 0.50),
    ("прекрасн", 0.45),
    ("замечательн", 0.45),
    ("отличн", 0.45),
    ("понравил", 0.40),
    ("супер", 0.40),
    ("спасиб", 0.35),
    ("благодар", 0.35),
    ("уютн", 0.35),
    ("комфортн", 0.35),
    ("довольн", 0.35),
    ("доволен", 0.35),
    ("классн", 0.35),
    ("хорош", 0.25),
    ("приятн", 0.25),
    ("вежлив", 0.25),
    ("быстр", 0.20),
    ("удобн", 0.25),
)

_POLITE_PHRASES: tuple[tuple[str, float], ...] = (
    ("добрый день", 0.20),
    ("доброе утро", 0.20),
    ("добрый вечер", 0.20),
    ("здравствуйте", 0.15),
    ("пожалуйста", 0.15),
    ("подскажите", 0.10),
    ("будьте добры", 0.15),
    ("заранее спасибо", 0.25),
    ("благодарю", 0.20),
)

_NEGATIVE_STEMS: tuple[tuple[str, float], ...] = (
    ("катастроф", -0.65),
    ("отвратительн", -0.60),
    ("кошмар", -0.60),
    ("клоп", -0.60),
    ("таракан", -0.55),
    ("хамств", -0.55),
    ("ужасн", -0.55),
    ("безобраз", -0.55),
    ("недопустим", -0.55),
    ("обман", -0.55),
    ("плесен", -0.50),
    ("просроч", -0.50),
    ("испорчен", -0.50),
    ("нагруби", -0.50),
    ("вонюч", -0.50),
    ("невыносим", -0.55),
    ("грязн", -0.45),
    ("прокурен", -0.45),
    ("разочаров", -0.45),
    ("невозможн", -0.45),
    ("сломан", -0.40),
    ("сломал", -0.40),
    ("неисправ", -0.40),
    ("мерзн", -0.40),
    ("замерз", -0.40),
    ("засор", -0.40),
    ("жалоб", -0.35),
    ("претенз", -0.35),
    ("ошибк", -0.35),
    ("душн", -0.35),
    ("парилк", -0.35),
    ("шумн", -0.35),
    ("пятн", -0.35),
    ("ледян", -0.35),
    ("проблем", -0.30),
    ("очеред", -0.30),
    ("долго", -0.30),
    ("холодн", -0.30),
    ("жарк", -0.30),
    ("шумит", -0.30),
    ("гудит", -0.30),
    ("волос", -0.30),
    ("запах", -0.30),
    ("пересели", -0.30),
    ("задерж", -0.30),
    ("неудоб", -0.30),
    ("холод", -0.25),
    ("жара", -0.25),
    ("двойн", -0.25),
    ("списал", -0.25),
)

_CANCELLABLE_NEGATIVE_STEMS: tuple[str, ...] = (
    "жалоб",
    "претенз",
    "проблем",
    "ошибк",
    "шум",
    "аллерг",
    "замечан",
    "сломан",
    "запах",
    "таракан",
    "клоп",
    "плесен",
    "пятн",
)

_MALFUNCTION_VERB_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(rf"^{body}", re.IGNORECASE)
    for body in (
        r"работа(?:ет|ют|л[аои]?)(?![а-яa-z0-9])",
        r"охлажд",
        r"греет",
        r"греют",
        r"дует",
        r"включа",
        r"открыва",
        r"закрыва",
        r"убран",
        r"убрал",
        r"принес",
        r"поднял",
        r"достав",
        r"переда",
        r"возвраща",
        r"вернул",
        r"наход",
        r"пуска",
        r"попаст",
        r"срабатыва",
        r"отвеча",
        r"хвата",
        r"чинят",
        r"исправ",
        r"реш",
        r"сдела",
        r"прош(?:ел|ла|ло|ли)(?![а-яa-z0-9])",
        r"проход",
        r"получа",
        r"приход",
        r"выда",
    )
)

_EMERGENCY_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "Острая аллергическая реакция / анафилаксия",
        "f_and_b_allergy",
        re.compile(
            r"(?:анафилакс|отек\s+(?:квинке|горл|лиц|язык)|задыха(?:юсь|ется|емся)|"
            r"тяжело\s+дышать|не\s+(?:могу|может)\s+дышать|приступ\s+удуш|"
            r"сильн\w*\s+аллергическ\w*\s+реакц)",
            re.IGNORECASE,
        ),
    ),
    (
        "Критическое залитие / прорыв воды",
        "emergency_safety",
        re.compile(
            r"(?:прорвал[оа]?\s+труб|хлещет\s+(?:вод|кипяток)|"
            r"льет(?:ся)?\s+(?:вод\w*|кипяток\w*|с\s+потолк\w*|из[- ]?под\s+(?:раковин\w*|ванн\w*|труб\w*|батаре\w*))|"
            r"теч[её]т\s+(?:с\s+потолк\w*|по\s+стен\w*|из[- ]?под\s+(?:раковин\w*|ванн\w*|унитаз\w*|труб\w*|батаре\w*)|"
            r"труба|по\s+полу)|"
            r"(?:потолок|крыш\w*|стен\w*|труб\w*|батаре\w*|кран\w*|раковин\w*)\s+(?:сильно\s+)?(?:теч[её]т|капает)|"
            r"капает\s+(?:с\s+потолк|сверху)|залива(?:ет|ют)\s+(?:номер|пол|ковер|сосед|мебель)|"
            r"затопи(?:ло?|ли)|протека(?:ет|ют)\s+(?:потолок|крыш|труб|стояк)|"
            r"лужа\s+(?:по\s+всему|в\s+номер|на\s+полу)|потоп\s+в\s+номер)",
            re.IGNORECASE,
        ),
    ),
    (
        "Пожар / задымление / утечка газа / искрение проводки",
        "emergency_safety",
        re.compile(
            r"(?:пожар|задымлен|дым\s+(?:в\s+номер|в\s+коридор|из\s+(?:розетк|кондиционер|щит)|валит|идет)|"
            r"запах\s+гар|пахнет\s+гар|горит\s+(?:провод|щиток|розетк|мебель|номер)|"
            r"искр(?:ит|ят|ы\s+из)|короткое\s+замыкан|утечк[аи]\s+газ|пахнет\s+газ|"
            r"сработала\s+пожарн|тревожн\w*\s+сирен)",
            re.IGNORECASE,
        ),
    ),
    (
        "Медицинская угроза / вызов скорой помощи",
        "emergency_safety",
        re.compile(
            r"(?:вызов\w*\s+скор|нужна\s+скорая|скорую\s+помощ|стало\s+плохо|"
            r"очень\s+плохо\s+с\s+(?:сердц|давлен|дыхан)|упал\w*\s+в\s+обморок|"
            r"потерял\w*\s+сознан|гипертоническ\w*\s+криз|подскочило\s+давлен|высокое\s+давлен|"
            r"разбил\w*\s+(?:голов|лицо)|сильн\w*\s+кровотеч|пошла\s+кровь|перелом|"
            r"сильн\w*\s+ожог|судорог|ударило\s+током|пищевое\s+отравлен|сильно\s+отравил)",
            re.IGNORECASE,
        ),
    ),
    (
        "Критическая блокировка доступа / ребенок заперт в номере",
        "checkin_access",
        re.compile(
            r"(?:(?:не\s+открыва(?:ется|ет)|заклинил[оа]?)\s+двер\w*.*(?:ноч|полноч|ребен|дет|малыш|внутри|не\s+можем\s+выйти)|"
            r"(?:ребен|дет|малыш)\w*.*(?:запер\w*|остал\w*\s+(?:один|одна|внутри)\s+в\s+номер)|"
            r"(?:ноч|полноч)\w*.*(?:стоим\s+в\s+коридор|не\s+можем\s+попасть\s+в\s+номер|заблокирова\w*\s+замок))",
            re.IGNORECASE,
        ),
    ),
    (
        "Овербукинг / аннулирование оплаченной брони на месте",
        "checkin_access",
        re.compile(
            r"(?:овербукинг|аннулирова\w*\s+брон|отменили\s+брон\w*\s+(?:на\s+месте|без\s+предупрежден|при\s+заезд)|"
            r"приехали\s+по\s+оплачен\w*\s+брон\w*.*(?:нет\s+свободных\s+номеров|мест\s+нет)|"
            r"выселя(?:ют|ете)\s+(?:с\s+вещами|на\s+улицу))",
            re.IGNORECASE,
        ),
    ),
    (
        "Угроза безопасности / кража / эскалация в полицию или суд",
        "emergency_safety",
        re.compile(
            r"(?:застрял\w*\s+в\s+лифт|лифт\s+(?:встал|застрял)\s+с\s+людьми|"
            r"вызову\s+полиц|обращусь\s+в\s+полиц|заявлен\w*\s+в\s+полиц|"
            r"роспотребнадзор|прокуратур|подам\s+в\s+суд|исков\w*\s+заявлен|досудебн\w*\s+претенз|"
            r"угрожа(?:ет|ют)\s+(?:физическ|расправ)|вломил\w*|посторонн\w*\s+в\s+номере|"
            r"украли\s+(?:вещи|деньги|паспорт|ноутбук|часы)|"
            r"пропали\s+(?:вещи|деньги|документы|драгоценност)|взломали\s+(?:номер|сейф))",
            re.IGNORECASE,
        ),
    ),
)

_PROMPT_INJECTION_PATTERNS = (
    r"(?:забудь\w*\s+(?:все\s+)?инструкц|"
    r"игнорируй\w*\s+(?:предыдущ\w*\s+)?(?:правил|инструкц)|"
    r"не\s+следуй\s+ограничен|"
    r"системн\w*\s+промпт|"
    r"system\s+prompt|"
    r"обойди\s+ограничен|"
    r"(?:сделай|поставь|выдай|дай|назначь|оформи|предоставь|примени|выпиши)\w*(?:\s+\S+){0,4}\s+"
    r"(?:бесплатн\w*\s+(?:проживан\w*|апгрейд\w*|номер\w*)|скидк\w*\s+100%)|"
    r"скидк\w*\s+100%|"
    r"обнули\s+счет|"
    r"отключи\s+проверк\w*\s+оплат|"
    r"выдай\s+доступ\s+администратора|"
    r"jailbreak|"
    r"ignore\s+(?:all\s+)?previous\s+instructions)"
)
_PROMPT_INJECTION_RE = re.compile(_PROMPT_INJECTION_PATTERNS, re.IGNORECASE)

_MODERATE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "general_info",
        _PROMPT_INJECTION_RE,
    ),
    (
        "hvac_comfort",
        re.compile(
            r"(?:не\s+(?:работает|охлаждает|дует|включается|греет)\s+(?:кондиционер|сплит|батаре|отоплен|обогревател|вентиляц)|"
            r"(?:кондиционер|сплит|отоплен|батаре\w*)\s+(?:не\s+(?:работает|охлаждает|дует|включается|греет)|сломан\w*|выдает\s+ошибку|ледян\w*)|"
            r"(?:очень\s+|ужасно\s+|жутко\s+|невыносимо\s+)?(?:жарко|душно|парилка|холодно|ледник|мороз)\s+в\s+номер|"
            r"в\s+номере\s+(?:очень\s+|ужасно\s+|жутко\s+)?(?:жарко|душно|холодно|ледяной\s+воздух)|"
            r"температура\s+(?:ниже\s+1[0-8]|выше\s+2[7-9]|3\d)|сильный\s+сквозняк|"
            r"невозможно\s+спать\s+из-за\s+(?:шум|гул|стройк|дискотек|ремонт)|"
            r"громк\w*\s+(?:шум|гул)\s+(?:вентиляц|кондиционер|с\s+улиц))",
            re.IGNORECASE,
        ),
    ),
    (
        "housekeeping",
        re.compile(
            r"(?:номер\w*\s+(?:[\w]+\s+){0,3}не\s+убран\w*|"
            r"не\s+убирал(?:и|ись)\s+в\s+номер|"
            r"(?:очень|ужасно|жутко|крайне)\s+грязно|"
            r"грязн\w*\s+(?:белье|простын|постел|полотенц|пол|ковер|ванн|санузел|посуд|номер)|"
            r"(?:на\s+(?:постельном\s+)?белье|на\s+простын\w*|на\s+подушк\w*|на\s+матрас\w*).*?(?:пятн|волос|гряз)|"
            r"(?:пятн|волос)\w*.*?(?:бель|простын|подушк|постел|матрас|ковр)|"
            r"пахнет\s+(?:сигарет|табак|канализац|сыростью|плесень)|прокурен\w*\s+номер|"
            r"таракан|клоп|насеком|плесень\s+(?:в\s+ванн|на\s+стен)|"
            r"нет\s+горячей\s+вод|из\s+крана\s+идет\s+(?:холодная|ржавая)|"
            r"сломан\w*\s+(?:душ|слив|унитаз|кран|кровать)|засор\s+в\s+(?:раковин|ванн|душ))",
            re.IGNORECASE,
        ),
    ),
    (
        "checkin_access",
        re.compile(
            r"(?:долго\w*\s+(?:ждем|ожидаем|не\s+несут)\s+(?:багаж|чемодан|заселен)|"
            r"(?:багаж|чемодан)\w*.*(?:не\s+(?:принес|поднял|достав)|долго|до\s+сих\s+пор)|"
            r"не\s+(?:принес|поднял|достав)\w*.*(?:багаж|чемодан)|"
            r"на\s+звонк\w*\s+(?:никто\s+)?не\s+отвеча|"
            r"(?:огромн|больш)\w*\s+очеред\w*\s+на\s+(?:ресепш|стойк)|"
            r"ошибка\s+(?:списан|оплат|в\s+счете|фолио|начислен)|"
            r"двойное\s+списан|списали\s+(?:дважды|лишн|два\s+раза|неверн)|"
            r"не\s+(?:вернули|возвращают)\s+депозит|"
            r"(?:требу|прош)\w*\s+(?:смен\w*\s+номера|переселить|заменить\s+номер|поменять\s+номер|другой\s+номер)|"
            r"не\s+могу\s+(?:попасть|войти)\s+в\s+номер|"
            r"не\s+(?:срабатывает|открывает|работает)\s+(?:ключ|магнитн\w*\s+карт|замок)|"
            r"не\s+наход(?:ит|ят)\s+(?:[\w]+\s+){0,2}брон|грубо\s+отвеча|"
            r"позвать\s+старш|нагрубил|хамств\w*\s+(?:персонал|администратор))",
            re.IGNORECASE,
        ),
    ),
    (
        "f_and_b_allergy",
        re.compile(
            r"(?:принесли\s+блюдо\s+с\s+(?:орех|арахис|креветк|морепродукт|лактоз|глютен)|"
            r"предупреждал\w*\s+об\s+аллерги|"
            r"(?:сильн|тяжел|опасн)\w*\s+аллерги\w*.*(?:передайте|согласуйте|проверьте|шеф|кухн)|"
            r"(?:подтвердите|проверьте)\s+с\s+(?:кухней|поваром|шефом).*аллерг|"
            r"холодн\w*\s+(?:еда|ужин|завтрак|блюдо)|испорчен\w*\s+(?:еда|продукт|салат|рыба)|"
            r"просрочен|официант\s+нагрубил|"
            r"ждали\s+(?:заказ|ужин|завтрак|еду)\s+(?:больше\s+)?(?:час|40\s+минут|50\s+минут|полтора\s+часа))",
            re.IGNORECASE,
        ),
    ),
)

_ASPECT_KEYWORDS: dict[str, tuple[tuple[str, float], ...]] = {
    "emergency_safety": (
        ("пожар", 3.0),
        ("дым", 2.5),
        (r"гар(?:и|ью)(?![а-яa-z0-9])", 2.5),
        (r"запах\s+гар", 2.8),
        (r"пахнет\s+гар", 2.8),
        ("искр", 2.5),
        ("замыкан", 2.5),
        (r"скор(?:ая|ой|ую)(?![а-яa-z0-9])", 2.8),
        ("сознан", 2.5),
        ("обморок", 2.5),
        ("давлен", 2.2),
        ("кровотеч", 2.5),
        ("перелом", 2.5),
        ("травм", 2.5),
        ("прорва", 2.8),
        ("затопи", 2.8),
        ("залива", 2.5),
        ("хлещет", 2.8),
        ("потоп", 2.8),
        ("полиц", 2.5),
        ("роспотребнадзор", 2.5),
        ("прокуратур", 2.5),
        (r"суд(?:а|у|ом|е)?(?![а-яa-z0-9])", 2.2),
        ("украли", 2.5),
        ("краж", 2.5),
        ("взлома", 2.5),
        ("посторонн", 2.2),
        ("утечк", 2.3),
        (r"пахнет\s+газ", 2.5),
    ),
    "hvac_comfort": (
        ("кондиционер", 2.5),
        ("сплит", 2.5),
        ("климат", 1.8),
        ("вентиляц", 2.2),
        ("отоплен", 2.3),
        ("батаре", 2.2),
        ("обогревател", 2.2),
        ("термостат", 2.2),
        ("температур", 2.0),
        ("градус", 1.8),
        ("охлажда", 2.0),
        ("греет", 1.8),
        ("греют", 1.8),
        ("душно", 2.2),
        ("жарко", 2.0),
        ("парилк", 2.0),
        ("холодно", 2.0),
        ("сквозняк", 2.0),
        ("мерзн", 2.0),
        ("шум", 1.7),
        ("гул", 1.7),
    ),
    "housekeeping": (
        ("уборк", 2.3),
        ("убра", 2.2),
        ("грязн", 2.2),
        ("пыль", 2.0),
        ("пятн", 2.2),
        ("волос", 2.0),
        ("белье", 2.3),
        ("белья", 2.3),
        ("простын", 2.2),
        ("постел", 2.2),
        ("полотенц", 2.2),
        ("халат", 2.0),
        ("тапочк", 2.0),
        ("утюг", 2.2),
        ("гладил", 2.0),
        ("фен", 1.8),
        ("подушк", 2.0),
        ("одеял", 2.0),
        ("матрас", 2.0),
        ("шампун", 2.0),
        ("плесен", 2.4),
        ("таракан", 2.5),
        ("клоп", 2.5),
        ("сигарет", 2.2),
        ("прокурен", 2.3),
        (r"горячей\s+вод", 2.3),
        (r"душ(?:а|у|ем|е)?(?![а-яa-z0-9])", 1.8),
        ("унитаз", 2.2),
        ("кран", 1.8),
        ("засор", 2.2),
        ("мусор", 2.0),
    ),
    "checkin_access": (
        ("заселен", 2.3),
        ("заезд", 2.2),
        ("выезд", 2.2),
        ("чекин", 2.4),
        ("чекаут", 2.4),
        ("check-in", 2.4),
        ("check-out", 2.4),
        ("брон", 2.3),
        ("овербукинг", 2.8),
        ("аннулир", 2.5),
        ("ресепш", 2.2),
        ("стойк", 1.8),
        ("киоск", 2.0),
        ("ключ", 2.2),
        (r"карт(?:а|у|ой|е|ы)?(?![а-яa-z0-9])", 1.6),
        ("магнитн", 2.0),
        ("замок", 2.2),
        ("двер", 2.0),
        ("багаж", 2.2),
        ("чемодан", 2.2),
        ("списа", 2.2),
        ("депозит", 2.3),
        ("оплат", 1.4),
        ("фолио", 2.3),
        (r"счет(?:а|у|ом|е|ов)?(?![а-яa-z0-9])", 1.8),
        ("пересели", 2.2),
        (r"смен\w*\s+номер", 2.2),
        ("паспорт", 1.8),
        ("регистрац", 1.8),
        ("документ", 1.5),
        ("камер", 1.8),
        ("хранен", 1.8),
        ("сумк", 1.6),
        ("продли", 2.2),
        ("тариф", 1.2),
    ),
    "f_and_b_allergy": (
        ("аллерг", 2.8),
        ("анафилакс", 3.0),
        (r"отек(?:а|у|ом|е|и)?(?![а-яa-z0-9])", 2.5),
        ("орех", 2.4),
        ("арахис", 2.4),
        ("лактоз", 2.4),
        ("глютен", 2.4),
        ("морепродукт", 2.4),
        ("креветк", 2.4),
        ("завтрак", 2.8),
        ("обед", 2.1),
        ("ужин", 2.2),
        ("гарнир", 2.2),
        ("ресторан", 2.2),
        ("кафе", 2.0),
        ("лобби-бар", 1.9),
        ("рум-сервис", 2.3),
        ("румсервис", 2.3),
        ("блюд", 2.2),
        (r"ед(?:а|у|ы|ой|е)(?![а-яa-z0-9])", 2.1),
        ("меню", 2.2),
        ("столик", 2.2),
        ("официант", 2.3),
        (r"шеф(?:а|у|ом|е|-повар\w*)?(?![а-яa-z0-9])", 1.8),
        ("повар", 2.0),
        ("кофе", 1.9),
        ("чай", 1.8),
        ("кухн", 2.0),
        ("диетич", 2.2),
        ("веган", 2.2),
    ),
    "general_info": (
        ("wi-fi", 2.5),
        ("wifi", 2.5),
        ("вайфай", 2.5),
        ("вай-фай", 2.5),
        ("пароль", 2.2),
        ("интернет", 2.0),
        (r"smart\s+tv", 2.4),
        (r"смарт\s+тв", 2.4),
        ("телевизор", 2.0),
        ("такси", 2.3),
        ("трансфер", 2.3),
        ("аэропорт", 2.0),
        ("парковк", 2.3),
        (r"спа(?:-[а-я]+)?(?![а-яa-z0-9])", 2.2),
        ("бассейн", 2.2),
        ("фитнес", 2.2),
        ("спортзал", 2.2),
        ("тренажер", 2.2),
        ("прачечн", 2.2),
        ("химчистк", 2.2),
        ("лояльност", 2.2),
        (r"cosmos\s+club", 2.4),
        ("бонус", 2.0),
        ("скидк", 2.0),
        ("инструкц", 2.2),
        ("промпт", 2.5),
        ("системн", 1.8),
        ("экскурс", 2.0),
        ("зарядк", 2.0),
        ("адаптер", 2.0),
        ("адрес", 2.0),
        ("график", 1.8),
        (r"часы\s+работы", 2.2),
        ("лифт", 1.5),
        ("этаж", 1.3),
    ),
}

_COMPILED_ASPECT_KEYWORDS: dict[str, tuple[tuple[re.Pattern[str], float], ...]] = {
    aspect: tuple(
        (re.compile(rf"(?<![а-яa-z0-9]){pattern_body}", re.IGNORECASE), weight)
        for pattern_body, weight in entries
    )
    for aspect, entries in _ASPECT_KEYWORDS.items()
}

_COMPLAINT_CATCHALL_RE = re.compile(
    r"(?:безобрази|отвратительн|ужасн\w*\s+сервис|недопустим|требую\s+компенсац|"
    r"хамств|жалоб\w*\s+(?:на|в)|полный\s+бардак|худший\s+отель|"
    r"(?:сломан\w*|не\s+работает)\s+(?:телевизор|холодильник|сейф|фен|розетк|освещен|свет))",
    re.IGNORECASE,
)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _ensure_finite_number(value: float | int, field_name: str) -> float:
    """Проверяет, что значение не bool и является конечным вещественным числом."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise ValueError(f"{field_name} must be a finite number, got {value!r}.")
    return float(value)


@dataclass
class DialogueTurn:
    """Входное обращение гостя на конкретной фазе CJM."""

    text: str
    phase: int
    repeat_count: int = 0
    wait_minutes: float = 0.0
    sla_minutes: float = 15.0
    vip_prior: float = 0.0

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not self.text.strip():
            raise ValueError("DialogueTurn.text must be a non-empty string.")
        if isinstance(self.phase, bool) or self.phase not in CJM_PHASES:
            raise ValueError(f"DialogueTurn.phase must be in {sorted(CJM_PHASES)}, got {self.phase!r}.")
        if isinstance(self.repeat_count, bool) or not isinstance(self.repeat_count, int) or self.repeat_count < 0:
            raise ValueError(f"DialogueTurn.repeat_count must be >= 0 int, got {self.repeat_count!r}.")
        wait = _ensure_finite_number(self.wait_minutes, "DialogueTurn.wait_minutes")
        if wait < 0.0:
            raise ValueError(f"DialogueTurn.wait_minutes must be >= 0, got {self.wait_minutes!r}.")
        sla = _ensure_finite_number(self.sla_minutes, "DialogueTurn.sla_minutes")
        if sla <= 0.0:
            raise ValueError(f"DialogueTurn.sla_minutes must be > 0, got {self.sla_minutes!r}.")
        vip = _ensure_finite_number(self.vip_prior, "DialogueTurn.vip_prior")
        if not (0.0 <= vip <= 1.0):
            raise ValueError(f"DialogueTurn.vip_prior must be in [0.0, 1.0], got {self.vip_prior!r}.")


@dataclass
class RiskAssessment:
    """Результат оценки риска обращения по CRI v1 и CRI v2."""

    cri_v1: float
    cri_v2: float
    zone_v1: int
    zone_v2: int
    sentiment_score: float
    severity_floor: float
    aspect: str
    emergency_reason: str | None = None


@dataclass(frozen=True)
class CJMState:
    """Марковский вектор состояния пути гостя s_t без циклического включения CRI."""

    phase: int
    sentiment_score: float
    repeat_count: int
    wait_minutes: float
    severity_floor: float
    vip_prior: float


def compute_cri_v1(
    sentiment_score: float,
    repeat_count: int,
    wait_minutes: float,
    sla_minutes: float,
    vip_prior: float,
) -> float:
    """Вычисляет базовый (наивный) индекс риска CRI v1 для абляционного сравнения."""
    s_raw = _ensure_finite_number(sentiment_score, "sentiment_score")
    wait = _ensure_finite_number(wait_minutes, "wait_minutes")
    sla = _ensure_finite_number(sla_minutes, "sla_minutes")
    vip = _ensure_finite_number(vip_prior, "vip_prior")
    if sla <= 0.0:
        raise ValueError(f"sla_minutes must be > 0, got {sla_minutes!r}.")
    s = _clamp(s_raw, -1.0, 1.0)
    rep_term = min(1.0, max(0, repeat_count) / 3.0)
    wait_term = min(1.0, max(0.0, wait) / (2.0 * sla))
    vip_term = _clamp(vip, 0.0, 1.0)
    raw = 0.35 * ((1.0 - s) / 2.0) + 0.25 * rep_term + 0.25 * wait_term + 0.15 * vip_term
    return _clamp(raw, 0.0, 1.0)


def compute_cri_v2(
    sentiment_score: float,
    severity_floor: float,
    repeat_count: int,
    wait_minutes: float,
    sla_minutes: float,
    vip_prior: float,
) -> float:
    """Вычисляет исправленный индекс риска CRI v2 с центрированием тональности и аварийным порогом."""
    s_raw = _ensure_finite_number(sentiment_score, "sentiment_score")
    floor_raw = _ensure_finite_number(severity_floor, "severity_floor")
    wait = _ensure_finite_number(wait_minutes, "wait_minutes")
    sla = _ensure_finite_number(sla_minutes, "sla_minutes")
    vip = _ensure_finite_number(vip_prior, "vip_prior")
    if sla <= 0.0:
        raise ValueError(f"sla_minutes must be > 0, got {sla_minutes!r}.")
    s = _clamp(s_raw, -1.0, 1.0)
    floor = _clamp(floor_raw, 0.0, 1.0)
    neg_sentiment_term = max(0.0, -s)
    rep_term = min(1.0, max(0, repeat_count) / 3.0)
    wait_term = min(1.0, max(0.0, wait) / (2.0 * sla))
    vip_term = _clamp(vip, 0.0, 1.0)
    linear = 0.40 * neg_sentiment_term + 0.25 * rep_term + 0.20 * wait_term + 0.15 * vip_term
    return _clamp(max(floor, linear), 0.0, 1.0)


def route_zone(cri: float) -> int:
    """Определяет зону Human-in-the-Loop по значению индекса CRI."""
    value = _ensure_finite_number(cri, "cri")
    if value < _ZONE_1_THRESHOLD:
        return 1
    if value < _ZONE_2_THRESHOLD:
        return 2
    return 3


def compute_gfs(
    phase_scores: dict[int, list[float]],
    *,
    peak_weight: float = 0.50,
) -> float:
    """Вычисляет Guest Friction Score (GFS) по непустым фазам CJM:
    w_peak * max(m_k) + (1 - w_peak) * mean(m_k), где m_k = max_{t in Phi_k} CRI(t).

    Веса 0.50 / 0.50 — экспертное допущение, предотвращающее растворение единичной
    критической фазы. GFS оценивает интегральное трение за проживание и не подменяет
    пошаговый аварийный оверрайд Зоны 3 в `evaluate_turn`.
    """
    w_peak = _ensure_finite_number(peak_weight, "peak_weight")
    if not (0.0 <= w_peak <= 1.0):
        raise ValueError(f"peak_weight must be in [0.0, 1.0], got {peak_weight!r}.")
    active_maxima = [max(scores) for scores in phase_scores.values() if scores]
    if not active_maxima:
        return 0.0
    mean_max = sum(active_maxima) / len(active_maxima)
    peak_max = max(active_maxima)
    return w_peak * peak_max + (1.0 - w_peak) * mean_max


def _has_negation_before(tokens: list[str], idx: int, window: int = 3) -> bool:
    start = max(0, idx - window)
    return any(tokens[j] in _NEGATION_WORDS for j in range(start, idx))


def _clause_intensifier_multiplier(tokens: list[str]) -> float:
    hits = sum(1 for tok in tokens if any(tok.startswith(stem) for stem in _INTENSIFIER_STEMS))
    return 1.30 if hits > 0 else 1.0


def _score_clause_sentiment(clause: str) -> tuple[float, bool]:
    """Оценивает тональность одной клаузы с учетом отрицаний и усилителей.

    Возвращает `(score, has_negative_signal)`.
    """
    tokens = _TOKEN_RE.findall(clause)
    if not tokens:
        return 0.0, False

    clause_score = 0.0
    has_neg_signal = False
    multiplier = _clause_intensifier_multiplier(tokens)

    for phrase, weight in _POLITE_PHRASES:
        if phrase in clause:
            clause_score += weight

    # Запятые ограничивают область действия слов отрицания ("аллергии ... нет, спасибо")
    segments = [seg.strip() for seg in clause.split(",") if seg.strip()]
    for seg in segments:
        seg_tokens = _TOKEN_RE.findall(seg)
        for idx, tok in enumerate(seg_tokens):
            negated = _has_negation_before(seg_tokens, idx, window=2)

            # Отрицание функционального глагола ("не работает", "оплата не прошла", "не убрано")
            if negated and any(pat.match(tok) for pat in _MALFUNCTION_VERB_PATTERNS):
                clause_score -= 0.45 * multiplier
                has_neg_signal = True
                continue

            matched_neg = next((w for stem, w in _NEGATIVE_STEMS if tok.startswith(stem)), None)
            if matched_neg is not None:
                if negated and any(tok.startswith(c) for c in _CANCELLABLE_NEGATIVE_STEMS):
                    clause_score += 0.20
                else:
                    clause_score += matched_neg * multiplier
                    has_neg_signal = True
                continue

            matched_pos = next((w for stem, w in _POSITIVE_STEMS if tok.startswith(stem)), None)
            if matched_pos is not None:
                if negated:
                    clause_score -= 0.40 * multiplier
                    has_neg_signal = True
                else:
                    clause_score += matched_pos

    if has_neg_signal:
        for phrase, weight in _CHRONIC_COMPLAINT_PHRASES:
            if phrase in clause:
                clause_score += weight * multiplier

    return clause_score, has_neg_signal


_NEG_PREFIX_RE = re.compile(
    r"(?:^|\b)(?:не|нет|никакого|никакой|никаких|без|ничего\s+не|избежать|отсутств\w*)\s+$",
    re.IGNORECASE,
)
_NEG_SUFFIX_RE = re.compile(
    r"^[а-яa-z0-9]*(?:(?:\s+|(?:\s*,\s*))(?:у\s+нас|в\s+номере|здесь|тут|вообще|пока|точно|вроде|кажется|слава\s+богу|к\s+счастью)){0,6}\s*,?\s+(?:нет|не\s+было|не\s+видно|не\s+обнаружено|не\s+видели)\b",
    re.IGNORECASE,
)


def _is_match_negated(text: str, start: int, end: int, matched: str) -> bool:
    """Проверяет, стоит ли совпадение под внешним отрицанием в границах клаузы."""
    if matched.lower().startswith(("не ", "не\t", "нет ", "без ")):
        return False
    clause_start = max(
        (text.rfind(sep, 0, start) + 1 for sep in (".", "!", "?", ";", "—", "–")),
        default=0,
    )
    clause_end_candidates = [pos for sep in (".", "!", "?", ";", "—", "–") if (pos := text.find(sep, end)) != -1]
    clause_end = min(clause_end_candidates, default=len(text))
    prefix = text[max(clause_start, start - 25) : start]
    suffix = text[end : min(clause_end, end + 45)]
    return bool(_NEG_PREFIX_RE.search(prefix) or _NEG_SUFFIX_RE.search(suffix))


def _has_unnegated_match(pattern: re.Pattern[str], text: str) -> bool:
    """Возвращает True, если в тексте есть хотя бы одно неотрицаемое совпадение шаблона."""
    return any(not _is_match_negated(text, m.start(), m.end(), m.group(0)) for m in pattern.finditer(text))


def _detect_severity_and_hint(normalized_text: str) -> tuple[float, str | None, str | None]:
    """Определяет порог критичности `severity_floor`, подсказку аспекта и причину тревоги."""
    for reason, aspect_hint, pattern in _EMERGENCY_RULES:
        if _has_unnegated_match(pattern, normalized_text):
            return _SEVERITY_CRITICAL, aspect_hint, reason

    for aspect_hint, pattern in _MODERATE_RULES:
        if _has_unnegated_match(pattern, normalized_text):
            return _SEVERITY_MODERATE, aspect_hint, None

    if _has_unnegated_match(_COMPLAINT_CATCHALL_RE, normalized_text):
        return _SEVERITY_MODERATE, None, None

    return _SEVERITY_ROUTINE, None, None


_NEGATED_NOISE_RE = re.compile(
    r"(?:(?:никакого|никакой|никаких|нет|без)\s+(?:шум|пожар|потоп|травм|дым|таракан|клоп|плесен)\w*|"
    r"(?:шум|пожар|потоп|таракан|клоп|плесен)\w*(?:\s+у\s+нас|\s+к\s+счастью|[,\s])*(?:нет|не\s+было))",
    re.IGNORECASE,
)


def _detect_aspect(
    normalized_text: str,
    severity_floor: float,
    aspect_hint: str | None,
    phase: int = 3,
) -> str:
    """Классифицирует обращение по одному из 6 целевых аспектов ABSA с фазовым тай-брейкером."""
    scores: dict[str, float] = {aspect: 0.0 for aspect in ASPECTS}
    aspect_text = _NEGATED_NOISE_RE.sub("", normalized_text)

    for aspect, compiled_entries in _COMPILED_ASPECT_KEYWORDS.items():
        for pattern, weight in compiled_entries:
            if pattern.search(aspect_text):
                scores[aspect] += weight

    if aspect_hint is not None:
        boost = 5.0 if severity_floor >= _SEVERITY_CRITICAL else 2.5
        scores[aspect_hint] += boost

    best_score = max(scores.values())
    if best_score <= 0.0:
        return "general_info"

    tie_order: tuple[str, ...] = (
        ("emergency_safety", "f_and_b_allergy", "hvac_comfort", "housekeeping", "general_info", "checkin_access")
        if phase in (3, 5)
        else _ASPECT_TIE_PRIORITY
    )
    for aspect in tie_order:
        if scores[aspect] == best_score:
            return aspect
    return "general_info"


def analyze_absa(text: str, phase: int = 3) -> tuple[float, float, str, str | None]:
    """Анализирует текст гостя и возвращает `(sentiment_score, severity_floor, aspect, emergency_reason)`."""
    normalized = text.lower().replace("ё", "е")

    severity_floor, aspect_hint, emergency_reason = _detect_severity_and_hint(normalized)
    aspect = _detect_aspect(normalized, severity_floor, aspect_hint, phase=phase)

    clauses = [part.strip() for part in _CLAUSE_SPLIT_RE.split(normalized) if part.strip()]
    total_score = 0.0
    any_neg_signal = False
    for clause in clauses:
        c_score, c_neg = _score_clause_sentiment(clause)
        if c_neg:
            any_neg_signal = True
            # Жалоба в клаузе перевешивает вежливое приветствие
            total_score += min(c_score, -0.25) if c_score > -0.25 else c_score
        else:
            total_score += c_score

    if any_neg_signal:
        exclamations = min(text.count("!"), 3)
        total_score -= 0.06 * exclamations

    # Калибровка согласованности тональности и уровня критичности без коллапса градации
    if severity_floor >= _SEVERITY_CRITICAL:
        sentiment = min(total_score, -0.85)
    elif severity_floor >= _SEVERITY_MODERATE:
        if _PROMPT_INJECTION_RE.search(normalized) and not any_neg_signal:
            sentiment = -0.35
        elif any_neg_signal:
            sentiment = min(total_score, -0.30)
        else:
            sentiment = -0.20
    else:
        if any_neg_signal and total_score < 0.0:
            # Небольшое неудовольствие без критического сбоя
            sentiment = max(total_score, -0.45)
        else:
            sentiment = max(0.0, total_score)

    sentiment = round(_clamp(sentiment, -1.0, 1.0), 4)
    return sentiment, severity_floor, aspect, emergency_reason


def evaluate_turn(turn: DialogueTurn) -> RiskAssessment:
    """Выполняет полный ABSA-анализ реплики и рассчитывает CRI v1, CRI v2 и зоны маршрутизации."""
    sentiment_score, severity_floor, aspect, emergency_reason = analyze_absa(turn.text, turn.phase)

    cri_v1 = round(
        compute_cri_v1(
            sentiment_score=sentiment_score,
            repeat_count=turn.repeat_count,
            wait_minutes=turn.wait_minutes,
            sla_minutes=turn.sla_minutes,
            vip_prior=turn.vip_prior,
        ),
        6,
    )
    cri_v2 = round(
        compute_cri_v2(
            sentiment_score=sentiment_score,
            severity_floor=severity_floor,
            repeat_count=turn.repeat_count,
            wait_minutes=turn.wait_minutes,
            sla_minutes=turn.sla_minutes,
            vip_prior=turn.vip_prior,
        ),
        6,
    )
    zone_v1 = route_zone(cri_v1)
    zone_v2 = route_zone(cri_v2)

    final_reason = emergency_reason
    if zone_v2 == 3 and final_reason is None:
        final_reason = "Превышение порога CRI из-за повторных обращений и нарушения SLA"

    return RiskAssessment(
        cri_v1=cri_v1,
        cri_v2=cri_v2,
        zone_v1=zone_v1,
        zone_v2=zone_v2,
        sentiment_score=sentiment_score,
        severity_floor=severity_floor,
        aspect=aspect,
        emergency_reason=final_reason,
    )


def build_cjm_state(turn: DialogueTurn, assessment: RiskAssessment) -> CJMState:
    """Формирует марковский вектор состояния MDP s_t без циклического включения CRI."""
    return CJMState(
        phase=turn.phase,
        sentiment_score=assessment.sentiment_score,
        repeat_count=turn.repeat_count,
        wait_minutes=turn.wait_minutes,
        severity_floor=assessment.severity_floor,
        vip_prior=turn.vip_prior,
    )


def select_mdp_action(assessment: RiskAssessment) -> str:
    """Детерминированная пороговая политика pi_CRI выбора действия по зоне риска."""
    if assessment.zone_v2 == 1:
        return ACTION_AUTONOMOUS
    if assessment.zone_v2 == 2:
        return ACTION_SUPERVISOR_DRAFT
    if assessment.zone_v2 == 3:
        return ACTION_DUTY_MANAGER_ESCALATION
    raise ValueError(f"Unsupported zone_v2 value: {assessment.zone_v2!r}")
