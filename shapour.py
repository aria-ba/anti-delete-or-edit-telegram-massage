import os
import re
import time as time_mod
from datetime import time

try:
    from zoneinfo import ZoneInfo  # Python 3.9+
except Exception:
    ZoneInfo = None

from telegram import Update, ChatPermissions
from telegram.ext import (
    Application,
    MessageHandler,
    CommandHandler,
    ContextTypes,
    filters,
)

# ========= تنظیمات =========
TOKEN = "8764766190:AAGMdgMKhvklWFwh9AvpiV-O3K7mEHkFfPM"

# 👇 اینو با Chat ID گروهت پر کن (مثلا -1001234567890)
GROUP_ID = -1003858672022

# ✅ تایم‌زون تهران
TZ_NAME = "Asia/Tehran"

WELCOME_TEXT = "خوش اومدی {mention} 🌿✨"
LEFT_TEXT    = "👋 {name} خودش لفت داد."
KICK_TEXT    = "🚫 {name} توسط {by} از گروه کیک شد."

DEFAULT_MUTE = "1h"  # میوت خالی = 1 ساعت

LOCK_MSG = "🔒 گروه از ساعت ۱:۳۰ تا ۷ صبح بسته شد. شب‌خوش 🌙"
UNLOCK_MSG = "🔓 گروه باز شد. صبح‌تون بخیر ☀️"


# ========= ابزارها =========
def _tzinfo():
    if ZoneInfo is None:
        return None
    try:
        return ZoneInfo(TZ_NAME)
    except Exception:
        return None


def mention_html(user) -> str:
    name = (user.full_name or "کاربر").replace("<", "").replace(">", "")
    return f'<a href="tg://user?id={user.id}">{name}</a>'


def parse_duration(s: str) -> int:
    s = (s or "").strip().lower()
    m = re.fullmatch(r"(\d+)\s*([smhd])", s)
    if not m:
        return 0
    n = int(m.group(1))
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)]
    return n * mult


