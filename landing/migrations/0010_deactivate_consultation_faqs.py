from django.db import migrations


def deactivate_consultation_faqs(apps, schema_editor):
    FAQ = apps.get_model("landing", "FAQ")
    for faq in FAQ.objects.all():
        if faq.answer and ("فرم" in faq.answer or "مشاوره" in faq.answer):
            faq.is_active = False
            faq.save(update_fields=["is_active"])


def reverse_code(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('landing', '0009_product_buy_url_product_sort_order_and_more'),
    ]

    operations = [
        migrations.RunPython(deactivate_consultation_faqs, reverse_code),
    ]
