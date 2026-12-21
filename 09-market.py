# -*- coding: utf-8 -*-
# 09-market.py — کیف پول تومانی (واریز/برداشت) و بازار سکه بین کاربران
PAGE = 8


def parse_toman(text):
    """مبلغ به تومان؛ «۱۰,۰۰۰ تومن» هم قبول است. None = نامعتبر."""
    t = (text or "").translate(FA_DIGITS).replace("تومان", "").replace("تومن", "")
    t = re.sub(r"[\s,٬،]", "", t)
    return int(t) if re.fullmatch(r"[0-9]{1,12}", t) else None


def toman_of(u):
    return int(u.get("toman", 0))


def add_toman(uid, n):
    db.users.update_one({"_id": uid}, {"$inc": {"toman": int(n)}})


def take_toman(uid, n):
    """برداشت اتمیک؛ موجودی هیچ‌وقت منفی نمی‌شود."""
    return bool(db.users.find_one_and_update({"_id": uid, "toman": {"$gte": n}}, {"$inc": {"toman": -int(n)}}))


def sale_net(price):
    """دریافتی فروشنده بعد از کارمزد بازار."""
    return int(price * (100 - S("market_fee")) / 100)


def money_on():
    return bool(ADMINS)


def cancel_kb(back):
    return [[B(B_CANCEL, back, "danger")]]


def admin_kb(pid):
    return [[B(BTN_APPROVE, f"pa:{pid}", "success"), B(BTN_REJECT, f"pr:{pid}", "danger")]]


# ======================= کیف پول =======================
def wallet(u, chat, mid):
    view(chat, mid, rtl(WALLET.format(toman=rial(toman_of(u)))),
         [[B(BTN_DEPOSIT, "dep", "success"), B(BTN_WITHDRAW, "wd", "primary")], [B(BTN_HIST, "hist", "primary")]] + back_kb())


def dep_home(u, chat, mid):
    if not money_on() or not S("card"):
        return view(chat, mid, DEP_OFF, [[B(B_BACK, "wal")]])
    set_state(u["_id"], {"step": "dep_amt"})
    view(chat, mid, rtl(DEP_AMT.format(mn=rial(S("min_deposit")))), cancel_kb("wal"))


def dep_got_amt(u, chat, text):
    n = parse_toman(text)
    if n is None or n < S("min_deposit"):
        return send(chat, DEP_E_AMT.format(mn=rial(S("min_deposit"))), cancel_kb("wal"))
    pid = db.pays.insert_one({"uid": u["_id"], "kind": "dep", "toman": n, "status": "wait",
                              "t": time.time()}).inserted_id
    set_state(u["_id"], {"step": "rcpt", "pid": pid})
    send(chat, rtl(DEP_PAY.format(toman=rial(n), card=esc(S("card")), name=esc(S("card_name")) or "—")),
         cancel_kb("wal"))


def got_receipt(u, chat, msg, st):
    if not (msg.get("photo") or msg.get("document")):
        return send(chat, DEP_E_RCPT, cancel_kb("wal"))
    p = db.pays.find_one_and_update({"_id": st.get("pid"), "uid": u["_id"], "status": "wait"},
                                    {"$set": {"status": "pending"}})
    set_state(u["_id"], None)
    if not p:
        return send(chat, menu_text(u), menu_kb())
    for a in ADMINS:
        tg("copyMessage", chat_id=a, from_chat_id=chat, message_id=msg["message_id"])
        send(a, ADM_DEP.format(uid=u["_id"], name=esc(u["name"]), toman=rial(p["toman"])), admin_kb(p["_id"]))
    send(chat, DEP_SENT, back_kb())


def wd_home(u, chat, mid):
    mn = S("min_withdraw")
    if not money_on():
        return view(chat, mid, WD_OFF, [[B(B_BACK, "wal")]])
    if toman_of(u) < mn:
        return view(chat, mid, rtl(WD_E_POOR.format(mn=rial(mn), toman=rial(toman_of(u)))), [[B(B_BACK, "wal")]])
    set_state(u["_id"], {"step": "wd_amt"})
    view(chat, mid, rtl(WD_AMT.format(toman=rial(toman_of(u)), mn=rial(mn))),
         cancel_kb("wal"))


