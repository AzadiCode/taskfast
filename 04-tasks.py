# -*- coding: utf-8 -*-
# 04-tasks.py — دریافت سکه، تأیید عضویت/ریکشن، بازبینی
from concurrent.futures import ThreadPoolExecutor
_SPAN = re.compile(r'<span class="tgme_reaction(?:\s[^"]*)?">(.*?)</span>', re.S)
_NUM = re.compile(r"(\d+(?:\.\d+)?)([KM]?)$")


def parse_reactions(page, uname, mid):
    """جمع ریکشن‌های یک پست از صفحه‌ی عمومی t.me. None = قابل خواندن نیست."""
    start = re.search(rf'data-post="{re.escape(uname)}/{mid}"', page, re.I)
    if not start:
        return None
    block = page[start.end():]
    nxt = block.find('data-post="')
    if nxt >= 0:
        block = block[:nxt]
    if "tgme_widget_message_date" not in block and "tgme_reaction" not in block:
        return None                                 # صفحه‌ی ناقص؛ صفر حساب نشود
    total = 0
    for inner in _SPAN.findall(block):
        m = _NUM.search(re.sub(r"<[^>]+>", "", inner).strip())
        if not m or m[2]:                           # عدد گردشده (1.2K) برای تأیید دقیق نیست
            return None
        total += int(float(m[1]))
    return total


