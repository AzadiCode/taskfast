# -*- coding: utf-8 -*-
# 01-core.py — تنظیمات، دیتابیس، API تلگرام
import os, re, time, html, hashlib, logging, threading
import requests
from flask import Flask, request
from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError
from bson import ObjectId
from bson.errors import InvalidId


def env(name, default=""):
    return os.environ.get(name, "").strip() or default


BOT_TOKEN = os.environ["BOT_TOKEN"]
BASE_URL = (env("BASE_URL") or env("RENDER_EXTERNAL_URL")).rstrip("/")   # روی Render خودکار پر می‌شود
MONGO_URI = env("MONGO_URI")                           # خالی = دیتابیس موقت (با ری‌استارت پاک می‌شود)
CHANNEL = env("TASKS_CHANNEL")                         # کانال تسک‌ها، مثل @mytasks (ربات ادمین باشد)
ADMINS = {int(x) for x in re.findall(r"\d+", env("ADMIN_IDS"))}
BRAND = env("BRAND_NAME", "ممبرلند")

# پاداش انجام‌دهنده / هزینه‌ی هر نفر برای سفارش‌دهنده
TYPES = {"join": {"reward": 3, "cost": 4}, "react": {"reward": 2, "cost": 3}}

START_COINS = int(env("START_COINS", "13"))
REF_BONUS = int(env("REF_BONUS", "10"))                 # بعد از اینکه دوستِ دعوت‌شده REF_TASKS تسک انجام داد
REF_TASKS = int(env("REF_TASKS", "3"))
HOLD_HOURS = float(env("HOLD_HOURS", "24"))             # بازبینی خروج از کانال / برداشتن ریکشن
STRIKE_LIMIT = int(env("STRIKE_LIMIT", "3"))
DAILY_TASKS = int(env("DAILY_TASKS", "60"))
MAX_QTY = int(env("MAX_QTY", "500"))
MAX_ACTIVE = int(env("MAX_ACTIVE", "10"))
REACT_WINDOW = int(env("REACT_WINDOW", "120"))          # ثانیه: مهلت دیده‌شدن ریکشن کانال

HOOK_SECRET = hashlib.sha256(("hook" + BOT_TOKEN).encode()).hexdigest()[:32]

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("bot")
app = Flask(__name__)

if MONGO_URI:
    db = MongoClient(MONGO_URI, serverSelectionTimeoutMS=8000).get_database(env("DB_NAME", "fastbot"))
else:
    import mongomock
    db = mongomock.MongoClient().get_database("fastbot")
    log.warning("MONGO_URI تنظیم نشده: دیتابیس موقت است و با ری‌استارت پاک می‌شود")
if not CHANNEL:
    log.warning("TASKS_CHANNEL تنظیم نشده: سفارش‌ها در کانال منتشر نمی‌شوند")

_http = requests.Session()                             # اتصال باز می‌ماند = پاسخ سریع‌تر
_me = {}


def tg(method, **data):
    try:
        r = _http.post(f"https://api.telegram.org/bot{BOT_TOKEN}/{method}", json=data, timeout=10).json()
    except Exception as e:
        log.warning("tg %s: %s", method, type(e).__name__)
        return {"ok": False, "description": "network"}
    if not r.get("ok") and "not modified" not in str(r.get("description")):
        log.warning("tg %s: %s", method, r.get("description"))
    return r


def me():
    if not _me:
        r = tg("getMe")
        if r.get("ok"):
            _me.update(r["result"])
    return _me


def B(text, data, style=None):
    b = {"text": text, "callback_data": data}
    if style:
        b["style"] = style                             # primary | success | danger
    return b


def U(text, url, style=None):
    b = {"text": text, "url": url}
    if style:
        b["style"] = style
    return b


def send(chat, text, kb=None):
    p = {"chat_id": chat, "text": text, "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}
    if kb:
        p["reply_markup"] = {"inline_keyboard": kb}
    return tg("sendMessage", **p)


def view(chat, mid, text, kb=None):
    """پیام قبلی را ویرایش می‌کند؛ اگر نشد پیام جدید می‌فرستد."""
    if mid:
        r = tg("editMessageText", chat_id=chat, message_id=mid, text=text, parse_mode="HTML",
               link_preview_options={"is_disabled": True}, reply_markup={"inline_keyboard": kb or []})
        if r.get("ok") or "not modified" in str(r.get("description")):
            return r
    return send(chat, text, kb)


def ans(cq, text="", alert=False):
    return tg("answerCallbackQuery", callback_query_id=cq["id"], text=text[:200], show_alert=alert)


def esc(s):
    return html.escape(str(s or ""), quote=False)


def oid(s):
    try:
        return ObjectId(s)
    except (InvalidId, TypeError):
        return None


def get_user(u):
    """کاربر را می‌سازد/برمی‌گرداند. new=True یعنی همین الان ساخته شد."""
    uid = u["id"]
    doc = db.users.find_one({"_id": uid})
    if doc:
        return doc
    doc = {"_id": uid, "name": (u.get("first_name") or "دوست")[:30], "coins": START_COINS, "hold": 0,
           "strikes": 0, "tasks": 0, "refs": 0, "joined": time.time()}
    try:
        db.users.insert_one(dict(doc))
    except DuplicateKeyError:
        return db.users.find_one({"_id": uid})
    doc["new"] = True
    return doc


def add_coins(uid, n):
    db.users.update_one({"_id": uid}, {"$inc": {"coins": n}})


def spendable(u):
    return max(0, u["coins"] - u.get("hold", 0))      # سکه‌ی در انتظار تأیید خرج نمی‌شود


def spend(u, n):
    """برداشت اتمیک فقط از سکه‌ی قابل خرج."""
    h = u.get("hold", 0)
    return bool(db.users.find_one_and_update({"_id": u["_id"], "hold": h, "coins": {"$gte": n + h}},
                                             {"$inc": {"coins": -n}}))


def set_state(uid, state):
    db.users.update_one({"_id": uid}, {"$set": {"state": state}})


def init_db():
    db.done.create_index([("uid", 1), ("cid", 1)], unique=True)
    db.done.create_index([("check_at", 1)])
    db.done.create_index([("vcheck", 1)])
    db.done.create_index([("uid", 1), ("t", 1)])
    db.orders.create_index([("owner", 1), ("status", 1)])
