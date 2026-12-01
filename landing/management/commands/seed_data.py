from django.core.management.base import BaseCommand
from landing.models import Category, SiteSettings


class Command(BaseCommand):
    help = "Seeds initial database structure: 5 categories and an empty SiteSettings row"

    def handle(self, *args, **options):
        self.stdout.write("Seeding database structure for Asre Ertebat...")

        # 1. Five Categories (names and slugs as currently used)
        cat_configs = [
            ("گوشی موبایل", "MobilePhone", "mobilephone", "📱", 1, True, "گوشی موبایل", 1),
            ("لپ‌تاپ و کامپیوتر", "computer devices", "computer-devices", "💻", 2, False, "", 0),
            ("ساعت هوشمند", "Smart watch", "smart-watch", "⌚", 3, False, "", 0),
            ("کنسول بازی", "Game console", "game-console", "🎮", 4, True, "کنسول بازی", 2),
            ("لوازم جانبی دیجیتال", "digital accessories", "mobile-accessories", "🎧", 5, True, "لوازم جانبی موبایل و کامپیوتر", 3),
        ]

        for name, name_en, slug, icon, order, show_sec, sec_title, sec_order in cat_configs:
            Category.objects.update_or_create(
                slug=slug,
                defaults={
                    "name": name,
                    "name_en": name_en,
                    "icon": icon,
                    "order": order,
                    "show_section": show_sec,
                    "section_title": sec_title,
                    "section_order": sec_order,
                },
            )

        self.stdout.write(f"Configured {len(cat_configs)} categories.")

        # 2. Empty SiteSettings row (all fields empty and all trust toggles off)
        settings_obj = SiteSettings.get_solo()
        settings_obj.phone = ""
        settings_obj.whatsapp = ""
        settings_obj.address = ""
        settings_obj.email = ""
        settings_obj.working_hours = ""
        settings_obj.enamad_html = ""
        settings_obj.hero_image = None
        settings_obj.shop_url = ""
        settings_obj.about_text = ""
        settings_obj.about_image = None
        settings_obj.trust_consultation_enabled = False
        settings_obj.trust_consultation_title = ""
        settings_obj.trust_consultation_text = ""
        settings_obj.trust_shipping_enabled = False
        settings_obj.trust_shipping_title = ""
        settings_obj.trust_shipping_text = ""
        settings_obj.trust_invoice_enabled = False
        settings_obj.trust_invoice_title = ""
        settings_obj.trust_invoice_text = ""
        settings_obj.trust_inquiry_enabled = False
        settings_obj.trust_inquiry_title = ""
        settings_obj.trust_inquiry_text = ""
        settings_obj.save()

        self.stdout.write("Configured empty SiteSettings row.")
        self.stdout.write(self.style.SUCCESS("Successfully seeded initial structure!"))
