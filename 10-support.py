# -*- coding: utf-8 -*-
# 10-support.py — پشتیبانی: تیکت کاربر برای همه‌ی مدیرها، پاسخ مدیر برای کاربر (هیچ پیامی پاک نمی‌شود)
SUP_GAP = 15                                            # حداقل ثانیه بین دو پیام کاربر


def tk_buttons(tid):
    return [[B(BTN_SUP_REPLY, f"tkr:{tid}", "primary"), B(BTN_TK_CLOSE, f"tkc:{tid}")]]


def sup_home(u, chat, mid):
    """mid=None یعنی پیام تازه (برای دکمه‌ی «پاسخ» زیر پیام مدیر؛ تا پاسخ قبلی پاک نشود)."""
    if not ADMINS:
        return view(chat, mid, SUP_OFF, [[B(B_BACK, "acc")]])
    set_state(u["_id"], {"step": "sup"})
    view(chat, mid, rtl(SUP_ASK), cancel_kb("acc"))


def sup_got(u, chat, msg, st):
    text = (msg.get("text") or "").strip()
    if not text:
        return send(chat, SUP_E_TEXT, cancel_kb("acc"))
    now = time.time()
    if now - u.get("sup_t", 0) < SUP_GAP:
        return send(chat, SUP_WAIT, cancel_kb("acc"))
    text = text[:1000]
    entry = {"who": "u", "text": text, "t": now}
    t = db.tickets.find_one_and_update({"uid": u["_id"], "status": "open"}, {"$push": {"msgs": entry}},
                                       return_document=ReturnDocument.AFTER)
    if not t:                                           # تیکت بازی نیست: تیکت تازه
        no = db.counters.find_one_and_update({"_id": "ticket"}, {"$inc": {"n": 1}}, upsert=True,
                                             return_document=ReturnDocument.AFTER)["n"]
        t = {"no": no, "uid": u["_id"], "name": u["name"], "status": "open", "msgs": [entry], "t": now}
        t["_id"] = db.tickets.insert_one(t).inserted_id
    db.users.update_one({"_id": u["_id"]}, {"$set": {"sup_t": now, "state": None}})
    for a in ADMINS:
        send(a, rtl(TK_ADMIN.format(no=t["no"], uid=u["_id"], name=esc(u["name"]), text=esc(text))), tk_buttons(t["_id"]))
    send(chat, SUP_SENT, back_kb())


def tk_admin_cb(cq, cmd, arg):
    admin = cq["from"]["id"]
    m = cq.get("message") or {}
    if cmd == "tkx":                                    # انصراف از نوشتن پاسخ
        set_state(admin, None)
        ans(cq)
        return view(m["chat"]["id"], m["message_id"], "انصراف داده شد.", [])
    t = db.tickets.find_one({"_id": oid(arg)})
    if not t:
        return ans(cq, TK_GONE, True)
    if cmd == "tkc":
        t = db.tickets.find_one_and_update({"_id": t["_id"], "status": "open"}, {"$set": {"status": "closed", "t2": time.time()}})
        if not t:
            return ans(cq, TK_CLOSED, True)
        ans(cq)
        return view(m["chat"]["id"], m["message_id"], esc(m.get("text")) + "\n\n" + TK_CLOSED_MARK, [])
    if t["status"] != "open":
        return ans(cq, TK_CLOSED, True)
    set_state(admin, {"step": "tk_reply", "tid": str(t["_id"])})
    ans(cq)
    send(admin, TK_PROMPT.format(no=t["no"]), [[B(B_CANCEL, "tkx", "danger")]])


def tk_admin_got(u, chat, msg, st):
    text = (msg.get("text") or "").strip()[:1000]
    if not text:
        return send(chat, SUP_E_TEXT, [[B(B_CANCEL, "tkx", "danger")]])
    set_state(chat, None)
    t = db.tickets.find_one_and_update({"_id": oid(st.get("tid")), "status": "open"},
                                       {"$push": {"msgs": {"who": "a", "by": chat, "text": text, "t": time.time()}}})
    if not t:
        return send(chat, TK_CLOSED)
    send(t["uid"], rtl(TK_TO_USER.format(text=esc(text))), [[B(BTN_SUP_REPLY, "tku", "primary")]])
    for a in ADMINS:                                    # همه‌ی مدیرها پاسخ را می‌بینند؛ پیام‌ها پاک نمی‌شوند
        if a == chat:
            send(a, TK_SENT.format(no=t["no"]))
        else:
            send(a, rtl(TK_OTHER.format(no=t["no"], who=esc(u["name"]), text=esc(text))), tk_buttons(t["_id"]))