async def is_admin_or_anonymous(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """
    ادمین/اونر + ادمین ناشناس (Anonymous) رو هم قبول می‌کنه
    """
    chat = update.effective_chat
    user = update.effective_user
    msg = update.effective_message

    if not chat or chat.type not in ("group", "supergroup"):
        return False

    # Anonymous admin/owner: sender_chat == خود گروه
    if msg and msg.sender_chat and msg.sender_chat.id == chat.id:
        return True

    if not user:
        return False

    member = await context.bot.get_chat_member(chat.id, user.id)
    return member.status in ("administrator", "creator")


# ========= Permissions =========
LOCK_PERMS = ChatPermissions(
    can_send_messages=False,
    can_send_audios=False,
    can_send_documents=False,
    can_send_photos=False,
    can_send_videos=False,
    can_send_video_notes=False,
    can_send_voice_notes=False,
    can_send_polls=False,
    can_send_other_messages=False,
    can_add_web_page_previews=False,
)

UNLOCK_PERMS = ChatPermissions(
    can_send_messages=True,
    can_send_audios=True,
    can_send_documents=True,
    can_send_photos=True,
    can_send_videos=True,
    can_send_video_notes=True,
    can_send_voice_notes=True,
    can_send_polls=True,
    can_send_other_messages=True,
    can_add_web_page_previews=True,
)


# ========= Jobs: قفل/باز گروه + پیام =========
async def lock_group_job(context: ContextTypes.DEFAULT_TYPE):
    if not GROUP_ID:
        return
    try:
        await context.bot.set_chat_permissions(chat_id=GROUP_ID, permissions=LOCK_PERMS)
        await context.bot.send_message(chat_id=GROUP_ID, text=LOCK_MSG)
    except Exception:
        pass


async def unlock_group_job(context: ContextTypes.DEFAULT_TYPE):
    if not GROUP_ID:
        return
    try:
        await context.bot.set_chat_permissions(chat_id=GROUP_ID, permissions=UNLOCK_PERMS)
        await context.bot.send_message(chat_id=GROUP_ID, text=UNLOCK_MSG)
    except Exception:
        pass


def schedule_night_lock(app: Application):
    """
    فقط برای GROUP_ID زمان‌بندی:
    01:30 قفل + پیام — 07:00 باز + پیام
    """
    tz = _tzinfo()
    lock_t = time(1, 30, tzinfo=tz) if tz else time(1, 30)
    unlock_t = time(7, 0, tzinfo=tz) if tz else time(7, 0)

    app.job_queue.run_daily(lock_group_job, time=lock_t, name="night_lock_one_group")
    app.job_queue.run_daily(unlock_group_job, time=unlock_t, name="night_unlock_one_group")


# ========= خوش‌آمد / لفت =========
async def delete_message_job(context: ContextTypes.DEFAULT_TYPE):
    try:
        await context.bot.delete_message(
            chat_id=context.job.data["chat_id"],
            message_id=context.job.data["message_id"],
        )
    except Exception:
        pass


async def on_new_members(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg or not msg.new_chat_members:
        return

    me = await context.bot.get_me()

    for user in msg.new_chat_members:
        if user.id == me.id:
            continue

        sent = await msg.reply_html(WELCOME_TEXT.format(mention=mention_html(user)))
        context.job_queue.run_once(
            delete_message_job,
            when=40,
            data={"chat_id": sent.chat_id, "message_id": sent.message_id},
        )


async def on_left_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg or not msg.left_chat_member:
        return

    left_user = msg.left_chat_member
    actor = msg.from_user

    if actor and actor.id != left_user.id:
        await msg.reply_text(KICK_TEXT.format(
            name=left_user.full_name or "یک نفر",
            by=actor.full_name or "یک مدیر"
        ))
    else:
        await msg.reply_text(LEFT_TEXT.format(name=left_user.full_name or "یک نفر"))


# ========= میوت / حذف میوت =========
async def do_mute(update: Update, context: ContextTypes.DEFAULT_TYPE, duration_arg: str):
    msg = update.effective_message
    chat = update.effective_chat

    if not await is_admin_or_anonymous(update, context):
        await msg.reply_text("❌ فقط ادمین‌ها و اونر می‌تونن میوت کنن.")
        return

    if not msg.reply_to_message or not msg.reply_to_message.from_user:
        await msg.reply_text(f"روی پیام طرف ریپلای کن بعد بنویس: میوت (پیش‌فرض {DEFAULT_MUTE}) یا میوت 30m")
        return

    target = msg.reply_to_message.from_user

    arg = (duration_arg or DEFAULT_MUTE).replace(" ", "")
    seconds = parse_duration(arg)
    if seconds <= 0:
        await msg.reply_text("فرمت زمان غلطه. مثال: میوت 1m یا میوت 2h یا میوت 1d")
        return

    until_date = int(time_mod.time()) + seconds

    try:
        await context.bot.restrict_chat_member(
            chat_id=chat.id,
            user_id=target.id,
            permissions=LOCK_PERMS,
            until_date=until_date,
        )
        await msg.reply_text(f"🔇 {target.full_name} تا {arg} میوت شد.")
    except Exception:
        await msg.reply_text("❌ نشد میوت کنم. یا دسترسی Restrict ندارم، یا طرف ادمینه.")


async def do_unmute(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    chat = update.effective_chat

    if not await is_admin_or_anonymous(update, context):
        await msg.reply_text("❌ فقط ادمین‌ها و اونر می‌تونن میوت رو بردارن.")
        return

    if not msg.reply_to_message or not msg.reply_to_message.from_user:
        await msg.reply_text("روی پیام طرف ریپلای کن بعد بنویس: حذف میوت")
        return

    target = msg.reply_to_message.from_user

    try:
        await context.bot.restrict_chat_member(
            chat_id=chat.id,
            user_id=target.id,
            permissions=UNLOCK_PERMS,
        )
        await msg.reply_text(f"✅ میوتِ {target.full_name} حذف شد.")
    except Exception:
        await msg.reply_text("❌ نشد آنمیوت کنم. شاید دسترسی Restrict ندارم.")


# /mute (و /mute حذف میوت)
async def mute_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    arg = " ".join(context.args).strip() if context.args else ""
    if arg == "حذف میوت":
        await do_unmute(update, context)
    else:
        duration = context.args[0] if context.args else DEFAULT_MUTE
        await do_mute(update, context, duration)


# فارسی بدون /
MUTE_FA_RE = re.compile(r"^\s*میوت(?:\s+(\d+\s*[smhd]))?\s*$", re.IGNORECASE)
UNMUTE_FA_RE = re.compile(r"^\s*حذف\s+میوت\s*$", re.IGNORECASE)

async def fa_text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.effective_message.text or "").strip()

    if UNMUTE_FA_RE.match(text):
        await do_unmute(update, context)
        return

    m = MUTE_FA_RE.match(text)
    if m:
        duration = (m.group(1) or DEFAULT_MUTE).replace(" ", "")
        await do_mute(update, context, duration)


# کمک برای گرفتن chat id
async def id_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat:
        await update.effective_message.reply_text(f"Chat ID: {chat.id}")


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN رو تو env ست نکردی!")
    if not GROUP_ID:
        print("⚠️ GROUP_ID ست نیست. تو گروه /id بزن و GROUP_ID رو پر کن (یا env بده).")

    tz = _tzinfo()
    builder = Application.builder().token(TOKEN)
    if tz:
        try:
            builder = builder.timezone(tz)
        except Exception:
            pass

    app = builder.build()

    # زمان‌بندی قفل/باز + پیام‌ها
    schedule_night_lock(app)

    # handlers
    app.add_handler(CommandHandler("id", id_cmd))
    app.add_handler(MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, on_new_members))
    app.add_handler(MessageHandler(filters.StatusUpdate.LEFT_CHAT_MEMBER, on_left_member))
    app.add_handler(CommandHandler("mute", mute_cmd))
    app.add_handler(MessageHandler(filters.TEXT & filters.ChatType.GROUPS, fa_text_router))

    print("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()