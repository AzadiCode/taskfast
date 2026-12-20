# -*- coding: utf-8 -*-
# 05-orders.py — ثبت سفارش (کانال/گروه ← تعداد ← تأیید)، سفارش‌ها، لغو
JOIN_RE = re.compile(r"^(?:https?://)?(?:(?:t\.me|telegram\.me)/|@)?([A-Za-z]\w{3,31})/?$", re.I | re.A)
POST_RE = re.compile(r"^(?:https?://)?(?:t\.me|telegram\.me)/([A-Za-z]\w{3,31})/(\d+)(?:\?\S*)?$", re.I | re.A)


def bot_admin(chat_id):
    """عضو ربات در کانال/گروه (None اگر ادمین نباشد)."""
    for attempt in range(3):                           # بعد از ادمین‌شدن، تلگرام گاهی چند ثانیه دیر به‌روز می‌شود
        r = tg("getChatMember", chat_id=chat_id, user_id=me().get("id"))
        m = r.get("result") if r.get("ok") else None
        if m and m.get("status") in ("administrator", "creator"):
            return m
        log.warning("bot_admin %s try=%s me=%s -> %s", chat_id, attempt, me().get("id"), r.get("description") or (m or {}).get("status"))
        if attempt < 2:
            time.sleep(1)
    return None


def order_home(u, chat, mid=None):
    """صفحه‌ی ثبت سفارش: موجودی، سقف سفارش، آموزش ادمین‌کردن ربات و لیست کانال/گروه‌های کاربر."""
    uid = u["_id"]
    if db.orders.count_documents({"owner": uid, "status": "active"}) >= MAX_ACTIVE:
        return view(chat, mid, E_MAX_ACTIVE.format(n=MAX_ACTIVE), [[B(B_ORDERS, "my")]] + back_kb())
    set_state(uid, {"step": "link", "type": "join"})
    bot = me().get("username", "")
    chats = list(db.chats.find({"by": uid, "admin": True}).sort("t", -1).limit(8))
    text = ORDER_HOME.format(coins=fmt(spendable(u)), mx=max_qty(u), cost=fmt(S("order_cost")))
    kb = [[U(BTN_ADD_CH, f"https://t.me/{bot}?startchannel=true&admin=invite_users", "success"),
           U(BTN_ADD_GR, f"https://t.me/{bot}?startgroup=true&admin=invite_users", "success")]]
    if chats:
        text += ORDER_PICK
        kb += [[B(f"{'📣' if c.get('type') == 'channel' else '💬'} {c['title'][:30]}", f"oc:{c['_id']}", "primary")] for c in chats]
    kb.append([B(B_ORDERS, "my")])                      # سفارش‌های من داخل همین صفحه است
    r = view(chat, mid, rtl(text), kb + back_kb())
    db.users.update_one({"_id": uid}, {"$set": {"order_msg": (r.get("result") or {}).get("message_id") or mid}})


def choose_chat(u, chat, mid, arg):
    """انتخاب از لیست کانال/گروه‌هایی که ربات در آن‌ها ادمین شده (عمومی یا خصوصی)."""
    try:
        cid = int(arg)
    except ValueError:
        return order_home(u, chat, mid)
    c = db.chats.find_one({"_id": cid})
    if not c or c.get("by") != u["_id"]:
        return view(chat, mid, E_EXPIRED, back_kb())
    m = bot_admin(cid)
    if not m:
        db.chats.update_one({"_id": cid}, {"$set": {"admin": False}})
        return view(chat, mid, E_NOT_ADMIN, [[B(B_BACK, "new")]])
    own = tg("getChatMember", chat_id=cid, user_id=u["_id"])
    if not own.get("ok") or own["result"].get("status") not in ("creator", "administrator"):
        return view(chat, mid, E_NOT_OWNER, [[B(B_BACK, "new")]])
    r = tg("getChat", chat_id=cid)
    ch = r.get("result") or {}
    uname = ch.get("username") or ""
    if uname:
        link = f"https://t.me/{uname}"
    else:                                               # خصوصی: لینک دعوت لازم است
        r2 = tg("createChatInviteLink", chat_id=cid, name="member-exchange") if m.get("can_invite_users") else {}
        if not r2.get("ok"):
            return view(chat, mid, E_NO_INVITE, [[B(B_BACK, "new")]])
        link = r2["result"]["invite_link"]
    st = {"step": "qty", "type": "join", "mode": "join", "chat_id": cid, "uname": uname,
          "title": (ch.get("title") or c.get("title") or "")[:50], "link": link}
    ask_qty(u, chat, st, mid)


