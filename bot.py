"""ربات تلگرام پخش نقش بازی مافیا (MafiaDelft).

همه‌چیز در پیوی انجام می‌شود و ربات هیچ پیامی در گروه نمی‌فرستد:
1. گرداننده در پیوی ربات /newgame می‌زند، سناریو و تعداد بازیکن را انتخاب می‌کند
   و نقش‌ها را با دکمه‌های + و − تنظیم می‌کند.
2. ربات یک لینک ورود می‌دهد؛ گرداننده آن را در گروه می‌فرستد. فقط به اندازه‌ی ظرفیت بازی
   می‌توانند وارد شوند.
3. گرداننده «پخش نقش‌ها» را می‌زند؛ نقش هر نفر در پیوی خودش ارسال می‌شود.
4. بعد از پخش، گرداننده با دکمه «کارت حرکت آخر» یک کارت تصادفی می‌کشد.
"""
from __future__ import annotations

import html
from urllib.parse import quote, urlencode
import logging
import os
import random
import secrets

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Update
from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, filters

import roles as R

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
log = logging.getLogger("mafia")

GAMES: dict[str, dict] = {}       # کد بازی -> بازی
MOD_GAME: dict[int, str] = {}     # گرداننده -> کد بازی
PLAYER_GAME: dict[int, str] = {}  # بازیکن -> کد بازی
# هر بار پخش نقش -> متن «نقش‌های این بازی» (برای دکمه‌ی زیر پیام نقش بازیکنان؛ بعد از پایان بازی هم می‌ماند)
DEAL_INFO: dict[str, str] = {}
HTML = ParseMode.HTML
DEFAULT_SIZE = 10
TEAM_ICON = {R.MAFIA: "🔴", R.CITIZEN: "🔵", R.INDEPENDENT: "⚪"}

# مراحل بازی
SCENARIO, SIZE, ROLES, LOBBY, DEALT = "scenario", "size", "roles", "lobby", "dealt"


def esc(s: str) -> str:
    return html.escape(s)


def mention(uid: int, name: str) -> str:
    return f'<a href="tg://user?id={uid}">{esc(name)}</a>' if uid > 0 else esc(name)


def fa(n: int) -> str:
    return str(n).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


# ---------- وضعیت بازی ----------

def new_game(mod_id: int, mod_name: str) -> dict:
    code = secrets.token_urlsafe(6)
    g = {"code": code, "mod": mod_id, "mod_name": mod_name, "stage": SCENARIO,
         "scenario": None, "size": DEFAULT_SIZE, "lineup": {}, "published": False,
         "players": {}, "msg": None, "assignment": {}, "cards": [], "test": False}
    GAMES[code] = g
    MOD_GAME[mod_id] = code
    return g


def end_game(g: dict) -> None:
    GAMES.pop(g["code"], None)
    if MOD_GAME.get(g["mod"]) == g["code"]:
        del MOD_GAME[g["mod"]]
    for uid in g["players"]:
        if PLAYER_GAME.get(uid) == g["code"]:
            del PLAYER_GAME[uid]


def mod_game(uid: int) -> dict | None:
    code = MOD_GAME.get(uid)
    return GAMES.get(code) if code else None


def sync_fake_players(g: dict) -> None:
    """در بازی آزمایشی، تعداد بازیکنان ساختگی را با ظرفیت بازی یکی می‌کند."""
    if not g["test"]:
        return
    real = {u: n for u, n in g["players"].items() if u > 0}
    fakes = {-i: f"بازیکن آزمایشی {i}" for i in range(1, max(0, g["size"] - len(real)) + 1)}
    g["players"] = {**real, **fakes}


def scenario_title(g: dict) -> str:
    """اسم سناریو؛ اگر چیدمان با بازی استاندارد فرق داشته باشد: «بر پایه‌ی ...»."""
    if not g["scenario"]:
        return ""
    name = R.SCENARIOS[g["scenario"]]["name"]
    if g["stage"] in (SCENARIO, SIZE) or not g["lineup"] or R.is_standard(g["scenario"], g["lineup"]):
        return name
    return f"بر پایه‌ی {name}"


