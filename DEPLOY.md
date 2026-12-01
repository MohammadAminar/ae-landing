# چک‌لیست استقرار در محیط پروداکشن (Production Deployment Checklist)

پیش از انتشار و دیپلوی فروشگاه اینترنتی **عصر ارتباط** در سرور عملیاتی (Production)، کلیه مراحل و الزامات زیر باید به ترتیب بررسی و تایید شوند:

---

## ۱. پاکسازی کامل داده‌های آزمایشی و ساختگی (Demo Products Gate) 🚨

> [!CAUTION]
> **شرط حیاتی:** سیستم بررسی سلامت دیپلوی (`check --deploy`) در صورت وجود حتی یک محصول با نشان دمو (`is_demo=True`) فوراً با خطای بحرانی `landing.E001` متوقف شده و از استقرار جلوگیری می‌کند.

1. اجرای پاکسازی داده‌های دمو:
   ```bash
   python manage.py seed_demo_products --clear
   ```
2. تایید عدم وجود هرگونه داده آزمایشی در پایگاه داده:
   ```bash
   python manage.py check --deploy
   ```
   در صورت وجود محصولات دمو، خطای زیر ظاهر شده و فرایند متوقف می‌شود:
   ```text
   ERRORS:
   ?: (landing.E001) محصولات آزمایشی (is_demo=True) در دیتابیس وجود دارند. این محصولات فقط برای تست محلی هستند و قبل از دیپلوی در محیط پروداکشن باید پاکسازی شوند.
       HINT: دستور 'python manage.py seed_demo_products --clear' را برای حذف محصولات آزمایشی اجرا فرمایید.
   ```

---

## ۲. متغیرهای محیطی امنیتی (Environment Variables)

- [ ] `DEBUG=False`
- [ ] `SECRET_KEY`: کلید اختصاصی قوی، تصادفی و حداقل ۵۰ کاراکتر
- [ ] `ALLOWED_HOSTS`: دامنه‌های رسمی فروشگاه (مثال: `asreertebat.com,www.asreertebat.com`)
- [ ] `CSRF_TRUSTED_ORIGINS`: آدرس‌های معتبر با پروتکل HTTPS (مثال: `https://asreertebat.com`)
- [ ] `TRUSTED_PROXY_HEADER`: تنظیم هدر امنیتی ارائه‌دهنده CDN/Reverse Proxy در صورت استفاده (مانند `HTTP_CF_CONNECTING_IP`)
- [ ] `SECURE_SSL_REDIRECT=True` (مگر در شرایطی که لودبالانسر بالادستی ریدایرکت HTTPS را انجام دهد)

---

## ۳. اجرای مایگریشن‌ها و آماده‌سازی فایل‌های استاتیک

```bash
# اعمال کلیه مایگریشن‌های دیتابیس
python manage.py migrate

# تجمیع فایل‌های استاتیک
python manage.py collectstatic --noinput
```

---

## ۴. بررسی نهایی استقرار (Production Readiness Check)

دستور زیر را با متغیرهای محیطی پروداکشن اجرا کنید:

```bash
DEBUG=False \
SECRET_KEY="production-secret-key-that-is-very-long-and-secure-at-least-50-characters" \
ALLOWED_HOSTS="asreertebat.com" \
SECURE_SSL_REDIRECT=True \
SESSION_COOKIE_SECURE=True \
CSRF_COOKIE_SECURE=True \
SECURE_HSTS_SECONDS=31536000 \
python manage.py check --deploy
```

خروجی مورد انتظار:
```text
System check identified no issues (0 silenced).
```
اگر هر محصول دمو وجود داشته باشد، بررسی با خطای `landing.E001` ناموفق خواهد بود.
