# ممبرلند سریع — فقط عضویت و ریکشن، بدون مینی‌اپ

## راه‌اندازی (Render)
- Build: `pip install -r requirements.txt`
- Start: `gunicorn bot:app --workers 1 --threads 8`
- فقط `BOT_TOKEN` اجباری است. برای تست همین کافی است (دیتابیس موقت، `BASE_URL` خودکار)
- برای استفاده‌ی واقعی: `MONGO_URI`، `TASKS_CHANNEL` (مثل @mytasks)، `ADMIN_IDS`
- اختیاری: `BRAND_NAME`، `START_COINS`، `REF_BONUS`، `REF_TASKS`، `HOLD_HOURS`، `DAILY_TASKS`، `MAX_QTY`

ربات را ادمین کانال تسک‌ها کنید. دستور مدیر: `/admin`

## فایل‌ها
| فایل | کار |
|---|---|
| bot.py | لودر |
| 01-core.py | تنظیمات، دیتابیس، تلگرام |
| 02-texts.py | متن‌ها |
| 03-cards.py | منو و کارت کانال |
| 04-tasks.py | دریافت سکه و تأیید |
| 05-orders.py | ثبت و لغو سفارش |
| 06-router.py | پیام‌ها، دکمه‌ها، وب‌هوک |
| 07-admin.py | مدیریت |

## تأیید ریکشن
- گروه: دقیق و فردی.
- کانال: از روی افزایش تعداد ریکشن در صفحه‌ی عمومی پست (هویت ریکشن‌دهنده در کانال معلوم نیست).
- کانال/گروه باید عمومی باشد.
