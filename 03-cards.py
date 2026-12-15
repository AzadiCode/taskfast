# -*- coding: utf-8 -*-
# 03-cards.py — کیبوردها و کارت تسک در کانال
def channel_url():
    """لینک کانال تسک‌ها؛ @name، t.me/name و https://… هر سه قبول است. خالی = لینک معتبر نیست."""
    v = (env("TASKS_CHANNEL_URL") or CHANNEL).strip()
    if v.startswith("http"):
        return v
    v = re.sub(r"^(?:t\.me|telegram\.me)/", "", v).lstrip("@")
    return "https://t.me/" + v if re.fullmatch(r"[A-Za-z]\w{3,31}", v) else ""


def earn_row():
    """دکمه‌ی «کسب سکه»؛ اگر لینک کانال معتبر نباشد دکمه نمایش داده نمی‌شود (پیام هیچ‌وقت رد نمی‌شود)."""
    return [U(B_EARN, channel_url(), "success")] if channel_url() else []


def deep(arg):
    return f"https://t.me/{me().get('username', '')}?start={arg}"


def rtl(text):
    return "\n".join(RLM + x if x.strip() else x for x in text.split("\n"))


def menu_text(u):
    hold = HOLD_LINE.format(hold=u["hold"]) if u.get("hold") else ""
    return rtl(MENU.format(brand=esc(BRAND), name=esc(u["name"]), coins=u["coins"], hold=hold))


def menu_kb():
    return [earn_row() + [B(B_ORDER, "new", "primary")],
            [B(B_MINE, "my"), B(B_REF, "ref")],
            [B(B_HELP, "help")]]


def back_kb():
    return [[B(B_BACK, "home")]]


def link_of(o):
    return f"https://t.me/{o['uname']}" + (f"/{o['mid']}" if o.get("mid") else "")


def card(o):
    """متن و دکمه‌های پست تسک در کانال."""
    cfg = TYPES[o["type"]]
    done = o["qty"] - o["left"]
    n = round(10 * done / o["qty"])
    action = "عضو شو" if o["type"] == "join" else "روی پست ریکشن بزن"
    lines = [f"<b>{NAMES[o['type']]}</b> · {esc(o['title'])}", "",
             f"🎁 پاداش: <b>{cfg['reward']}</b> سکه",
             f"{'▰' * n}{'▱' * (10 - n)} {done}/{o['qty']}"]
    order_row = [U("🚀 ثبت سفارش", deep("order"))]
    if o["status"] == "active":
        lines += ["", f"👈 {action}، بعد «دریافت سکه» رو بزن."]
        kb = [[U("👈 " + ("عضویت" if o["type"] == "join" else "ریکشن"), link_of(o), "primary"),
               B("✅ دریافت سکه", f"g:{o['_id']}", "success")], order_row]
    else:
        lines += ["", STATUS[o["status"]]]
        kb = [order_row]
    return rtl("\n".join(lines)), kb


def publish(o):
    text, kb = card(o)
    r = send(CHANNEL, text, kb)
    if not r.get("ok"):
        return False
    db.orders.update_one({"_id": o["_id"]}, {"$set": {"card": r["result"]["message_id"]}})
    return True


def refresh_card(cid):
    o = db.orders.find_one({"_id": cid})
    if o and o.get("card"):
        text, kb = card(o)
        view_card = {"chat_id": CHANNEL, "message_id": o["card"], "text": text, "parse_mode": "HTML",
                     "link_preview_options": {"is_disabled": True}, "reply_markup": {"inline_keyboard": kb}}
        tg("editMessageText", **view_card)        # ویرایش ناموفق هرگز پست تکراری نمی‌سازد