def _read(url, uname, mid):
    try:
        r = _http.get(url, timeout=5, headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache", "Pragma": "no-cache"})
        return parse_reactions(r.text, uname, mid)
    except Exception as e:
        log.warning("read post: %s", type(e).__name__)
        return None


def reaction_sources(o):
    """هر دو صفحه‌ی عمومی را همزمان و با پارامتر ضدکش می‌خواند. خروجی: (embed, preview)."""
    ts = int(time.time() * 1000)
    urls = (f"{link_of(o)}?embed=1&mode=tme&_={ts}",
            f"https://t.me/s/{o['uname']}?before={int(o['mid']) + 1}&_={ts}")
    with ThreadPoolExecutor(2) as ex:
        return tuple(ex.map(lambda u: _read(u, o["uname"], o["mid"]), urls))


def reaction_total(o):
    """بزرگ‌ترین عدد از دو صفحه (کش‌شده‌ترین کمتر است)؛ اگر هیچ‌کدام نشد، آخرین عدد تلگرام."""
    e, p = reaction_sources(o)
    log.info("reactions %s/%s embed=%s preview=%s", o["uname"], o["mid"], e, p)
    got = [x for x in (e, p) if x is not None]
    if got:
        return max(got)
    d = db.posts.find_one({"_id": f"{o['chat_id']}:{o['mid']}"})
    return d["total"] if d else None


def is_member(chat_id, uid):
    """True / False ، یا None اگر تلگرام جواب درست نداد."""
    r = tg("getChatMember", chat_id=chat_id, user_id=uid)
    if not r.get("ok"):
        return False if "not found" in str(r.get("description")).lower() else None
    m = r["result"]
    return m["status"] in ("creator", "administrator", "member") or bool(m.get("is_member"))


def group_reacted(o, uid):
    return bool(db.reacts.find_one({"_id": f"{o['chat_id']}:{o['mid']}:{uid}", "on": True}))


def take_spot(o):
    """یک ظرفیت برمی‌دارد (اتمیک)."""
    return db.orders.find_one_and_update({"_id": o["_id"], "status": "active", "left": {"$gt": 0}},
                                         {"$inc": {"left": -1, "counted": 1}}, return_document=ReturnDocument.AFTER)


def take_credit(cid, avail):
    """یک واحد ریکشن واقعی (شمارش − پایه) را اتمیک مصرف می‌کند؛ ادعای ردشده چیزی مصرف نمی‌کند."""
    db.orders.update_one({"_id": cid, "ok_n": {"$exists": False}}, {"$set": {"ok_n": 0}})
    return bool(db.orders.find_one_and_update({"_id": cid, "ok_n": {"$lt": avail}}, {"$inc": {"ok_n": 1}}))


def core_claim(u, o):
    """منطق مشترک دریافت سکه (کارت کانال و خود ربات). خروجی: (code, ctx). ok/wait یعنی سکه ثبت شد."""
    uid = u["_id"]
    if not o or o["status"] != "active":
        return "full", None
    if o["mode"] != "join" and not REACT_ENABLED:
        return "off", None
    if o["owner"] == uid:
        return "own", None
    if u["strikes"] >= STRIKE_LIMIT:
        return "banned", None
    prev = db.done.find_one({"uid": uid, "cid": o["_id"]})
    if prev:
        return ("member" if prev.get("pre") else "pending" if prev.get("vcheck") else "dup"), None
    if db.done.count_documents({"uid": uid, "pre": {"$ne": True}, "t": {"$gt": time.time() - 86400}}) >= DAILY_TASKS:
        return "limit", None

    total = None
    if o["mode"] == "join":
        ok = is_member(o["chat_id"], uid)
        if ok is None:
            return "unavail", None
        if not ok:
            return "not_member", None
    elif o["mode"] == "group":
        if not group_reacted(o, uid):
            return "no_react", None
    else:
        total = reaction_total(o)                      # فقط برای مسیر سریع؛ نخواندنش مانع پرداخت نیست

    reward = reward_of(o)
    rec = {"uid": uid, "cid": o["_id"], "reward": reward, "t": time.time()}
    try:
        db.done.insert_one(rec)
    except DuplicateKeyError:
        return "dup", None
    after = take_spot(o)
    if not after:
        db.done.delete_one({"uid": uid, "cid": o["_id"]})
        return "full", None

    wait = False
    if o["mode"] == "count":
        wait = True                                          # مسیر سریع: فقط اگر اعتبار آزاد باشد و کسی جلوتر در صف نباشد
        if total is not None and not db.done.find_one({"cid": o["_id"], "vcheck": {"$exists": True}}):
            wait = not take_credit(o["_id"], total - o["base"])
        if wait:
            db.done.update_one({"_id": rec["_id"]}, {"$set": {"vcheck": time.time() + REACT_WINDOW, "tries": 0}})
    else:
        schedule_stay(rec["_id"])
    inc = {"coins": reward}
    inc.update({"hold": reward} if wait else {"tasks": 1})
    u = db.users.find_one_and_update({"_id": uid}, {"$inc": inc}, return_document=ReturnDocument.AFTER)
    return ("wait" if wait else "ok"), {"u": u, "o": o, "after": after, "reward": reward}


def schedule_stay(rid):
    """مهلت ماندن (7 روز) و زمان اولین بازبینی."""
    until = time.time() + S("hold_days") * 86400
    db.done.update_one({"_id": rid}, {"$set": {"until": until, "check_at": min(until, time.time() + CHECK_HOURS * 3600)}})


def on_chat_member(m):
    """خروج از کانال همان لحظه بررسی می‌شود (ربات باید ادمین باشد)."""
    new = m.get("new_chat_member") or {}
    if new.get("status") not in ("left", "kicked"):
        return
    uid, chat_id = new.get("user", {}).get("id"), m.get("chat", {}).get("id")
    ids = [o["_id"] for o in db.orders.find({"chat_id": chat_id}, {"_id": 1})]
    while True:
        rec = db.done.find_one_and_update({"uid": uid, "cid": {"$in": ids}, "check_at": {"$exists": True}},
                                          {"$unset": {"check_at": ""}})
        if not rec:
            break
        if rec.get("until") and time.time() > rec["until"]:
            continue                                     # مهلت تمام شده؛ پایین‌تر با جریمه‌ی کمتر بررسی می‌شود
        recheck(rec)
    late_leave(uid, ids)


def post_claim(code, ctx):
    """کارهای کندتر بعد از پرداخت: اعلان تکمیل، به‌روزرسانی کارت، پورسانت."""
    o, after = ctx["o"], ctx["after"]
    if after["left"] == 0:
        db.orders.update_one({"_id": o["_id"], "left": 0, "status": "active"}, {"$set": {"status": "done"}})
        send(o["owner"], N_FULL.format(title=esc(o["title"])))
    refresh_card(o["_id"])
    if code == "ok":
        pay_commission(ctx["u"], o)
        if ctx["u"].get("tasks", 0) >= S("ref_tasks"):
            pay_referrer(ctx["u"])                      # دوست دعوت‌شده تسک‌های لازم را انجام داد


def claim(cq, u, cid):                                  # دکمه‌ی «دریافت سکه» روی کارت کانال
    o = db.orders.find_one({"_id": oid(cid)})
    code, ctx = core_claim(u, o)
    if code not in ("ok", "wait"):
        return ans(cq, CLAIM_ERR[code], True)
    r = ctx["reward"]
    ans(cq, (A_PAID_WAIT.format(reward=fmt(r), m=max(1, round(REACT_WINDOW / 60))) if code == "wait"
             else A_PAID.format(reward=fmt(r), coins=fmt(ctx["u"]["coins"]))), True)    # اول جواب، بعد کارهای دیگر
    post_claim(code, ctx)


def finish_claim(rec, o, total, ok):
    log.info("verify %s user=%s total=%s base=%s -> %s", o["_id"], rec["uid"], total, o["base"], "ok" if ok else "FAIL")
    if ok:
        u = db.users.find_one_and_update({"_id": rec["uid"]}, {"$inc": {"hold": -rec["reward"], "tasks": 1}},
                                         return_document=ReturnDocument.AFTER)
        send(rec["uid"], N_REACT_OK.format(title=esc(o["title"]), reward=fmt(rec["reward"])))
        pay_commission(u, o)
        return
    db.done.delete_one({"_id": rec["_id"]})                 # ادعا پاک می‌شود تا کاربر دوباره بتواند بزند
    u = db.users.find_one_and_update({"_id": rec["uid"]},
                                     {"$inc": {"coins": -rec["reward"], "hold": -rec["reward"], "strikes": 1}},
                                     return_document=ReturnDocument.AFTER)
    r = db.orders.update_one({"_id": o["_id"], "status": {"$in": ["active", "done"]}},
                             {"$inc": {"left": 1}, "$set": {"status": "active"}})     # ظرفیت دوباره باز می‌شود
    if r.modified_count:
        refresh_card(o["_id"])
    else:
        add_coins(o["owner"], cost_of(o))      # سفارش لغو شده بود
    send(rec["uid"], N_REACT_FAIL.format(title=esc(o["title"]), reward=fmt(rec["reward"]), s=u["strikes"], limit=STRIKE_LIMIT))


def settle_counts():
    """هر ادعای در انتظار، به ترتیب زمان: اگر اعتبار ریکشن آزاد بود تأیید؛ اگر مهلتش تمام شد و اعتباری نبود رد.
    رد فقط بعد از مهلت است (شمارش تلگرام دیر می‌رسد). نهایی‌شدن هر ادعا اتمیک است (برداشتن vcheck)."""
    cache = {}
    now = time.time()
    for rec in list(db.done.find({"vcheck": {"$exists": True}}).sort("t", 1).limit(100)):
        try:
            o = db.orders.find_one({"_id": rec["cid"]})
            if not o:
                db.done.update_one({"_id": rec["_id"]}, {"$unset": {"vcheck": ""}})
                continue
            if o["_id"] not in cache:
                cache[o["_id"]] = reaction_total(o)
            total = cache[o["_id"]]
            avail = None if total is None else total - o["base"]
            due = now >= rec["vcheck"]
            if not due and (avail is None or avail <= o.get("ok_n", 0)):
                continue                                         # هنوز زود است و اعتباری نیست
            if not db.done.find_one_and_update({"_id": rec["_id"], "vcheck": {"$exists": True}}, {"$unset": {"vcheck": ""}}):
                continue                                         # همزمان توسط ترد دیگری نهایی شد
            try:
                if avail is not None and take_credit(o["_id"], avail):
                    finish_claim(rec, o, total, True)
                elif not due:                                    # رقابت بر سر آخرین اعتبار؛ به صف برمی‌گردد
                    db.done.update_one({"_id": rec["_id"]}, {"$set": {"vcheck": rec["vcheck"]}})
                elif avail is None and rec.get("tries", 0) < 3:  # صفحه خوانده نشد: تا 3 بار دوباره
                    db.done.update_one({"_id": rec["_id"]}, {"$set": {"vcheck": now + 30}, "$inc": {"tries": 1}})
                else:
                    finish_claim(rec, o, total, avail is None)   # نخواندن صفحه به نفع کاربر
            except Exception:
                db.done.update_one({"_id": rec["_id"]}, {"$set": {"vcheck": time.time() + 30}})
                raise
        except Exception as e:                          # خطا نباید ادعا را برای همیشه گیر بیندازد
            log.exception("settle")
            _tick["err"] = f"{type(e).__name__}: {e}"[:150]


def pay_referrer(u):
    """پاداش دعوت: یک بار، وقتی دوست دعوت‌شده ref_tasks تسک (مثلاً 5 عضویت) را انجام داد.
    هر دو نفر: سکه + تومان + یک کارگر معدن."""
    if not u.get("ref") or u.get("ref_paid"):
        return
    if not db.users.find_one_and_update({"_id": u["_id"], "ref_paid": {"$ne": True}}, {"$set": {"ref_paid": True}}):
        return
    bank_mine(u["ref"])                                # تولید تا این لحظه با تعداد کارگران قبلی ثبت شود
    bank_mine(u["_id"])
    bonus, tm = S("ref_bonus"), int(S("ref_toman"))
    db.users.update_one({"_id": u["ref"]}, {"$inc": {"coins": round(bonus, 4), "refs": 1, "toman": tm}})
    db.users.update_one({"_id": u["_id"]}, {"$inc": {"coins": round(bonus, 4), "extra_w": 1, "toman": tm}})
    send(u["ref"], N_REF.format(bonus=fmt(bonus), toman=rial(tm)))
    send(u["_id"], N_REF_NEW.format(bonus=fmt(bonus), toman=rial(tm)))


def pay_commission(u, o):
    """پورسانت دعوت‌کننده از هر عضویتی که دوستش انجام می‌دهد (از هزینه‌ی سفارش‌دهنده، نه از جیب دوست)."""
    c = o.get("comm", S("commission") if o["type"] == "join" else 0)
    if u.get("ref") and c > 0:
        db.users.update_one({"_id": u["ref"]}, {"$inc": {"coins": round(c, 4), "ref_income": round(c, 4)}})


def apply_leave(rec, o, pen, strike):
    """جریمه‌ی خروج از کانال/گروه؛ در هر حالت owner_refund به صاحب سفارش برمی‌گردد. متن به کاربر مهلت را لو نمی‌دهد."""
    inc = {"coins": -round(pen, 4)}
    if strike:
        inc["strikes"] = 1
    u = db.users.find_one_and_update({"_id": rec["uid"]}, {"$inc": inc}, return_document=ReturnDocument.AFTER)
    refund = S("owner_refund")
    if refund > 0:
        add_coins(o["owner"], refund)
        send(o["owner"], N_OWNER_LEFT.format(title=esc(o["title"]), refund=fmt(refund)))
    send(rec["uid"], N_LEFT.format(title=esc(o["title"]), penalty=fmt(pen), coins=fmt(u["coins"])))


def late_leave(uid, ids):
    """خروج بعد از مهلت (مثلاً بعد از یک هفته): جریمه‌ی کمتر، بدون اخطار؛ هر عضویت فقط یک بار."""
    q = {"uid": uid, "cid": {"$in": ids}, "pre": {"$ne": True}, "left": {"$ne": True}, "vcheck": {"$exists": False},
         "check_at": {"$exists": False}, "until": {"$lte": time.time()}}
    for rec in list(db.done.find(q)):
        if not db.done.find_one_and_update({"_id": rec["_id"], "left": {"$ne": True}}, {"$set": {"left": True}}):
            continue
        o = db.orders.find_one({"_id": rec["cid"]})
        if not o or o["mode"] != "join":
            continue
        if is_member(o["chat_id"], uid) is not False:    # هنوز عضو است یا نتیجه نامشخص
            db.done.update_one({"_id": rec["_id"]}, {"$unset": {"left": ""}})
            continue
        apply_leave(rec, o, S("late_penalty"), False)


def recheck(rec):
    """تا پایان مهلت ماندن: اگر خارج شده، جریمه می‌شود و (برای عضویت) به صاحب سفارش سکه برمی‌گردد."""
    o = db.orders.find_one({"_id": rec["cid"]})
    if not o:
        return
    ok = is_member(o["chat_id"], rec["uid"]) if o["mode"] == "join" else group_reacted(o, rec["uid"])
    if ok is None:                                   # خطای موقت: یک ساعت بعد دوباره
        db.done.update_one({"_id": rec["_id"]}, {"$set": {"check_at": time.time() + 3600}})
        return
    if ok:
        until = rec.get("until", 0)                     # رکوردهای قدیمی بدون مهلت همین‌جا تمام می‌شوند
        if time.time() < until:
            db.done.update_one({"_id": rec["_id"]},
                               {"$set": {"check_at": min(until, time.time() + CHECK_HOURS * 3600)}})
        return
    if o["mode"] == "join":
        db.done.update_one({"_id": rec["_id"]}, {"$set": {"left": True}})
        apply_leave(rec, o, S("leave_penalty"), True)       # زودتر از مهلت: جریمه‌ی کامل + اخطار
        return
    u = db.users.find_one_and_update({"_id": rec["uid"]}, {"$inc": {"coins": -rec["reward"], "strikes": 1}},
                                     return_document=ReturnDocument.AFTER)
    r = db.orders.update_one({"_id": o["_id"], "status": {"$in": ["active", "done"]}},
                             {"$inc": {"left": 1}, "$set": {"status": "active"}})
    if r.modified_count:
        refresh_card(o["_id"])
    else:
        add_coins(o["owner"], cost_of(o))
    send(rec["uid"], N_REVERSED.format(title=esc(o["title"]), reward=fmt(rec["reward"]), s=u["strikes"], limit=STRIKE_LIMIT))


_tick = {"at": 0.0, "err": ""}


def tick():
    _tick["at"] = time.time()
    try:
        settle_counts()
    except Exception as e:
        log.exception("settle_counts")
        _tick["err"] = f"{type(e).__name__}: {e}"[:150]
    for _ in range(30):
        rec = db.done.find_one_and_update({"check_at": {"$lte": time.time()}}, {"$unset": {"check_at": ""}})
        if not rec:
            break
        try:
            recheck(rec)
        except Exception:
            log.exception("recheck")
            db.done.update_one({"_id": rec["_id"]}, {"$set": {"check_at": time.time() + 3600}})


def on_reaction(mr):                                  # گروه: مشخص است چه کسی ریکشن زده
    if mr.get("user"):
        db.reacts.update_one({"_id": f"{mr['chat']['id']}:{mr['message_id']}:{mr['user']['id']}"},
                             {"$set": {"on": bool(mr.get("new_reaction"))}}, upsert=True)


def on_reaction_count(mr):                            # کانال: پشتیبان برای وقتی صفحه خوانده نشود
    total = sum(x.get("total_count", 0) for x in mr.get("reactions", []))
    db.posts.update_one({"_id": f"{mr['chat']['id']}:{mr['message_id']}"}, {"$set": {"total": total}}, upsert=True)