def got_link(u, chat, text, st, msg=None):
    """آیدی کانال عمومی یا یک پست فورواردشده از کانال (برای خصوصی). لینک دعوت خصوصی قابل استفاده نیست."""
    cancel = [[B(B_CANCEL, "home", "danger")]]
    fo = (msg or {}).get("forward_origin") or {}
    if fo.get("type") == "channel":
        ref = fo["chat"]["id"]
    elif re.search(r"t\.me/(?:\+|joinchat)", text or "", re.I):
        return send(chat, E_PRIVATE_LINK, cancel)
    else:
        m = JOIN_RE.match(text)
        if not m:
            return send(chat, E_LINK_JOIN, cancel)
        ref = "@" + m[1]
    r = tg("getChat", chat_id=ref)
    if not r.get("ok") or r["result"].get("type") not in ("channel", "supergroup"):
        return send(chat, E_NOT_ADMIN if fo else E_NOT_FOUND, cancel)
    ch = r["result"]
    if not bot_admin(ch["id"]):
        return send(chat, E_NOT_ADMIN, cancel)
    own = tg("getChatMember", chat_id=ch["id"], user_id=u["_id"])
    if not own.get("ok") or own["result"].get("status") not in ("creator", "administrator"):
        return send(chat, E_NOT_OWNER, cancel)
    db.chats.update_one({"_id": ch["id"]}, {"$set": {"title": (ch.get("title") or "")[:50], "uname": ch.get("username") or "",
                                                     "admin": True, "type": "channel" if ch["type"] == "channel" else "group",
                                                     "by": u["_id"], "t": time.time()}}, upsert=True)   # ذخیره برای دفعه‌های بعد
    choose_chat(u, chat, None, str(ch["id"]))                      # لینک، چک ادمین و مرحله‌ی تعداد


def ask_qty(u, chat, st, mid=None):
    cost, mx = S("order_cost"), max_qty(u)
    if mx < 1:
        set_state(u["_id"], None)
        return view(chat, mid, E_POOR.format(coins=fmt(spendable(u)), cost=fmt(cost)),
                    [[B(B_EARN, "earn", "success")]] + back_kb())
    st["step"] = "qty"
    set_state(u["_id"], st)
    opts = sorted({n for n in (5, 10, 25, 50) if n < mx} | {mx})[-4:]
    view(chat, mid, ASK_QTY.format(title=esc(st["title"]), cost=fmt(cost), mx=mx),
         [[B(str(n), f"q:{n}", "primary" if n == mx else None) for n in opts], [B(B_CANCEL, "home", "danger")]])


def set_qty(u, chat, mid, qty):
    st = u.get("state") or {}
    if st.get("step") not in ("qty", "confirm"):
        return view(chat, mid, E_EXPIRED, menu_kb())
    cost, mx = S("order_cost"), max_qty(u)
    if not 1 <= qty <= mx:
        return send(chat, E_QTY.format(mx=mx))
    st.update(step="confirm", qty=qty)
    set_state(u["_id"], st)
    view(chat, mid, CONFIRM.format(type=NAMES[st["type"]], title=esc(st["title"]), qty=qty, total=fmt(qty * cost)),
         [[B(BTN_OK, "ok", "success"), B(B_CANCEL, "home", "danger")]])


def confirm(cq, u, chat, mid):
    uid = u["_id"]
    before = db.users.find_one_and_update({"_id": uid, "state.step": "confirm"}, {"$set": {"state": None}})
    if not before:                                     # دو بار زدن = فقط یک سفارش
        return ans(cq, E_EXPIRED, True)
    st = before["state"]
    if not bot_admin(st["chat_id"]):                   # بدون ادمین بودن ربات سفارش ثبت نمی‌شود
        ans(cq)
        return view(chat, mid, E_NOT_ADMIN, back_kb())
    cost = S("order_cost")
    reward = min(S("join_reward"), cost)
    comm = round(max(0.0, min(S("commission"), cost - reward)), 4)
    total = round(cost * st["qty"], 4)
    if not spend(u, total):
        return ans(cq, E_POOR_SHORT, True)
    ans(cq)
    order = {"owner": uid, "type": "join", "mode": "join", "chat_id": st["chat_id"], "uname": st.get("uname", ""),
             "title": st["title"], "link": st["link"], "qty": st["qty"], "left": st["qty"], "counted": 0,
             "cost": cost, "reward": reward, "comm": comm, "status": "active", "t": time.time()}
    order["_id"] = db.orders.insert_one(order).inserted_id
    publish(order)
    view(chat, mid, PUBLISHED, ([[U(BTN_VIEW, channel_url(), "primary")]] if CHANNEL and channel_url() else [])
         + [[B(B_ORDERS, "my"), B(B_BACK, "home")]])


def my_orders(uid, chat, mid):
    orders = list(db.orders.find({"owner": uid}).sort("t", -1).limit(8))
    if not orders:
        return view(chat, mid, MY_EMPTY, [[B(B_ORDER, "new", "primary")]] + back_kb())
    rows, kb = [], []
    for i, o in enumerate(orders, 1):
        rows.append(f"<b>{i}.</b> {NAMES[o['type']]} · {esc(o['title'])}\n"
                    f"{STATUS[o['status']]} · {o['qty'] - o['left']}/{o['qty']}")
        if o["status"] == "active":
            kb.append([B(BTN_CANCEL_N.format(i=i), f"x:{o['_id']}", "danger")])
    view(chat, mid, rtl(MY_HEAD + "\n\n".join(rows)), kb + [[B(B_BACK, "new")]])


def cancel_order(cq, uid, chat, mid, cid, sure):
    if not sure:
        ans(cq)
        return view(chat, mid, CANCEL_ASK,
                    [[B(BTN_YES_CANCEL, f"xy:{cid}", "danger"), B(B_BACK, "my")]])
    o = db.orders.find_one_and_update({"_id": oid(cid), "owner": uid, "status": "active"},
                                      {"$set": {"status": "cancelled"}})
    if o:
        back = round(o["left"] * cost_of(o), 4)
        add_coins(uid, back)
        ans(cq, CANCEL_DONE.format(back=fmt(back)), True)
        refresh_card(o["_id"])
    else:
        ans(cq, CANCEL_NA, True)
    my_orders(uid, chat, mid)
