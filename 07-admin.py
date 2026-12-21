# -*- coding: utf-8 -*-
# 07-admin.py — پنل مدیریت (دکمه‌ای: /admin) + دستورهای مدیر
import datetime

NUM_KEYS = {
    "join_reward": "پاداش عضویت", "leave_penalty": "جریمه‌ی خروج زودتر از مهلت", "late_penalty": "جریمه‌ی خروج بعد از مهلت",
    "early_count": "تعداد کاربران اول با هدیه‌ی بیشتر", "early_bonus": "هدیه‌ی استارت کاربران اول", "owner_refund": "بازگشت به صاحب سفارش بعد از خروج",
    "order_cost": "هزینه‌ی هر عضو در سفارش", "start_bonus": "هدیه‌ی استارت", "ref_bonus": "سکه‌ی دعوت (برای هر دو نفر)",
    "commission": "پورسانت دعوت‌کننده", "ref_toman": "تومان دعوت (برای هر دو نفر)", "ref_tasks": "تعداد تسک لازم برای پاداش دعوت", "worker_rate": "تولید روزانه‌ی هر کارگر", "mine_cap": "گنجایش معدن",
    "max_workers": "سقف کارگران", "transfer_fee": "کارمزد انتقال (درصد)", "min_transfer": "حداقل انتقال",
    "hold_days": "روزهای ماندن اجباری", "min_sell": "حداقل سکه برای فروش",
    "min_deposit": "حداقل واریز (تومان)", "min_withdraw": "حداقل برداشت (تومان)",
    "market_fee": "کارمزد فروش بازار (درصد)",
}
TXT_KEYS = {"card": "شماره کارت واریز", "card_name": "نام صاحب کارت"}
SET_GROUPS = [                                          # بخش‌های صفحه‌ی تنظیمات پنل (نام بخش‌ها: AP_GROUPS)
    ["join_reward", "start_bonus", "early_count", "early_bonus", "ref_bonus", "ref_toman", "ref_tasks", "commission"],
    ["leave_penalty", "late_penalty", "owner_refund", "hold_days"],
    ["order_cost", "transfer_fee", "min_transfer", "market_fee", "min_sell", "min_deposit", "min_withdraw", "card", "card_name"],
    ["worker_rate", "mine_cap", "max_workers"],
]
ADMIN_HELP = ("<b>مدیریت</b>\n/admin — پنل مدیریت\n/settings — مقدارهای فعلی\n/set کلید مقدار — تغییر تنظیم\n"
              "/forces — کانال‌های عضویت اجباری\n/addforce @کانال [لینک دعوت] — افزودن (ربات باید ادمین باشد)\n"
              "/delforce @کانال — حذف\n/stats آمار\n/give ID تعداد (منفی = کسر)\n/ban ID\n/unban ID\n"
              "/send — ریپلای روی یک پیام = ارسال همگانی")
ONLINE_SEC = 300                                        # آنلاین = فعالیت در ۵ دقیقه‌ی اخیر (فیلد seen کاربر؛ get_user آن را می‌نویسد)
PAGE = 8


# ======================= ابزارهای نمایش =======================
def _jalali(gy, gm, gd):
    g = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = 355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 + gd + g[gm - 1]
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        return jy, 1 + days // 31, 1 + days % 31
    return jy, 7 + (days - 186) // 30, 1 + (days - 186) % 30


def when(t):
    """تاریخ شمسی به وقت تهران"""
    if not t:
        return "—"
    d = datetime.datetime.fromtimestamp(t, datetime.timezone.utc) + datetime.timedelta(hours=3, minutes=30)
    jy, jm, jd = _jalali(d.year, d.month, d.day)
    return f"{jy}/{jm:02d}/{jd:02d} {d:%H:%M}"


def ago(t):
    if not t:
        return "—"
    s = max(0, int(time.time() - t))
    if s < 60:
        return "همین الان"
    if s < 3600:
        return f"{s // 60} دقیقه پیش"
    if s < 86400:
        return f"{s // 3600} ساعت پیش"
    return f"{s // 86400} روز پیش"


def _cnt(q):
    return db.users.count_documents(q)


