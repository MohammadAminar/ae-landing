from django.db import migrations


def reset_prices_and_seed_faqs(apps, schema_editor):
    Product = apps.get_model("landing", "Product")
    # Clear fake copied prices from all existing products
    Product.objects.all().update(price=None)

    FAQ = apps.get_model("landing", "FAQ")
    # Create initial FAQs with neutral answers where warranty/shipping/exchange answers are [متن سیاست فروشگاه]
    initial_faqs = [
        (
            "شرایط و رویه گارانتی کالاهای دیجیتال چگونه است؟",
            "[متن سیاست فروشگاه]",
            1,
        ),
        (
            "شیوه‌ها و زمان‌بندی ارسال کالا به چه صورت است؟",
            "[متن سیاست فروشگاه]",
            2,
        ),
        (
            "شرایط مهلت تست و تعویض کالا در عصر ارتباط چیست؟",
            "[متن سیاست فروشگاه]",
            3,
        ),
        (
            "نحوه دریافت مشاوره تخصصی قبل از خرید چگونه است؟",
            "کافیست فرم مشاوره انتهای صفحه را تکمیل نمایید یا از طریق اطلاعات تماس با کارشناسان ما ارتباط برقرار فرمایید.",
            4,
        ),
        (
            "آیا امکان استعلام قیمت لحظه‌ای یا تامین مدل‌های دیگر وجود دارد؟",
            "بله؛ می‌توانید از طریق ثبت نام کالا در فرم مشاوره یا تماس با فروشگاه، قیمت روز کالای مدنظر را استعلام فرمایید.",
            5,
        ),
    ]

    for question, answer, order in initial_faqs:
        FAQ.objects.get_or_create(
            question=question,
            defaults={"answer": answer, "order": order, "is_active": True},
        )

    SiteSettings = apps.get_model("landing", "SiteSettings")
    # Ensure a single empty SiteSettings instance exists
    SiteSettings.objects.get_or_create(id=1)


class Migration(migrations.Migration):

    dependencies = [
        ("landing", "0005_faq_sitesettings_testimonial_remove_product_colors_and_more"),
    ]

    operations = [
        migrations.RunPython(reset_prices_and_seed_faqs, reverse_code=migrations.RunPython.noop),
    ]
