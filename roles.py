"""تعریف نقش‌ها و منطق پخش نقش‌ها (بدون وابستگی به تلگرام)."""
import random

MAFIA = "مافیا"
CITIZEN = "شهروند"
INDEPENDENT = "مستقل"

# نام نقش -> (تیم، توضیح)
ROLES = {
    "پدرخوانده": (MAFIA, "رئیس مافیا. شب‌ها تصمیم نهایی شلیک با شماست. استعلام کارآگاه روی شما منفی است."),
    "دکتر لکتر": (MAFIA, "پزشک مافیا. هر شب می‌توانید یکی از اعضای مافیا را از شلیک تک‌تیرانداز نجات دهید."),
    "مافیای ساده": (MAFIA, "عضو تیم مافیا. شب‌ها با تیم خود برای حذف شهروندان همفکری می‌کنید."),
    "دکتر": (CITIZEN, "هر شب یک نفر را نجات می‌دهید (خودتان را فقط یک‌بار)."),
    "کارآگاه": (CITIZEN, "هر شب از گرداننده استعلام یک نفر را می‌گیرید که مافیاست یا نه."),
    "تک‌تیرانداز": (CITIZEN, "شب‌ها می‌توانید به یک نفر شلیک کنید. اگر شهروند را بزنید، خودتان حذف می‌شوید."),
    "رویین‌تن": (CITIZEN, "شلیک شب اول مافیا روی شما اثری ندارد. یک‌بار می‌توانید استعلام نقش‌های حذف‌شده را بگیرید."),
    "شهروند ساده": (CITIZEN, "نقش ویژه‌ای ندارید. با استدلال و رأی‌گیری مافیا را پیدا کنید."),
}

MIN_PLAYERS = 4
DEFAULT_ROLE = "شهروند ساده"
MAFIA_ORDER = ["پدرخوانده", "دکتر لکتر"]          # بقیه: مافیای ساده
CITIZEN_ORDER = ["دکتر", "کارآگاه", "تک‌تیرانداز", "رویین‌تن"]


def team_of(role: str) -> str:
    return ROLES.get(role, (INDEPENDENT, ""))[0]


def describe(role: str) -> str:
    return ROLES.get(role, (None, "توضیح این نقش را از گرداننده بپرسید."))[1]


def default_roles(n: int) -> list[str]:
    """چیدمان پیش‌فرض بر اساس تعداد بازیکن."""
    mafia_count = max(1, n // 3)
    roles = [MAFIA_ORDER[i] if i < len(MAFIA_ORDER) else "مافیای ساده" for i in range(mafia_count)]
    specials = min(len(CITIZEN_ORDER), max(1, (n - mafia_count) // 2))
    roles += CITIZEN_ORDER[:specials]
    roles += [DEFAULT_ROLE] * (n - len(roles))
    return roles


def parse_roles(text: str) -> dict[str, int]:
    """'پدرخوانده, مافیای ساده:2, دکتر' -> {'پدرخوانده':1, 'مافیای ساده':2, 'دکتر':1}"""
    result: dict[str, int] = {}
    for part in text.replace("،", ",").replace("\n", ",").split(","):
        part = part.strip()
        if not part:
            continue
        name, count = part, 1
        if ":" in part:
            name, _, num = part.rpartition(":")
            name = name.strip()
            num = num.strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
            if not num.isdigit() or int(num) < 1:
                raise ValueError(f"تعداد نامعتبر: «{part}»")
            count = int(num)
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