def member_stats():
    now = time.time()
    return {"total": _cnt({}), "online": _cnt({"seen": {"$gt": now - ONLINE_SEC}}),
            "d1": _cnt({"seen": {"$gt": now - 86400}}), "d7": _cnt({"seen": {"$gt": now - 7 * 86400}}),
            "new1": _cnt({"joined": {"$gt": now - 86400}}), "new7": _cnt({"joined": {"$gt": now - 7 * 86400}}),
            "banned": _cnt({"strikes": {"$gte": STRIKE_LIMIT}})}


def user_btn(d):
    if d.get("strikes", 0) >= STRIKE_LIMIT:
        dot = "🚫"
    else:
        dot = "🟢" if d.get("seen", 0) > time.time() - ONLINE_SEC else "⚪"
    return B(f"{dot} {(d.get('name') or '—')[:16]} · {fmt(d.get('coins', 0))}", f"ap:u:{d['_id']}")


def sum_pays(kind, status, since=0):
    return sum(p.get("toman", 0) for p in db.pays.find({"kind": kind, "status": status, "t2": {"$gt": since}} if since else
                                                         {"kind": kind, "status": status}))


# ======================= صفحه‌ها =======================
def ap_home(chat, mid):
    set_state(chat, None)
    pays, tks = db.pays.count_documents({"status": "pending"}), db.tickets.count_documents({"status": "open"})
    text = AP_HOME.format(**member_stats(), orders=db.orders.count_documents({"status": "active"}), pays=pays, tickets=tks)
    kb = [[B(AP_B_MEMBERS, "ap:m", "primary"), B(AP_B_STATS, "ap:st")],
          [B(f"{AP_B_PAYS} ({pays})" if pays else AP_B_PAYS, "ap:pay", "success" if pays else None),
           B(f"{AP_B_TICKETS} ({tks})" if tks else AP_B_TICKETS, "ap:tks", "success" if tks else None)],
          [B(AP_B_BC, "ap:bcs"), B(AP_B_SET, "ap:set")],
          [B(AP_B_FORCE, "ap:fc"), B(AP_B_CMDS, "ap:cmd")],
          [B(AP_B_TEXTS, "ap:tx", "primary"), B(AP_B_REFRESH, "ap:home")]]
    view(chat, mid, text, kb)


def ap_members(chat, mid):
    kb = [[B(AP_B_ON, "ap:l:on:0", "success"), B(AP_B_NEW, "ap:l:new:0")],
          [B(AP_B_RICH, "ap:l:rich:0"), B(AP_B_TOP, "ap:l:top:0")],
          [B(AP_B_BAN, "ap:l:ban:0", "danger"), B(AP_B_FIND, "ap:s", "primary")],
          [B(AP_B_REFRESH, "ap:m"), B(B_BACK, "ap:home")]]
    view(chat, mid, AP_MEM.format(**member_stats()), kb)


LISTS = {"on": (lambda: {"seen": {"$gt": time.time() - ONLINE_SEC}}, [("seen", -1)]),
         "new": (lambda: {}, [("joined", -1)]),
         "rich": (lambda: {}, [("coins", -1)]),
         "top": (lambda: {}, [("tasks", -1)]),
         "ban": (lambda: {"strikes": {"$gte": STRIKE_LIMIT}}, [("joined", -1)])}


