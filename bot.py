"""ربات تلگرام پخش نقش بازی مافیا."""
import html
import logging
import os

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType, ParseMode
from telegram.error import Forbidden, BadRequest
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

import roles as R

logging.basicConfig(format="%(asctime)s %(levelname)s %(message)s", level=logging.INFO)
log = logging.getLogger("mafia")

# chat_id -> {"mod": id, "mod_name": str, "players": {id: name}, "custom": dict|None, "msg_id": int}
GAMES: dict[int, dict] = {}


def esc(s: str) -> str:
    return html.escape(s)


def mention(uid: int, name: str) -> str:
    return f'<a href="tg://user?id={uid}">{esc(name)}</a>'


def lobby_text(g: dict) -> str:
    lines = [f"🎭 <b>بازی مافیا</b>\nگرداننده: {mention(g['mod'], g['mod_name'])}\n"]
    if g["players"]:
        lines.append(f"بازیکنان ({len(g['players'])}):")
        lines += [f"{i}. {mention(u, n)}" for i, (u, n) in enumerate(g["players"].items(), 1)]
    else:
        lines.append("هنوز کسی وارد نشده.")
    if g["custom"]:
        lines.append("\n<b>نقش‌های تنظیم‌شده:</b> " + "، ".join(f"{esc(r)}×{c}" for r, c in g["custom"].items()))
        lines.append("(بقیه: شهروند ساده)")
    else:
        n = len(g["players"])
        lines.append("\n<b>سناریو:</b> پدرخوانده (با نوستراداموس)")
        if n >= R.MIN_PLAYERS:
            lines.append("نقش‌ها: " + "، ".join(esc(r) for r in R.default_roles(n)))
        lines.append("(با /setroles قابل تغییر)")
    lines.append("\n⚠️ هر بازیکن باید یک‌بار ربات را در پیوی استارت کرده باشد.")
    return "\n".join(lines)


def lobby_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✋ ورود", callback_data="join"),
         InlineKeyboardButton("🚪 خروج", callback_data="leave")],
        [InlineKeyboardButton("🎲 پخش نقش‌ها", callback_data="deal"),
         InlineKeyboardButton("❌ لغو بازی", callback_data="cancel")],
    ])


