import io
import urllib.error
import urllib.request
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from landing.importer import normalize_product_image
from landing.models import Product

CDN_STUDIO_MAPPING = {
    # 1. Phones (verified Samsung/Xiaomi/iPhone mappings)
    "demo-samsung-galaxy-a55": "https://cdn2.mobit.ir/mobit/product/36560/68dbda01c0e07.webp?w=800&h=800",
    "demo-xiaomi-redmi-note-13": "https://cdn2.mobit.ir/mobit/product/38163/69abd235237d2.webp?w=800&h=800",
    "demo-xiaomi-poco-x6": "https://cdn2.mobit.ir/mobit/product/41421/6a76f1932a8e9.webp?w=800&h=800",
    "demo-apple-iphone-15": "https://cdn2.mobit.ir/mobit/product/43663/d6e99f26d1a1c93d7062f552eb1b51d8.jpg?w=800&h=800",
    # 2. Game Consoles (verified PS5/Xbox + Group 5 console/controller URLs)
    "demo-sony-playstation-5-slim": "https://cdn2.mobit.ir/mobit/product/37492/69568b111a795.webp?w=800&h=800",
    "demo-microsoft-xbox-series-s": "https://cdn2.mobit.ir/mobit/product/22200/61b82dcfed635.webp?w=800&h=800",
    "demo-nintendo-switch-oled": "https://cdn2.mobit.ir/mobit/product/20262/60a22a52bdfa5.webp?w=800&h=800",
    "demo-sony-dualsense": "https://cdn2.mobit.ir/mobit/product/44724/a4c8d650ed65b4067b5ff7b78a19193e.jpg?w=800&h=800",
    # 3. Accessories (verified Anker powerbank + AirPods + Headphones + Adapter)
    "demo-sony-wh-1000xm5": "https://cdn2.mobit.ir/mobit/product/41875/e262d62968d4264fbb1a07654c6dcc7d.png?w=800&h=800",
    "demo-anker-powerbank-10000mah": "https://cdn2.mobit.ir/mobit/product/41914/8efd5790bef3432319a5174e888b034c.png?w=800&h=800",
    "demo-samsung-wall-charger-25w": "https://cdn2.mobit.ir/mobit/product/41848/3ca0c6539035ca2b919b9c90d4828294.png?w=800&h=800",
    "demo-apple-airpods-pro-2": "https://cdn2.mobit.ir/mobit/product/33075/670cd62b29866.webp?w=800&h=800",
}

# Verified extra CDN URLs grouped by category for future/additional products:
# - Phones: 43853/63cbbbee009946319b7f2a0435fefd6c.jpg, 41421/6a76f1932a8e9.webp
# - Mobile Accessories: 41848/3ca0c6539035ca2b919b9c90d4828294.png, 38506/69fb1aceaecf6.webp, 37816/696e1961440f2.webp, 43622/a4aca170cd7b518f8dcc98ea36b7181b.jpg
# - Powerbanks: 41915/206a149c58533ee1a832ddcb6d52330c.png, 44776/1a9d483c4df6d8bc1cf442311713d595.webp, 45388/3887ca53a84c36e9b2aa386053834842.jpg, 39811/6a6483c167ee2.webp
# - Consoles/Controllers: 44721/d77abd920304c0d241a6cea97ee2900f.png, 41479/6a8c01e738f08.webp, 41552/6a8bf52e0d233.webp
# - Headphones/Earbuds: 42131/cb3fac31429317c61ad6a5260d714451.jpg, 41875/e262d62968d4264fbb1a07654c6dcc7d.png, 21662/616169c1b3702.webp
# - Smartwatches: 43546/28cbcc5ea66e9da19759081c42859f27.jpeg, 41862/42375fdb530a16efe8784ce9826563be.png, 45419/0e55f0f799876a62f46065099873499a.jpg, 36628/68e283389b920.webp, 38681/6a0e97085591a.webp, 38655/6a0bfa70265da.webp
# - Smart Gadgets: 41400/6a746061a05d7.webp, 41623/6a9c0ecd4aca6.webp, 43510/6869e861a8b776275071a3ec5dfd55d7.jpg, 40207/6a4ddf5570c7e.webp, 41223/6a6d91c35b24a.webp


