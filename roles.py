"""نقش‌های سناریوی «پدرخوانده» (با نوستراداموس) و منطق پخش نقش‌ها.

توضیح نقش‌ها را می‌توانید مستقیم در دیکشنری ROLES ویرایش کنید تا با قوانین گروه شما یکی باشد.
"""
from __future__ import annotations

import random

MAFIA = "مافیا"
CITIZEN = "شهروند"
INDEPENDENT = "مستقل"

# نام نقش -> (تیم، توضیح)
ROLES = {
    # --- تیم مافیا ---
    "پدرخوانده": (MAFIA,
        "رئیس تیم مافیا. تصمیم شلیک شب با شماست. به جای شلیک می‌توانید «حس ششم» بزنید: "
        "نقش دقیق یک نفر را حدس می‌زنید و اگر درست باشد، او از بازی خارج می‌شود (حتی اگر نجات داده شود). "
        "یک‌بار در برابر شلیک شب در امان هستید."),
    "ماتادور": (MAFIA,
        "هر شب توانایی یک نفر را برای همان شب و روز بعد از کار می‌اندازید. "
        "دو شب پشت سر هم نمی‌توانید یک نفر را انتخاب کنید."),
    "ساول گودمن": (MAFIA,
        "یک‌بار در بازی، وقتی یکی از هم‌تیمی‌هایتان خارج شده باشد، می‌توانید به جای شلیک آن شب "
        "یک نفر را «خریداری» کنید. اگر او شهروند ساده باشد به تیم مافیا می‌پیوندد؛ وگرنه خرید بی‌اثر است."),
    "مافیای ساده": (MAFIA,
        "عضو تیم مافیا. شب‌ها با تیم خود برای حذف شهروندان همفکری می‌کنید."),

    # --- تیم شهروند ---
    "دکتر واتسون": (CITIZEN,
        "هر شب یک نفر را از شلیک نجات می‌دهید. خودتان را فقط یک‌بار در کل بازی."),
    "لئون حرفه‌ای": (CITIZEN,
        "تک‌تیرانداز شهر با دو تیر. اگر به مافیا شلیک کنید او خارج می‌شود و اگر به شهروند بزنید، خودتان. "
        "یک جلیقه دارید و اولین شلیک شب مافیا روی شما اثر ندارد."),
    "همشهری کین": (CITIZEN,
        "یک‌بار در بازی، شب یک نفر را نشانه می‌گیرید. اگر مافیا باشد، گرداننده روز بعد هویتش را اعلام می‌کند "
        "و شما شب بعد از بازی خارج می‌شوید. اگر مافیا نباشد اتفاقی نمی‌افتد."),
    "کنستانتین": (CITIZEN,
        "یک‌بار در بازی، شب می‌توانید یکی از بازیکنان خارج‌شده را به بازی برگردانید."),
    "شهروند ساده": (CITIZEN,
        "نقش ویژه‌ای ندارید. با استدلال و رأی‌گیری مافیا را پیدا کنید."),

    # --- مستقل ---
    "نوستراداموس": (INDEPENDENT,
        "شب اول به تعداد مافیاهای بازی (حداقل ۳ نفر) را انتخاب می‌کنید و گرداننده می‌گوید چند نفر از آن‌ها مافیا هستند. "
        "استعلام پدرخوانده منفی است. اگر بیشترین تعداد ممکن را ببینید، مجبورید با تیم مافیا بازی کنید؛ "
        "وگرنه خودتان تیمتان را انتخاب می‌کنید. شلیک شب روی شما اثر ندارد."),
}

# نام‌های کوتاه/جایگزین که در /setroles پذیرفته می‌شوند
ALIASES = {
    "پدر": "پدرخوانده", "گادفادر": "پدرخوانده",
    "ساول": "ساول گودمن", "گودمن": "ساول گودمن",
    "مافیا": "مافیای ساده",
    "واتسون": "دکتر واتسون", "دکتر": "دکتر واتسون",
    "لئون": "لئون حرفه‌ای",
    "کین": "همشهری کین",
    "کنستانتین": "کنستانتین",
    "نوستر": "نوستراداموس",
    "شهروند": "شهروند ساده",
}

MIN_PLAYERS = 4
DEFAULT_ROLE = "شهروند ساده"
MAFIA_ORDER = ["پدرخوانده", "ماتادور", "ساول گودمن"]          # بقیه: مافیای ساده
CITIZEN_ORDER = ["دکتر واتسون", "لئون حرفه‌ای", "همشهری کین", "کنستانتین"]
NOSTRADAMUS_MIN_PLAYERS = 7


def _norm(s: str) -> str:
    return s.replace("‌", "").replace(" ", "").replace("ي", "ی").replace("ك", "ک")


