# -*- coding: utf-8 -*-
# 08-extra.py — کانال/گروه‌های ادمین‌شده، عضویت اجباری، جمع‌آوری سکه، معدن، حساب، انتقال
from urllib.parse import quote

FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def parse_num(text):
    t = (text or "").translate(FA_DIGITS).replace("٫", ".").replace(",", ".").strip()
    return float(t) if re.fullmatch(r"\d+(?:\.\d+)?", t) else None


# ======================= کانال‌ها و گروه‌های ادمین‌شده =======================
def on_my_chat_member(m):
    chat, new, old = m.get("chat", {}), m.get("new_chat_member", {}), m.get("old_chat_member", {})
    if chat.get("type") not in ("channel", "group", "supergroup"):
        return
    cid = chat["id"]
    if new.get("status") == "administrator":
        by = (m.get("from") or {}).get("id")
        fresh = old.get("status") != "administrator"
        data = {"title": (chat.get("title") or "")[:50], "uname": chat.get("username") or "", "admin": True,
                "type": "channel" if chat["type"] == "channel" else "group"}
        if fresh:
            data.update(by=by, t=time.time())
        db.chats.update_one({"_id": cid}, {"$set": data}, upsert=True)
        if fresh and by:
            u = db.users.find_one({"_id": by}) or {}
            if (u.get("state") or {}).get("step") == "link" and u.get("order_msg"):
                tg("deleteMessage", chat_id=by, message_id=u["order_msg"])      # پیام مرحله 1 پاک می‌شود
                choose_chat(u, by, None, str(cid))                              # و پیام جدید مرحله 2 (با اعلان) فرستاده می‌شود
            else:
                send(by, BOT_ADDED.format(title=esc(chat.get("title"))), [[B(BTN_ORDER_THIS, f"oc:{cid}", "primary")]])
    else:
        db.chats.update_one({"_id": cid}, {"$set": {"admin": False}})
        stop_orders(cid)


def stop_orders(cid):
    """ربات دیگر ادمین نیست: سفارش‌های فعال لغو و هزینه‌ی باقی‌مانده برگردانده می‌شود."""
    for o in list(db.orders.find({"chat_id": cid, "status": "active"})):
        r = db.orders.find_one_and_update({"_id": o["_id"], "status": "active"}, {"$set": {"status": "cancelled"}})
        if r:
            back = round(r["left"] * cost_of(r), 4)
            add_coins(r["owner"], back)
            refresh_card(r["_id"])
            send(r["owner"], N_STOPPED.format(title=esc(r["title"]), back=fmt(back)))


# ======================= کپچا (ورود اول) =======================
CAP_ITEMS = [("🍎", "سیب"), ("🚗", "ماشین"), ("🐱", "گربه"), ("⭐", "ستاره"), ("🔑", "کلید"), ("🌙", "ماه"),
             ("🎈", "بادکنک"), ("🍌", "موز"), ("🏠", "خانه"), ("🐟", "ماهی"), ("🌳", "درخت"), ("⚽", "توپ")]


def captcha_ok(u):
    return u.get("cap_ok", True)                       # کاربران قدیمی دوباره کپچا نمی‌زنند


def captcha_send(u, chat, mid=None):
    if u.get("cap_until", 0) > time.time():
        return view(chat, mid, CAP_LOCK, [])
    opts = random.sample(CAP_ITEMS, 4)
    idx = random.randrange(4)
    db.users.update_one({"_id": u["_id"]}, {"$set": {"cap": idx}})
    view(chat, mid, rtl(CAP.format(name=opts[idx][1])), [[B(em, f"cp:{i}", "primary") for i, (em, _) in enumerate(opts)]])