class Command(BaseCommand):
    help = (
        "دانلود تصاویر استودیویی محصولات از CDN (مثل cdn2.mobit.ir) و نرمال‌سازی آن‌ها به فرمت WebP لوکال، "
        "یا اتصال لینک مستقیم CDN به مدل Product جهت نمایش بی‌واسطه در مرورگر."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--slug",
            type=str,
            default=None,
            help="نامک (slug) محصول خاص جهت دانلود یا اتصال لینک.",
        )
        parser.add_argument(
            "--use-cdn",
            action="store_true",
            help="صرفاً تنظیم image_url و حذف فایل لوکال جهت لود بی‌واسطه از CDN در مرورگر کاربر.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="دانلود و بازنویسی تصویر حتی در صورتی که تصویر لوکال قبلاً وجود داشته باشد.",
        )

    def handle(self, *args, **options):
        target_slug = options.get("slug")
        use_cdn_only = options.get("use_cdn")
        force = options.get("force")

        # 1. Populate mapping for any matching product
        products_qs = Product.objects.all()
        if target_slug:
            products_qs = products_qs.filter(slug=target_slug)

        for prod in products_qs:
            if prod.slug in CDN_STUDIO_MAPPING and (not prod.image_url or use_cdn_only or force):
                mapped_url = CDN_STUDIO_MAPPING[prod.slug]
                if prod.image_url != mapped_url:
                    prod.image_url = mapped_url
                    prod.save(update_fields=["image_url"])

        # 2. Iterate products with image_url
        candidates = list(products_qs.exclude(image_url="").order_by("id"))
        if not candidates:
            self.stdout.write(self.style.WARNING("هیچ محصولی با image_url جهت دانلود یافت نشد."))
            return

        self.stdout.write(f"تعداد {len(candidates)} محصول با لینک CDN جهت پردازش یافت شد.")

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "image/webp,image/apng,image/*,*/*;q=0.8",
        }

        downloaded_count = 0
        cdn_linked_count = 0

        for prod in candidates:
            url = prod.image_url
            if use_cdn_only:
                if prod.image:
                    prod.image = None
                    prod.save(update_fields=["image"])
                cdn_linked_count += 1
                self.stdout.write(f"✓ [{prod.title}]: لینک مستقیم CDN فعال شد ({url}).")
                continue

            if prod.image and not force:
                self.stdout.write(f"- [{prod.title}]: تصویر لوکال قبلاً ثبت شده است (استفاده از --force جهت بازنویسی).")
                continue

            self.stdout.write(f"در حال دانلود تصویر برای «{prod.title}» از CDN: {url} ...")
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=8) as response:
                    raw_bytes = response.read()

                webp_bytes, warnings = normalize_product_image(raw_bytes)
                prod.image.save(f"{prod.slug}.webp", ContentFile(webp_bytes), save=True)
                downloaded_count += 1
                self.stdout.write(self.style.SUCCESS(f"✓ تصویر «{prod.title}» با موفقیت دانلود، نرمال‌سازی و ذخیره شد."))
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, Exception) as err:
                self.stdout.write(
                    self.style.WARNING(
                        f"هشدار: ارتباط شبکه با CDN برقرار نشد ({err}). "
                        f"تصویر لوکال پاکسازی شد تا مرورگر کاربر مستقیماً تصویر را از CDN بارگذاری کند."
                    )
                )
                if prod.image:
                    prod.image = None
                    prod.save(update_fields=["image"])
                cdn_linked_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"پایان عملیات: {downloaded_count} تصویر دانلود و به WebP تبدیل شد، "
                f"{cdn_linked_count} تصویر جهت بارگذاری مستقیم از CDN در مرورگر تنظیم گردید."
            )
        )
