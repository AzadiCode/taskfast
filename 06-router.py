# -*- coding: utf-8 -*-
# 06-router.py — پیام‌ها، دکمه‌ها، وب‌هوک، راه‌اندازی
def on_message(msg):
    if msg.get("chat", {}).get("type") != "private" or "from" not in msg:
        return
    chat, text = msg["chat"]["id"], (msg.get("text") or "").strip()
    u = get_user(msg["from"])
    if text.startswith("/") and chat in ADMINS and admin_command(chat, text, msg):
        return
    if text.startswith("/start"):
        arg = text[6:].strip()
        set_state(chat, None)
        if u.get("new") and arg.startswith("ref_") and arg[4:].isdigit():
            ref = int(arg[4:])
            if ref != chat and db.users.find_one({"_id": ref}):
                db.users.update_one({"_id": chat}, {"$set": {"ref": ref}})
                u["ref"] = ref
                tm = int(S("ref_toman"))
                send(ref, N_REF_JOIN.format(name=esc(u["name"]), id=chat, n=int(S("ref_tasks")), bonus=fmt(S("ref_bonus")),
                                            toman_part=N_TM_PART.format(toman=rial(tm)) if tm else ""))
        if not captcha_ok(u):
            return captcha_send(u, chat)
        if not gate(u, chat):
            return
        return order_home(u, chat) if arg == "order" else send(chat, menu_text(u), menu_kb())
    if chat in ADMINS and str((u.get("state") or {}).get("step", "")).startswith("ad_"):   # مراحل پنل مدیر (جستجو، تغییر سکه، ارسال همگانی…)
        return panel_input(chat, msg, u["state"])
    if not captcha_ok(u):
        return captcha_send(u, chat)
    if not gate(u, chat):
        return
    if text == "/help":
        return help_page(chat, None)
    st = u.get("state") or {}
    step = st.get("step")
    if step == "rcpt":                                 # رسید پرداخت: عکس، فایل یا متن
        return got_receipt(u, chat, msg, st)
    if step == "link":
        return got_link(u, chat, text, st, msg)
    if step == "sup":                                  # پیام پشتیبانی کاربر
        return sup_got(u, chat, msg, st)
    if step == "tk_reply" and chat in ADMINS:          # پاسخ مدیر به تیکت
        return tk_admin_got(u, chat, msg, st)
    num = parse_num(text)
    if step in ("qty", "confirm") and num is not None and num == int(num):
        return set_qty(u, chat, None, int(num))
    if step == "tr_id":
        return tr_got_id(u, chat, text)
    if step == "tr_amt" and num:
        return tr_got_amt(u, chat, num, st)
    if step == "sell_qty" and num:
        return sell_got_qty(u, chat, num)
    if step == "sell_price":
        return sell_got_price(u, chat, text, st)
    if step == "dep_amt":
        return dep_got_amt(u, chat, text)
    if step == "wd_amt":
        return wd_got_amt(u, chat, text)
    if step == "wd_card":
        return wd_got_card(u, chat, text, st)
    send(chat, menu_text(u), menu_kb())


