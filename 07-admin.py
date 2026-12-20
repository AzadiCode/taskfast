# -*- coding: utf-8 -*-
# 07-admin.py — دستورهای مدیر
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
ADMIN_HELP = ("<b>مدیریت</b>\n/settings — مقدارهای فعلی\n/set کلید مقدار — تغییر تنظیم\n"
              "/forces — کانال‌های عضویت اجباری\n/addforce @کانال [لینک دعوت] — افزودن (ربات باید ادمین باشد)\n"
              "/delforce @کانال — حذف\n/stats آمار\n/give ID تعداد (منفی = کسر)\n/ban ID\n/unban ID\n"
              "/send — ریپلای روی یک پیام = ارسال همگانی")


def broadcast(admin, from_chat, mid):
    ok = 0
    for u in db.users.find({}, {"_id": 1}):
        ok += bool(tg("copyMessage", chat_id=u["_id"], from_chat_id=from_chat, message_id=mid).get("ok"))
        time.sleep(0.05)
    send(admin, f"ارسال شد به {ok} نفر")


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
        return send(chat, E_NOT_FOUND)
    if not bot_admin(ch["id"]):
        return send(chat, E_NOT_ADMIN)
    link = args[1] if len(args) > 1 else (f"https://t.me/{ch['username']}" if ch.get("username") else "")
    if not link:
        link = tg("exportChatInviteLink", chat_id=ch["id"]).get("result") or ""
    if not link:
        return send(chat, E_NO_INVITE)
    lst = [c for c in S("force") if c["chat_id"] != ch["id"]]
    lst.append({"chat_id": ch["id"], "title": (ch.get("title") or "")[:40], "link": link})
    set_conf("force", lst)
    send(chat, "انجام شد")


def admin_command(chat, text, msg):
    parts = text.split()
    cmd, args = parts[0], parts[1:]
    if cmd == "/admin":
        send(chat, ADMIN_HELP)
    elif cmd == "/settings":
        show_settings(chat)
    elif cmd == "/set" and len(parts) >= 3:
        key, val = parts[1], text.split(None, 2)[2].strip()
        if key in NUM_KEYS and parse_num(val) is not None:
            n = parse_num(val)
            set_conf(key, int(n) if n == int(n) else n)
        elif key in TXT_KEYS:
            set_conf(key, val)
        else:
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
        send(chat, f"کاربران: {db.users.count_documents({})}\n"
                   f"سفارش فعال: {db.orders.count_documents({'status': 'active'})}\n"
                   f"عضویت 24 ساعت: {db.done.count_documents({'t': {'$gt': time.time() - 86400}, 'pre': {'$ne': True}})}\n"
                   f"پرداخت در انتظار: {db.pays.count_documents({'status': 'pending'})}\n"
                   f"موجودی تومانی کاربران: {rial(sum(u.get('toman', 0) for u in db.users.find({}, {'toman': 1})))}\n"
                   f"برداشت در انتظار: {rial(sum(p['toman'] for p in db.pays.find({'kind': 'wd', 'status': 'pending'})))}")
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
