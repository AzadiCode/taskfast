# -*- coding: utf-8 -*-
# 08-extra.py — کانال/گروه‌های ادمین‌شده، عضویت اجباری، جمع‌آوری سکه، معدن، حساب، انتقال، خرید و فروش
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


# ======================= عضویت اجباری =======================
def force_missing(uid):
    lst = S("force")
    if not lst:
        return []
    with ThreadPoolExecutor(len(lst)) as ex:
        res = list(ex.map(lambda c: is_member(c["chat_id"], uid), lst))
    return [c for c, ok in zip(lst, res) if ok is False]      # نتیجه‌ی نامشخص مانع کاربر نمی‌شود


def gate(u, chat, mid=None):
    """True = کاربر مجاز است. نتیجه ۱۰ دقیقه کش می‌شود تا ربات کند نشود."""
    if u.get("fj_until", 0) > time.time():
        return True
    miss = force_missing(u["_id"])
    if miss:
        kb = [[U("📢 " + c["title"], c["link"])] for c in miss if c.get("link")] + [[B(BTN_JOINED, "fj", "success")]]
        view(chat, mid, rtl(FORCE), kb)
        return False
    db.users.update_one({"_id": u["_id"]}, {"$set": {"fj_until": time.time() + 600}})
    pay_referrer(u)
    return True


def force_ok(u):
    return u.get("fj_until", 0) > time.time() or not force_missing(u["_id"])


def force_check(cq, u, chat, mid):
    if force_missing(u["_id"]):
        return ans(cq, FORCE_FAIL, True)
    db.users.update_one({"_id": u["_id"]}, {"$set": {"fj_until": time.time() + 600}})
    pay_referrer(u)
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
        for o in db.orders.find({**base, "_id": {"$nin": ex}}).sort("t", 1).limit(5):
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


def show_task(u, chat, mid):
    o = pick_task(u)
    if not o:
        return view(chat, mid, TASK_NONE, [[B(BTN_MINE, "mine", "success")], [B(B_BACK, "earn")]])
    view(chat, mid, rtl(TASK.format(title=esc(o["title"]), reward=fmt(reward_of(o)))),
         [[U(BTN_GO["join"], link_of(o), "primary")],
          [B(BTN_JOINED, f"jc:{o['_id']}", "success"), B(BTN_NEXT, f"jn:{o['_id']}")],
          [B(B_BACK, "earn")]])


def task_next(u, chat, mid, skip_id=None):
    o = oid(skip_id) if skip_id else None
    if o:
        sk = (u.get("skip") or [])[-29:] + [o]
        db.users.update_one({"_id": u["_id"]}, {"$set": {"skip": sk}})
        u["skip"] = sk
    show_task(u, chat, mid)


def join_claim(cq, u, chat, mid, cid):
    o = db.orders.find_one({"_id": oid(cid)})
    code, ctx = core_claim(u, o)
    if code != "ok":
        ans(cq, CLAIM_ERR.get(code, A_UNAVAIL), True)
        if code in ("full", "dup", "own", "pending"):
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
    w = min(maxw, 1 + int(u.get("refs", 0)))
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
                                       tasks=u.get("tasks", 0), active=active, strikes=strikes)),
         [[B(BTN_TRANSFER, "tr"), B(BTN_SELL, "sell")], [B(BTN_HELP, "help")], [B(B_BACK, "home")]])


def ref_page(u, chat, mid):
    link = deep(f"ref_{u['_id']}")
    view(chat, mid, rtl(REF.format(bonus=fmt(S("ref_bonus")), comm=fmt(S("commission")), refs=u.get("refs", 0),
                                   income=fmt(u.get("ref_income", 0)), link=link)),
         [[U(BTN_SHARE, f"https://t.me/share/url?url={quote(link)}&text={quote(SHARE_TEXT)}", "primary")],
          [B(B_BACK, "home")]])


