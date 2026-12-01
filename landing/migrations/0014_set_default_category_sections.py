from django.db import migrations


def set_category_sections(apps, schema_editor):
    Category = apps.get_model("landing", "Category")
    configs = {
        "mobilephone": {
            "show_section": True,
            "section_order": 1,
            "section_title": "گوشی موبایل",
        },
        "game-console": {
            "show_section": True,
            "section_order": 2,
            "section_title": "کنسول بازی",
        },
        "mobile-accessories": {
            "show_section": True,
            "section_order": 3,
            "section_title": "لوازم جانبی موبایل و کامپیوتر",
        },
    }

    for slug, data in configs.items():
        Category.objects.filter(slug=slug).update(
            show_section=data["show_section"],
            section_order=data["section_order"],
            section_title=data["section_title"],
        )


def reverse_category_sections(apps, schema_editor):
    Category = apps.get_model("landing", "Category")
    Category.objects.filter(slug__in=["mobilephone", "game-console", "mobile-accessories"]).update(
        show_section=False,
        section_order=0,
        section_title="",
    )


class Migration(migrations.Migration):

    dependencies = [
        ('landing', '0013_category_category_url_category_section_order_and_more'),
    ]

    operations = [
        migrations.RunPython(set_category_sections, reverse_category_sections),
    ]
