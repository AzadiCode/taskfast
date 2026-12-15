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


def take_spot(o, total):
    """یک ظرفیت برمی‌دارد (اتمیک). برای ریکشن کانال: فقط اگر شمارش از پرداخت‌شده‌ها جلوتر باشد."""
    q = {"_id": o["_id"], "status": "active", "left": {"$gt": 0}}
    if o["mode"] == "count":
        q["counted"] = {"$lt": total - o["base"]}
    return db.orders.find_one_and_update(q, {"$inc": {"left": -1, "counted": 1}},
                                         return_document=ReturnDocument.AFTER)


def claim(cq, u, cid):
    uid = u["_id"]
    o = db.orders.find_one({"_id": oid(cid)})
    if not o or o["status"] != "active":
        return ans(cq, A_FULL, True)
    if o["owner"] == uid:
        return ans(cq, A_OWN, True)
    if u["strikes"] >= STRIKE_LIMIT:
        return ans(cq, A_BANNED, True)
    if db.done.find_one({"uid": uid, "cid": o["_id"]}):
        return ans(cq, A_DUP, True)
    if db.done.count_documents({"uid": uid, "t": {"$gt": time.time() - 86400}}) >= DAILY_TASKS:
        return ans(cq, A_LIMIT, True)

    total = None
    if o["mode"] == "join":
        ok = is_member(o["chat_id"], uid)
        if ok is None:
            return ans(cq, A_UNAVAIL, True)
        if not ok:
            return ans(cq, A_NOT_MEMBER, True)
    elif o["mode"] == "group":
        if not group_reacted(o, uid):
            return ans(cq, A_NO_REACT, True)
    else:
        total = reaction_total(o)
        if total is None:
            return ans(cq, A_UNAVAIL, True)

    reward = TYPES[o["type"]]["reward"]
    rec = {"uid": uid, "cid": o["_id"], "reward": reward, "t": time.time()}
    if o["mode"] != "count":                         # ریکشن کانال ناشناس است و بازبینی ندارد
        rec["check_at"] = time.time() + HOLD_HOURS * 3600
    try:
        db.done.insert_one(rec)
    except DuplicateKeyError:
        return ans(cq, A_DUP, True)
    after = take_spot(o, total)
    if not after:
        db.done.delete_one({"uid": uid, "cid": o["_id"]})
        return ans(cq, A_NO_COUNT if o["mode"] == "count" else A_FULL, True)

    u = db.users.find_one_and_update({"_id": uid}, {"$inc": {"coins": reward, "tasks": 1}},
                                     return_document=ReturnDocument.AFTER)
    ans(cq, A_PAID.format(reward=reward, coins=u["coins"]), True)    # اول جواب، بعد کارهای دیگر
    if after["left"] == 0:
        db.orders.update_one({"_id": o["_id"], "left": 0, "status": "active"}, {"$set": {"status": "done"}})
        send(o["owner"], N_FULL.format(title=esc(o["title"])))
    refresh_card(o["_id"])
    pay_referrer(u)


def pay_referrer(u):
    if not u.get("ref") or u["tasks"] < REF_TASKS:
        return
    if not db.users.find_one_and_update({"_id": u["_id"], "ref_paid": {"$ne": True}}, {"$set": {"ref_paid": True}}):
        return
    db.users.update_one({"_id": u["ref"]}, {"$inc": {"coins": REF_BONUS, "refs": 1}})
    send(u["ref"], N_REF.format(bonus=REF_BONUS))


def recheck(rec):
    """بعد از HOLD_HOURS: اگر خارج شده، سکه برمی‌گردد و ظرفیت دوباره باز می‌شود."""
    o = db.orders.find_one({"_id": rec["cid"]})
    if not o:
        return
    ok = is_member(o["chat_id"], rec["uid"]) if o["mode"] == "join" else group_reacted(o, rec["uid"])
    if ok is None:                                   # خطای موقت: یک ساعت بعد دوباره
        db.done.update_one({"_id": rec["_id"]}, {"$set": {"check_at": time.time() + 3600}})
        return
    if ok:
        return
    u = db.users.find_one_and_update({"_id": rec["uid"]}, {"$inc": {"coins": -rec["reward"], "strikes": 1}},
                                     return_document=ReturnDocument.AFTER)
    r = db.orders.update_one({"_id": o["_id"], "status": {"$in": ["active", "done"]}},
                             {"$inc": {"left": 1}, "$set": {"status": "active"}})
    if r.modified_count:
        refresh_card(o["_id"])
    else:
        add_coins(o["owner"], TYPES[o["type"]]["cost"])
    send(rec["uid"], N_REVERSED.format(title=esc(o["title"]), reward=rec["reward"], s=u["strikes"], limit=STRIKE_LIMIT))


def tick():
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