def lineup_total(g: dict) -> int:
    return sum(g["lineup"].values())


def lineup_text(lineup: dict[str, int]) -> str:
    return "، ".join(f"{esc(r)}" + (f" ×{fa(c)}" if c > 1 else "") for r, c in lineup.items() if c)


def teams_text(lineup: dict[str, int]) -> str:
    t = R.team_counts(lineup)
    parts = [f"{TEAM_ICON[k]} {k} {fa(v)}" for k, v in t.items() if v or k != R.INDEPENDENT]
    return " | ".join(parts)


# ---------- پیام کنترل گرداننده (یک پیام که در هر مرحله عوض می‌شود) ----------

def render(g: dict, bot_username: str) -> tuple[str, Kb]:
    st = g["stage"]
    sc_name = scenario_title(g)

    if st == SCENARIO:
        rows = [[Btn(f"🎬 {sc['name']}", callback_data=f"sc:{key}")] for key, sc in R.SCENARIOS.items()]
        rows.append([Btn("❌ لغو", callback_data="cancel")])
        title = "🧪 <b>بازی آزمایشی</b>" if g["test"] else "🎭 <b>بازی جدید</b>"
        return f"{title}\n\nسناریو را انتخاب کنید:", Kb(rows)

    if st == SIZE:
        text = (f"🎭 <b>{esc(sc_name)}</b>\n\n👥 بازی چند نفره است؟ (بدون گرداننده)\n\n"
                f"<b>{fa(g['size'])} نفر</b>")
        if g["test"]:
            text += "\n\n🧪 شما هم یکی از بازیکن‌ها هستید؛ جای بقیه بازیکن ساختگی گذاشته می‌شود."
        elif g["players"]:
            text += f"\n\n({fa(len(g['players']))} نفر الان وارد شده‌اند)"
        rows = [[Btn("➖", callback_data="sz:-1"), Btn(f"{fa(g['size'])} نفر", callback_data="noop"),
                 Btn("➕", callback_data="sz:+1")],
                [Btn("✅ ادامه: انتخاب نقش‌ها", callback_data="sz:ok")]]
        if not g["published"]:
            rows.append([Btn("↩️ تغییر سناریو", callback_data="sz:back")])
        return text, Kb(rows)

    if st == ROLES:
        total, size = lineup_total(g), g["size"]
        if total == size:
            status = f"✅ جمع نقش‌ها: {fa(total)} از {fa(size)}"
        elif total < size:
            status = f"⚠️ جمع نقش‌ها: {fa(total)} از {fa(size)} — {fa(size - total)} نقش کم است"
        else:
            status = f"⚠️ جمع نقش‌ها: {fa(total)} از {fa(size)} — {fa(total - size)} نقش اضافه است"
        text = (f"🎭 <b>{esc(sc_name)}</b> — {fa(size)} نفر\n\n"
                f"با ➕ و ➖ نقش‌ها را اضافه یا کم کنید. روی اسم نقش بزنید تا توضیحش را ببینید.\n\n"
                f"{teams_text(g['lineup'])}\n{status}")
        rows = []
        core = R.SCENARIOS[g["scenario"]]["bank"]
        for i, role in enumerate(R.full_bank(g["scenario"])):
            if i == len(core):
                rows.append([Btn("➕ بانک نقش اضافه ➕", callback_data="noop")])
            c = g["lineup"].get(role, 0)
            label = f"{TEAM_ICON[R.team_of(role)]} {role}" + (f" ({fa(c)})" if c else " —")
            rows.append([Btn("➖", callback_data=f"rm:{i}"), Btn(label, callback_data=f"ri:{i}"),
                         Btn("➕", callback_data=f"rp:{i}")])
        rows.append([Btn("♻️ چیدمان پیش‌فرض", callback_data="ro:reset"),
                     Btn("👥 تعداد بازیکن", callback_data="ro:size")])
        rows.append([Btn("✅ تأیید نقش‌ها", callback_data="ro:ok")])
        return text, Kb(rows)

    if st == LOBBY:
        link = f"https://t.me/{bot_username}?start=j_{g['code']}"
        n, size = len(g["players"]), g["size"]
        lines = [f"🎭 <b>{esc(sc_name)}</b> — {fa(size)} نفر\n",
                 "🔗 <b>لینک ورود بازیکنان</b>",
                 "👇 دکمه‌ی <b>«📤 فرستادن لینک به گروه»</b> را بزنید و گروه را انتخاب کنید.",
                 "(یا روی لینک زیر بزنید تا کپی شود)",
                 f"<code>{link}</code>\n",
                 f"<b>بازیکنان ({fa(n)} از {fa(size)}):</b>"]
        lines += [f"{i}. {mention(u, name)}" for i, (u, name) in enumerate(g["players"].items(), 1)] \
            or ["هنوز کسی وارد نشده."]
        if g["test"]:
            lines.append("🧪 بازی آزمایشی: هر دوستی که با لینک وارد شود، جای یک بازیکن ساختگی را می‌گیرد.")
        elif n >= size:
            lines.append("✅ ظرفیت پر شد. کس دیگری نمی‌تواند وارد شود.")
        lines.append(f"\n<b>نقش‌ها:</b> {lineup_text(g['lineup'])}\n{teams_text(g['lineup'])}")
        share = "https://t.me/share/url?" + urlencode(
            {"url": link, "text": f"🎭 بازی مافیا ({sc_name}) — برای ورود روی لینک بزنید"}, quote_via=quote)
        rows = [[Btn("📤 فرستادن لینک به گروه", url=share)],
                [Btn("🎲 پخش نقش‌ها", callback_data="deal")],
                [Btn("✏️ نقش‌ها و تعداد", callback_data="edit")]]
        if g["players"]:
            rows.append([Btn("👤 حذف بازیکن", callback_data="kickmenu")])
        rows.append([Btn("❌ لغو بازی", callback_data="cancel")])
        return "\n".join(lines), Kb(rows)

    return "", Kb([])