_LOOKUP = {_norm(k): k for k in ROLES} | {_norm(k): v for k, v in ALIASES.items()}


def canonical(name: str) -> str:
    """نام واردشده را به نام رسمی نقش تبدیل می‌کند (اگر شناخته‌شده باشد)."""
    return _LOOKUP.get(_norm(name), name.strip())


def team_of(role: str) -> str:
    return ROLES.get(role, (INDEPENDENT, ""))[0]


def describe(role: str) -> str:
    return ROLES.get(role, (None, "توضیح این نقش را از گرداننده بپرسید."))[1]


def default_roles(n: int) -> list[str]:
    """چیدمان پیش‌فرض سناریوی پدرخوانده. با ۱۰ نفر دقیقاً چیدمان استاندارد:
    پدرخوانده، ماتادور، ساول گودمن، نوستراداموس، واتسون، لئون، کین، کنستانتین + ۲ شهروند ساده."""
    mafia_count = max(1, n // 3)
    roles = [MAFIA_ORDER[i] if i < len(MAFIA_ORDER) else "مافیای ساده" for i in range(mafia_count)]
    if n >= NOSTRADAMUS_MIN_PLAYERS:
        roles.append("نوستراداموس")
    specials = min(len(CITIZEN_ORDER), max(1, n - len(roles) - 2))
    roles += CITIZEN_ORDER[:specials]
    roles += [DEFAULT_ROLE] * (n - len(roles))
    return roles


def parse_roles(text: str) -> dict[str, int]:
    """'پدرخوانده, مافیا:2, لئون' -> {'پدرخوانده':1, 'مافیای ساده':2, 'لئون حرفه‌ای':1}"""
    result: dict[str, int] = {}
    for part in text.replace("،", ",").replace("\n", ",").split(","):
        part = part.strip()
        if not part:
            continue
        name, count = part, 1
        if ":" in part:
            name, _, num = part.rpartition(":")
            num = num.strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
            if not num.isdigit() or int(num) < 1:
                raise ValueError(f"تعداد نامعتبر: «{part}»")
            count = int(num)
        name = canonical(name)
        if not name:
            raise ValueError(f"نام نقش خالی است: «{part}»")
        result[name] = result.get(name, 0) + count
    if not result:
        raise ValueError("هیچ نقشی وارد نشده.")
    return result


def build_role_list(n: int, custom: dict[str, int] | None) -> list[str]:
    if custom is None:
        return default_roles(n)
    roles = [r for r, c in custom.items() for _ in range(c)]
    if len(roles) > n:
        raise ValueError(f"تعداد نقش‌ها ({len(roles)}) از تعداد بازیکنان ({n}) بیشتر است.")
    roles += [DEFAULT_ROLE] * (n - len(roles))
    return roles


def assign(player_ids: list[int], custom: dict[str, int] | None = None) -> dict[int, str]:
    roles = build_role_list(len(player_ids), custom)
    random.SystemRandom().shuffle(roles)
    return dict(zip(player_ids, roles))


def nostradamus_rule(role_list) -> str:
    """قانون نوستراداموس با توجه به تعداد مافیاهای همین بازی."""
    mafia = sum(1 for r in role_list if team_of(r) == MAFIA)
    picks = max(3, mafia)
    visible = mafia - (1 if "پدرخوانده" in role_list else 0)
    return (f"در این بازی {mafia} مافیا هست. شب اول {picks} نفر را انتخاب می‌کنید و گرداننده می‌گوید چند نفر از آن‌ها مافیا هستند "
            f"(استعلام پدرخوانده منفی است، پس حداکثر {visible} نفر را می‌بینید). "
            f"اگر {visible} نفر دیدید، مجبورید با تیم مافیا بازی کنید؛ وگرنه خودتان تیمتان را انتخاب می‌کنید. "
            "شلیک شب روی شما اثر ندارد.")


# کارت‌های حرکت آخر: نام -> توضیح (قابل ویرایش)
LAST_MOVE_CARDS = {
    "ذهن زیبا": "بازیکن اخراجی نوستراداموس را حدس می‌زند. اگر درست باشد، خودش به بازی برمی‌گردد و نوستراداموس از بازی خارج می‌شود.",
    "تغییر چهره": "بازیکن اخراجی نقش خود را با یکی از بازیکنان حاضر عوض می‌کند.",
    "دستبند": "بازیکن اخراجی به یک نفر دستبند می‌زند و توانایی او برای یک شب گرفته می‌شود.",
    "سکوت بره‌ها": "بازیکن اخراجی یک نفر را انتخاب می‌کند که روز بعد حق صحبت ندارد.",
    "افشای هویت": "بازیکن اخراجی باید نقش خود را برای همه اعلام کند.",
}