def help_page(chat, mid):
    view(chat, mid, rtl(HELP.format(rj=fmt(S("join_reward")), cost=fmt(S("order_cost")), hold=f"{HOLD_HOURS:g}",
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


# ======================= خرید سکه =======================
def buy_home(u, chat, mid):
    price = S("buy_price")
    if price <= 0 or not S("card") or not ADMINS:
        return view(chat, mid, BUY_OFF, back_kb())
    mn = S("min_buy")
    set_state(u["_id"], {"step": "buy_qty"})
    packs = [n for n in (50, 100, 250, 500) if n >= mn][:4] or [int(mn)]
    view(chat, mid, rtl(BUY_HOME.format(price=rial(price), min=fmt(mn))),
         [[B(f"{n} سکه · {rial(n * price)} ریال", f"bq:{n}", "primary")] for n in packs] + back_kb())


def buy_pick(u, chat, mid, n):
    mn = S("min_buy")
    if n < mn:
        return send(chat, BUY_E_MIN.format(min=fmt(mn)))
    amount = int(round(n * S("buy_price")))
    pid = db.pays.insert_one({"uid": u["_id"], "kind": "buy", "coins": n, "rial": amount,
                              "status": "wait", "t": time.time()}).inserted_id
    set_state(u["_id"], {"step": "rcpt", "pid": pid})
    view(chat, mid, rtl(BUY_PAY.format(coins=fmt(n), rial=rial(amount), card=esc(S("card")),
                                       name=esc(S("card_name")) or "—")), [[B(B_CANCEL, "home", "danger")]])


def got_receipt(u, chat, msg, st):
    p = db.pays.find_one_and_update({"_id": st.get("pid"), "uid": u["_id"], "status": "wait"},
                                    {"$set": {"status": "pending"}})
    set_state(u["_id"], None)
    if not p:
        return send(chat, menu_text(u), menu_kb())
    kb = [[B(BTN_APPROVE, f"pa:{p['_id']}", "success"), B(BTN_REJECT, f"pr:{p['_id']}", "danger")]]
    for a in ADMINS:
        tg("copyMessage", chat_id=a, from_chat_id=chat, message_id=msg["message_id"])
        send(a, ADM_BUY.format(uid=u["_id"], name=esc(u["name"]), coins=fmt(p["coins"]), rial=rial(p["rial"])), kb)
    send(chat, BUY_SENT, back_kb())


# ======================= فروش سکه =======================
def sell_home(u, chat, mid):
    price = S("sell_price")
    if price <= 0 or not ADMINS:
        return view(chat, mid, SELL_OFF, [[B(B_BACK, "acc")]])
    set_state(u["_id"], {"step": "sell_qty"})
    view(chat, mid, rtl(SELL_HOME.format(price=rial(price), min=fmt(S("min_sell")), mx=fmt(spendable(u)))),
         [[B(B_CANCEL, "acc", "danger")]])


def sell_got_qty(u, chat, n):
    mn, mx = S("min_sell"), spendable(u)
    n = round(n, 2)
    if not mn <= n <= mx + 1e-9:
        return send(chat, SELL_E_QTY.format(min=fmt(mn), mx=fmt(mx)))
    set_state(u["_id"], {"step": "sell_card", "qty": n})
    send(chat, rtl(SELL_CARD.format(rial=rial(n * S("sell_price")))), [[B(B_CANCEL, "acc", "danger")]])


def sell_got_card(u, chat, text, st):
    card_no = re.sub(r"\D", "", text.translate(FA_DIGITS))
    if len(card_no) != 16:
        return send(chat, SELL_E_CARD)
    st.update(step="sell_ok", card=card_no)
    set_state(u["_id"], st)
    send(chat, rtl(SELL_CONFIRM.format(qty=fmt(st["qty"]), rial=rial(st["qty"] * S("sell_price")), card=card_no)),
         [[B(BTN_OK, "sok", "success"), B(B_CANCEL, "acc", "danger")]])


def sell_confirm(cq, u, chat, mid):
    before = db.users.find_one_and_update({"_id": u["_id"], "state.step": "sell_ok"}, {"$set": {"state": None}})
    if not before:
        return ans(cq, E_EXPIRED, True)
    st = before["state"]
    if not spend(u, st["qty"]):                         # سکه از همین لحظه کنار گذاشته می‌شود
        return ans(cq, E_POOR_SHORT, True)
    ans(cq)
    amount = int(round(st["qty"] * S("sell_price")))
    pid = db.pays.insert_one({"uid": u["_id"], "kind": "sell", "coins": st["qty"], "rial": amount, "card": st["card"],
                              "status": "pending", "t": time.time()}).inserted_id
    kb = [[B(BTN_APPROVE, f"pa:{pid}", "success"), B(BTN_REJECT, f"pr:{pid}", "danger")]]
    for a in ADMINS:
        send(a, ADM_SELL.format(uid=u["_id"], name=esc(u["name"]), coins=fmt(st["qty"]), rial=rial(amount),
                                card=st["card"]), kb)
    view(chat, mid, SELL_SENT, back_kb())


# ======================= تأیید/رد مدیر (خرید و فروش) =======================
def admin_pay(cq, cmd, pid):
    new = "done" if cmd == "pa" else "rejected"
    p = db.pays.find_one_and_update({"_id": oid(pid), "status": "pending"},
                                    {"$set": {"status": new, "by": cq["from"]["id"], "t2": time.time()}})
    if not p:
        return ans(cq, ADM_SEEN, True)
    ans(cq)
    if p["kind"] == "buy":
        if new == "done":
            add_coins(p["uid"], p["coins"])
            send(p["uid"], BUY_DONE_USER.format(coins=fmt(p["coins"])))
        else:
            send(p["uid"], BUY_REJ_USER)
    elif new == "done":
        send(p["uid"], SELL_PAID_USER.format(rial=rial(p["rial"])))
    else:
        add_coins(p["uid"], p["coins"])
        send(p["uid"], SELL_REJ_USER.format(qty=fmt(p["coins"])))
    m = cq.get("message") or {}
    if m:
        view(m["chat"]["id"], m["message_id"], esc(m.get("text")) + "\n\n" + (ADM_DONE if new == "done" else ADM_REJECTED), [])
