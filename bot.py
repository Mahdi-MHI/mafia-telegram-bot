"""ربات تلگرام پخش نقش بازی مافیا (سناریوی پدرخوانده).

همه‌چیز در پیوی انجام می‌شود و ربات هیچ پیامی در گروه نمی‌فرستد:
- گرداننده در پیوی ربات /newgame می‌زند و یک لینک ورود می‌گیرد.
- گرداننده لینک را خودش در گروه می‌فرستد؛ بازیکنان با زدن لینک وارد بازی می‌شوند.
- گرداننده «پخش نقش‌ها» را می‌زند؛ نقش هر نفر در پیوی خودش ارسال می‌شود.
- بعد از پخش، گرداننده با دکمه «کارت حرکت آخر» یک کارت تصادفی می‌کشد.
"""
from __future__ import annotations

import html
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
HTML = ParseMode.HTML


def esc(s: str) -> str:
    return html.escape(s)


def mention(uid: int, name: str) -> str:
    return f'<a href="tg://user?id={uid}">{esc(name)}</a>'


def new_game(mod_id: int, mod_name: str, players: dict | None = None, custom=None) -> dict:
    code = secrets.token_urlsafe(6)
    g = {"code": code, "mod": mod_id, "mod_name": mod_name, "players": dict(players or {}),
         "custom": custom, "lobby_msg": None, "dealt": False, "assignment": {}, "cards": []}
    GAMES[code] = g
    MOD_GAME[mod_id] = code
    for uid in g["players"]:
        PLAYER_GAME[uid] = code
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


# ---------- پیام لابی (فقط در پیوی گرداننده) ----------

def lobby_text(g: dict, bot_username: str) -> str:
    link = f"https://t.me/{bot_username}?start=j_{g['code']}"
    n = len(g["players"])
    lines = ["🎭 <b>بازی مافیا — سناریوی پدرخوانده</b>\n",
             "🔗 این لینک را در گروه بفرستید تا بازیکنان وارد شوند:",
             f"<code>{link}</code>\n",
             f"<b>بازیکنان ({n}):</b>"]
    lines += [f"{i}. {mention(u, name) if u > 0 else esc(name)}" for i, (u, name) in enumerate(g["players"].items(), 1)] or ["هنوز کسی وارد نشده."]
    if g["custom"]:
        lines.append("\n<b>نقش‌های تنظیم‌شده:</b> " + "، ".join(f"{esc(r)}×{c}" for r, c in g["custom"].items())
                     + " (بقیه شهروند ساده)")
    elif n >= R.MIN_PLAYERS:
        lines.append("\n<b>نقش‌ها:</b> " + "، ".join(esc(r) for r in R.default_roles(n)))
    lines.append("\nتغییر نقش‌ها: /setroles")
    return "\n".join(lines)


def lobby_kb(g: dict) -> Kb:
    rows = [[Btn("🎲 پخش نقش‌ها", callback_data="deal")]]
    if g["players"]:
        rows.append([Btn("👤 حذف بازیکن", callback_data="kickmenu")])
    rows.append([Btn("❌ لغو بازی", callback_data="cancel")])
    return Kb(rows)


async def show_lobby(context: ContextTypes.DEFAULT_TYPE, g: dict, fresh: bool = False) -> None:
    username = (await context.bot.get_me()).username
    text, kb = lobby_text(g, username), lobby_kb(g)
    if g["lobby_msg"] and not fresh:
        try:
            await context.bot.edit_message_text(text, g["mod"], g["lobby_msg"], parse_mode=HTML,
                                                reply_markup=kb, disable_web_page_preview=True)
            return
        except BadRequest as e:
            if "not modified" in str(e):
                return
    msg = await context.bot.send_message(g["mod"], text, parse_mode=HTML, reply_markup=kb,
                                         disable_web_page_preview=True)
    g["lobby_msg"] = msg.message_id


# ---------- دستورات ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    arg = context.args[0] if context.args else ""
    if arg.startswith("j_"):
        await join(update, context, arg[2:])
        return
    await update.message.reply_text(
        "🎭 <b>MafiaDelft</b>\n\nسلام! 👋 من نقش‌های بازی مافیا (سناریوی پدرخوانده) را پخش می‌کنم.\n\n"
        "🎩 <b>گرداننده:</b> /newgame بزنید، لینک ورود را در گروه بفرستید و بعد «پخش نقش‌ها» را بزنید.\n"
        "🙋 <b>بازیکن:</b> روی لینکی که گرداننده فرستاده بزنید؛ نقشتان همین‌جا می‌آید.\n\n"
        "لیست نقش‌ها و کارت‌ها: /roles", parse_mode=HTML)