def wd_got_amt(u, chat, text):
    n, mn = parse_toman(text), S("min_withdraw")
    if n is None or not mn <= n <= toman_of(u):
        return send(chat, WD_E_AMT.format(mn=rial(mn), mx=rial(toman_of(u))), cancel_kb("wal"))
    set_state(u["_id"], {"step": "wd_card", "amt": n})
    send(chat, WD_CARD, cancel_kb("wal"))


def wd_got_card(u, chat, text, st):
    card_no = re.sub(r"\D", "", text.translate(FA_DIGITS))
    if len(card_no) != 16:
        return send(chat, E_CARD, cancel_kb("wal"))
    fee = 0                                             # کارمزد برداشت نداریم
    st.update(step="wd_ok", card=card_no, fee=fee)
    set_state(u["_id"], st)
    send(chat, rtl(WD_CONFIRM.format(net=rial(st["amt"]), card=card_no)),
         [[B(BTN_OK, "wdok", "success"), B(B_CANCEL, "wal", "danger")]])


def wd_confirm(cq, u, chat, mid):
    before = db.users.find_one_and_update({"_id": u["_id"], "state.step": "wd_ok"}, {"$set": {"state": None}})
    if not before:
        return ans(cq, E_EXPIRED, True)
    st = before["state"]
    if not take_toman(u["_id"], st["amt"]):             # مبلغ از همین لحظه کنار گذاشته می‌شود
        return ans(cq, E_POOR_SHORT, True)
    ans(cq)
    net = st["amt"] - st["fee"]
    pid = db.pays.insert_one({"uid": u["_id"], "kind": "wd", "toman": st["amt"], "fee": st["fee"],
                              "card": st["card"], "status": "pending", "t": time.time()}).inserted_id
    for a in ADMINS:
        send(a, ADM_WD.format(uid=u["_id"], name=esc(u["name"]), net=rial(net), card=st["card"]), admin_kb(pid))
    view(chat, mid, WD_SENT, back_kb())


def admin_pay(cq, cmd, pid):
    new = "done" if cmd == "pa" else "rejected"
    p = db.pays.find_one_and_update({"_id": oid(pid), "status": "pending"},
                                    {"$set": {"status": new, "by": cq["from"]["id"], "t2": time.time()}})
    if not p:
        return ans(cq, ADM_SEEN, True)
    ans(cq)
    ok, uid, kind = new == "done", p["uid"], p["kind"]
    if kind == "dep":
        if ok:
            add_toman(uid, p["toman"])
        send(uid, DEP_DONE.format(toman=rial(p["toman"])) if ok else DEP_REJ)
    elif kind == "wd":
        if not ok:
            add_toman(uid, p["toman"])
        send(uid, WD_DONE.format(net=rial(p["toman"] - p["fee"])) if ok else WD_REJ.format(amt=rial(p["toman"])))
    elif kind == "buy":                                 # درخواست‌های باقی‌مانده از سیستم قبلی
        if ok:
            add_coins(uid, p["coins"])
        send(uid, OLD_BUY_DONE.format(coins=fmt(p["coins"])) if ok else DEP_REJ)
    elif kind == "sell":
        if not ok:
            add_coins(uid, p["coins"])
        send(uid, OLD_SELL_DONE if ok else OLD_SELL_REJ.format(qty=fmt(p["coins"])))
    m = cq.get("message") or {}
    if m:
        view(m["chat"]["id"], m["message_id"], esc(m.get("text")) + "\n\n" + (ADM_DONE if ok else ADM_REJECTED), [[B(AP_B_PAYS, "ap:pay")]])