async def refresh_lobby(context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    g = GAMES[chat_id]
    try:
        await context.bot.edit_message_text(lobby_text(g), chat_id, g["msg_id"],
                                            parse_mode=ParseMode.HTML, reply_markup=lobby_kb())
    except BadRequest as e:  # "message is not modified"
        log.debug("edit skipped: %s", e)


# ---------- دستورات ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_chat.type == ChatType.PRIVATE:
        await update.message.reply_text(
            "سلام! 👋 ربات فعال شد و از این به بعد نقش شما در بازی مافیا همین‌جا فرستاده می‌شود.\n\n"
            "برای شروع بازی، ربات را به گروه اضافه کنید و در گروه /newgame بزنید.\n"
            "لیست نقش‌ها: /roles")
    else:
        await update.message.reply_text("برای ساخت بازی جدید /newgame را بزنید.")


async def roles_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lines = ["🎬 <b>سناریوی پدرخوانده (با نوستراداموس)</b>",
             "چیدمان استاندارد ۱۰ نفره: " + "، ".join(esc(r) for r in R.default_roles(10))]
    for team in (R.MAFIA, R.CITIZEN, R.INDEPENDENT):
        lines.append(f"\n<b>— تیم {team} —</b>")
        for name, (t, desc) in R.ROLES.items():
            if t == team:
                lines.append(f"• <b>{esc(name)}</b>: {esc(desc)}")
    lines.append("\nبا تعداد دیگر، نقش‌ها خودکار کم و زیاد می‌شوند. "
                 "نقش با نام دلخواه هم می‌توانید در /setroles بنویسید.")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def newgame(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat = update.effective_chat
    if chat.type == ChatType.PRIVATE:
        await update.message.reply_text("این دستور را در گروه بزنید.")
        return
    if chat.id in GAMES:
        await update.message.reply_text("یک بازی در این گروه در حال جمع‌شدن است. اول آن را لغو کنید.")
        return
    user = update.effective_user
    g = {"mod": user.id, "mod_name": user.full_name, "players": {}, "custom": None, "msg_id": 0}
    GAMES[chat.id] = g
    msg = await update.message.reply_text(lobby_text(g), parse_mode=ParseMode.HTML, reply_markup=lobby_kb())
    g["msg_id"] = msg.message_id


async def setroles(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    g = GAMES.get(chat_id)
    if not g:
        await update.message.reply_text("اول با /newgame بازی بسازید.")
        return
    if update.effective_user.id != g["mod"]:
        await update.message.reply_text("فقط گرداننده می‌تواند نقش‌ها را تنظیم کند.")
        return
    text = update.message.text.partition(" ")[2].strip()
    if not text:
        await update.message.reply_text(
            "نمونه:\n/setroles پدرخوانده, ماتادور, ساول, نوستراداموس, واتسون, لئون, کین, کنستانتین\n"
            "برای تعداد بیشتر از یک نقش: مافیا:2\n"
            "بقیه بازیکنان شهروند ساده می‌شوند.\n"
            "برای برگشت به چیدمان پیش‌فرض: /setroles پیش‌فرض")
        return
    if text in ("پیش‌فرض", "پیش فرض", "default"):
        g["custom"] = None
    else:
        try:
            g["custom"] = R.parse_roles(text)
        except ValueError as e:
            await update.message.reply_text(f"❗ {e}")
            return
    await update.message.reply_text("✅ نقش‌ها تنظیم شد.")
    await refresh_lobby(context, chat_id)


# ---------- دکمه‌ها ----------

async def on_button(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    chat_id = q.message.chat.id
    user = q.from_user
    g = GAMES.get(chat_id)
    if not g or q.message.message_id != g["msg_id"]:
        await q.answer("این بازی دیگر فعال نیست.", show_alert=True)
        return

    if q.data == "join":
        if user.id in g["players"]:
            await q.answer("شما قبلاً وارد شده‌اید.")
            return
        g["players"][user.id] = user.full_name
        await q.answer("وارد بازی شدید ✅")
        await refresh_lobby(context, chat_id)

    elif q.data == "leave":
        if g["players"].pop(user.id, None) is None:
            await q.answer("شما در بازی نیستید.")
            return
        await q.answer("از بازی خارج شدید.")
        await refresh_lobby(context, chat_id)

    elif q.data == "cancel":
        if user.id != g["mod"]:
            await q.answer("فقط گرداننده می‌تواند بازی را لغو کند.", show_alert=True)
            return
        del GAMES[chat_id]
        await q.answer()
        await q.edit_message_text("❌ بازی لغو شد.")

    elif q.data == "deal":
        if user.id != g["mod"]:
            await q.answer("فقط گرداننده می‌تواند نقش‌ها را پخش کند.", show_alert=True)
            return
        await deal(q, context, chat_id, g)


async def deal(q, context: ContextTypes.DEFAULT_TYPE, chat_id: int, g: dict) -> None:
    players = g["players"]
    if len(players) < R.MIN_PLAYERS:
        await q.answer(f"حداقل {R.MIN_PLAYERS} بازیکن لازم است.", show_alert=True)
        return
    try:
        R.build_role_list(len(players), g["custom"])
    except ValueError as e:
        await q.answer(str(e), show_alert=True)
        return

    # بررسی اینکه ربات به همه (و گرداننده) می‌تواند پیام خصوصی بدهد
    unreachable = []
    for uid, name in list(players.items()) + [(g["mod"], g["mod_name"])]:
        try:
            await context.bot.send_chat_action(uid, "typing")
        except (Forbidden, BadRequest):
            if name not in unreachable:
                unreachable.append(name)
    if unreachable:
        await q.answer()
        me = await context.bot.get_me()
        await context.bot.send_message(
            chat_id,
            "⛔ این افراد باید اول ربات را در پیوی استارت کنند:\n"
            + "\n".join(f"• {esc(n)}" for n in unreachable)
            + f"\n\n👉 @{me.username}",
            parse_mode=ParseMode.HTML)
        return

    await q.answer("در حال پخش نقش‌ها...")
    assignment = R.assign(list(players), g["custom"])
    mafia = [(u, players[u], r) for u, r in assignment.items() if R.team_of(r) == R.MAFIA]

    for uid, role in assignment.items():
        team = R.team_of(role)
        text = f"🎭 نقش شما: <b>{esc(role)}</b>\nتیم: {team}\n\n{esc(R.describe(role))}"
        if team == R.MAFIA and len(mafia) > 1:
            mates = [f"• {mention(u, n)} — {esc(r)}" for u, n, r in mafia if u != uid]
            text += "\n\n🤝 هم‌تیمی‌های شما:\n" + "\n".join(mates)
        if role == "نوستراداموس":
            text += "\n\n🔮 تیم خود را بعد از پیشگویی شب اول به گرداننده اعلام کنید."
        await context.bot.send_message(uid, text, parse_mode=ParseMode.HTML)

    order = {r: i for i, r in enumerate(R.ROLES)}
    summary_lines = []
    for team in (R.MAFIA, R.CITIZEN, R.INDEPENDENT):
        rows = sorted(((u, r) for u, r in assignment.items() if R.team_of(r) == team),
                      key=lambda x: order.get(x[1], len(order)))
        if rows:
            summary_lines.append(f"\n<b>تیم {team}:</b>")
            summary_lines += [f"• {mention(u, players[u])} — <b>{esc(r)}</b>" for u, r in rows]
    summary = "\n".join(summary_lines)
    await context.bot.send_message(g["mod"], "📋 <b>لیست نقش‌ها (فقط برای گرداننده):</b>\n" + summary,
                                   parse_mode=ParseMode.HTML)

    del GAMES[chat_id]
    names = "\n".join(f"• {mention(u, n)}" for u, n in players.items())
    await q.edit_message_text(f"✅ نقش‌ها برای {len(players)} بازیکن در پیوی ارسال شد.\n\n{names}\n\n"
                              "بازی بعدی: /newgame", parse_mode=ParseMode.HTML)


def main() -> None:
    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise SystemExit("BOT_TOKEN را تنظیم کنید (توکن از @BotFather).")
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("roles", roles_cmd))
    app.add_handler(CommandHandler("newgame", newgame))
    app.add_handler(CommandHandler("setroles", setroles))
    app.add_handler(CallbackQueryHandler(on_button))
    log.info("ربات اجرا شد.")
    app.run_polling()


if __name__ == "__main__":
    main()