def captcha_answer(cq, u, chat, mid, arg):
    if captcha_ok(u):
        return ans(cq)
    if u.get("cap_until", 0) > time.time():
        return ans(cq, CAP_LOCK, True)
    if u.get("cap") is None or not arg.isdigit() or int(arg) != u["cap"]:
        bad = u.get("cap_bad", 0) + 1
        if bad >= 3:                                   # سه اشتباه پشت‌سرهم: پنج دقیقه صبر
            db.users.update_one({"_id": u["_id"]}, {"$set": {"cap_bad": 0, "cap_until": time.time() + 300}, "$unset": {"cap": ""}})
            ans(cq, CAP_LOCK, True)
            return view(chat, mid, CAP_LOCK, [])
        db.users.update_one({"_id": u["_id"]}, {"$set": {"cap_bad": bad}})
        ans(cq, CAP_FAIL)
        return captcha_send(u, chat, mid)
    db.users.update_one({"_id": u["_id"]}, {"$set": {"cap_ok": True}, "$unset": {"cap": "", "cap_bad": "", "cap_until": ""}})
    u["cap_ok"] = True
    ans(cq, CAP_OK)
    if gate(u, chat, mid):
        view(chat, mid, menu_text(u), menu_kb())


# ======================= عضویت اجباری =======================
def force_missing(uid):
    lst = S("force")
    if not lst:
        return []
    with ThreadPoolExecutor(len(lst)) as ex:
        res = list(ex.map(lambda c: is_member(c["chat_id"], uid), lst))
    return [c for c, ok in zip(lst, res) if ok is False]      # نتیجه‌ی نامشخص مانع کاربر نمی‌شود


def gate(u, chat, mid=None):
    """True = کاربر مجاز است. نتیجه 10 دقیقه کش می‌شود تا ربات کند نشود."""
    if u.get("fj_until", 0) > time.time():
        return True
    miss = force_missing(u["_id"])
    if miss:
        kb = [[U("📢 " + c["title"], c["link"])] for c in miss if c.get("link")] + [[B(BTN_JOINED, "fj", "success")]]
        view(chat, mid, rtl(FORCE), kb)
        return False
    db.users.update_one({"_id": u["_id"]}, {"$set": {"fj_until": time.time() + 600}})
    return True


def force_ok(u):
    return u.get("fj_until", 0) > time.time() or not force_missing(u["_id"])


def force_check(cq, u, chat, mid):
    if force_missing(u["_id"]):
        return ans(cq, FORCE_FAIL, True)
    db.users.update_one({"_id": u["_id"]}, {"$set": {"fj_until": time.time() + 600}})
    ans(cq, FORCE_OK)
    view(chat, mid, menu_text(u), menu_kb())


# ======================= جمع‌آوری سکه: عضو شدن =======================
def earn_home(u, chat, mid):
    view(chat, mid, rtl(EARN.format(reward=fmt(S("join_reward")))),
         [[B(BTN_JOIN, "jn", "primary"), B(BTN_MINE, "mine", "success")], [B(B_BACK, "home")]])


def pick_task(u):
    """اولین سفارش فعالی که کاربر هنوز انجام نداده. اگر از قبل عضو باشد، پاداشی ندارد و رد می‌شود."""
    uid = u["_id"]
    done = [d["cid"] for d in db.done.find({"uid": uid}, {"cid": 1})]
    skip = list(u.get("skip") or [])
    base = {"status": "active", "mode": "join", "left": {"$gt": 0}, "owner": {"$ne": uid}}
    for ex, reset in ((done + skip, False), (done, True)):
        for o in db.orders.find({**base, "_id": {"$nin": ex}}).sort("t", 1).limit(30):
            ok = is_member(o["chat_id"], uid)
            if ok is False:
                if reset:
                    db.users.update_one({"_id": uid}, {"$set": {"skip": []}})
                return o
            if ok is True:
                try:
                    db.done.insert_one({"uid": uid, "cid": o["_id"], "reward": 0, "t": time.time(), "pre": True})
                except DuplicateKeyError:
                    pass
    return None


def pick_other(u):
    """وقتی سفارش قابل انجامی نمانده: سفارش خود کاربر، عضو بوده‌ها و انجام‌شده‌ها هم نمایش داده می‌شوند."""
    uid = u["_id"]
    done = [d["cid"] for d in db.done.find({"uid": uid}, {"cid": 1})]
    q = {"status": "active", "mode": "join", "left": {"$gt": 0}}
    all_o = [o for o in db.orders.find(q).sort("t", 1) if o["owner"] == uid or o["_id"] in done]
    if not all_o:
        return None
    skip = list(u.get("skip") or [])
    # اول ندیده‌ها؛ اگر همه دیده شده‌اند، قدیمی‌ترین دیده‌شده (تا «بعدی» بچرخد)
    return min(all_o, key=lambda o: skip.index(o["_id"]) + 1 if o["_id"] in skip else 0)


