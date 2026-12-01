from django.core.checks import Error, register, Tags
from django.db import connection


@register(Tags.security, deploy=True)
def check_no_demo_products_in_production(app_configs, **kwargs):
    """
    Production readiness check:
    Fails if any is_demo=True product exists in the database.
    """
    errors = []
    try:
        table_names = connection.introspection.table_names()
        if "landing_product" in table_names:
            from landing.models import Product

            if Product.objects.filter(is_demo=True).exists():
                errors.append(
                    Error(
                        "محصولات آزمایشی (is_demo=True) در دیتابیس وجود دارند. این محصولات فقط برای تست محلی هستند و قبل از دیپلوی در محیط پروداکشن باید پاکسازی شوند.",
                        hint="دستور 'python manage.py seed_demo_products --clear' را برای حذف محصولات آزمایشی اجرا فرمایید.",
                        id="landing.E001",
                    )
                )
    except Exception:
        pass
    return errors
