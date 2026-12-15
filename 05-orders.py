# -*- coding: utf-8 -*-
# 05-orders.py — ثبت سفارش (نوع ← لینک ← تعداد ← تأیید)، سفارش‌های من، لغو
JOIN_RE = re.compile(r"^(?:https?://)?(?:(?:t\.me|telegram\.me)/|@)?([A-Za-z]\w{3,31})/?$", re.I | re.A)
POST_RE = re.compile(r"^(?:https?://)?(?:t\.me|telegram\.me)/([A-Za-z]\w{3,31})/(\d+)(?:\?\S*)?$", re.I | re.A)


def pick_type(chat, mid=None):
    kb = [[B(f"{NAMES[k]} · {v['cost']} سکه", f"nt:{k}", "primary")] for k, v in TYPES.items()]
    view(chat, mid, PICK, kb + back_kb())


def ask_link(uid, chat, mid, typ):
    if db.orders.count_documents({"owner": uid, "status": "active"}) >= MAX_ACTIVE:
        return view(chat, mid, f"حداکثر {MAX_ACTIVE} سفارش فعال می‌تونی داشته باشی.", back_kb())
    set_state(uid, {"step": "link", "type": typ})
    bot = me().get("username", "")
    view(chat, mid, ASK_JOIN if typ == "join" else ASK_REACT, [
        [U("➕ ادمین در کانال", f"https://t.me/{bot}?startchannel=true&admin=invite_users"),
         U("➕ ادمین در گروه", f"https://t.me/{bot}?startgroup=true&admin=invite_users")],
        [B(B_CANCEL, "home", "danger")]])


def got_link(u, chat, text, st):
    cancel = [[B(B_CANCEL, "home", "danger")]]
    m = (JOIN_RE if st["type"] == "join" else POST_RE).match(text)
    if not m:
        return send(chat, E_LINK_JOIN if st["type"] == "join" else E_LINK_POST, cancel)
    r = tg("getChat", chat_id="@" + m[1])
    if not r.get("ok") or r["result"].get("type") not in ("channel", "supergroup"):
        return send(chat, E_NOT_FOUND, cancel)
    ch = r["result"]
    a = tg("getChatMember", chat_id=ch["id"], user_id=me().get("id"))
    if not a.get("ok") or a["result"].get("status") != "administrator":
        return send(chat, E_NOT_ADMIN, cancel)
    st.update(chat_id=ch["id"], uname=ch.get("username") or m[1], title=(ch.get("title") or m[1])[:50])
    if st["type"] == "join":
        st["mode"] = "join"
    else:
        st["mid"] = int(m[2])
        st["mode"] = "group" if ch["type"] == "supergroup" else "count"
    ask_qty(u, chat, st)


def ask_qty(u, chat, st):
    cost = TYPES[st["type"]]["cost"]
    mx = min(MAX_QTY, u["coins"] // cost)
    if mx < 1:
        set_state(u["_id"], None)
        return send(chat, E_POOR.format(coins=u["coins"], cost=cost),
                    [earn_row() + [B(B_REF, "ref")]] + back_kb())
    st["step"] = "qty"
    set_state(u["_id"], st)
    opts = sorted({n for n in (5, 10, 25, 50) if n < mx} | {mx})[-4:]
    send(chat, ASK_QTY.format(title=esc(st["title"]), cost=cost, mx=mx),
         [[B(str(n), f"q:{n}", "primary" if n == mx else None) for n in opts], [B(B_CANCEL, "home", "danger")]])


def set_qty(u, chat, mid, qty):
    st = u.get("state") or {}
    if st.get("step") not in ("qty", "confirm"):
        return view(chat, mid, E_EXPIRED, menu_kb())
    cost = TYPES[st["type"]]["cost"]
    mx = min(MAX_QTY, u["coins"] // cost)
    if not 1 <= qty <= mx:
        return send(chat, E_QTY.format(mx=mx))
    st.update(step="confirm", qty=qty)
    set_state(u["_id"], st)
    view(chat, mid, CONFIRM.format(type=NAMES[st["type"]], title=esc(st["title"]), qty=qty, total=qty * cost),
         [[B("✓ تأیید", "ok", "success"), B(B_CANCEL, "home", "danger")]])


def confirm(cq, u, chat, mid):
    uid = u["_id"]
    before = db.users.find_one_and_update({"_id": uid, "state.step": "confirm"}, {"$set": {"state": None}})
    if not before:                                     # دو بار زدن = فقط یک سفارش
        return ans(cq, E_EXPIRED, True)
    st = before["state"]
    cost = TYPES[st["type"]]["cost"] * st["qty"]
    order = {"owner": uid, "type": st["type"], "mode": st["mode"], "chat_id": st["chat_id"], "uname": st["uname"],
             "title": st["title"], "mid": st.get("mid"), "qty": st["qty"], "left": st["qty"], "counted": 0,
             "status": "active", "t": time.time()}
    if st["mode"] == "count":
        order["base"] = reaction_total(order)
        if order["base"] is None:
            ans(cq)
            return view(chat, mid, "شمارش ریکشن این پست خوانده نشد. یک ریکشن روی پست بزن و چند دقیقه بعد دوباره امتحان کن.",
                        back_kb())
    if not db.users.find_one_and_update({"_id": uid, "coins": {"$gte": cost}}, {"$inc": {"coins": -cost}}):
        return ans(cq, "سکه‌ت کافی نیست.", True)
    ans(cq)
    order["_id"] = db.orders.insert_one(order).inserted_id
    if not publish(order):
        db.orders.delete_one({"_id": order["_id"]})
        add_coins(uid, cost)
        return view(chat, mid, E_PUBLISH, back_kb())
    view(chat, mid, PUBLISHED, ([[U("👁 دیدن در کانال", channel_url(), "primary")]] if channel_url() else []) + [[B(B_MINE, "my"), B(B_BACK, "home")]])


def my_orders(uid, chat, mid):
    orders = list(db.orders.find({"owner": uid}).sort("t", -1).limit(8))
    if not orders:
        return view(chat, mid, MY_EMPTY, [[B(B_ORDER, "new", "primary")]] + back_kb())
    rows, kb = [], []
    for i, o in enumerate(orders, 1):
        rows.append(f"<b>{i}.</b> {NAMES[o['type']]} · {esc(o['title'])}\n"
                    f"{STATUS[o['status']]} · {o['qty'] - o['left']}/{o['qty']}")
        if o["status"] == "active":
            kb.append([B(f"✕ لغو {i}", f"x:{o['_id']}", "danger")])
    view(chat, mid, rtl(MY_HEAD + "\n\n".join(rows)), kb + back_kb())


def cancel_order(cq, uid, chat, mid, cid, sure):
    if not sure:
        ans(cq)
        return view(chat, mid, "این سفارش لغو بشه؟ سکه‌ی باقی‌مانده برمی‌گرده.",
                    [[B("بله، لغو", f"xy:{cid}", "danger"), B(B_BACK, "my")]])
    o = db.orders.find_one_and_update({"_id": oid(cid), "owner": uid, "status": "active"},
                                      {"$set": {"status": "cancelled"}})
    if o:
        back = o["left"] * TYPES[o["type"]]["cost"]
        add_coins(uid, back)
        ans(cq, f"لغو شد. {back} سکه برگشت.", True)
        refresh_card(o["_id"])
    else:
        ans(cq, "این سفارش فعال نیست.", True)
    my_orders(uid, chat, mid)
