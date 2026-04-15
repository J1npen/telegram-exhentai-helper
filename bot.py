import asyncio
import json
import logging
import os
import random
import time
from pathlib import Path

import cloudscraper
from dotenv import load_dotenv
from fake_useragent import UserAgent
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ConversationHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from monitor import build_url, extract_first_gallery

load_dotenv()
BOT_TOKEN = os.environ["BOT_TOKEN"]
USERS_FILE = Path(__file__).parent / "users_data.json"

# ConversationHandler states for /setcookies
CONV_IPB_MEMBER_ID = 0
CONV_IPB_PASS_HASH = 1
CONV_YAY = 2
CONV_IGNEOUS = 3

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# i18n
# ---------------------------------------------------------------------------

STRINGS: dict[str, dict[str, str]] = {
    "help_text": {
        "zh": (
            "命令列表：\n"
            "/setcookies — 设置 exhentai Cookie（分步引导）\n"
            "/cookies — 查看 Cookie 状态\n"
            "/setinterval <分钟> — 设置轮询间隔（5–1440）\n"
            "/searches — 查看搜索列表\n"
            "/add <名称> | <查询词> — 添加搜索\n"
            "/del <序号或名称> — 删除搜索\n"
            "/rename <序号或名称> | <新名称> — 重命名搜索\n"
            "/editquery <序号或名称> | <新查询词> — 修改查询词\n"
            "/startmon — 启动后台监控\n"
            "/stopmon — 停止后台监控\n"
            "/check — 立即执行一次检查\n"
            "/status — 查看当前状态\n"
            "/setlang — 切换语言 / Switch language\n"
            "/cancel — 取消当前操作"
        ),
        "en": (
            "Commands:\n"
            "/setcookies — Set your exhentai cookies (guided steps)\n"
            "/cookies — Show cookie status\n"
            "/setinterval <minutes> — Set polling interval (5–1440)\n"
            "/searches — List your searches\n"
            "/add <name> | <query> — Add a search\n"
            "/del <index or name> — Delete a search\n"
            "/rename <index or name> | <new name> — Rename a search\n"
            "/editquery <index or name> | <new query> — Edit a search query\n"
            "/startmon — Start background monitoring\n"
            "/stopmon — Stop background monitoring\n"
            "/check — Run a one-time check now\n"
            "/status — Show current status\n"
            "/setlang — 切换语言 / Switch language\n"
            "/cancel — Cancel the current operation"
        ),
    },
    "welcome": {
        "zh": "欢迎！本 Bot 监控 exhentai.org 的新画廊内容。\n\n{help_text}",
        "en": "Welcome! This bot monitors exhentai.org for new gallery content.\n\n{help_text}",
    },
    "setlang_prompt": {
        "zh": "请选择语言 / Please select language:",
        "en": "请选择语言 / Please select language:",
    },
    "setlang_done": {
        "zh": "语言已设置为中文。",
        "en": "Language set to English.",
    },
    "setcookies_start": {
        "zh": "开始设置 Cookie。请发送 ipb_member_id 的值：\n（发送 /cancel 可取消）",
        "en": "Let's set your cookies. Send your ipb_member_id value:\n(Send /cancel to abort)",
    },
    "setcookies_got_member_id": {
        "zh": "已记录。请发送 ipb_pass_hash 的值：",
        "en": "Got it. Now send your ipb_pass_hash value:",
    },
    "setcookies_got_pass_hash": {
        "zh": "已记录。请发送 yay 的值：",
        "en": "Got it. Now send your yay value:",
    },
    "setcookies_got_yay": {
        "zh": "已记录。最后，请发送 igneous 的值：",
        "en": "Got it. Finally, send your igneous value:",
    },
    "setcookies_done": {
        "zh": "所有 Cookie 已保存成功。",
        "en": "All cookies saved successfully.",
    },
    "cancelled": {
        "zh": "已取消。",
        "en": "Cancelled.",
    },
    "cookie_set": {
        "zh": "已设置",
        "en": "SET",
    },
    "cookie_not_set": {
        "zh": "未设置",
        "en": "NOT SET",
    },
    "setinterval_usage": {
        "zh": "用法：/setinterval <分钟>（5–1440）",
        "en": "Usage: /setinterval <minutes> (5–1440)",
    },
    "setinterval_not_int": {
        "zh": "请输入整数分钟数。",
        "en": "Please provide an integer number of minutes.",
    },
    "setinterval_range": {
        "zh": "间隔必须在 5 到 1440 分钟之间。",
        "en": "Interval must be between 5 and 1440 minutes.",
    },
    "setinterval_restarted": {
        "zh": "间隔已更新为 {minutes} 分钟，监控已重启。",
        "en": "Interval updated to {minutes} minutes. Monitoring restarted.",
    },
    "setinterval_set": {
        "zh": "间隔已设置为 {minutes} 分钟。",
        "en": "Interval set to {minutes} minutes.",
    },
    "no_searches": {
        "zh": "尚未配置搜索条目。使用 /add <名称> | <查询词> 添加。",
        "en": "No searches configured. Use /add <name> | <query>.",
    },
    "add_usage": {
        "zh": "用法：/add <名称> | <查询词>",
        "en": "Usage: /add <name> | <query>",
    },
    "add_empty": {
        "zh": "名称和查询词均不能为空。",
        "en": "Both name and query must be non-empty.",
    },
    "add_duplicate": {
        "zh": '已存在名为 "{name}" 的搜索条目。',
        "en": 'A search named "{name}" already exists.',
    },
    "add_success": {
        "zh": '已添加搜索条目 "{name}"。',
        "en": 'Added search "{name}".',
    },
    "del_usage": {
        "zh": "用法：/del <序号或名称>",
        "en": "Usage: /del <index or name>",
    },
    "search_not_found": {
        "zh": "未找到该搜索条目。",
        "en": "Search not found.",
    },
    "del_success": {
        "zh": '已删除搜索条目 "{name}"。',
        "en": 'Deleted search "{name}".',
    },
    "rename_usage": {
        "zh": "用法：/rename <序号或名称> | <新名称>",
        "en": "Usage: /rename <index or name> | <new name>",
    },
    "rename_new_name_empty": {
        "zh": "新名称不能为空。",
        "en": "New name must be non-empty.",
    },
    "rename_duplicate": {
        "zh": '已存在名为 "{name}" 的搜索条目。',
        "en": 'A search named "{name}" already exists.',
    },
    "rename_success": {
        "zh": '已将 "{old_name}" 重命名为 "{new_name}"。',
        "en": 'Renamed "{old_name}" to "{new_name}".',
    },
    "editquery_usage": {
        "zh": "用法：/editquery <序号或名称> | <新查询词>",
        "en": "Usage: /editquery <index or name> | <new query>",
    },
    "editquery_new_query_empty": {
        "zh": "新查询词不能为空。",
        "en": "New query must be non-empty.",
    },
    "editquery_success": {
        "zh": '已更新 "{name}" 的查询词，状态已重置。',
        "en": 'Updated query for "{name}". State reset.',
    },
    "startmon_no_cookies": {
        "zh": "Cookie 尚未完整设置，请先使用 /setcookies。",
        "en": "Cookies are not fully set. Use /setcookies first.",
    },
    "startmon_no_searches": {
        "zh": "尚未配置搜索条目，请先使用 /add <名称> | <查询词>。",
        "en": "No searches configured. Use /add <name> | <query> first.",
    },
    "startmon_started": {
        "zh": "监控已启动，每 {minutes} 分钟检查一次。",
        "en": "Monitoring started. Checking every {minutes} minutes.",
    },
    "stopmon_not_active": {
        "zh": "监控当前未运行。",
        "en": "Monitoring is not active.",
    },
    "stopmon_stopped": {
        "zh": "监控已停止。",
        "en": "Monitoring stopped.",
    },
    "check_waiting": {
        "zh": "正在检查，请稍候……",
        "en": "Checking now, please wait...",
    },
    "check_cookie_expired": {
        "zh": "Cookie 可能已过期或被拦截（检测到 sad panda）。请使用 /setcookies 更新 Cookie。",
        "en": "Cookie may have expired or been blocked (sad panda detected). Use /setcookies to update your cookies.",
    },
    "check_errors": {
        "zh": "部分搜索出现错误：\n{errors}",
        "en": "Some searches had errors:\n{errors}",
    },
    "check_new_items": {
        "zh": "发现新画廊：\n{items}",
        "en": "New galleries found:\n{items}",
    },
    "check_no_new": {
        "zh": "暂无新内容。",
        "en": "No new content found.",
    },
    "status_text": {
        "zh": "监控：{monitoring}\n间隔：{minutes} 分钟\n搜索条目：{count} 个\nCookie：{cookies}/4 已设置",
        "en": "Monitoring: {monitoring}\nInterval: {minutes} minutes\nSearches: {count}\nCookies set: {cookies}/4",
    },
    "status_on": {
        "zh": "运行中",
        "en": "ON",
    },
    "status_off": {
        "zh": "未运行",
        "en": "OFF",
    },
    "monitor_cookie_expired": {
        "zh": (
            "Cookie 可能已过期或被拦截（检测到 sad panda）。\n"
            "监控已停止。请使用 /setcookies 更新 Cookie，然后重新 /startmon。"
        ),
        "en": (
            "Cookie may have expired or been blocked (sad panda detected). "
            "Monitoring stopped. Use /setcookies to update your cookies, then /startmon."
        ),
    },
    "monitor_new_gallery": {
        "zh": "发现新画廊 [{name}]：\n<code>{query}</code>",
        "en": "New gallery found for [{name}]:\n<code>{query}</code>",
    },
}