async def show(context: ContextTypes.DEFAULT_TYPE, g: dict, fresh: bool = False) -> None:
    """پیام کنترل گرداننده را با مرحله‌ی فعلی به‌روز می‌کند (یا پیام تازه می‌فرستد)."""
    if g["stage"] == DEALT:
        return
    username = (await context.bot.get_me()).username
    text, kb = render(g, username)
    if g["msg"] and not fresh:
        try:
            await context.bot.edit_message_text(text, g["mod"], g["msg"], parse_mode=HTML,
                                                reply_markup=kb, disable_web_page_preview=True)
            return
        except BadRequest as e:
            if "not modified" in str(e):
                return
    msg = await context.bot.send_message(g["mod"], text, parse_mode=HTML, reply_markup=kb,
                                         disable_web_page_preview=True)
    g["msg"] = msg.message_id


# ---------- دستورات ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    arg = context.args[0] if context.args else ""
    if arg.startswith("j_"):
        await join(update, context, arg[2:])
        return
    await update.message.reply_text(
        "🎭 <b>MafiaDelft</b>\n\nسلام! 👋 من نقش‌های بازی مافیا را پخش می‌کنم.\n\n"
        "🎩 <b>گرداننده:</b> /newgame بزنید، سناریو و نقش‌ها را انتخاب کنید، "
        "لینک ورود را در گروه بفرستید و بعد «پخش نقش‌ها» را بزنید.\n"
        "🙋 <b>بازیکن:</b> روی لینکی که گرداننده فرستاده بزنید؛ نقشتان همین‌جا می‌آید.\n\n"
        "لیست نقش‌ها و کارت‌ها: /roles", parse_mode=HTML)