async def join(update: Update, context: ContextTypes.DEFAULT_TYPE, code: str) -> None:
    user = update.effective_user
    g = GAMES.get(code)
    if not g:
        await update.message.reply_text("این لینک دیگر معتبر نیست. لینک جدید را از گرداننده بگیرید.")
        return
    if user.id == g["mod"]:
        await update.message.reply_text("شما گرداننده‌ی این بازی هستید و نمی‌توانید بازیکن باشید.")
        return
    if g["dealt"]:
        await update.message.reply_text("نقش‌های این بازی قبلاً پخش شده.")
        return
    if user.id in g["players"]:
        await update.message.reply_text("شما قبلاً وارد این بازی شده‌اید. منتظر پخش نقش‌ها بمانید.")
        return
    old = GAMES.get(PLAYER_GAME.get(user.id, ""))
    if old and not old["dealt"] and user.id in old["players"]:
        del old["players"][user.id]
        await show_lobby(context, old)
    g["players"][user.id] = user.full_name
    PLAYER_GAME[user.id] = code
    await update.message.reply_text(
        f"✅ وارد بازی شدید (گرداننده: {esc(g['mod_name'])}).\nنقش شما بعد از پخش، همین‌جا ارسال می‌شود.",
        parse_mode=HTML, reply_markup=Kb([[Btn("🚪 خروج از بازی", callback_data=f"leave:{code}")]]))
    await show_lobby(context, g)


