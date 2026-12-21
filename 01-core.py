# -*- coding: utf-8 -*-
# 01-core.py — تنظیمات، دیتابیس، API تلگرام
import os, re, time, html, math, random, hashlib, logging, threading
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

REACT_ENABLED = env("REACT_ENABLED") == "1"             # ریکشن تا اطلاع ثانوی غیرفعال است
CHECK_HOURS = float(env("CHECK_HOURS", "6"))            # فاصله‌ی بازبینی خروج از کانال
STRIKE_LIMIT = int(env("STRIKE_LIMIT", "9"))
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

# تنظیمات قابل‌تغییر توسط مدیر با /set (در دیتابیس ذخیره می‌شود)
DEFAULTS = {
    "join_reward": 0.9,      # پاداش عضویت
    "leave_penalty": 1,      # جریمه‌ی خروج زودتر از مهلت (hold_days)
    "late_penalty": 0.5,     # جریمه‌ی خروج بعد از مهلت
    "owner_refund": 0.5,     # بازگشت به صاحب سفارش بعد از خروج عضو
    "order_cost": 1,         # هزینه‌ی هر عضو برای سفارش‌دهنده
    "start_bonus": 5,        # هدیه‌ی استارت
    "early_count": 20,       # این تعداد کاربر اول هدیه‌ی بیشتر می‌گیرند
    "early_bonus": 10,       # هدیه‌ی استارت برای آن‌ها
    "ref_bonus": 5,          # سکه‌ی دعوت (برای هر دو نفر)
    "ref_tasks": 5,          # تعداد تسکی که دوست دعوت‌شده باید انجام بدهد تا پاداش دعوت پرداخت شود
    "ref_toman": 1000,       # تومان دعوت (برای هر دو نفر)؛ 0 = بدون تومان
    "commission": 0.1,       # پورسانت دعوت‌کننده از هر عضویت دوستش
    "worker_rate": 0.1,      # تولید روزانه‌ی هر کارگر
    "mine_cap": 10,          # گنجایش معدن
    "max_workers": 25,       # سقف کارگران
    "transfer_fee": 5,       # کارمزد انتقال (درصد)
    "min_transfer": 1,
    "hold_days": 7,          # مدت ماندن اجباری در کانال (روز)
    "min_sell": 10,          # حداقل سکه برای فروش در بازار
    "min_deposit": 1000,     # تومان
    "min_withdraw": 50000,   # تومان (کارمزد برداشت نداریم)
    "market_fee": 3,         # کارمزد فروش در بازار (درصد؛ از دریافتی فروشنده کم می‌شود)
    "card": "", "card_name": "",
    "force": [],             # کانال‌های عضویت اجباری
}
_conf = {"t": 0.0, "v": {}}


def S(key):
    if time.time() - _conf["t"] > 15:                  # کش کوتاه؛ هر درخواست دیتابیس نمی‌زند
        try:
            _conf["v"] = db.settings.find_one({"_id": "conf"}) or {}
        except Exception:
            pass
        _conf["t"] = time.time()
    return _conf["v"].get(key, DEFAULTS[key])


def set_conf(key, val):
    db.settings.update_one({"_id": "conf"}, {"$set": {key: val}}, upsert=True)
    _conf["t"] = 0.0


def fmt(n):
    """عدد سکه با حداکثر دو رقم اعشار: 0.9 ، 12 ، 3.25"""
    s = f"{round(float(n), 2):.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("", "-0") else s


def rial(n):
    return f"{int(round(n)):,}"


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


_TAGS = re.compile(r"</?(?:b|strong|i|em|u|ins|s|strike|del|a|code|pre|blockquote|span|tg-spoiler|tg-emoji|tg-time)(?:\s[^<>]*)?>")
_EMOJI = re.compile(r'<tg-emoji emoji-id="(\d+)">(.*?)</tg-emoji>', re.S)


def plain(s):
    """متن HTML → متن ساده (دکمه‌ها و پاپ‌آپ‌ها قالب‌بندی HTML نمی‌پذیرند)."""
    return html.unescape(_TAGS.sub("", str(s)))


def _btn(text):
    """ایموجی پریمیوم در متن دکمه → آیکن دکمه (icon_custom_emoji_id)."""
    m = _EMOJI.search(text)
    if not m:
        return {"text": plain(text)}
    rest = plain(text[:m.start()] + text[m.end():]).strip()
    return {"text": rest, "icon_custom_emoji_id": m[1]} if rest else {"text": plain(text)}


def B(text, data, style=None):
    b = {**_btn(text), "callback_data": data}
    if style:
        b["style"] = style                             # primary | success | danger
    return b


def U(text, url, style=None):
    b = {**_btn(text), "url": url}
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
    return tg("answerCallbackQuery", callback_query_id=cq["id"], text=plain(text)[:200], show_alert=alert)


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
        if time.time() - doc.get("seen", 0) > 30:                        # آخرین فعالیت (برای آمار آنلاین پنل مدیر)؛ حداکثر هر ۳۰ ثانیه یک نوشتن
            db.users.update_one({"_id": uid}, {"$set": {"seen": time.time(), "uname": u.get("username") or ""}})
        return doc
    early = db.users.count_documents({}) < S("early_count")            # چند نفر اول هدیه‌ی بیشتر می‌گیرند
    doc = {"_id": uid, "name": (u.get("first_name") or "دوست")[:30], "coins": S("early_bonus" if early else "start_bonus"), "hold": 0,
           "strikes": 0, "tasks": 0, "toman": 0, "refs": 0, "joined": time.time(),
           "mine_at": time.time(), "mine_acc": 0, "cap_ok": False, "seen": time.time(), "uname": u.get("username") or ""}
    try:
        db.users.insert_one(dict(doc))
    except DuplicateKeyError:
        return db.users.find_one({"_id": uid})
    doc["new"] = True
    return doc


def add_coins(uid, n):
    db.users.update_one({"_id": uid}, {"$inc": {"coins": round(n, 4)}})


def spendable(u):
    return max(0, round(u["coins"] - u.get("hold", 0), 6))      # سکه‌ی در انتظار تأیید خرج نمی‌شود


def spend(u, n):
    """برداشت اتمیک فقط از سکه‌ی قابل خرج."""
    h = u.get("hold", 0)
    return bool(db.users.find_one_and_update({"_id": u["_id"], "hold": h, "coins": {"$gte": n + h - 1e-9}},
                                             {"$inc": {"coins": -round(n, 4)}}))


def cost_of(o):
    return o.get("cost", S("order_cost") if o["type"] == "join" else 3)


def reward_of(o):
    return o.get("reward", S("join_reward") if o["type"] == "join" else 2)


def max_qty(u):
    cost = S("order_cost")
    return MAX_QTY if cost <= 0 else max(0, min(MAX_QTY, int(math.floor((spendable(u) + 1e-9) / cost))))


def set_state(uid, state):
    db.users.update_one({"_id": uid}, {"$set": {"state": state}})


def init_db():
    db.done.create_index([("uid", 1), ("cid", 1)], unique=True)
    db.done.create_index([("check_at", 1)])
    db.done.create_index([("vcheck", 1)])
    db.done.create_index([("uid", 1), ("t", 1)])
    db.orders.create_index([("owner", 1), ("status", 1)])
    db.orders.create_index([("status", 1), ("mode", 1), ("t", 1)])
    db.chats.create_index([("by", 1), ("admin", 1)])
    db.market.create_index([("status", 1), ("each", 1), ("t", 1)])