def t(lang: str, key: str, **kwargs) -> str:
    """Return the localised string for key, falling back to 'en'."""
    text = STRINGS[key].get(lang) or STRINGS[key]["en"]
    return text.format(**kwargs) if kwargs else text


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------

def load_users() -> dict:
    if USERS_FILE.exists():
        with open(USERS_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_users(data: dict) -> None:
    with open(USERS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_user(user_id: int) -> dict:
    data = load_users()
    uid = str(user_id)
    if uid not in data:
        data[uid] = {
            "chat_id": None,
            "lang": "zh",
            "cookies": {
                "ipb_member_id": "",
                "ipb_pass_hash": "",
                "yay": "",
                "igneous": "",
            },
            "interval_minutes": 30,
            "searches": [],
            "state": {},
            "monitoring": False,
        }
        save_users(data)
    return data[uid]


def save_user(user_id: int, user_data: dict) -> None:
    data = load_users()
    data[str(user_id)] = user_data
    save_users(data)


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def resolve_search(searches: list, key: str) -> int | None:
    """Resolve a search by 1-based index (digit string) or case-insensitive name.
    Returns 0-based index, or None if not found."""
    stripped = key.strip()
    if stripped.isdigit():
        idx = int(stripped) - 1
        return idx if 0 <= idx < len(searches) else None
    lower = stripped.lower()
    for i, s in enumerate(searches):
        if s["name"].lower() == lower:
            return i
    return None


def get_lock(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> asyncio.Lock:
    locks = context.application.bot_data.setdefault("locks", {})
    if user_id not in locks:
        locks[user_id] = asyncio.Lock()
    return locks[user_id]


def cookies_complete(cookies: dict) -> bool:
    return all(cookies.get(k) for k in ("ipb_member_id", "ipb_pass_hash", "yay", "igneous"))


def user_lang(user_id: int) -> str:
    return get_user(user_id).get("lang", "zh")


# ---------------------------------------------------------------------------
# Core HTTP checker (runs in thread executor)
# ---------------------------------------------------------------------------

def run_checks_sync(user_data: dict) -> tuple[list[tuple[str, str]], list[str]]:
    """Synchronous function — run via run_in_executor.

    Returns:
        new_items: list of (name, url) for newly found galleries
        errors: list of error strings (e.g. "COOKIE_EXPIRED")

    Mutates user_data["state"] in-place.
    """
    scraper = cloudscraper.create_scraper()
    scraper.cookies.update(user_data["cookies"])
    ua = UserAgent()
    new_items: list[tuple[str, str]] = []
    errors: list[str] = []
    state = user_data["state"]

    for i, search in enumerate(user_data["searches"]):
        name = search["name"]
        query = search["query"]
        url = build_url(query)
        headers = {"User-Agent": ua.random}

        try:
            resp = scraper.get(url, headers=headers, timeout=30)
        except Exception as e:
            errors.append(f"[{name}] Request failed: {e}")
            continue

        if resp.status_code != 200:
            errors.append(f"[{name}] HTTP {resp.status_code}")
            continue

        html = resp.text
        gallery_id, gallery_url = extract_first_gallery(html)

        if gallery_id is None:
            if "sadpanda" in html.lower() or len(html) < 500:
                errors.append("COOKIE_EXPIRED")
            continue

        prev_id = state.get(name)
        state[name] = gallery_id

        if prev_id is not None and gallery_id != prev_id:
            new_items.append((name, query))

        if i < len(user_data["searches"]) - 1:
            time.sleep(random.uniform(1, 3))

    return new_items, errors


# ---------------------------------------------------------------------------
# JobQueue worker
# ---------------------------------------------------------------------------

async def monitor_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    uid: int = context.job.data
    chat_id: int = context.job.chat_id

    lock = get_lock(context, uid)
    async with lock:
        user_data = get_user(uid)
        if not user_data.get("searches"):
            return

        loop = asyncio.get_event_loop()
        new_items, errors = await loop.run_in_executor(None, run_checks_sync, user_data)
        save_user(uid, user_data)

    lang = user_data.get("lang", "zh")

    if "COOKIE_EXPIRED" in errors:
        user_data = get_user(uid)
        user_data["monitoring"] = False
        save_user(uid, user_data)
        job_name = f"monitor_{uid}"
        for job in context.job_queue.get_jobs_by_name(job_name):
            job.schedule_removal()
        await context.bot.send_message(
            chat_id=chat_id,
            text=t(lang, "monitor_cookie_expired"),
        )
        return

    for name, query in new_items:
        await context.bot.send_message(
            chat_id=chat_id,
            text=t(lang, "monitor_new_gallery", name=name, query=query),
            parse_mode="HTML",
        )


# ---------------------------------------------------------------------------
# Bot restart — restore jobs
# ---------------------------------------------------------------------------

async def restore_jobs(application: Application) -> None:
    data = load_users()
    for uid_str, user_data in data.items():
        if not user_data.get("monitoring"):
            continue
        chat_id = user_data.get("chat_id")
        if not chat_id:
            continue
        uid = int(uid_str)
        job_name = f"monitor_{uid}"
        interval = user_data.get("interval_minutes", 30) * 60
        application.job_queue.run_repeating(
            monitor_job,
            interval=interval,
            first=60,
            name=job_name,
            data=uid,
            chat_id=chat_id,
            user_id=uid,
        )
        logger.info("Restored monitoring job for user %s", uid_str)


# ---------------------------------------------------------------------------
# /start  /help
# ---------------------------------------------------------------------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    user_data = get_user(uid)
    lang = user_data.get("lang", "zh")
    await update.message.reply_text(
        t(lang, "welcome", help_text=t(lang, "help_text"))
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = user_lang(update.effective_user.id)
    await update.message.reply_text(t(lang, "help_text"))


# ---------------------------------------------------------------------------
# /setlang
# ---------------------------------------------------------------------------

async def setlang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = user_lang(update.effective_user.id)
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("中文", callback_data="setlang_zh"),
            InlineKeyboardButton("English", callback_data="setlang_en"),
        ]
    ])
    await update.message.reply_text(t(lang, "setlang_prompt"), reply_markup=keyboard)


async def setlang_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    uid = query.from_user.id
    chosen = "zh" if query.data == "setlang_zh" else "en"

    user_data = get_user(uid)
    user_data["lang"] = chosen
    save_user(uid, user_data)

    await query.edit_message_text(t(chosen, "setlang_done"))


# ---------------------------------------------------------------------------
# /setcookies  (ConversationHandler)
# ---------------------------------------------------------------------------

async def setcookies_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    uid = update.effective_user.id
    lang = user_lang(uid)
    context.user_data["lang"] = lang
    await update.message.reply_text(t(lang, "setcookies_start"))
    return CONV_IPB_MEMBER_ID


async def got_ipb_member_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["ipb_member_id"] = update.message.text.strip()
    lang = context.user_data.get("lang", "zh")
    await update.message.reply_text(t(lang, "setcookies_got_member_id"))
    return CONV_IPB_PASS_HASH


async def got_ipb_pass_hash(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["ipb_pass_hash"] = update.message.text.strip()
    lang = context.user_data.get("lang", "zh")
    await update.message.reply_text(t(lang, "setcookies_got_pass_hash"))
    return CONV_YAY


async def got_yay(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["yay"] = update.message.text.strip()
    lang = context.user_data.get("lang", "zh")
    await update.message.reply_text(t(lang, "setcookies_got_yay"))
    return CONV_IGNEOUS


async def got_igneous(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    uid = update.effective_user.id
    lang = context.user_data.get("lang", "zh")
    user_data = get_user(uid)
    user_data["cookies"]["ipb_member_id"] = context.user_data.pop("ipb_member_id", "")
    user_data["cookies"]["ipb_pass_hash"] = context.user_data.pop("ipb_pass_hash", "")
    user_data["cookies"]["yay"] = context.user_data.pop("yay", "")
    user_data["cookies"]["igneous"] = update.message.text.strip()
    save_user(uid, user_data)
    await update.message.reply_text(t(lang, "setcookies_done"))
    return ConversationHandler.END


async def cancel_conv(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    lang = context.user_data.get("lang", user_lang(update.effective_user.id))
    context.user_data.clear()
    await update.message.reply_text(t(lang, "cancelled"))
    return ConversationHandler.END


# ---------------------------------------------------------------------------
# /cookies
# ---------------------------------------------------------------------------

async def cookies_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    user_data = get_user(uid)
    lang = user_data.get("lang", "zh")
    cookies = user_data["cookies"]
    lines = []
    for key in ("ipb_member_id", "ipb_pass_hash", "yay", "igneous"):
        status = t(lang, "cookie_set") if cookies.get(key) else t(lang, "cookie_not_set")
        lines.append(f"{key}: {status}")
    await update.message.reply_text("\n".join(lines))


# ---------------------------------------------------------------------------
# /setinterval
# ---------------------------------------------------------------------------

async def setinterval(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang = user_lang(uid)

    if not context.args:
        await update.message.reply_text(t(lang, "setinterval_usage"))
        return

    try:
        minutes = int(context.args[0])
    except ValueError:
        await update.message.reply_text(t(lang, "setinterval_not_int"))
        return

    if not 5 <= minutes <= 1440:
        await update.message.reply_text(t(lang, "setinterval_range"))
        return

    user_data = get_user(uid)
    user_data["interval_minutes"] = minutes
    save_user(uid, user_data)

    job_name = f"monitor_{uid}"
    existing_jobs = context.job_queue.get_jobs_by_name(job_name)
    if existing_jobs:
        for job in existing_jobs:
            job.schedule_removal()
        context.job_queue.run_repeating(
            monitor_job,
            interval=minutes * 60,
            first=10,
            name=job_name,
            data=uid,
            chat_id=update.effective_chat.id,
            user_id=uid,
        )
        await update.message.reply_text(t(lang, "setinterval_restarted", minutes=minutes))
    else:
        await update.message.reply_text(t(lang, "setinterval_set", minutes=minutes))


# ---------------------------------------------------------------------------
# /searches  /add  /del  /rename  /editquery
# ---------------------------------------------------------------------------

async def searches_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    user_data = get_user(uid)
    lang = user_data.get("lang", "zh")
    searches = user_data["searches"]
    if not searches:
        await update.message.reply_text(t(lang, "no_searches"))
        return

    lines = [f"{i + 1}. {s['name']} — {s['query']}" for i, s in enumerate(searches)]
    chunk, chunks, current_len = [], [], 0
    for line in lines:
        if current_len + len(line) + 1 > 3800:
            chunks.append("\n".join(chunk))
            chunk, current_len = [], 0
        chunk.append(line)
        current_len += len(line) + 1
    if chunk:
        chunks.append("\n".join(chunk))

    for text in chunks:
        await update.message.reply_text(text)


async def add_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang = user_lang(uid)
    raw = update.message.text.partition(" ")[2]
    if "|" not in raw:
        await update.message.reply_text(t(lang, "add_usage"))
        return

    name, _, query = raw.partition("|")
    name, query = name.strip(), query.strip()

    if not name or not query:
        await update.message.reply_text(t(lang, "add_empty"))
        return

    user_data = get_user(uid)
    if any(s["name"].lower() == name.lower() for s in user_data["searches"]):
        await update.message.reply_text(t(lang, "add_duplicate", name=name))
        return

    user_data["searches"].append({"name": name, "query": query})
    save_user(uid, user_data)
    await update.message.reply_text(t(lang, "add_success", name=name))


async def del_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang = user_lang(uid)
    key = update.message.text.partition(" ")[2].strip()
    if not key:
        await update.message.reply_text(t(lang, "del_usage"))
        return

    user_data = get_user(uid)
    idx = resolve_search(user_data["searches"], key)
    if idx is None:
        await update.message.reply_text(t(lang, "search_not_found"))
        return

    removed = user_data["searches"].pop(idx)
    user_data["state"].pop(removed["name"], None)
    save_user(uid, user_data)
    await update.message.reply_text(t(lang, "del_success", name=removed["name"]))


async def rename_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang = user_lang(uid)
    raw = update.message.text.partition(" ")[2]
    if "|" not in raw:
        await update.message.reply_text(t(lang, "rename_usage"))
        return

    key, _, new_name = raw.partition("|")
    key, new_name = key.strip(), new_name.strip()

    if not new_name:
        await update.message.reply_text(t(lang, "rename_new_name_empty"))
        return

    user_data = get_user(uid)
    idx = resolve_search(user_data["searches"], key)
    if idx is None:
        await update.message.reply_text(t(lang, "search_not_found"))
        return

    if any(
        i != idx and s["name"].lower() == new_name.lower()
        for i, s in enumerate(user_data["searches"])
    ):
        await update.message.reply_text(t(lang, "rename_duplicate", name=new_name))
        return

    old_name = user_data["searches"][idx]["name"]
    user_data["searches"][idx]["name"] = new_name
    if old_name in user_data["state"]:
        user_data["state"][new_name] = user_data["state"].pop(old_name)
    save_user(uid, user_data)
    await update.message.reply_text(t(lang, "rename_success", old_name=old_name, new_name=new_name))


async def editquery(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang = user_lang(uid)
    raw = update.message.text.partition(" ")[2]
    if "|" not in raw:
        await update.message.reply_text(t(lang, "editquery_usage"))
        return

    key, _, new_query = raw.partition("|")
    key, new_query = key.strip(), new_query.strip()

    if not new_query:
        await update.message.reply_text(t(lang, "editquery_new_query_empty"))
        return

    user_data = get_user(uid)
    idx = resolve_search(user_data["searches"], key)
    if idx is None:
        await update.message.reply_text(t(lang, "search_not_found"))
        return

    name = user_data["searches"][idx]["name"]
    user_data["searches"][idx]["query"] = new_query
    user_data["state"].pop(name, None)
    save_user(uid, user_data)
    await update.message.reply_text(t(lang, "editquery_success", name=name))


# ---------------------------------------------------------------------------
# /startmon  /stopmon
# ---------------------------------------------------------------------------

async def startmon(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    user_data = get_user(uid)
    lang = user_data.get("lang", "zh")

    if not cookies_complete(user_data["cookies"]):
        await update.message.reply_text(t(lang, "startmon_no_cookies"))
        return

    if not user_data["searches"]:
        await update.message.reply_text(t(lang, "startmon_no_searches"))
        return

    chat_id = update.effective_chat.id
    job_name = f"monitor_{uid}"
    for job in context.job_queue.get_jobs_by_name(job_name):
        job.schedule_removal()

    interval = user_data["interval_minutes"] * 60
    context.job_queue.run_repeating(
        monitor_job,
        interval=interval,
        first=10,
        name=job_name,
        data=uid,
        chat_id=chat_id,
        user_id=uid,
    )

    user_data["monitoring"] = True
    user_data["chat_id"] = chat_id
    save_user(uid, user_data)
    await update.message.reply_text(
        t(lang, "startmon_started", minutes=user_data["interval_minutes"])
    )


async def stopmon(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    lang = user_lang(uid)
    job_name = f"monitor_{uid}"
    jobs = context.job_queue.get_jobs_by_name(job_name)
    if not jobs:
        await update.message.reply_text(t(lang, "stopmon_not_active"))
        return

    for job in jobs:
        job.schedule_removal()

    user_data = get_user(uid)
    user_data["monitoring"] = False
    save_user(uid, user_data)
    await update.message.reply_text(t(lang, "stopmon_stopped"))


# ---------------------------------------------------------------------------
# /check
# ---------------------------------------------------------------------------

async def check(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    user_data = get_user(uid)
    lang = user_data.get("lang", "zh")

    if not cookies_complete(user_data["cookies"]):
        await update.message.reply_text(t(lang, "startmon_no_cookies"))
        return

    if not user_data["searches"]:
        await update.message.reply_text(t(lang, "startmon_no_searches"))
        return

    await update.message.reply_text(t(lang, "check_waiting"))

    lock = get_lock(context, uid)
    async with lock:
        loop = asyncio.get_event_loop()
        new_items, errors = await loop.run_in_executor(None, run_checks_sync, user_data)
        save_user(uid, user_data)

    non_cookie_errors = [e for e in errors if e != "COOKIE_EXPIRED"]
    if "COOKIE_EXPIRED" in errors:
        await update.message.reply_text(t(lang, "check_cookie_expired"))
    elif non_cookie_errors:
        await update.message.reply_text(
            t(lang, "check_errors", errors="\n".join(non_cookie_errors))
        )

    if new_items:
        items = "\n".join(f"[{name}]: <code>{query}</code>" for name, query in new_items)
        await update.message.reply_text(
            t(lang, "check_new_items", items=items),
            parse_mode="HTML",
        )
    elif not errors:
        await update.message.reply_text(t(lang, "check_no_new"))


# ---------------------------------------------------------------------------
# /status
# ---------------------------------------------------------------------------

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    uid = update.effective_user.id
    user_data = get_user(uid)
    lang = user_data.get("lang", "zh")
    cookies_set = sum(1 for v in user_data["cookies"].values() if v)
    job_active = bool(context.job_queue.get_jobs_by_name(f"monitor_{uid}"))
    monitoring_str = t(lang, "status_on") if job_active else t(lang, "status_off")
    await update.message.reply_text(
        t(lang, "status_text",
          monitoring=monitoring_str,
          minutes=user_data["interval_minutes"],
          count=len(user_data["searches"]),
          cookies=cookies_set)
    )


# ---------------------------------------------------------------------------
# Application setup
# ---------------------------------------------------------------------------

def main() -> None:
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("setcookies", setcookies_start)],
        states={
            CONV_IPB_MEMBER_ID: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, got_ipb_member_id)
            ],
            CONV_IPB_PASS_HASH: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, got_ipb_pass_hash)
            ],
            CONV_YAY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, got_yay)
            ],
            CONV_IGNEOUS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, got_igneous)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel_conv)],
    )

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(restore_jobs)
        .build()
    )

    app.add_handler(conv_handler)
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("cookies", cookies_cmd))
    app.add_handler(CommandHandler("setinterval", setinterval))
    app.add_handler(CommandHandler("searches", searches_cmd))
    app.add_handler(CommandHandler("add", add_search))
    app.add_handler(CommandHandler("del", del_search))
    app.add_handler(CommandHandler("rename", rename_search))
    app.add_handler(CommandHandler("editquery", editquery))
    app.add_handler(CommandHandler("startmon", startmon))
    app.add_handler(CommandHandler("stopmon", stopmon))
    app.add_handler(CommandHandler("check", check))
    app.add_handler(CommandHandler("setlang", setlang))
    app.add_handler(CallbackQueryHandler(setlang_callback, pattern="^setlang_"))

    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
