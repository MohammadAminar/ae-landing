import os
from django.core.management.base import BaseCommand
from landing.models import (
    Product, Brand, FAQ, Testimonial, SpecialOffer, Article, Banner
)

# Seed items defined in seed_data.py and early seed migrations
SEED_PRODUCT_SLUGS = {
    "honor-choice-watch-2i",
    "honor-choice-mini-speaker",
    "anker-soundcore-r60i-nc",
    "porodo-piano-solar-powerbank-20000",
    "tch-hd1-3d-hero1-smartwatch",
    "green-lion-earbuds-4-g1",
    "hadron-universal-adapter-a10",
    "hadron-p103-smart-timer-adapter",
    "samsung-25w-adapter-ep-t2510",
    "apple-20w-usb-c-power-adapter",
    "xiaomi-poco-m7-256gb",
    "samsung-galaxy-a55-5g-256gb",
    "sony-playstation-5-slim-1tb",
    "asus-rog-strix-g16-i7-rtx4060",
    "apple-ipad-10th-gen-64gb",
    "green-lion-voltix-10000mah",
}

SEED_BANNER_TITLES = {
    "پیشنهادهای شگفت‌انگیز عصر ارتباط",
    "انواع ساعت هوشمند و مچ‌بند دیجیتال",
    "طرح‌های خرید کالای دیجیتال در عصر ارتباط",
    "بررسی و استعلام قیمت جدیدترین گوشی‌های موبایل",
    "مشاوره تخصصی کالای دیجیتال",
    "استعلام قیمت روز انواع گوشی موبایل",
    "لوازم جانبی موبایل و کامپیوتر",
    "انواع پاوربانک با ظرفیت‌های متنوع",
    "ساعت هوشمند با تنوع مدل‌ها",
    "استعلام قیمت انواع کالای دیجیتال",
}

SEED_ARTICLE_SLUGS = {
    "best-smartphones-under-30-million-guide",
    "apple-watch-vs-galaxy-watch-honor-comparison",
    "how-to-buy-installments-asreertebat-guide",
}

SEED_BRAND_SLUGS = {
    "apple", "samsung", "xiaomi", "asus", "sony", "honor", "anker", "hadron"
}

SEED_FAQ_QUESTIONS = {
    "شرایط و رویه گارانتی کالاهای دیجیتال چگونه است؟",
    "شیوه‌ها و زمان‌بندی ارسال کالا به چه صورت است؟",
    "شرایط مهلت تست و تعویض کالا در عصر ارتباط چیست؟",
    "نحوه دریافت مشاوره تخصصی قبل از خرید چگونه است؟",
    "آیا امکان استعلام قیمت لحظه‌ای یا تامین مدل‌های دیگر وجود دارد؟",
}