# ======================= بازار: فروش =======================
def sell_home(u, chat, mid):
    mn = S("min_sell")
    if spendable(u) < mn:
        return view(chat, mid, rtl(SELL_E_POOR.format(mn=fmt(mn), mx=fmt(spendable(u)))),
                    [[B(BTN_MY_ADS, "mine_ads")]] + back_kb())
    set_state(u["_id"], {"step": "sell_qty"})
    view(chat, mid, rtl(SELL_HOME.format(mn=fmt(mn), mx=fmt(spendable(u)))),
         [[B(BTN_MY_ADS, "mine_ads")]] + cancel_kb("home"))


def sell_got_qty(u, chat, n):
    mn, mx = S("min_sell"), spendable(u)
    if n != int(n) or not mn <= n <= mx + 1e-9:
        return send(chat, SELL_E_QTY.format(mn=fmt(mn), mx=fmt(mx)), cancel_kb("home"))
    set_state(u["_id"], {"step": "sell_price", "qty": int(n)})
    send(chat, rtl(SELL_PRICE.format(qty=int(n))), cancel_kb("home"))


def sell_got_price(u, chat, text, st):
    price = parse_toman(text)
    if not price:
        return send(chat, SELL_E_PRICE, cancel_kb("home"))
    st.update(step="sell_ok", price=price)
    set_state(u["_id"], st)
    send(chat, rtl(SELL_CONFIRM.format(qty=st["qty"], price=rial(price), each=rial(price / st["qty"]),
                                      fee=fmt(S("market_fee")), net=rial(sale_net(price)))),
         [[B(BTN_OK, "sok", "success"), B(B_CANCEL, "home", "danger")]])


def sell_confirm(cq, u, chat, mid):
    before = db.users.find_one_and_update({"_id": u["_id"], "state.step": "sell_ok"}, {"$set": {"state": None}})
    if not before:
        return ans(cq, E_EXPIRED, True)
    st = before["state"]
    if db.market.count_documents({"seller": u["_id"], "status": "open"}) >= MAX_ACTIVE:
        return ans(cq, E_MAX_ADS.format(n=MAX_ACTIVE), True)
    if not spend(u, st["qty"]):                         # سکه تا فروش یا لغو نزد ربات می‌ماند
        return ans(cq, E_POOR_SHORT, True)
    db.market.insert_one({"seller": u["_id"], "qty": st["qty"], "price": st["price"],
                          "each": st["price"] / st["qty"], "status": "open", "t": time.time()})
    ans(cq)
    view(chat, mid, SELL_DONE, [[B(BTN_MY_ADS, "mine_ads"), B(B_BACK, "home")]])


def my_ads(u, chat, mid):
    ads = list(db.market.find({"seller": u["_id"], "status": "open"}).sort("t", -1))
    rows = [f"{i}. " + BTN_AD_ROW.format(qty=a["qty"], price=rial(a["price"])) for i, a in enumerate(ads, 1)]
    kb = [[B(BTN_DEL_AD.format(i=i), f"mx:{a['_id']}", "danger")] for i, a in enumerate(ads, 1)]
    view(chat, mid, rtl(MY_ADS + ("\n".join(rows) or NO_MY_ADS)), kb + back_kb())


def ad_cancel(cq, u, chat, mid, aid):
    a = db.market.find_one_and_update({"_id": oid(aid), "seller": u["_id"], "status": "open"},
                                      {"$set": {"status": "cancelled"}})
    if a:
        add_coins(u["_id"], a["qty"])
        ans(cq, AD_CANCELLED.format(qty=a["qty"]), True)
    else:
        ans(cq, AD_GONE, True)
    my_ads(u, chat, mid)


