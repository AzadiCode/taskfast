# -*- coding: utf-8 -*-
# 06-router.py — پیام‌ها، دکمه‌ها، وب‌هوک، راه‌اندازی
FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def on_message(msg):
    if msg.get("chat", {}).get("type") != "private" or "from" not in msg:
        return
    chat, text = msg["chat"]["id"], (msg.get("text") or "").strip()
    u = get_user(msg["from"])
    if text.startswith("/start"):
        arg = text[6:].strip()
        set_state(chat, None)
        if u.get("new") and arg.startswith("ref_") and arg[4:].isdigit():
            ref = int(arg[4:])
            if ref != chat and db.users.find_one({"_id": ref}):
                db.users.update_one({"_id": chat}, {"$set": {"ref": ref}})
        return pick_type(chat) if arg == "order" else send(chat, menu_text(u), menu_kb())
    if text.startswith("/") and chat in ADMINS and admin_command(chat, text, msg):
        return
    st = u.get("state") or {}
    if st.get("step") == "link":
        return got_link(u, chat, text, st)
    if st.get("step") in ("qty", "confirm"):
        num = text.translate(FA_DIGITS)
        if num.isdecimal():
            return set_qty(u, chat, None, int(num))
    send(chat, menu_text(u), menu_kb())


def on_callback(cq):
    data = cq.get("data") or ""
    u = get_user(cq["from"])
    uid = u["_id"]
    cmd, _, arg = data.partition(":")
    if cmd == "g":                                     # دکمه‌ی «دریافت سکه» در کانال
        return claim(cq, u, arg)
    msg = cq.get("message") or {}
    if msg.get("chat", {}).get("type") != "private":
        return ans(cq)
    chat, mid = msg["chat"]["id"], msg["message_id"]
    if cmd == "ok":
        return confirm(cq, u, chat, mid)
    if cmd in ("x", "xy"):
        return cancel_order(cq, uid, chat, mid, arg, cmd == "xy")
    ans(cq)
    if cmd == "home":
        set_state(uid, None)
        view(chat, mid, menu_text(u), menu_kb())
    elif cmd == "new":
        pick_type(chat, mid)
    elif cmd == "nt" and arg in TYPES:
        ask_link(uid, chat, mid, arg)
    elif cmd == "q" and arg.isdigit():
        set_qty(u, chat, mid, int(arg))
    elif cmd == "my":
        my_orders(uid, chat, mid)
    elif cmd == "ref":
        view(chat, mid, rtl(REF.format(tasks=REF_TASKS, bonus=REF_BONUS, refs=u["refs"], link=deep(f"ref_{uid}"))),
             back_kb())
    elif cmd == "help":
        view(chat, mid, rtl(HELP.format(rj=TYPES["join"]["reward"], rr=TYPES["react"]["reward"],
                                        hold=f"{HOLD_HOURS:g}", limit=STRIKE_LIMIT)), back_kb())


@app.post("/hook")
def hook():
    if request.headers.get("X-Telegram-Bot-Api-Secret-Token") != HOOK_SECRET:
        return "", 403
    up = request.get_json(silent=True) or {}
    try:
        if "callback_query" in up:
            on_callback(up["callback_query"])
        elif "message" in up:
            on_message(up["message"])
        elif "message_reaction" in up:
            on_reaction(up["message_reaction"])
        elif "message_reaction_count" in up:
            on_reaction_count(up["message_reaction_count"])
    except Exception:
        log.exception("update")
    kick()
    return "ok"


@app.get("/")
def home():
    return "ok"


def kick():
    """هر پیام ورودی هم در صورت لزوم بررسی‌ها را اجرا می‌کند؛ یعنی به یک ترد پس‌زمینه‌ی سالم وابسته نیست."""
    if time.time() - _tick["at"] > 8:
        _tick["at"] = time.time()
        threading.Thread(target=tick, daemon=True).start()


_bg = {"pid": None}


@app.before_request
def ensure_worker():
    """ترد پس‌زمینه باید داخل پروسه‌ی کارگرِ خودِ gunicorn شروع شود (ترد پروسه‌ی مادر بعد از fork نمی‌ماند).
    سلامت‌سنجی Render هر چند ثانیه به / می‌زند، پس بلافاصله بعد از بالا آمدن راه می‌افتد."""
    if _bg["pid"] != os.getpid():
        _bg["pid"] = os.getpid()
        threading.Thread(target=worker, daemon=True).start()


def worker():
    while True:
        time.sleep(5)
        try:
            tick()
        except Exception:
            log.exception("tick")


def boot():
    init_db()
    tg("setWebhook", url=BASE_URL + "/hook", secret_token=HOOK_SECRET,
       allowed_updates=["message", "callback_query", "message_reaction", "message_reaction_count"])
    tg("setMyCommands", commands=[{"command": "start", "description": "منوی اصلی"}])
