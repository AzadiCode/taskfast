# -*- coding: utf-8 -*-
# 07-admin.py — دستورهای مدیر
ADMIN_HELP = ("<b>مدیریت</b>\n/stats آمار\n/give ID تعداد\n/ban ID\n/unban ID\n"
              "/check لینک‌پست (خواندن ریکشن از هر دو صفحه)\n/pending (وضعیت بررسی ریکشن‌ها)\n/send — ریپلای روی یک پیام = ارسال همگانی")


def broadcast(admin, from_chat, mid):
    ok = 0
    for u in db.users.find({}, {"_id": 1}):
        ok += bool(tg("copyMessage", chat_id=u["_id"], from_chat_id=from_chat, message_id=mid).get("ok"))
        time.sleep(0.05)
    send(admin, f"ارسال شد به {ok} نفر")


def admin_command(chat, text, msg):
    parts = text.split()
    cmd, args = parts[0], parts[1:]
    if cmd == "/admin":
        send(chat, ADMIN_HELP)
    elif cmd == "/stats":
        send(chat, f"کاربران: {db.users.count_documents({})}\n"
                   f"سفارش فعال: {db.orders.count_documents({'status': 'active'})}\n"
                   f"تسک ۲۴ ساعت: {db.done.count_documents({'t': {'$gt': time.time() - 86400}})}")
    elif cmd == "/give" and len(args) == 2 and args[0].isdigit() and args[1].lstrip("-").isdecimal():
        add_coins(int(args[0]), int(args[1]))
        send(chat, "انجام شد")
    elif cmd in ("/ban", "/unban") and args and args[0].isdigit():
        db.users.update_one({"_id": int(args[0])}, {"$set": {"strikes": STRIKE_LIMIT if cmd == "/ban" else 0}})
        send(chat, "انجام شد")
    elif cmd == "/check" and args and POST_RE.match(args[0]):
        m = POST_RE.match(args[0])
        t0 = time.time()
        e, p = reaction_sources({"uname": m[1], "mid": int(m[2]), "chat_id": 0, "uname": m[1]})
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