def show_task(u, chat, mid):
    o = pick_task(u) or pick_other(u)
    if not o:
        return view(chat, mid, TASK_NONE, [[B(BTN_MINE, "mine", "success")], [B(B_BACK, "earn")]])
    view(chat, mid, rtl(TASK.format(title=esc(o["title"]), reward=fmt(reward_of(o)),
                                penalty=fmt(S("leave_penalty")))),
         [[U(BTN_GO["join"], link_of(o), "primary")],
          [B(BTN_JOINED, f"jc:{o['_id']}", "success"), B(BTN_NEXT, f"jn:{o['_id']}")],
          [B(B_BACK, "earn")]])


def task_next(u, chat, mid, skip_id=None):
    o = oid(skip_id) if skip_id else None
    if o:
        sk = [x for x in (u.get("skip") or []) if x != o][-29:] + [o]
        db.users.update_one({"_id": u["_id"]}, {"$set": {"skip": sk}})
        u["skip"] = sk
    show_task(u, chat, mid)


def join_claim(cq, u, chat, mid, cid):
    o = db.orders.find_one({"_id": oid(cid)})
    code, ctx = core_claim(u, o)
    if code != "ok":
        ans(cq, CLAIM_ERR.get(code, A_UNAVAIL), True)
        if code in ("full", "pending"):
            show_task(u, chat, mid)
        return
    ans(cq, A_PAID.format(reward=fmt(ctx["reward"]), coins=fmt(ctx["u"]["coins"])))
    post_claim(code, ctx)
    show_task(ctx["u"], chat, mid)


# ======================= معدن سکه =======================
def mine_init(u):
    if "mine_at" not in u:
        now = time.time()
        db.users.update_one({"_id": u["_id"], "mine_at": {"$exists": False}}, {"$set": {"mine_at": now, "mine_acc": 0}})
        u["mine_at"], u["mine_acc"] = now, 0


def mine_stats(u):
    mine_init(u)
    maxw = max(1, int(S("max_workers")))
    w = min(maxw, 1 + int(u.get("refs", 0)) + int(u.get("extra_w", 0)))
    rate = w * S("worker_rate")                                   # سکه در روز
    cap = S("mine_cap")
    pend = min(cap, u.get("mine_acc", 0) + rate * (time.time() - u["mine_at"]) / 86400)
    return w, maxw, rate, cap, pend


def bank_mine(uid):
    """قبل از تغییر تعداد کارگران، تولید جمع‌شده با تعداد قبلی ثبت می‌شود."""
    u = db.users.find_one({"_id": uid})
    if u:
        pend = mine_stats(u)[4]
        db.users.update_one({"_id": uid}, {"$set": {"mine_acc": round(pend, 4), "mine_at": time.time()}})


def mine_home(u, chat, mid):
    w, maxw, rate, cap, pend = mine_stats(u)
    note = MINE_FULL if pend >= cap - 1e-9 else ""
    note += MINE_MAXED if w >= maxw else MINE_HINT
    kb = [[B(BTN_COLLECT, "mcol", "success")] if pend >= 0.01 else [],
          [B(B_REF, "ref")], [B(B_BACK, "earn")]]
    view(chat, mid, rtl(MINE.format(w=w, maxw=maxw, rate=fmt(S("worker_rate")), daily=fmt(rate),
                                    pend=fmt(pend), cap=fmt(cap), note=note)), [r for r in kb if r])


def mine_collect(cq, u, chat, mid):
    pend = mine_stats(u)[4]
    amt = round(pend, 2)
    if amt < 0.01:
        return ans(cq, MINE_EMPTY, True)
    r = db.users.find_one_and_update({"_id": u["_id"], "mine_at": u["mine_at"]},
                                     {"$set": {"mine_acc": 0, "mine_at": time.time()}, "$inc": {"coins": amt}},
                                     return_document=ReturnDocument.AFTER)
    if not r:
        return ans(cq, MINE_RETRY, True)
    ans(cq, MINE_DONE.format(amt=fmt(amt)), True)
    mine_home(r, chat, mid)