def on_callback(cq):
    data = cq.get("data") or ""
    u = get_user(cq["from"])
    uid = u["_id"]
    cmd, _, arg = data.partition(":")
    if cmd == "g":                                     # دکمه‌ی «دریافت سکه» روی کارت کانال
        if not captcha_ok(u):
            return ans(cq, A_CAP, True)
        if not force_ok(u):
            return ans(cq, A_FORCE, True)
        return claim(cq, u, arg)
    if cmd in ("pa", "pr") and uid in ADMINS:          # تأیید/رد پرداخت توسط مدیر
        return admin_pay(cq, cmd, arg)
    if cmd == "ap" and uid in ADMINS:                  # پنل مدیر
        return panel_cb(cq, u, arg)
    if cmd in ("tkr", "tkc", "tkx") and uid in ADMINS:   # دکمه‌های تیکت برای مدیر
        return tk_admin_cb(cq, cmd, arg)
    msg = cq.get("message") or {}
    if msg.get("chat", {}).get("type") != "private":
        return ans(cq)
    chat, mid = msg["chat"]["id"], msg["message_id"]
    if cmd == "cp":
        return captcha_answer(cq, u, chat, mid, arg)
    if not captcha_ok(u):
        ans(cq)
        return captcha_send(u, chat, mid)
    if cmd == "fj":
        return force_check(cq, u, chat, mid)
    if not gate(u, chat, mid):
        return ans(cq)
    if cmd == "ok":
        return confirm(cq, u, chat, mid)
    if cmd in ("x", "xy"):
        return cancel_order(cq, uid, chat, mid, arg, cmd == "xy")
    if cmd == "jc":
        return join_claim(cq, u, chat, mid, arg)
    if cmd == "mcol":
        return mine_collect(cq, u, chat, mid)
    if cmd == "trok":
        return transfer_confirm(cq, u, chat, mid)
    if cmd == "sok":
        return sell_confirm(cq, u, chat, mid)
    if cmd == "wdok":
        return wd_confirm(cq, u, chat, mid)
    if cmd == "mb":
        return ad_buy(cq, u, chat, mid, arg)
    if cmd == "mx":
        return ad_cancel(cq, u, chat, mid, arg)
    ans(cq)
    if cmd == "home":
        set_state(uid, None)
        view(chat, mid, menu_text(u), menu_kb())
    elif cmd == "earn":
        set_state(uid, None)
        earn_home(u, chat, mid)
    elif cmd == "jn":
        task_next(u, chat, mid, arg)
    elif cmd == "mine":
        mine_home(u, chat, mid)
    elif cmd == "new":
        order_home(u, chat, mid)
    elif cmd == "oc":
        choose_chat(u, chat, mid, arg)
    elif cmd == "q" and arg.isdigit():
        set_qty(u, chat, mid, int(arg))
    elif cmd == "my":
        my_orders(uid, chat, mid)
    elif cmd == "acc":
        set_state(uid, None)
        account(u, chat, mid)
    elif cmd == "ref":
        ref_page(u, chat, mid)
    elif cmd == "help":
        help_page(chat, mid)
    elif cmd == "tr":
        tr_home(u, chat, mid)
    elif cmd == "mk":
        set_state(uid, None)
        market(u, chat, mid, int(arg) if arg.isdigit() else 0)
    elif cmd == "ad":
        ad_page(u, chat, mid, arg)
    elif cmd == "sell":
        set_state(uid, None)
        sell_home(u, chat, mid)
    elif cmd == "mine_ads":
        set_state(uid, None)
        my_ads(u, chat, mid)
    elif cmd == "wal":
        set_state(uid, None)
        wallet(u, chat, mid)
    elif cmd == "dep":
        dep_home(u, chat, mid)
    elif cmd == "wd":
        wd_home(u, chat, mid)
    elif cmd == "hist":
        hist_page(u, chat, mid)
    elif cmd == "sup":
        sup_home(u, chat, mid)
    elif cmd == "tku":                                 # «پاسخ» زیر پیام مدیر: پیام جدید، پاسخ قبلی پاک نمی‌شود
        sup_home(u, chat, None)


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
        elif "chat_member" in up:
            on_chat_member(up["chat_member"])
        elif "my_chat_member" in up:
            on_my_chat_member(up["my_chat_member"])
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
    load_texts()
    tg("setWebhook", url=BASE_URL + "/hook", secret_token=HOOK_SECRET,
       allowed_updates=["message", "callback_query", "message_reaction", "message_reaction_count",
                        "my_chat_member", "chat_member"])
    tg("setMyCommands", commands=[{"command": "start", "description": "منوی اصلی"}, {"command": "help", "description": "راهنما"}])