async def join(update: Update, context: ContextTypes.DEFAULT_TYPE, code: str) -> None:
    user = update.effective_user
    reply = update.message.reply_text
    g = GAMES.get(code)
    if not g or not g["published"]:
        await reply("این لینک دیگر معتبر نیست. لینک جدید را از گرداننده بگیرید.")
        return
    if user.id == g["mod"]:
        await reply("شما گرداننده‌ی این بازی هستید و نمی‌توانید بازیکن باشید.")
        return
    if g["stage"] == DEALT:
        if user.id in g["players"]:
            await reply("شما در این بازی هستید و نقشتان قبلاً برایتان فرستاده شده. پیام‌های بالا را ببینید.")
        else:
            await reply("نقش‌های این بازی پخش شده و بازی شروع شده است. دیگر نمی‌توانید وارد شوید.")
        return
    if user.id in g["players"]:
        await reply("شما قبلاً وارد این بازی شده‌اید. منتظر پخش نقش‌ها بمانید.")
        return
    taken = sum(1 for u in g["players"] if u > 0 or not g["test"])  # در بازی آزمایشی، ساختگی‌ها جا را نمی‌گیرند
    if taken >= g["size"]:
        await reply(f"⛔ ظرفیت این بازی ({fa(g['size'])} نفر) پر شده است.")
        return
    old = GAMES.get(PLAYER_GAME.get(user.id, ""))
    if old and old["stage"] != DEALT and user.id in old["players"]:
        del old["players"][user.id]
        await show(context, old)
    g["players"][user.id] = user.full_name
    PLAYER_GAME[user.id] = code
    sync_fake_players(g)  # بازی آزمایشی: یک بازیکن ساختگی کم می‌شود
    await update.message.reply_text(
        f"✅ وارد بازی شدید (گرداننده: {esc(g['mod_name'])}).\nنقش شما بعد از پخش، همین‌جا ارسال می‌شود.",
        parse_mode=HTML, reply_markup=Kb([[Btn("🚪 خروج از بازی", callback_data=f"leave:{code}")]]))
    await show(context, g)


