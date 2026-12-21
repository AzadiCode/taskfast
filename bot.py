# -*- coding: utf-8 -*-
"""ربات تبادل عضو (بدون مینی‌اپ).  اجرا: gunicorn bot:app
فایل‌های شماره‌دار به ترتیب داخل همین ماژول اجرا می‌شوند؛ پس import بین آن‌ها لازم نیست."""
import os

PARTS = ("01-core.py", "02-texts.py", "03-cards.py", "04-tasks.py",
         "05-orders.py", "06-router.py", "07-admin.py", "08-extra.py", "09-market.py", "10-support.py", "11-textedit.py")

_HERE = os.path.dirname(os.path.abspath(__file__))
for _name in PARTS:
    _path = os.path.join(_HERE, _name)
    with open(_path, encoding="utf-8") as _f:
        exec(compile(_f.read(), _path, "exec"), globals())

boot()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