def ap_list(chat, mid, kind, page):
    if kind not in LISTS:
        return ap_members(chat, mid)
    q, srt = LISTS[kind][0](), LISTS[kind][1]
    n = _cnt(q)
    pages = max(1, -(-n // PAGE))
    page = min(max(page, 0), pages - 1)
    docs = list(db.users.find(q).sort(srt).skip(page * PAGE).limit(PAGE))
    kb = [[user_btn(d)] for d in docs]
    nav = ([B(BTN_PREV, f"ap:l:{kind}:{page - 1}")] if page > 0 else []) + \
          ([B(AP_B_NEXT, f"ap:l:{kind}:{page + 1}")] if page < pages - 1 else [])
    if nav:
        kb.append(nav)
    kb.append([B(AP_B_REFRESH, f"ap:l:{kind}:{page}"), B(B_BACK, "ap:m")])
    view(chat, mid, AP_LIST_HEAD.format(title=AP_LIST[kind], n=n, p=page + 1, pages=pages) + ("" if docs else "\n" + AP_EMPTY), kb)


def ap_find(chat, text):
    t = text.translate(FA_DIGITS).strip()
    set_state(chat, None)
    if t.isdigit():
        docs = list(db.users.find({"_id": int(t)}))
    elif t.startswith("@"):
        docs = list(db.users.find({"uname": {"$regex": "^" + re.escape(t[1:]) + "$", "$options": "i"}}).limit(PAGE))
    else:
        docs = list(db.users.find({"name": {"$regex": re.escape(t), "$options": "i"}}).limit(PAGE))
    if len(docs) == 1:
        return ap_user(chat, None, docs[0]["_id"])
    send(chat, AP_FIND_HEAD.format(n=len(docs)) + ("" if docs else "\n" + AP_EMPTY), [[user_btn(d)] for d in docs] + [[B(B_BACK, "ap:m")]])


def ap_user(chat, mid, uid, note=""):
    d = db.users.find_one({"_id": uid})
    if not d:
        return view(chat, mid, AP_EMPTY, [[B(B_BACK, "ap:m")]])
    banned = d.get("strikes", 0) >= STRIKE_LIMIT
    text = AP_USER.format(name=esc(d.get("name")), id=uid, uname=("@" + esc(d["uname"])) if d.get("uname") else "—",
                          status=AP_BANNED if banned else AP_OK, joined=when(d.get("joined")),
                          seen="آنلاین" if d.get("seen", 0) > time.time() - ONLINE_SEC else ago(d.get("seen")),
                          coins=fmt(d.get("coins", 0)), hold=fmt(d.get("hold", 0)), toman=rial(d.get("toman", 0)),
                          tasks=d.get("tasks", 0), refs=d.get("refs", 0), strikes=d.get("strikes", 0), limit=STRIKE_LIMIT,
                          orders=db.orders.count_documents({"owner": uid, "status": "active"}), ref=d.get("ref") or "—")
    kb = [[B(AP_B_COIN, f"ap:c:{uid}", "primary"), B(AP_B_TOMAN, f"ap:tm:{uid}", "primary")],
          [B(AP_B_DM, f"ap:d:{uid}"), B(AP_B_UNBAN if banned else AP_B_BAN1, f"ap:b:{uid}", "success" if banned else "danger")],
          [B(AP_B_DEL, f"ap:xd:{uid}", "danger")],
          [B(AP_B_REFRESH, f"ap:u:{uid}"), B(B_BACK, "ap:m")]]
    view(chat, mid, text + (f"\n\n{note}" if note else ""), kb)


def ap_del_ask(chat, mid, uid):
    d = db.users.find_one({"_id": uid})
    if not d:
        return view(chat, mid, AP_EMPTY, [[B(B_BACK, "ap:m")]])
    if uid in ADMINS:
        return ap_user(chat, mid, uid, AP_DEL_ADMIN)
    view(chat, mid, AP_DEL_ASK.format(name=esc(d.get("name")), id=uid, coins=fmt(d.get("coins", 0)), toman=rial(d.get("toman", 0))),
         [[B(AP_B_DEL_YES, f"ap:xy:{uid}", "danger")], [B(B_CANCEL, f"ap:u:{uid}")]])


def ap_del_do(chat, mid, uid):
    """حذف کاربر و داده‌هایش. اگر مورد باز مالی/سفارشی دارد، حذف نمی‌شود."""
    if uid in ADMINS:
        return ap_user(chat, mid, uid, AP_DEL_ADMIN)
    open_ = {"سفارش فعال": db.orders.count_documents({"owner": uid, "status": "active"}),
             "آگهی باز بازار": db.market.count_documents({"seller": uid, "status": {"$ne": "sold"}}),
             "درخواست مالی در انتظار": db.pays.count_documents({"uid": uid, "status": {"$in": ["pending", "wait"]}})}
    items = "، ".join(f"{v} {k}" for k, v in open_.items() if v)
    if items:
        return ap_user(chat, mid, uid, AP_DEL_BLOCK.format(items=items))
    db.users.delete_one({"_id": uid})
    for col, q in ((db.done, {"uid": uid}), (db.orders, {"owner": uid}), (db.tickets, {"uid": uid}),
                   (db.pays, {"uid": uid}), (db.chats, {"by": uid})):
        col.delete_many(q)
    view(chat, mid, AP_DEL_DONE.format(id=uid), [[B(B_BACK, "ap:m")]])


def ap_stats(chat, mid):
    now = time.time()
    agg = next(iter(db.users.aggregate([{"$group": {"_id": None, "c": {"$sum": "$coins"}, "h": {"$sum": "$hold"},
                                                    "t": {"$sum": "$toman"}}}])), {})
    text = AP_STATS.format(**member_stats(), coins=fmt(agg.get("c", 0)), hold=fmt(agg.get("h", 0)),
                           orders=db.orders.count_documents({"status": "active"}), ads=db.market.count_documents({"status": "open"}),
                           joins=db.done.count_documents({"t": {"$gt": now - 86400}, "pre": {"$ne": True}}),
                           toman=rial(agg.get("t", 0)), wd=rial(sum_pays("wd", "pending")), dep=rial(sum_pays("dep", "done")),
                           wddone=rial(sum_pays("wd", "done")), pays=db.pays.count_documents({"status": "pending"}),
                           tickets=db.tickets.count_documents({"status": "open"}))
    view(chat, mid, text, [[B(AP_B_REFRESH, "ap:st"), B(B_BACK, "ap:home")]])


def _pay_amt(p):
    return f"{rial(p['toman'])} تومان" if p.get("toman") else f"{fmt(p.get('coins', 0))} سکه"


def ap_pays(chat, mid):
    docs = list(db.pays.find({"status": "pending"}).sort("t", 1).limit(10))
    kb = [[B(f"{AP_PAY_KIND.get(p['kind'], p['kind'])} · {_pay_amt(p)} · {ago(p['t'])}", f"ap:pp:{p['_id']}")] for p in docs]
    kb.append([B(AP_B_REFRESH, "ap:pay"), B(B_BACK, "ap:home")])
    n = db.pays.count_documents({"status": "pending"})
    view(chat, mid, AP_PAYS.format(n=n) + ("" if docs else "\n" + AP_EMPTY), kb)


def ap_pay(chat, mid, pid):
    p = db.pays.find_one({"_id": oid(pid)})
    if not p or p["status"] != "pending":
        return view(chat, mid, ADM_SEEN, [[B(B_BACK, "ap:pay")]])
    u = db.users.find_one({"_id": p["uid"]}) or {}
    card = f"\nکارت: <code>{p['card']}</code>" if p.get("card") else ""
    text = AP_PAY.format(kind=AP_PAY_KIND.get(p["kind"], p["kind"]), uid=p["uid"], name=esc(u.get("name")),
                         amt=_pay_amt(p), card=card, t=ago(p["t"]))
    view(chat, mid, text, admin_kb(p["_id"]) + [[B(AP_B_USER, f"ap:u:{p['uid']}"), B(B_BACK, "ap:pay")]])


def ap_tickets(chat, mid):
    docs = list(db.tickets.find({"status": "open"}).sort("t", -1).limit(10))
    kb = [[B(f"#{t['no']} · {(t.get('name') or '—')[:14]} · {ago(t['msgs'][-1]['t'])}", f"ap:tk:{t['_id']}")] for t in docs]
    kb.append([B(AP_B_REFRESH, "ap:tks"), B(B_BACK, "ap:home")])
    n = db.tickets.count_documents({"status": "open"})
    view(chat, mid, AP_TKS.format(n=n) + ("" if docs else "\n" + AP_EMPTY), kb)


def ap_ticket(chat, mid, tid):
    t = db.tickets.find_one({"_id": oid(tid)})
    if not t:
        return view(chat, mid, TK_GONE, [[B(B_BACK, "ap:tks")]])
    msgs = "\n\n".join(f"<b>{AP_WHO.get(m['who'], '')}:</b> {esc(m['text'])}" for m in t["msgs"][-6:])
    kb = (tk_buttons(t["_id"]) if t["status"] == "open" else []) + [[B(AP_B_USER, f"ap:u:{t['uid']}"), B(B_BACK, "ap:tks")]]
    view(chat, mid, AP_TK.format(no=t["no"], name=esc(t.get("name")), uid=t["uid"], msgs=msgs), kb)


def _label(k):
    return NUM_KEYS.get(k) or TXT_KEYS.get(k)


def _val(k):
    return fmt(S(k)) if k in NUM_KEYS else (esc(S(k)) or "—")


def ap_settings(chat, mid):
    kb = [[B(AP_GROUPS[i], f"ap:sg:{i}") for i in (0, 1)], [B(AP_GROUPS[i], f"ap:sg:{i}") for i in (2, 3)], [B(B_BACK, "ap:home")]]
    view(chat, mid, AP_SET, kb)


def ap_group(chat, mid, gi, note=""):
    kb = [[B(f"{_label(k)} · {_val(k)}", f"ap:sk:{gi}:{k}")] for k in SET_GROUPS[gi]] + [[B(B_BACK, "ap:set")]]
    view(chat, mid, AP_GROUP_HEAD.format(title=AP_GROUPS[gi]) + (f"\n\n{note}" if note else ""), kb)


def ap_force(chat, mid):
    lst = S("force")
    kb = [[B(f"🗑 {c.get('title') or c['chat_id']}"[:40], f"ap:fd:{c['chat_id']}")] for c in lst]
    kb += [[B(AP_B_ADD, "ap:fa", "success")], [B(B_BACK, "ap:home")]]
    view(chat, mid, AP_FORCE.format(n=len(lst)), kb)


def ap_ask(chat, mid, state, text, back):
    set_state(chat, state)
    view(chat, mid, text, [[B(B_CANCEL, back, "danger")]])


# ======================= دکمه‌ها و ورودی متن =======================
def panel_cb(cq, u, arg):
    msg = cq.get("message") or {}
    if msg.get("chat", {}).get("type") != "private":
        return ans(cq)
    chat, mid, sub, _, rest = msg["chat"]["id"], msg["message_id"], *arg.partition(":")
    if sub == "bc":                                    # تأیید ارسال همگانی: state باید بماند
        st = u.get("state") or {}
        if st.get("step") != "ad_bcok":
            return ans(cq, E_EXPIRED, True)
        ans(cq)
        set_state(chat, None)
        q = {"seen": {"$gt": time.time() - 86400}} if rest == "day" else {}
        threading.Thread(target=broadcast, args=(chat, chat, st["mid"], q), daemon=True).start()
        return view(chat, mid, AP_BC_START, [[B(AP_B_HOME, "ap:home")]])
    ans(cq)
    set_state(chat, None)
    uid = int(rest) if rest.isdigit() or rest.lstrip("-").isdigit() else 0
    if sub == "home":
        ap_home(chat, mid)
    elif sub == "m":
        ap_members(chat, mid)
    elif sub == "l":
        kind, _, p = rest.partition(":")
        ap_list(chat, mid, kind, int(p) if p.isdigit() else 0)
    elif sub == "u":
        ap_user(chat, mid, uid)
    elif sub == "s":
        ap_ask(chat, mid, {"step": "ad_find"}, AP_FIND_ASK, "ap:m")
    elif sub in ("c", "tm", "d"):
        d = db.users.find_one({"_id": uid})
        if not d:
            return ap_user(chat, mid, uid)
        step, text, cur = {"c": ("ad_coin", AP_ASK_COIN, fmt(d.get("coins", 0))), "tm": ("ad_tm", AP_ASK_TOMAN, rial(d.get("toman", 0))),
                           "d": ("ad_dm", AP_ASK_DM, "")}[sub]
        ap_ask(chat, mid, {"step": step, "uid": uid}, text.format(name=esc(d.get("name")), cur=cur), f"ap:u:{uid}")
    elif sub == "b":
        d = db.users.find_one({"_id": uid})
        if d:
            was = d.get("strikes", 0) >= STRIKE_LIMIT
            db.users.update_one({"_id": uid}, {"$set": {"strikes": 0 if was else STRIKE_LIMIT}})
            ap_user(chat, mid, uid, AP_BAN_OFF if was else AP_BAN_ON)
        else:
            ap_user(chat, mid, uid)
    elif sub == "xd":
        ap_del_ask(chat, mid, uid)
    elif sub == "xy":
        ap_del_do(chat, mid, uid)
    elif sub == "st":
        ap_stats(chat, mid)
    elif sub == "pay":
        ap_pays(chat, mid)
    elif sub == "pp":
        ap_pay(chat, mid, rest)
    elif sub == "tks":
        ap_tickets(chat, mid)
    elif sub == "tk":
        ap_ticket(chat, mid, rest)
    elif sub == "bcs":
        ap_ask(chat, mid, {"step": "ad_bc"}, AP_BC_ASK, "ap:home")
    elif sub == "set":
        ap_settings(chat, mid)
    elif sub == "sg" and rest.isdigit() and int(rest) < len(SET_GROUPS):
        ap_group(chat, mid, int(rest))
    elif sub == "sk":
        gi, _, key = rest.partition(":")
        if gi.isdigit() and int(gi) < len(SET_GROUPS) and key in SET_GROUPS[int(gi)]:
            ap_ask(chat, mid, {"step": "ad_set", "key": key, "gi": int(gi)},
                   AP_SET_ASK.format(label=_label(key), val=_val(key)), f"ap:sg:{gi}")
    elif sub == "fc":
        ap_force(chat, mid)
    elif sub == "fd":
        set_conf("force", [c for c in S("force") if c["chat_id"] != uid])
        ap_force(chat, mid)
    elif sub == "fa":
        ap_ask(chat, mid, {"step": "ad_force"}, AP_FORCE_ASK, "ap:fc")
    elif sub.startswith("tx"):
        tx_cb(chat, mid, sub, rest)
    elif sub == "cmd":
        view(chat, mid, ADMIN_HELP, [[B(B_BACK, "ap:home")]])


def panel_input(chat, msg, st):
    step, text = st["step"], (msg.get("text") or "").strip()
    if step == "ad_find":
        return ap_find(chat, text) if text else None
    if step in ("ad_coin", "ad_tm"):
        uid, t = st["uid"], text.translate(FA_DIGITS).replace("٫", ".")
        if not re.fullmatch(r"[+-]?\d+(?:\.\d+)?", t):
            return send(chat, AP_E_NUM, [[B(B_CANCEL, f"ap:u:{uid}", "danger")]])
        n = float(t)
        if step == "ad_coin":
            add_coins(uid, n)
            note = AP_DONE_COIN
        else:
            if n < 0 and not take_toman(uid, -int(n)):
                return send(chat, AP_E_TOMAN, [[B(B_CANCEL, f"ap:u:{uid}", "danger")]])
            if n >= 0:
                add_toman(uid, n)
            note = AP_DONE_TOMAN
        set_state(chat, None)
        return ap_user(chat, None, uid, note)
    if step == "ad_dm":
        r = tg("copyMessage", chat_id=st["uid"], from_chat_id=chat, message_id=msg["message_id"])
        set_state(chat, None)
        return ap_user(chat, None, st["uid"], AP_DM_OK if r.get("ok") else AP_DM_FAIL)
    if step in ("ad_bc", "ad_bcok"):
        set_state(chat, {"step": "ad_bcok", "mid": msg["message_id"]})
        n, d = _cnt({}), _cnt({"seen": {"$gt": time.time() - 86400}})
        return send(chat, AP_BC_CONFIRM, [[B(AP_B_BC_ALL.format(n=n), "ap:bc:all", "success")],
                                          [B(AP_B_BC_DAY.format(n=d), "ap:bc:day")],
                                          [B(B_CANCEL, "ap:home", "danger")]])
    if step == "ad_set":
        if not text or not apply_setting(st["key"], text):
            return send(chat, AP_E_VAL, [[B(B_CANCEL, f"ap:sg:{st['gi']}", "danger")]])
        set_state(chat, None)
        return ap_group(chat, None, st["gi"], AP_DONE_SET)
    if step == "ad_force":
        set_state(chat, None)
        if text and add_force(chat, text.split()):
            ap_force(chat, None)
        return None
    if step in ("ad_tx", "ad_txs"):
        return tx_input(chat, msg, st)
    set_state(chat, None)


# ======================= دستورها =======================
def apply_setting(key, val):
    if key in NUM_KEYS:
        n = parse_num(val)
        if n is None:
            return False
        set_conf(key, int(n) if n == int(n) else n)
        return True
    if key in TXT_KEYS:
        set_conf(key, val)
        return True
    return False


def broadcast(admin, from_chat, mid, q=None):
    ids = [d["_id"] for d in db.users.find(q or {}, {"_id": 1})]
    ok = 0
    for i in ids:
        ok += bool(tg("copyMessage", chat_id=i, from_chat_id=from_chat, message_id=mid).get("ok"))
        time.sleep(0.05)
    send(admin, AP_BC_DONE.format(ok=ok, bad=len(ids) - ok))


def show_settings(chat):
    rows = [f"<code>{k}</code> = <b>{fmt(S(k))}</b> — {t}" for k, t in NUM_KEYS.items()]
    rows += [f"<code>{k}</code> = <b>{esc(S(k)) or '—'}</b> — {t}" for k, t in TXT_KEYS.items()]
    send(chat, "<b>تنظیمات</b>\n" + "\n".join(rows))


def force_chat(ref):
    cid = int(ref) if ref.lstrip("-").isdigit() else "@" + ref.lstrip("@")
    r = tg("getChat", chat_id=cid)
    return r["result"] if r.get("ok") else None


def add_force(chat, args):
    ch = force_chat(args[0])
    if not ch:
        return send(chat, E_NOT_FOUND) and False
    if not bot_admin(ch["id"]):
        return send(chat, E_NOT_ADMIN) and False
    link = args[1] if len(args) > 1 else (f"https://t.me/{ch['username']}" if ch.get("username") else "")
    if not link:
        link = tg("exportChatInviteLink", chat_id=ch["id"]).get("result") or ""
    if not link:
        return send(chat, E_NO_INVITE) and False
    lst = [c for c in S("force") if c["chat_id"] != ch["id"]]
    lst.append({"chat_id": ch["id"], "title": (ch.get("title") or "")[:40], "link": link})
    set_conf("force", lst)
    send(chat, "انجام شد")
    return True


def admin_command(chat, text, msg):
    parts = text.split()
    cmd, args = parts[0], parts[1:]
    if cmd in ("/admin", "/panel"):
        ap_home(chat, None)
    elif cmd == "/settings":
        show_settings(chat)
    elif cmd == "/set" and len(parts) >= 3:
        if not apply_setting(parts[1], text.split(None, 2)[2].strip()):
            return send(chat, "کلید یا مقدار نامعتبر است. /settings") or True
        send(chat, "انجام شد")
    elif cmd == "/forces":
        lst = S("force")
        send(chat, "\n".join(f"{c['chat_id']} · {esc(c['title'])}" for c in lst) or "لیست خالی است.")
    elif cmd == "/addforce" and args:
        add_force(chat, args)
    elif cmd == "/delforce" and args:
        ch = force_chat(args[0])
        cid = ch["id"] if ch else (int(args[0]) if args[0].lstrip("-").isdigit() else None)
        set_conf("force", [c for c in S("force") if c["chat_id"] != cid])
        send(chat, "انجام شد")
    elif cmd == "/stats":
        ap_stats(chat, None)
    elif cmd == "/give" and len(args) == 2 and args[0].isdigit() and re.fullmatch(r"-?\d+(?:\.\d+)?", args[1]):
        add_coins(int(args[0]), float(args[1]))
        send(chat, "انجام شد")
    elif cmd in ("/ban", "/unban") and args and args[0].isdigit():
        db.users.update_one({"_id": int(args[0])}, {"$set": {"strikes": STRIKE_LIMIT if cmd == "/ban" else 0}})
        send(chat, "انجام شد")
    elif cmd == "/check" and args and POST_RE.match(args[0]):
        m = POST_RE.match(args[0])
        t0 = time.time()
        e, p = reaction_sources({"uname": m[1], "mid": int(m[2]), "chat_id": 0})
        send(chat, f"embed: {e}\npreview: {p}\nزمان: {time.time() - t0:.1f}s")
    elif cmd == "/pending":
        rows = [f"{d['uid']} · {int(d['vcheck'] - time.time())}s" for d in db.done.find({"vcheck": {"$exists": True}}).limit(10)]
        age = int(time.time() - _tick["at"]) if _tick["at"] else None
        send(chat, f"آخرین بررسی: {age}s پیش\nخطا: {_tick['err'] or '—'}\nدر انتظار: {len(rows)}\n" + "\n".join(rows))
    elif cmd == "/send" and msg.get("reply_to_message"):
        threading.Thread(target=broadcast, args=(chat, chat, msg["reply_to_message"]["message_id"]), daemon=True).start()
        send(chat, "در حال ارسال…")
    else:
        return False
    return True