async def newgame(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    old = mod_game(user.id)
    if old:
        end_game(old)
    g = new_game(user.id, user.full_name)
    await show_lobby(context, g, fresh=True)


async def testgame(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """بازی آزمایشی برای تست تنهایی: خود گرداننده + ۹ بازیکن ساختگی."""
    user = update.effective_user
    old = mod_game(user.id)
    if old:
        end_game(old)
    fakes = {-i: f"بازیکن آزمایشی {i}" for i in range(1, 10)}
    g = new_game(user.id, user.full_name, {user.id: user.full_name, **fakes})
    PLAYER_GAME.pop(user.id, None)
    await update.message.reply_text(
        "🧪 بازی آزمایشی ساخته شد: شما + ۹ بازیکن ساختگی.\n"
        "«پخش نقش‌ها» را بزنید؛ نقش خودتان مثل یک بازیکن واقعی برایتان می‌آید و لیست کامل هم مثل گرداننده.")
    await show_lobby(context, g, fresh=True)


async def roles_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lines = ["🎬 <b>سناریوی پدرخوانده (با نوستراداموس)</b>",
             "چیدمان استاندارد ۱۰ نفره: " + "، ".join(esc(r) for r in R.default_roles(10))]
    for team in (R.MAFIA, R.CITIZEN, R.INDEPENDENT):
        lines.append(f"\n<b>— تیم {team} —</b>")
        lines += [f"• <b>{esc(name)}</b>: {esc(desc)}" for name, (t, desc) in R.ROLES.items() if t == team]
    lines.append("\n<b>— کارت‌های حرکت آخر —</b>")
    lines += [f"• <b>{esc(c)}</b>: {esc(d)}" for c, d in R.LAST_MOVE_CARDS.items()]
    await update.message.reply_text("\n".join(lines), parse_mode=HTML)


async def setroles(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    g = mod_game(update.effective_user.id)
    if not g or g["dealt"]:
        await update.message.reply_text("اول با /newgame یک بازی بسازید.")
        return
    text = " ".join(context.args).strip()
    if not text:
        await update.message.reply_text(
            "نمونه:\n/setroles پدرخوانده, ماتادور, ساول, نوستراداموس, واتسون, لئون, کین, کنستانتین\n"
            "برای تعداد بیشتر از یک نقش: مافیا:2\n"
            "بقیه بازیکنان شهروند ساده می‌شوند.\n"
            "برگشت به چیدمان پیش‌فرض: /setroles پیش‌فرض")
        return
    if text in ("پیش‌فرض", "پیش فرض", "default"):
        g["custom"] = None
    else:
        try:
            g["custom"] = R.parse_roles(text)
        except ValueError as e:
            await update.message.reply_text(f"❗ {e}")
            return
    await show_lobby(context, g, fresh=True)


# ---------- دکمه‌ها ----------

async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    user = q.from_user
    data = q.data

    if data.startswith("leave:"):
        g = GAMES.get(data[6:])
        if not g or g["dealt"] or user.id not in g["players"]:
            await q.answer("دیگر امکان خروج نیست.", show_alert=True)
            return
        del g["players"][user.id]
        PLAYER_GAME.pop(user.id, None)
        await q.answer()
        await q.edit_message_text("از بازی خارج شدید.")
        await show_lobby(context, g)
        return

    g = mod_game(user.id)
    if not g:
        await q.answer("بازی فعالی ندارید. /newgame", show_alert=True)
        return

    if data == "cancel":
        end_game(g)
        await q.answer()
        await q.edit_message_text("❌ بازی لغو شد. بازی جدید: /newgame")

    elif data == "kickmenu" and not g["dealt"]:
        rows = [[Btn(f"❌ {name}", callback_data=f"kick:{uid}")] for uid, name in g["players"].items()]
        rows.append([Btn("↩️ برگشت", callback_data="back")])
        await q.answer()
        await q.edit_message_reply_markup(Kb(rows))

    elif data.startswith("kick:") and not g["dealt"]:
        uid = int(data[5:])
        if g["players"].pop(uid, None) is not None:
            PLAYER_GAME.pop(uid, None)
        await q.answer("حذف شد.")
        await show_lobby(context, g)

    elif data == "back":
        await q.answer()
        await show_lobby(context, g)

    elif data == "deal" and not g["dealt"]:
        await deal(q, context, g)

    elif data == "card" and g["dealt"]:
        await draw_card(q, context, g)

    elif data == "again" and g["dealt"]:
        await q.answer()
        await q.edit_message_reply_markup(None)
        players, custom = g["players"], g["custom"]
        end_game(g)
        await show_lobby(context, new_game(user.id, user.full_name, players, custom), fresh=True)

    else:
        await q.answer("این دکمه دیگر فعال نیست.")


async def deal(q, context: ContextTypes.DEFAULT_TYPE, g: dict) -> None:
    players = g["players"]
    if len(players) < R.MIN_PLAYERS:
        await q.answer(f"حداقل {R.MIN_PLAYERS} بازیکن لازم است.", show_alert=True)
        return
    try:
        R.build_role_list(len(players), g["custom"])
    except ValueError as e:
        await q.answer(str(e), show_alert=True)
        return

    await q.answer("در حال پخش نقش‌ها...")
    assignment = R.assign(list(players), g["custom"])
    role_list = list(assignment.values())
    failed = []
    for uid, role in assignment.items():
        if uid < 0:  # بازیکن ساختگی بازی آزمایشی
            continue
        desc = R.nostradamus_rule(role_list) if role == "نوستراداموس" else R.describe(role)
        text = f"🎭 نقش شما: <b>{esc(role)}</b>\nتیم: {R.team_of(role)}\n\n{esc(desc)}"
        try:
            await context.bot.send_message(uid, text, parse_mode=HTML)
        except (Forbidden, BadRequest):
            failed.append(players[uid])

    g["dealt"] = True
    g["assignment"] = assignment
    g["cards"] = list(R.LAST_MOVE_CARDS)
    random.SystemRandom().shuffle(g["cards"])

    order = {r: i for i, r in enumerate(R.ROLES)}
    lines = ["📋 <b>لیست نقش‌ها (فقط برای شما):</b>"]
    for team in (R.MAFIA, R.CITIZEN, R.INDEPENDENT):
        rows = sorted(((u, r) for u, r in assignment.items() if R.team_of(r) == team),
                      key=lambda x: order.get(x[1], len(order)))
        if rows:
            lines.append(f"\n<b>تیم {team}:</b>")
            lines += [f"• {mention(u, players[u]) if u > 0 else esc(players[u])} — <b>{esc(r)}</b>" for u, r in rows]
    if failed:
        lines.append("\n⚠️ ارسال نقش به این افراد ناموفق بود (ربات را بلاک کرده‌اند):\n"
                     + "\n".join(f"• {esc(n)}" for n in failed))
    await q.edit_message_text("\n".join(lines), parse_mode=HTML, reply_markup=after_deal_kb(g))


def after_deal_kb(g: dict) -> Kb:
    return Kb([[Btn(f"🃏 کارت حرکت آخر ({len(g['cards'])} باقی‌مانده)", callback_data="card")],
               [Btn("🔁 دست جدید با همین بازیکن‌ها", callback_data="again")]])


async def draw_card(q, context: ContextTypes.DEFAULT_TYPE, g: dict) -> None:
    if not g["cards"]:
        await q.answer("همه‌ی کارت‌های حرکت آخر کشیده شده‌اند.", show_alert=True)
        return
    card = g["cards"].pop()
    await q.answer()
    await q.edit_message_reply_markup(after_deal_kb(g))
    await context.bot.send_message(g["mod"], f"🃏 کارت حرکت آخر: <b>{esc(card)}</b>\n\n{esc(R.LAST_MOVE_CARDS[card])}",
                                   parse_mode=HTML)


def load_env_token() -> str | None:
    """توکن را از فایل .env کنار همین فایل می‌خواند (خط BOT_TOKEN=...)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            key, _, value = line.strip().partition("=")
            if key == "BOT_TOKEN" and value:
                return value.strip().strip('"').strip("'")
    return None


def main() -> None:
    token = os.environ.get("BOT_TOKEN") or load_env_token()
    if not token:
        raise SystemExit("BOT_TOKEN را تنظیم کنید (توکن از @BotFather).")
    app = Application.builder().token(token).build()
    private = filters.ChatType.PRIVATE  # ربات در گروه به هیچ دستوری جواب نمی‌دهد
    app.add_handler(CommandHandler("start", start, filters=private))
    app.add_handler(CommandHandler("newgame", newgame, filters=private))
    app.add_handler(CommandHandler("setroles", setroles, filters=private))
    app.add_handler(CommandHandler("roles", roles_cmd, filters=private))
    app.add_handler(CommandHandler("testgame", testgame, filters=private))
    app.add_handler(CallbackQueryHandler(on_button))
    log.info("ربات اجرا شد.")
    app.run_polling()


if __name__ == "__main__":
    main()
