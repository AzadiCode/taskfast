# -*- coding: utf-8 -*-
# 11-textedit.py — ویرایش همه‌ی متن‌های 02-texts.py از پنل مدیر (ذخیره در db.texts)
import ast, string

TX_PAGE = 8
TX_CATS = []          # [(نام بخش، [کلیدها])]
TX_DEF = {}           # کلید -> متن پیش‌فرض
TX_ALIAS = []         # (دیکشنری، کلید، نام متن)  مثل CLAIM_ERR که به A_* اشاره می‌کند


TX_GROUPS = (("🏠 منو و دکمه‌ها", ("منو", "دکمه")), ("💰 جمع‌آوری سکه", ("جمع‌آوری", "کارت تسک", "اجباری", "کپچا")),
             ("✅ سفارش عضو", ("سفارش",)), ("👛 کیف پول و بازار", ("کیف پول", "بازار", "انتقال")),
             ("👤 حساب و پشتیبانی", ("حساب", "پشتیبانی")), ("🔔 اعلان‌ها و سایر", ()))


def _tx_scan():
    with open(os.path.join(_HERE, "02-texts.py"), encoding="utf-8") as f:
        src = f.read()
    heads = [(i, l.strip("#-= ")) for i, l in enumerate(src.split("\n"), 1) if i > 2 and l.startswith("# ")]
    cats = {}
    for node in ast.parse(src).body:
        if not isinstance(node, ast.Assign):
            continue
        t = node.targets[0]
        cat = next((h for i, h in reversed(heads) if i < node.lineno), "منو")
        for name in [n.id for n in (t.elts if isinstance(t, ast.Tuple) else [t])]:
            if name == "RLM" or name.startswith(("TX_", "BTN_TX_")):
                continue
            val = globals()[name]
            if isinstance(node.value, ast.Dict):
                items = []
                for k, v in zip(node.value.keys, node.value.values):
                    if isinstance(v, ast.Name):
                        TX_ALIAS.append((val, k.value, v.id))
                    else:
                        items.append((f"{name}.{k.value}", val[k.value]))
            elif isinstance(val, list):
                items = [(f"{name}.{i}", v) for i, v in enumerate(val)]
            else:
                items = [(name, val)]
            for key, v in items:
                if isinstance(v, str):
                    TX_DEF[key] = v
                    cats.setdefault(cat, []).append(key)
    groups = {g: [] for g, _ in TX_GROUPS}                     # چند بخش ساده؛ متن‌های پنل مدیر نمایش داده نمی‌شوند
    for cat, keys in cats.items():
        g = next((g for g, words in TX_GROUPS if any(w in cat for w in words)), TX_GROUPS[-1][0])
        groups[g] += [k for k in keys if not k.startswith(("AP_", "ADM_"))]
    TX_CATS.extend((g, sorted(k, key=_tx_plain)) for g, k in groups.items() if k)     # اول پیام‌ها، بعد دکمه‌ها


def tx_get(key):
    name, _, sub = key.partition(".")
    v = globals()[name]
    return v if not sub else v[int(sub) if isinstance(v, list) else sub]


def tx_put(key, val):
    name, _, sub = key.partition(".")
    if not sub:
        globals()[name] = val
    else:
        box = globals()[name]
        box[int(sub) if isinstance(box, list) else sub] = val
    for box, k, ref in TX_ALIAS:
        box[k] = globals()[ref]


def tx_vars(s):
    """نام متغیرهای {…}؛ None یعنی آکولاد خراب."""
    try:
        return {f + (f"!{c}" if c else "") + (f":{p}" if p else "") for _, f, p, c in string.Formatter().parse(s) if f is not None}
    except ValueError:
        return None


def tx_ok(key, val):
    new = tx_vars(val)
    if new is None or not new <= tx_vars(TX_DEF[key]):
        return False
    return "{{" not in val and "}}" not in val


def load_texts():
    _tx_scan()
    for d in db.texts.find({}):
        if d["_id"] in TX_DEF and tx_ok(d["_id"], d["v"]):
            tx_put(d["_id"], d["v"])


# ---------- تبدیل قالب‌بندی تلگرام به HTML ----------
_SIMPLE = {"bold": "b", "italic": "i", "underline": "u", "strikethrough": "s", "spoiler": "tg-spoiler",
           "code": "code", "blockquote": "blockquote"}


def _tags(e):
    t = e["type"]
    if t in _SIMPLE:
        return f"<{_SIMPLE[t]}>", f"</{_SIMPLE[t]}>"
    if t == "expandable_blockquote":
        return "<blockquote expandable>", "</blockquote>"
    if t == "pre":
        lang = e.get("language")
        if lang:
            return f'<pre><code class="language-{html.escape(lang)}">', "</code></pre>"
        return "<pre>", "</pre>"
    if t in ("text_link", "text_mention"):
        url = e["url"] if t == "text_link" else f"tg://user?id={e['user']['id']}"
        return f'<a href="{html.escape(url)}">', "</a>"
    if t == "custom_emoji":
        return f'<tg-emoji emoji-id="{e["custom_emoji_id"]}">', "</tg-emoji>"
    if t == "date_time":
        fm = e.get("date_time_format")
        return f'<tg-time unix="{e["unix_time"]}"' + (f' format="{fm}"' if fm else "") + ">", "</tg-time>"
    return None