class Command(BaseCommand):
    help = (
        "Cleanup leftover seed content from seed_data.py. "
        "Defaults to --dry-run. Use --apply to execute deletion."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Execute the deletion. If omitted, command runs in --dry-run mode.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate cleanup and print what would be deleted without making changes (default).",
        )

    def handle(self, *args, **options):
        apply_mode = options.get("apply", False)
        dry_run = not apply_mode or options.get("dry_run", False)

        mode_str = "حالت آزمایشی (DRY-RUN - هیچ تغییری اعمال نمی‌شود)" if dry_run else "حالت اجرایی (APPLY - حذف قطعی)"
        self.stdout.write("=" * 80)
        self.stdout.write(f"پاکسازی محتوای بجامانده از seed_data: {mode_str}")
        self.stdout.write("=" * 80)

        # 1. Target Products (strictly seed products, never demo products or admin-created ones)
        products_to_delete = Product.objects.filter(slug__in=SEED_PRODUCT_SLUGS).exclude(
            brand="برند نمونه"
        ).exclude(slug__startswith="demo-product-")

        # 2. Target Articles
        articles_to_delete = Article.objects.filter(slug__in=SEED_ARTICLE_SLUGS)

        # 3. Target Banners
        banners_to_delete = Banner.objects.filter(title__in=SEED_BANNER_TITLES)

        # 4. Target Brands
        brands_to_delete = Brand.objects.filter(slug__in=SEED_BRAND_SLUGS)

        # 5. Target FAQs
        faqs_to_delete = FAQ.objects.filter(question__in=SEED_FAQ_QUESTIONS)

        # 6. Target Testimonials (if any from seed, currently none)
        testimonials_to_delete = Testimonial.objects.filter(
            name__in=["کاربر نمونه", "مشتری نمونه"]
        )

        # Print Details
        self.stdout.write(f"\n۱. محصولات قدیمی seed_data (تعداد: {products_to_delete.count()}):")
        media_files_to_remove = []
        for p in products_to_delete:
            img_info = "بدون تصویر"
            if p.image:
                img_info = f"فایل تصویر: {p.image.name}"
                if hasattr(p.image, "path") and os.path.isfile(p.image.path):
                    media_files_to_remove.append(p.image.path)
            self.stdout.write(f"   [ID {p.id:3d}] ({p.slug}) {p.brand} - {p.title} | {img_info}")

        self.stdout.write(f"\n۲. مقالات مجله seed_data (تعداد: {articles_to_delete.count()}):")
        for a in articles_to_delete:
            img_info = "بدون تصویر"
            if a.image:
                img_info = f"فایل تصویر: {a.image.name}"
                if hasattr(a.image, "path") and os.path.isfile(a.image.path):
                    media_files_to_remove.append(a.image.path)
            self.stdout.write(f"   [ID {a.id:3d}] ({a.slug}) {a.title} | {img_info}")

        self.stdout.write(f"\n۳. بنرها و اسلایدرهای seed_data (تعداد: {banners_to_delete.count()}):")
        for b in banners_to_delete:
            self.stdout.write(f"   [ID {b.id:3d}] [{b.banner_type}] {b.title}")

        self.stdout.write(f"\n۴. برندهای نمونه seed_data (تعداد: {brands_to_delete.count()}):")
        for br in brands_to_delete:
            self.stdout.write(f"   [ID {br.id:3d}] ({br.slug}) {br.name} ({br.name_fa})")

        self.stdout.write(f"\n۵. سوالات متداول اولیه seed_data (تعداد: {faqs_to_delete.count()}):")
        for f in faqs_to_delete:
            self.stdout.write(f"   [ID {f.id:3d}] {f.question}")

        self.stdout.write(f"\n۶. نظرات مشتریان seed_data (تعداد: {testimonials_to_delete.count()}):")
        for t in testimonials_to_delete:
            self.stdout.write(f"   [ID {t.id:3d}] {t.name}")

        self.stdout.write(f"\n۷. فایل‌های مدیا وابسته شناسایی شده برای حذف (تعداد: {len(media_files_to_remove)}):")
        for mf in media_files_to_remove:
            self.stdout.write(f"   • {mf}")

        # Summary counts
        total_rows = (
            products_to_delete.count()
            + articles_to_delete.count()
            + banners_to_delete.count()
            + brands_to_delete.count()
            + faqs_to_delete.count()
            + testimonials_to_delete.count()
        )

        self.stdout.write("\n" + "=" * 80)
        self.stdout.write(f"مجموع رکوردهای کاندید حذف: {total_rows}")
        self.stdout.write(f"مجموع فایل‌های رسانه‌ای کاندید حذف: {len(media_files_to_remove)}")
        self.stdout.write("جدول‌های مصون از حذف: Category (دسته‌بندی‌ها), Page (برگه‌ها), SiteSettings (تنظیمات), ConsultationRequest (درخواست‌ها), محصولات demo.")
        self.stdout.write("=" * 80)

        if dry_run:
            self.stdout.write(
                self.style.WARNING(
                    "\n[DRY-RUN] این یک اجرای آزمایشی بود و هیچ رکوردی از دیتابیس یا فایل مدیا حذف نشد.\n"
                    "برای اعمال حذف نهایی دستور زیر را اجرا کنید:\n"
                    "python manage.py cleanup_seed_content --apply"
                )
            )
        else:
            self.stdout.write(self.style.NOTICE("\nدر حال اعمال حذف قطعی..."))

            # Delete media files from disk
            deleted_files = 0
            for mf in media_files_to_remove:
                try:
                    if os.path.isfile(mf):
                        os.remove(mf)
                        deleted_files += 1
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f"خطا در حذف فایل {mf}: {e}"))

            # Delete DB records
            p_cnt = products_to_delete.delete()[0]
            a_cnt = articles_to_delete.delete()[0]
            b_cnt = banners_to_delete.delete()[0]
            br_cnt = brands_to_delete.delete()[0]
            f_cnt = faqs_to_delete.delete()[0]
            t_cnt = testimonials_to_delete.delete()[0]

            self.stdout.write(
                self.style.SUCCESS(
                    f"حذف با موفقیت انجام شد: {p_cnt} محصول، {a_cnt} مقاله، {b_cnt} بنر، "
                    f"{br_cnt} برند، {f_cnt} پرسش متداول، {t_cnt} نظر مشتری، و {deleted_files} فایل مدیا."
                )
            )