# ======================= بازار: خرید =======================
def market(u, chat, mid, page=0):
    q = {"status": "open", "seller": {"$ne": u["_id"]}}
    total = db.market.count_documents(q)
    if not total:                                       # آگهی دیگری نیست: آگهی‌های خود کاربر هم دیده می‌شوند
        q = {"status": "open"}
        total = db.market.count_documents(q)
    page = max(0, min(page, (total - 1) // PAGE))
    ads = db.market.find(q).sort([("t", -1)]).skip(page * PAGE).limit(PAGE)      # جدیدترین اول؛ مرتب‌سازی بر اساس قیمت نداریم
    kb = [[B(BTN_AD_ROW.format(qty=a["qty"], price=rial(a["price"])), f"ad:{a['_id']}", "primary")] for a in ads]
    nav = [B(BTN_PREV, f"mk:{page - 1}")] if page > 0 else []
    if (page + 1) * PAGE < total:
        nav.append(B(BTN_NEXT, f"mk:{page + 1}"))
    view(chat, mid, rtl(MARKET.format(toman=rial(toman_of(u))) + ("" if total else "\n\n" + MARKET_EMPTY)),
         kb + ([nav] if nav else []) + [[B(BTN_DEPOSIT, "dep", "success"), B(BTN_HIST, "hist", "primary")]] + back_kb())


def ad_page(u, chat, mid, aid):
    a = db.market.find_one({"_id": oid(aid), "status": "open"})
    if not a:
        return view(chat, mid, AD_GONE, [[B(B_BACK, "mk:0")]])
    view(chat, mid, rtl(AD.format(qty=a["qty"], price=rial(a["price"]), toman=rial(toman_of(u)))),
         [[B(BTN_BUY_NOW, f"mb:{a['_id']}", "success"), B(B_BACK, "mk:0")]])


def ad_buy(cq, u, chat, mid, aid):
    uid = u["_id"]
    if db.market.find_one({"_id": oid(aid), "seller": uid, "status": "open"}):
        return ans(cq, AD_OWN, True)
    # اول آگهی قفل می‌شود تا دو نفر نتوانند همزمان بخرند
    a = db.market.find_one_and_update({"_id": oid(aid), "status": "open", "seller": {"$ne": uid}},
                                      {"$set": {"status": "sold", "buyer": uid, "t2": time.time()}})
    if not a:
        return ans(cq, AD_GONE, True)
    if not take_toman(uid, a["price"]):
        db.market.update_one({"_id": a["_id"]}, {"$set": {"status": "open"}, "$unset": {"buyer": "", "t2": ""}})
        return ans(cq, NO_TOMAN, True)
    add_coins(uid, a["qty"])
    net = sale_net(a["price"])                          # کارمزد فروش از فروشنده کم می‌شود؛ خریدار قیمت کامل می‌دهد
    db.market.update_one({"_id": a["_id"]}, {"$set": {"net": net}})
    add_toman(a["seller"], net)
    ans(cq)
    send(a["seller"], AD_SOLD.format(qty=a["qty"], net=rial(net), fee=fmt(S("market_fee"))))
    view(chat, mid, AD_BOUGHT.format(qty=a["qty"], price=rial(a["price"])), [[B(BTN_MARKET, "mk:0")]] + back_kb())


# ======================= تاریخچه خرید و فروش =======================
def jdate(ts):
    """تاریخ شمسی به وقت ایران: 1405/09/28 14:30"""
    g = time.gmtime(ts + 12600)
    gy, gm, gd = g.tm_year, g.tm_mon, g.tm_mday
    gy2 = gy + 1 if gm > 2 else gy
    days = (355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 + gd
            + (0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)[gm - 1])
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    jm, jd = (1 + days // 31, 1 + days % 31) if days < 186 else (7 + (days - 186) // 30, 1 + (days - 186) % 30)
    return f"{jy}/{jm:02d}/{jd:02d} {g.tm_hour:02d}:{g.tm_min:02d}"


def hist_page(u, chat, mid):
    uid = u["_id"]
    rows = []
    for a in db.market.find({"status": "sold", "$or": [{"seller": uid}, {"buyer": uid}]}).sort("t2", -1).limit(20):
        tpl = HIST_SELL if a["seller"] == uid else HIST_BUY
        rows.append(tpl.format(qty=a["qty"], price=rial(a.get("net", a["price"]) if a["seller"] == uid else a["price"]), date=jdate(a.get("t2") or a["t"])))
    view(chat, mid, rtl(HIST + ("\n".join(rows) or HIST_EMPTY)), [[B(BTN_MARKET, "mk:0", "success")]] + back_kb())