async def newgame(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    old = mod_game(user.id)
    if old:
        end_game(old)
    g = new_game(user.id, user.full_name)
    await show(context, g, fresh=True)


async def testgame(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """بازی آزمایشی: دقیقاً مثل بازی واقعی (سناریو ← تعداد ← نقش‌ها)، ولی جای خالی را بازیکن ساختگی پر می‌کند."""
    user = update.effective_user
    old = mod_game(user.id)
    if old:
        end_game(old)
    g = new_game(user.id, user.full_name)
    g.update(test=True, players={user.id: user.full_name})
    await update.message.reply_text(
        "🧪 <b>بازی آزمایشی</b>\n\nمثل بازی واقعی سناریو، تعداد و نقش‌ها را انتخاب کنید. "
        "شما هم یکی از بازیکن‌ها هستید و نقشتان برایتان می‌آید؛ جای بقیه بازیکن ساختگی گذاشته می‌شود.\n"
        "👥 اگر لینک را برای دوستانتان بفرستید، هر کس وارد شود جای یک بازیکن ساختگی را می‌گیرد.",
        parse_mode=HTML)
    await show(context, g, fresh=True)


def game_roles_text(g: dict, role_list: list[str]) -> str:
    """نقش‌های همین دست بازی با تعداد هر تیم و توضیح هر نقش (بدون اینکه بگوید نقش دست کیست)."""
    lineup = {r: role_list.count(r) for r in R.full_bank(g["scenario"]) if r in role_list}
    lines = [f"📖 <b>نقش‌های این بازی — {esc(scenario_title(g))}</b>",
             f"{fa(len(role_list))} بازیکن | {teams_text(lineup)}"]
    for team in (R.MAFIA, R.CITIZEN, R.INDEPENDENT):
        team_roles = [r for r in lineup if R.team_of(r) == team]
        if team_roles:
            lines.append(f"\n<b>{TEAM_ICON[team]} تیم {team} ({fa(sum(lineup[r] for r in team_roles))} نفر)</b>")
            for r in team_roles:
                desc = R.nostradamus_rule(role_list) if r == "نوستراداموس" else R.describe(r, g["scenario"])
                count = f" ×{fa(lineup[r])}" if lineup[r] > 1 else ""
                lines.append(f"• <b>{esc(r)}</b>{count}: {esc(desc)}")
    return "\n".join(lines)


def split_text(text: str, limit: int = 3500) -> list[str]:
    """متن بلند را بین خط‌ها به چند پیام تقسیم می‌کند (سقف پیام تلگرام ۴۰۹۶ کاراکتر است)."""
    parts, cur = [], ""
    for line in text.split("\n"):
        if cur and len(cur) + len(line) + 1 > limit:
            parts.append(cur)
            cur = line
        else:
            cur = f"{cur}\n{line}" if cur else line
    parts.append(cur)
    return parts


def scenario_info(key: str) -> str:
    """توضیح بازی استاندارد یک سناریو + کارت‌ها + بانک نقش اضافه."""
    sc = R.SCENARIOS[key]
    std = R.standard_lineup(key)
    lines = [f"🎬 <b>سناریوی {esc(sc['name'])}</b>",
             f"بازی استاندارد {fa(sc['standard'])} نفره: {lineup_text(std)}",
             teams_text(std)]
    for team in (R.MAFIA, R.CITIZEN, R.INDEPENDENT):
        team_roles = [r for r in std if R.team_of(r) == team]
        if team_roles:
            lines.append(f"\n<b>{TEAM_ICON[team]} تیم {team}</b>")
            lines += [f"• <b>{esc(r)}</b>: {esc(R.describe(r, key))}" for r in team_roles]
    if sc.get("notes"):
        lines.append("\n<b>📜 قوانین این سناریو</b>")
        lines += [f"• {n}" for n in sc["notes"]]  # متن ثابت خود ما، HTML مجاز
    if sc["cards"]:
        lines.append("\n<b>🃏 کارت‌های حرکت آخر</b>")
        lines += [f"• <b>{esc(c)}</b>: {esc(d)}" for c, d in sc["cards"].items()]
    else:
        lines.append("\n🃏 این سناریو کارت حرکت آخر ندارد.")
    extras = [r for r in R.full_bank(key) if r not in std]
    if sc.get("extras") and extras:
        lines.append("\n<b>➕ بانک نقش اضافه</b>\nبرای بازی با تعداد بیشتر، با نظر جمع از این نقش‌ها اضافه کنید. "
                     f"با اضافه کردن نقش، بازی دیگر {esc(sc['name'])} استاندارد نیست و «بر پایه‌ی» آن است.")
        lines += [f"• {TEAM_ICON[R.team_of(r)]} <b>{esc(r)}</b>: {esc(R.describe(r, key))}" for r in extras]
    return "\n".join(lines)


def scenarios_menu_kb() -> Kb:
    return Kb([[Btn(f"🎬 {sc['name']}", callback_data=f"info:{key}")] for key, sc in R.SCENARIOS.items()])


async def roles_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("📖 توضیح نقش‌های کدام سناریو را می‌خواهید؟", reply_markup=scenarios_menu_kb())


# ---------- دکمه‌ها ----------

async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = q.from_user
    data = q.data

    if data.startswith("info:"):
        key = data[5:]
        await q.answer()
        if key in R.SCENARIOS:
            parts = split_text(scenario_info(key))
            back = Kb([[Btn("↩️ سناریوهای دیگر", callback_data="info:menu")]])
            await q.edit_message_text(parts[0], parse_mode=HTML, reply_markup=back if len(parts) == 1 else None)
            for i, part in enumerate(parts[1:], 2):
                await context.bot.send_message(q.from_user.id, part, parse_mode=HTML,
                                               reply_markup=back if i == len(parts) else None)
        else:
            await q.edit_message_text("📖 توضیح نقش‌های کدام سناریو را می‌خواهید؟", reply_markup=scenarios_menu_kb())
        return

    if data.startswith("gi:"):
        info = DEAL_INFO.get(data[3:])
        if not info:
            await q.answer("اطلاعات این بازی دیگر در دسترس نیست.", show_alert=True)
            return
        await q.answer()
        for part in split_text(info):
            await context.bot.send_message(user.id, part, parse_mode=HTML)
        return

    if data.startswith("leave:"):
        g = GAMES.get(data[6:])
        if not g or g["stage"] == DEALT or user.id not in g["players"]:
            await q.answer("دیگر امکان خروج نیست.", show_alert=True)
            return
        del g["players"][user.id]
        PLAYER_GAME.pop(user.id, None)
        sync_fake_players(g)
        await q.answer()
        await q.edit_message_text("از بازی خارج شدید.")
        await show(context, g)
        return

    g = mod_game(user.id)
    if not g:
        await q.answer("بازی فعالی ندارید. /newgame", show_alert=True)
        return
    st = g["stage"]
    kind, _, arg = data.partition(":")

    if data == "noop":
        await q.answer()

    elif data == "cancel":
        end_game(g)
        await q.answer()
        await q.edit_message_text("❌ بازی لغو شد. بازی جدید: /newgame")

    # --- انتخاب سناریو ---
    elif kind == "sc" and st == SCENARIO and arg in R.SCENARIOS:
        g["scenario"], g["stage"] = arg, SIZE
        g["size"], g["lineup"] = R.SCENARIOS[arg]["standard"], {}
        await q.answer()
        await show(context, g)

    # --- تعداد بازیکن ---
    elif kind == "sz" and st == SIZE:
        if arg in ("-1", "+1"):
            new = g["size"] + int(arg)
            if not R.MIN_PLAYERS <= new <= R.MAX_PLAYERS:
                await q.answer(f"تعداد باید بین {fa(R.MIN_PLAYERS)} و {fa(R.MAX_PLAYERS)} باشد.", show_alert=True)
                return
            g["size"] = new
            await q.answer()
        elif arg == "ok":
            sync_fake_players(g)
            if len(g["players"]) > g["size"]:
                await q.answer(f"{fa(len(g['players']))} نفر وارد شده‌اند؛ تعداد نمی‌تواند کمتر باشد. "
                               "اول با «حذف بازیکن» کسی را بیرون کنید.", show_alert=True)
                return
            if lineup_total(g) != g["size"]:
                g["lineup"] = R.default_lineup(g["scenario"], g["size"])
            g["stage"] = ROLES
            await q.answer()
        elif arg == "back" and not g["published"]:
            g["stage"] = SCENARIO
            await q.answer()
        await show(context, g)

    # --- ویرایش نقش‌ها ---
    elif kind in ("rp", "rm", "ri") and st == ROLES:
        bank = R.full_bank(g["scenario"])
        role = bank[int(arg)]
        c = g["lineup"].get(role, 0)
        if kind == "ri":
            await q.answer(f"{role} ({R.team_of(role)}): {R.describe(role, g['scenario'])}"[:195], show_alert=True)
            return
        if kind == "rp":
            if c >= R.max_count(g["scenario"], role):
                await q.answer(f"«{role}» فقط یکی می‌تواند باشد.", show_alert=True)
                return
            c += 1
        else:
            if c == 0:
                await q.answer()
                return
            c -= 1
        # ترتیب نقش‌ها همان ترتیب بانک بماند
        g["lineup"][role] = c
        g["lineup"] = {r: g["lineup"][r] for r in bank if g["lineup"].get(r)}
        await q.answer()
        await show(context, g)

    elif kind == "ro" and st == ROLES:
        if arg == "reset":
            g["lineup"] = R.default_lineup(g["scenario"], g["size"])
            await q.answer("چیدمان پیش‌فرض برگشت.")
        elif arg == "size":
            g["stage"] = SIZE
            await q.answer()
        elif arg == "ok":
            total = lineup_total(g)
            if total != g["size"]:
                diff = g["size"] - total
                msg = f"{fa(diff)} نقش کم است" if diff > 0 else f"{fa(-diff)} نقش اضافه است"
                await q.answer(f"⚠️ {msg}. جمع نقش‌ها باید {fa(g['size'])} باشد.", show_alert=True)
                return
            g["stage"], g["published"] = LOBBY, True
            await q.answer()
        await show(context, g)

    # --- لابی ---
    elif data == "edit" and st == LOBBY:
        g["stage"] = ROLES
        await q.answer()
        await show(context, g)

    elif data == "kickmenu" and st == LOBBY:
        rows = [[Btn(f"❌ {name}", callback_data=f"kick:{uid}")] for uid, name in g["players"].items()]
        rows.append([Btn("↩️ برگشت", callback_data="back")])
        await q.answer()
        await q.edit_message_reply_markup(Kb(rows))

    elif kind == "kick" and st == LOBBY:
        uid = int(arg)
        if g["players"].pop(uid, None) is not None and PLAYER_GAME.get(uid) == g["code"]:
            del PLAYER_GAME[uid]
        sync_fake_players(g)
        await q.answer("حذف شد.")
        await show(context, g)

    elif data == "back" and st == LOBBY:
        await q.answer()
        await show(context, g)

    elif data == "deal" and st == LOBBY:
        await deal(q, context, g)

    # --- بعد از پخش ---
    elif data == "card" and st == DEALT:
        await draw_card(q, context, g)

    elif data == "again" and st == DEALT:
        await q.answer()
        await q.edit_message_reply_markup(None)
        g.update(stage=LOBBY, assignment={}, cards=[])
        await show(context, g, fresh=True)

    else:
        await q.answer("این دکمه دیگر فعال نیست.")


async def deal(q, context: ContextTypes.DEFAULT_TYPE, g: dict) -> None:
    players, size = g["players"], g["size"]
    if len(players) != size:
        missing = size - len(players)
        await q.answer(f"هنوز {fa(missing)} نفر کم است ({fa(len(players))} از {fa(size)}). "
                       "منتظر بمانید یا با «نقش‌ها و تعداد» تعداد را کم کنید.", show_alert=True)
        return
    if lineup_total(g) != size:
        await q.answer("جمع نقش‌ها با تعداد بازیکنان برابر نیست. «نقش‌ها و تعداد» را بزنید.", show_alert=True)
        return

    await q.answer("در حال پخش نقش‌ها...")
    assignment = R.assign(list(players), g["lineup"])
    role_list = list(assignment.values())
    info_id = secrets.token_urlsafe(6)
    DEAL_INFO[info_id] = game_roles_text(g, role_list)
    info_kb = Kb([[Btn("📖 نقش‌های این بازی", callback_data=f"gi:{info_id}")]])
    failed = []
    for uid, role in assignment.items():
        if uid < 0:  # بازیکن ساختگی بازی آزمایشی
            continue
        desc = R.nostradamus_rule(role_list) if role == "نوستراداموس" else R.describe(role, g["scenario"])
        text = (f"🎭 نقش شما: <b>{esc(role)}</b>\nتیم: {TEAM_ICON[R.team_of(role)]} {R.team_of(role)}\n\n"
                f"{esc(desc)}")
        if any(ch in desc for ch in "۰۱۲۳۴۵۶۷۸۹"):  # فقط نقش‌هایی که در توضیحشان عدد آمده
            text += "\n\nℹ️ <i>عددها برای بازی استاندارد است؛ اگر گرداننده عدد دیگری اعلام کند، حرف گرداننده ملاک است.</i>"
        try:
            await context.bot.send_message(uid, text, parse_mode=HTML, reply_markup=info_kb)
        except (Forbidden, BadRequest):
            failed.append(players[uid])

    g.update(stage=DEALT, assignment=assignment)
    g["cards"] = list(R.SCENARIOS[g["scenario"]]["cards"])
    random.SystemRandom().shuffle(g["cards"])

    order = {r: i for i, r in enumerate(R.full_bank(g["scenario"]))}
    lines = [f"📋 <b>لیست نقش‌ها — {esc(scenario_title(g))}</b> (فقط برای شما)"]
    for team in (R.MAFIA, R.CITIZEN, R.INDEPENDENT):
        rows = sorted(((u, r) for u, r in assignment.items() if R.team_of(r) == team),
                      key=lambda x: order.get(x[1], len(order)))
        if rows:
            lines.append(f"\n<b>{TEAM_ICON[team]} تیم {team}:</b>")
            lines += [f"• {mention(u, players[u])} — <b>{esc(r)}</b>" for u, r in rows]
    if failed:
        lines.append("\n⚠️ ارسال نقش به این افراد ناموفق بود (ربات را بلاک کرده‌اند):\n"
                     + "\n".join(f"• {esc(n)}" for n in failed))
    await q.edit_message_text("\n".join(lines), parse_mode=HTML, reply_markup=after_deal_kb(g))


def after_deal_kb(g: dict) -> Kb:
    rows = []
    if R.SCENARIOS[g["scenario"]]["cards"]:
        rows.append([Btn(f"🃏 کارت حرکت آخر ({fa(len(g['cards']))} باقی‌مانده)", callback_data="card")])
    rows.append([Btn("🔁 دست جدید با همین بازیکن‌ها", callback_data="again")])
    return Kb(rows)


async def draw_card(q, context: ContextTypes.DEFAULT_TYPE, g: dict) -> None:
    if not g["cards"]:
        await q.answer("همه‌ی کارت‌های حرکت آخر کشیده شده‌اند.", show_alert=True)
        return
    card = g["cards"].pop()
    await q.answer()
    await q.edit_message_reply_markup(after_deal_kb(g))
    desc = R.SCENARIOS[g["scenario"]]["cards"][card]
    await context.bot.send_message(g["mod"], f"🃏 کارت حرکت آخر: <b>{esc(card)}</b>\n\n{esc(desc)}", parse_mode=HTML)


def load_env_token() -> str | None:
    """توکن را از فایل .env کنار همین فایل می‌خواند (خط BOT_TOKEN=...)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            key, _, value = line.strip().partition("=")
            if key == "BOT_TOKEN" and value:
                return value.strip().strip('"').strip("'")
    return None


BOT_DESCRIPTION = (
    "🎭 MafiaDelft — ربات پخش نقش بازی مافیا\n\n"
    "گرداننده بازی می‌سازد، سناریو (پدرخوانده، زودیاک، جک یا ناتاشا) و نقش‌ها را انتخاب می‌کند "
    "و لینک ورود را در گروه می‌گذارد. بازیکنان با لینک وارد می‌شوند و نقش هر نفر "
    "همین‌جا در پیوی برایش فرستاده می‌شود.\n\n"
    "برای شروع دکمه‌ی Start را بزنید."
)
BOT_SHORT_DESCRIPTION = "🎭 پخش نقش بازی مافیا — پدرخوانده، زودیاک، جک و ناتاشا"
BOT_COMMANDS = [
    ("newgame", "ساخت بازی جدید (گرداننده)"),
    ("roles", "توضیح نقش‌های هر سناریو"),
    ("testgame", "بازی آزمایشی با بازیکن‌های ساختگی"),
]


async def post_init(app: Application) -> None:
    """متن معرفی (قبل از Start) و منوی دستورات را در تلگرام تنظیم می‌کند."""
    try:
        await app.bot.set_my_description(BOT_DESCRIPTION)
        await app.bot.set_my_short_description(BOT_SHORT_DESCRIPTION)
        await app.bot.set_my_commands(BOT_COMMANDS)
    except Exception as e:  # نبود این‌ها نباید جلوی اجرای ربات را بگیرد
        log.warning("set description failed: %s", e)


def main() -> None:
    token = os.environ.get("BOT_TOKEN") or load_env_token()
    if not token:
        raise SystemExit("BOT_TOKEN را تنظیم کنید (توکن از @BotFather).")
    app = Application.builder().token(token).post_init(post_init).build()
    private = filters.ChatType.PRIVATE  # ربات در گروه به هیچ دستوری جواب نمی‌دهد
    app.add_handler(CommandHandler("start", start, filters=private))
    app.add_handler(CommandHandler("newgame", newgame, filters=private))
    app.add_handler(CommandHandler("roles", roles_cmd, filters=private))
    app.add_handler(CommandHandler("testgame", testgame, filters=private))
    app.add_handler(CallbackQueryHandler(on_button))
    log.info("ربات اجرا شد.")
    app.run_polling()


if __name__ == "__main__":
    main()
