# -*- coding: utf-8 -*-
# 03-cards.py — کیبوردها و کارت تسک در کانال
def channel_url():
    """لینک کانال تسک‌ها؛ @name، t.me/name و https://… هر سه قبول است. خالی = لینک معتبر نیست."""
    v = (env("TASKS_CHANNEL_URL") or CHANNEL).strip()
    if v.startswith("http"):
        return v
    v = re.sub(r"^(?:t\.me|telegram\.me)/", "", v).lstrip("@")
    return "https://t.me/" + v if re.fullmatch(r"[A-Za-z]\w{3,31}", v) else ""


def deep(arg):
    return f"https://t.me/{me().get('username', '')}?start={arg}"


def rtl(text):
    return "\n".join(RLM + x if x.strip() else x for x in text.split("\n"))


def menu_text(u):
    hold = HOLD_LINE.format(hold=fmt(u["hold"])) if u.get("hold") else ""
    return rtl(MENU.format(name=esc(u["name"]), coins=fmt(u["coins"]), hold=hold,
                           toman=rial(u.get("toman", 0))))


def menu_kb():
    return [[B(B_EARN, "earn", "success"), B(B_ORDER, "new", "primary")],
            [B(B_BUY, "mk:0", "success"), B(B_SELL, "sell", "danger")],
            [B(B_WALLET, "wal"), B(B_ACCOUNT, "acc")],
            [B(B_ORDERS, "my"), B(B_REF, "ref")]]


def back_kb():
    return [[B(B_BACK, "home")]]


def link_of(o):
    return o.get("link") or (f"https://t.me/{o['uname']}" + (f"/{o['mid']}" if o.get("mid") else ""))


def card(o):
    """متن و دکمه‌های پست تسک در کانال."""
    done = o["qty"] - o["left"]
    n = round(10 * done / o["qty"])
    lines = [f"<b>{NAMES[o['type']]}</b> · {esc(o['title'])}", "",
             CARD_REWARD.format(reward=fmt(reward_of(o))),
             f"{'▰' * n}{'▱' * (10 - n)} {done}/{o['qty']}"]
    order_row = [U(B_ORDER, deep("order"))]
    if o["status"] == "active":
        lines += ["", CARD_HINT[o["type"]]]
        kb = [[U(BTN_GO[o["type"]], link_of(o), "primary"),
               B(BTN_CLAIM, f"g:{o['_id']}", "success")], order_row]
    else:
        lines += ["", STATUS[o["status"]]]
        kb = [order_row]
    return rtl("\n".join(lines)), kb


def publish(o):
    """انتشار کارت در کانال تسک‌ها اختیاری است؛ سفارش در خود ربات هم نمایش داده می‌شود."""
    if not CHANNEL:
        return True
    text, kb = card(o)
    r = send(CHANNEL, text, kb)
    if r.get("ok"):
        db.orders.update_one({"_id": o["_id"]}, {"$set": {"card": r["result"]["message_id"]}})
    return True


def refresh_card(cid):
    o = db.orders.find_one({"_id": cid})
    if o and o.get("card"):
        text, kb = card(o)
        view_card = {"chat_id": CHANNEL, "message_id": o["card"], "text": text, "parse_mode": "HTML",
                     "link_preview_options": {"is_disabled": True}, "reply_markup": {"inline_keyboard": kb}}
        tg("editMessageText", **view_card)        # ویرایش ناموفق هرگز پست تکراری نمی‌سازد