def to_html(text, entities):
    """offsetهای تلگرام بر حسب UTF-16 هستند."""
    raw = text.encode("utf-16-le")
    ents = [(e["offset"], e["offset"] + e["length"], _tags(e), e["type"]) for e in entities or [] if _tags(e)]
    if not ents:                       # بدون قالب‌بندی: اگر مدیر خودش HTML نوشته، همان استفاده می‌شود
        return text if _TAGS.search(text) else html.escape(text, quote=False)
    ents.sort(key=lambda x: ("blockquote" not in x[3], x[0], -x[1]))
    cuts = sorted({0, len(raw) // 2, *[x[0] for x in ents], *[x[1] for x in ents]})
    out, stack = [], []
    for a, b in zip(cuts, cuts[1:]):
        active = [x for x in ents if x[0] <= a and x[1] >= b]
        keep = 0
        while keep < min(len(stack), len(active)) and stack[keep] is active[keep]:
            keep += 1
        out += [x[2][1] for x in reversed(stack[keep:])] + [x[2][0] for x in active[keep:]]
        stack = active
        out.append(html.escape(raw[a * 2:b * 2].decode("utf-16-le"), quote=False))
    out += [x[2][1] for x in reversed(stack)]
    return "".join(out)


# ---------- صفحه‌های پنل ----------
def _tx_row(key):
    mark = "✏️ " if tx_get(key) != TX_DEF[key] else ""
    return [B(mark + " ".join(plain(tx_get(key)).split())[:40] or key, f"ap:txk:{key}")]


def _tx_plain(key):
    return key.startswith(("B_", "BTN_", "AP_B_", "A_", "AP_LIST.", "AP_GROUPS.", "AP_PAY_KIND."))


def tx_home(chat, mid):
    btns = [B(c[:30], f"ap:txc:{i}:0") for i, (c, _) in enumerate(TX_CATS)]
    kb = [[B(BTN_TX_FIND, "ap:txs", "primary")]] + [btns[i:i + 2] for i in range(0, len(btns), 2)]
    view(chat, mid, TX_HOME, kb + [[B(B_BACK, "ap:home")]])


def tx_list(chat, mid, ci, page):
    title, keys = TX_CATS[ci]
    pages = max(1, -(-len(keys) // TX_PAGE))
    page = min(page, pages - 1)
    kb = [_tx_row(k) for k in keys[page * TX_PAGE:(page + 1) * TX_PAGE]]
    nav = ([B(BTN_PREV, f"ap:txc:{ci}:{page - 1}")] if page else []) + \
          ([B(AP_B_NEXT, f"ap:txc:{ci}:{page + 1}")] if page < pages - 1 else [])
    if nav:
        kb.append(nav)
    view(chat, mid, TX_LIST.format(title=title, p=page + 1, pages=pages), kb + [[B(B_BACK, "ap:tx")]])


def tx_show(chat, mid, key):
    ci = next((i for i, (_, keys) in enumerate(TX_CATS) if key in keys), None)
    set_state(chat, {"step": "ad_tx", "key": key})
    cur = tx_get(key).strip("\n")
    hint = TX_ASK + (TX_KEEP if tx_vars(TX_DEF[key]) else "")
    kb = [[B(BTN_TX_RESET, f"ap:txr:{key}")]] if tx_get(key) != TX_DEF[key] else []
    back = "ap:tx" if ci is None else f"ap:txc:{ci}:{TX_CATS[ci][1].index(key) // TX_PAGE}"
    view(chat, mid, cur + "\n\n┄┄┄┄┄┄┄┄┄┄┄┄\n" + hint, kb + [[B(B_BACK, back)]])


def tx_cb(chat, mid, sub, rest):
    if sub == "tx":
        tx_home(chat, mid)
    elif sub == "txs":
        ap_ask(chat, mid, {"step": "ad_txs"}, TX_FIND, "ap:tx")
    elif sub == "txc":
        ci, _, p = rest.partition(":")
        if ci.isdigit() and int(ci) < len(TX_CATS):
            tx_list(chat, mid, int(ci), int(p) if p.isdigit() else 0)
    elif rest in TX_DEF:
        if sub == "txr":
            db.texts.delete_one({"_id": rest})
            tx_put(rest, TX_DEF[rest])
        tx_show(chat, mid, rest)


def tx_input(chat, msg, st):
    text = msg.get("text")
    if not text:
        return send(chat, TX_E_TEXT)
    if st["step"] == "ad_txs":
        q = text.strip().lower()
        found = [k for _, keys in TX_CATS for k in keys if q in plain(tx_get(k)).lower()]
        return send(chat, TX_FOUND.format(n=len(found)), [_tx_row(k) for k in found[:20]] + [[B(B_BACK, "ap:tx")]])
    key = st["key"]
    if key not in TX_DEF:
        return set_state(chat, None)
    val, old = to_html(text, msg.get("entities")).strip("\n"), TX_DEF[key]
    val = old[:len(old) - len(old.lstrip("\n"))] + val + old[len(old.rstrip("\n")):]      # فاصله‌ی سطرهای ابتدا/انتها حفظ شود
    back = [[B(B_BACK, f"ap:txk:{key}")]]
    if not tx_ok(key, val):
        return send(chat, TX_E_VARS.format(vars=" ".join("{%s}" % v for v in sorted(tx_vars(old))) or "—"), back)
    if not send(chat, val.strip("\n")).get("ok"):          # پیش‌نمایش = اعتبارسنجی خود تلگرام
        return send(chat, TX_E_HTML, back)
    db.texts.update_one({"_id": key}, {"$set": {"v": val}}, upsert=True)
    tx_put(key, val)
    set_state(chat, None)
    send(chat, TX_SAVED, back + [[B(AP_B_HOME, "ap:home")]])