# ======================= حساب و زیرمجموعه =======================
def account(u, chat, mid):
    hold = HOLD_LINE.format(hold=fmt(u["hold"])) if u.get("hold") else ""
    strikes = STRIKES_LINE.format(s=u["strikes"], limit=STRIKE_LIMIT) if u.get("strikes") else ""
    active = db.orders.count_documents({"owner": u["_id"], "status": "active"})
    view(chat, mid, rtl(ACCOUNT.format(id=u["_id"], coins=fmt(u["coins"]), hold=hold, refs=u.get("refs", 0),
                                       tasks=u.get("tasks", 0), toman=rial(u.get("toman", 0)), active=active, strikes=strikes)),
         [[B(BTN_TRANSFER, "tr"), B(B_WALLET, "wal")], [B(BTN_HELP, "help")], [B(B_BACK, "home")]])


def ref_page(u, chat, mid):
    link = deep(f"ref_{u['_id']}")
    view(chat, mid, rtl(REF.format(bonus=fmt(S("ref_bonus")), toman=rial(S("ref_toman")), n=int(S("ref_tasks")), comm=fmt(S("commission")), refs=u.get("refs", 0),
                                   income=fmt(u.get("ref_income", 0)), link=link)),
         [[U(BTN_SHARE, f"https://t.me/share/url?url={quote(link)}&text={quote(SHARE_TEXT)}", "primary")],
          [B(B_BACK, "home")]])


def help_page(chat, mid):
    view(chat, mid, rtl(HELP.format(rj=fmt(S("join_reward")), cost=fmt(S("order_cost")),
                                    penalty=fmt(S("leave_penalty")), limit=STRIKE_LIMIT)), [[B(B_BACK, "acc")]])


# ======================= انتقال سکه =======================
def tr_home(u, chat, mid):
    set_state(u["_id"], {"step": "tr_id"})
    view(chat, mid, rtl(TR_ID), [[B(B_CANCEL, "acc", "danger")]])


def tr_got_id(u, chat, text):
    t = text.translate(FA_DIGITS)
    to = db.users.find_one({"_id": int(t)}) if t.isdigit() else None
    if not to:
        return send(chat, TR_E_ID)
    if to["_id"] == u["_id"]:
        return send(chat, TR_E_SELF)
    mn, mx = S("min_transfer"), spendable(u)
    set_state(u["_id"], {"step": "tr_amt", "to": to["_id"], "name": to["name"]})
    send(chat, rtl(TR_AMT.format(name=esc(to["name"]), min=fmt(mn), mx=fmt(mx), fee=fmt(S("transfer_fee")))),
         [[B(B_CANCEL, "acc", "danger")]])


def tr_got_amt(u, chat, amt, st):
    mn, mx = S("min_transfer"), spendable(u)
    amt = round(amt, 2)
    if not mn <= amt <= mx + 1e-9:
        return send(chat, TR_E_AMT.format(min=fmt(mn), mx=fmt(mx)))
    fee = S("transfer_fee")
    recv = round(amt * (1 - fee / 100), 2)
    st.update(step="tr_ok", amt=amt, recv=recv)
    set_state(u["_id"], st)
    send(chat, rtl(TR_CONFIRM.format(name=esc(st["name"]), amt=fmt(amt), fee=fmt(fee), fee_amt=fmt(amt - recv),
                                     recv=fmt(recv))),
         [[B(BTN_OK, "trok", "success"), B(B_CANCEL, "acc", "danger")]])


def transfer_confirm(cq, u, chat, mid):
    before = db.users.find_one_and_update({"_id": u["_id"], "state.step": "tr_ok"}, {"$set": {"state": None}})
    if not before:
        return ans(cq, E_EXPIRED, True)
    st = before["state"]
    if not spend(u, st["amt"]):
        return ans(cq, E_POOR_SHORT, True)
    add_coins(st["to"], st["recv"])
    ans(cq, TR_DONE)
    send(st["to"], TR_GOT.format(name=esc(u["name"]), recv=fmt(st["recv"])))
    view(chat, mid, TR_DONE, [[B(B_BACK, "acc")]])
