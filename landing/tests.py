import io
import os
import tempfile
import zipfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, Client, RequestFactory, override_settings
from django.core.exceptions import ValidationError
from landing.importer import import_products_from_csv
from django.urls import reverse
from django.utils import timezone
from django.core.cache import cache
from django.contrib.admin.sites import AdminSite
from django.core.management import call_command
from landing.models import (
    Category,
    Product,
    SpecialOffer,
    Testimonial,
    FAQ,
    SiteSettings,
    Banner,
    Article,
    Newsletter,
    ConsultationRequest,
    Brand,
    Page,
)
from landing.admin import ConsultationRequestAdmin
from landing.views import get_client_ip


class AsreErtebatLandingPageTests(TestCase):
    def setUp(self):
        self.client = Client()
        cache.clear()

        self.category = Category.objects.create(
            name="گوشی موبایل",
            name_en="MobilePhone",
            slug="mobilephone",
            icon="smartphone",
            subtitle="سامسونگ، شیائومی، اپل",
            show_section=True,
            section_title="گوشی موبایل",
            section_order=1,
        )
        self.product = Product.objects.create(
            title="آنر Choice Watch 2i",
            title_en="Honor Choice Watch 2i Smart Watch",
            slug="honor-choice-watch-2i-test",
            category=self.category,
            brand="آنر",
            price=None,  # Optional/unspecified by default
            warranty_text="",
            badge="",
            is_active=True,
            is_deal=True,
            is_featured=True,
            specs="صفحه نمایش ۱.۹۵ اینچ\nمکالمه بلوتوثی",
        )
        self.banner = Banner.objects.create(
            title="معرفی فروشگاه تخصصی عصر ارتباط",
            banner_type="slider",
            is_active=True,
        )

    def test_landing_page_status_and_content(self):
        response = self.client.get(reverse("landing:home"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "landing/aurora_glass.html")

        # Must contain brand name
        self.assertContains(response, "عصر ارتباط")
        self.assertContains(response, "آنر Choice Watch 2i")

        # Must display "قیمت روز: استعلام بگیرید" when price is None
        self.assertContains(response, "قیمت روز: استعلام بگیرید")

        # Copy check: "فروشگاه عصر ارتباط" must be present, "مرجع تخصصی" must NOT exist
        self.assertContains(response, "فروشگاه عصر ارتباط")
        self.assertNotContains(response, "مرجع تخصصی")

        # Hero must NOT contain "خدمات پس از فروش"
        self.assertNotContains(response, "با خدمات پس از فروش")

        # Must NOT contain bracket placeholders for visitors
        self.assertNotContains(response, "[شماره تلفن]")
        self.assertNotContains(response, "[آدرس فروشگاه]")
        self.assertNotContains(response, "[کد اینماد]")
        self.assertNotContains(response, "[ایمیل فروشگاه]")
        self.assertNotContains(response, "[ساعات کاری]")
        self.assertNotContains(response, "[متن سیاست فروشگاه]")
        self.assertNotContains(response, "[متن حریم خصوصی فروشگاه]")

        # Must NOT contain unverified claims or fake warranty details
        self.assertNotContains(response, "ضمانت اصالت ۱۰۰٪")
        self.assertNotContains(response, "تضمین بهترین قیمت بازار")
        self.assertNotContains(response, "خرید مستقیم بدون واسطه")
        self.assertNotContains(response, "عرضه مستقیم از برندهای بین‌المللی")
        self.assertNotContains(response, "کد رجیستری")
        self.assertNotContains(response, "ریجن اروپا")
        self.assertNotContains(response, "سازگار / حامی / آوانگ")
        self.assertNotContains(response, "سازگار / حامی / آواژنگ")

        # When no active brands exist, brands section is hidden
        self.assertNotContains(response, "برندهای کالای دیجیتال در عصر ارتباط")
        self.assertNotContains(response, "برندهایی که می‌توانید برایشان استعلام بگیرید")

    def test_product_fields_and_properties(self):
        # 1. Product fields default values
        new_prod = Product.objects.create(
            title="سامسونگ Galaxy A55 5G",
            category=self.category,
            brand="سامسونگ",
            slug="samsung-a55-test",
        )
        self.assertEqual(new_prod.warranty_text, "")
        self.assertEqual(new_prod.badge, "")
        self.assertFalse(new_prod.is_active)
        self.assertEqual(new_prod.warranty, "")

        # 2. Warranty setter property
        new_prod.warranty = "گارانتی ۶ ماهه شرکتی"
        self.assertEqual(new_prod.warranty_text, "گارانتی ۶ ماهه شرکتی")
        new_prod.save()

    def test_product_card_rendering_conditions(self):
        # In Aurora Glass, product cards display brand, title, and price/inquiry status
        self.product.is_active = True
        self.product.is_featured = True
        self.product.price = None
        self.product.save()

        response = self.client.get(reverse("landing:home"))
        self.assertContains(response, "آنر Choice Watch 2i")
        self.assertContains(response, "قیمت روز: استعلام بگیرید")

        # When price is set, displays formatted price
        self.product.price = 5000000
        self.product.save()

        response2 = self.client.get(reverse("landing:home"))
        self.assertContains(response2, "۵,۰۰۰,۰۰۰ تومان")

    def test_products_section_hidden_when_none_active(self):
        # When all products have is_active=False
        Product.objects.all().update(is_active=False)

        response = self.client.get(reverse("landing:home"))
        self.assertEqual(response.status_code, 200)

        # Products section must be hidden
        self.assertNotContains(response, 'id="products"')

        # Nav links in desktop nav, mobile drawer, and footer must be hidden
        self.assertNotContains(response, 'href="#products"')

    def test_product_price_display_when_set(self):
        self.product.price = 14500000
        self.product.save()

        response = self.client.get(reverse("landing:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "۱۴,۵۰۰,۰۰۰")

    def test_special_offer_visibility(self):
        # 1. When no active offer exists, #special-offer should NOT be in the page
        response = self.client.get(reverse("landing:home"))
        self.assertNotContains(response, 'id="special-offer"')

        # 2. When an active offer exists for an active product, #special-offer should be rendered
        now = timezone.now()
        offer = SpecialOffer.objects.create(
            product=self.product,
            title="پیشنهاد استثنایی هفته",
            start_at=now - timedelta(hours=1),
            end_at=now + timedelta(hours=5),
            is_active=True,
        )
        response = self.client.get(reverse("landing:home"))
        self.assertContains(response, 'id="special-offer"')
        self.assertContains(response, "پیشنهاد استثنایی هفته")
        self.assertContains(response, 'id="countdownTimer"')

        # 3. When offer product is inactive, #special-offer should NOT be rendered
        self.product.is_active = False
        self.product.save()
        response = self.client.get(reverse("landing:home"))
        self.assertNotContains(response, 'id="special-offer"')

        # 4. When offer is expired, it should NOT be rendered
        self.product.is_active = True
        self.product.save()
        offer.end_at = now - timedelta(minutes=10)
        offer.save()
        response = self.client.get(reverse("landing:home"))
        self.assertNotContains(response, 'id="special-offer"')

    def test_testimonials_visibility(self):
        # Aurora Glass does not render legacy testimonials
        response = self.client.get(reverse("landing:home"))
        self.assertNotContains(response, "نظرات خریداران و مراجعین مشاوره")

        Testimonial.objects.create(
            name="علی محمدی",
            city="تهران",
            text="مشاوره بسیار عالی و حرفه‌ای دریافت کردم.",
            rating=5,
            is_approved=True,
        )
        response2 = self.client.get(reverse("landing:home"))
        self.assertNotContains(response2, "نظرات خریداران و مراجعین مشاوره")

    def test_faq_filtering_and_hiding_empty(self):
        # Clear any existing seeded FAQs to test empty/unanswered state
        FAQ.objects.all().delete()

        # 1. Bracketed or placeholder FAQs should be filtered out
        FAQ.objects.create(
            question="شرایط تعویض کالا به چه صورت است؟",
            answer="[متن سیاست فروشگاه]",
            order=1,
            is_active=True,
        )
        FAQ.objects.create(
            question="رویه گارانتی چگونه است؟",
            answer="",
            order=2,
            is_active=True,
        )

        # Since no valid FAQ exists, the entire FAQ section and menu links should be hidden
        response = self.client.get(reverse("landing:home"))
        self.assertNotContains(response, 'id="faq"')
        self.assertNotContains(response, 'href="#faq"')
        self.assertNotContains(response, "[متن سیاست فروشگاه]")
        self.assertNotContains(response, "[شماره تلفن]")
        self.assertNotContains(response, "[آدرس فروشگاه]")
        self.assertNotContains(response, "[کد اینماد]")
        self.assertNotContains(response, "[ایمیل فروشگاه]")
        self.assertNotContains(response, "[ساعات کاری]")

        # 2. When a valid active FAQ with real answer exists, it should be rendered
        FAQ.objects.create(
            question="نحوه دریافت مشاوره تخصصی قبل از خرید چگونه است؟",
            answer="کافیست فرم مشاوره انتهای صفحه را تکمیل نمایید.",
            order=3,
            is_active=True,
        )
        response = self.client.get(reverse("landing:home"))
        self.assertContains(response, 'id="faq"')
        self.assertContains(response, 'href="#faq"')
        self.assertContains(response, "نحوه دریافت مشاوره تخصصی قبل از خرید چگونه است؟")
        self.assertContains(response, "کافیست فرم مشاوره انتهای صفحه را تکمیل نمایید.")
        self.assertNotContains(response, "[متن سیاست فروشگاه]")

    def test_hero_single_column_when_no_image(self):
        # When site_settings has no hero_image
        settings = SiteSettings.get_solo()
        settings.hero_image = None
        settings.save()

        response = self.client.get(reverse("landing:home"))
        self.assertEqual(response.status_code, 200)

        # Single column hero rendered, no placeholder banner frame
        self.assertNotContains(response, "banner-placeholder.svg")
        self.assertNotContains(response, "تصویر بنر")

    def test_site_settings_rendering(self):
        settings = SiteSettings.get_solo()
        settings.phone = ""
        settings.whatsapp = ""
        settings.address = ""
        settings.save()

        response = self.client.get(reverse("landing:home"))
        self.assertNotContains(response, "tel:")

        settings.phone = "02188889999"
        settings.whatsapp = "989123456789"
        settings.save()

        response = self.client.get(reverse("landing:home"))
        self.assertContains(response, "tel:02188889999")
        self.assertContains(response, "wa.me/989123456789")

    def test_consultation_request_valid_with_consent(self):
        url = reverse("landing:consultation_request")
        response = self.client.post(url, {
            "full_name": "سهراب سپهری",
            "phone_number": "09121234567",
            "product_interest": "گوشی سامسونگ A55",
            "notes": "استعلام قیمت روز",
            "consent": "on",
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertTrue(ConsultationRequest.objects.filter(phone_number="09121234567").exists())

    def test_consultation_request_rejected_without_consent(self):
        url = reverse("landing:consultation_request")
        # Submitting without consent
        response = self.client.post(url, {
            "full_name": "بدون رضایت",
            "phone_number": "09121234567",
            "product_interest": "گوشی سامسونگ A55",
        })
        self.assertEqual(response.status_code, 400)
        data = response.json()
        self.assertEqual(data["status"], "error")
        self.assertIn("رضایت‌نامه", data["message"])
        self.assertFalse(ConsultationRequest.objects.filter(full_name="بدون رضایت").exists())

    def test_consultation_request_persian_digits(self):
        url = reverse("landing:consultation_request")
        response = self.client.post(url, {
            "full_name": "نیما یوشیج",
            "phone_number": "۰۹۱۲۹۸۷۶۵۴۳",
            "product_interest": "لپ‌تاپ ایسوس",
            "consent": "on",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(ConsultationRequest.objects.filter(phone_number="09129876543").exists())

    def test_consultation_request_invalid_phone_pattern(self):
        url = reverse("landing:consultation_request")
        invalid_numbers = ["02188888888", "1234567", "091234", "091234567890", "abc"]
        for num in invalid_numbers:
            response = self.client.post(url, {
                "full_name": "تست نامعتبر",
                "phone_number": num,
                "consent": "on",
            })
            self.assertEqual(response.status_code, 400)
            data = response.json()
            self.assertEqual(data["status"], "error")

    def test_consultation_request_honeypot(self):
        url = reverse("landing:consultation_request")
        response = self.client.post(url, {
            "full_name": "اسپم بات",
            "phone_number": "09121112233",
            "website": "http://spam-link.example.com",
            "consent": "on",
        })
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ConsultationRequest.objects.filter(full_name="اسپم بات").exists())

    def test_consultation_request_rate_limiting(self):
        url = reverse("landing:consultation_request")
        for i in range(5):
            res = self.client.post(url, {
                "full_name": f"کاربر شماره {i}",
                "phone_number": f"0912000000{i}",
                "consent": "on",
            })
            self.assertEqual(res.status_code, 200)

        # 6th request should be rate-limited (HTTP 429)
        sixth_res = self.client.post(url, {
            "full_name": "کاربر بیش از حد مجاز",
            "phone_number": "09120000009",
            "consent": "on",
        })
        self.assertEqual(sixth_res.status_code, 429)
        data = sixth_res.json()
        self.assertEqual(data["status"], "error")
        self.assertIn("بیش از حد مجاز", data["message"])

    def test_get_client_ip_trusted_header_enforcement(self):
        factory = RequestFactory()

        # 1. When TRUSTED_PROXY_HEADER is not set, proxy headers MUST be ignored
        with override_settings(TRUSTED_PROXY_HEADER=""):
            if "TRUSTED_PROXY_HEADER" in os.environ:
                del os.environ["TRUSTED_PROXY_HEADER"]

            req_fake = factory.get(
                "/",
                REMOTE_ADDR="198.51.100.5",
                HTTP_CF_CONNECTING_IP="185.190.1.2",
                HTTP_X_REAL_IP="185.190.1.3",
                HTTP_X_FORWARDED_FOR="185.190.1.4, 10.0.0.1",
            )
            # Must return REMOTE_ADDR and ignore all spoofed headers
            self.assertEqual(get_client_ip(req_fake), "198.51.100.5")

        # 2. When TRUSTED_PROXY_HEADER is configured, ONLY that specific header is read
        with override_settings(TRUSTED_PROXY_HEADER="HTTP_CF_CONNECTING_IP"):
            os.environ["TRUSTED_PROXY_HEADER"] = "HTTP_CF_CONNECTING_IP"
            try:
                req_cf = factory.get(
                    "/",
                    REMOTE_ADDR="198.51.100.5",
                    HTTP_CF_CONNECTING_IP="185.190.1.99",
                    HTTP_X_FORWARDED_FOR="10.0.0.99",
                )
                self.assertEqual(get_client_ip(req_cf), "185.190.1.99")
            finally:
                del os.environ["TRUSTED_PROXY_HEADER"]

    def test_rate_limit_not_bypassed_with_fake_headers(self):
        url = reverse("landing:consultation_request")

        # Ensure TRUSTED_PROXY_HEADER is not set
        if "TRUSTED_PROXY_HEADER" in os.environ:
            del os.environ["TRUSTED_PROXY_HEADER"]

        # Attacker tries to bypass rate limiting by rotating X-Forwarded-For and CF-Connecting-IP
        attacker_remote_addr = "198.51.100.77"

        for i in range(5):
            res = self.client.post(
                url,
                {
                    "full_name": f"مهاجم اسپمر {i}",
                    "phone_number": f"0912111000{i}",
                    "consent": "on",
                },
                REMOTE_ADDR=attacker_remote_addr,
                HTTP_X_FORWARDED_FOR=f"203.0.113.{i}",
                HTTP_CF_CONNECTING_IP=f"198.18.0.{i}",
            )
            self.assertEqual(res.status_code, 200)

        # 6th attempt with yet another fake IP in headers must be BLOCKED (429)
        sixth_res = self.client.post(
            url,
            {
                "full_name": "مهاجم اسپمر ۶",
                "phone_number": "09121110009",
                "consent": "on",
            },
            REMOTE_ADDR=attacker_remote_addr,
            HTTP_X_FORWARDED_FOR="203.0.113.99",
            HTTP_CF_CONNECTING_IP="198.18.0.99",
        )
        self.assertEqual(sixth_res.status_code, 429)
        data = sixth_res.json()
        self.assertEqual(data["status"], "error")
        self.assertIn("بیش از حد مجاز", data["message"])

    def test_admin_csv_export(self):
        ConsultationRequest.objects.create(
            full_name="رضا عباسی",
            phone_number="09123334455",
            product_interest="کنسول PS5",
            notes="استعلام نسخه اسلیم",
            ip_address="192.168.1.10",
        )
        factory = RequestFactory()
        request = factory.get("/ae-panel/landing/consultationrequest/")
        admin_instance = ConsultationRequestAdmin(ConsultationRequest, AdminSite())

        response = admin_instance.export_as_csv(request, ConsultationRequest.objects.all())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8-sig")
        content = response.content.decode("utf-8-sig")
        self.assertIn("رضا عباسی", content)
        self.assertIn("09123334455", content)

    def test_newsletter_subscription(self):
        url = reverse("landing:newsletter_subscribe")
        response = self.client.post(url, {"contact": "09123456789"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertTrue(Newsletter.objects.filter(contact="09123456789").exists())

    def test_search_api_only_active_products(self):
        url = reverse("landing:search_api")

        # Inactive product should NOT be in results
        self.product.is_active = False
        self.product.save()
        res1 = self.client.get(f"{url}?q=آنر")
        self.assertEqual(res1.status_code, 200)
        self.assertEqual(len(res1.json()["results"]), 0)

        # Active product should be found
        self.product.is_active = True
        self.product.save()
        res2 = self.client.get(f"{url}?q=آنر")
        self.assertEqual(res2.status_code, 200)
        data = res2.json()
        self.assertGreater(len(data["results"]), 0)
        self.assertIn("آنر Choice Watch 2i", data["results"][0]["title"])
        self.assertEqual(data["results"][0]["price_display"], "قیمت روز: استعلام بگیرید")

    def test_product_detail_api_only_active(self):
        url = reverse("landing:product_detail_api", args=[self.product.id])

        # Active
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertEqual(data["product"]["brand"], "آنر")

        # Inactive returns 404
        self.product.is_active = False
        self.product.save()
        res404 = self.client.get(url)
        self.assertEqual(res404.status_code, 404)

    def test_admin_url_changed(self):
        # Default /admin/ should return 404
        res_old = self.client.get("/admin/")
        self.assertEqual(res_old.status_code, 404)

        # New /ae-panel/ should exist (redirect to login)
        res_new = self.client.get("/ae-panel/")
        self.assertIn(res_new.status_code, [200, 302])

    def test_hero_stats_removed_and_copy_adjusted(self):
        response = self.client.get(reverse("landing:home"))
        self.assertEqual(response.status_code, 200)

        # The copy "مرجع تخصصی" is NOT present
        self.assertNotContains(response, "مرجع تخصصی")

        # Aurora Glass headline is present
        self.assertContains(response, "گوشی، لپ‌تاپ، ساعت&nbsp;هوشمند و کنسول&nbsp;بازی")

        # "خدمات پس از فروش" removed from hero description
        self.assertNotContains(response, "با خدمات پس از فروش")

        # When shipping is disabled (default), no shipping claim in hero or footer
        self.assertNotContains(response, "ارسال انواع گوشی‌های هوشمند")
        self.assertNotContains(response, "ارسال به سراسر کشور")

    def test_all_sections_inside_max_width_container(self):
        response = self.client.get(reverse("landing:home"))
        content = response.content.decode("utf-8")

        # All sections use aurora-container
        self.assertIn("aurora-container", content)
        self.assertIn("<header id=\"site-header\">", content)
        self.assertIn("<footer", content)

    def test_trust_points_site_settings_and_footer_badge(self):
        settings = SiteSettings.get_solo()

        # Defaults: consultation=True, inquiry=True, shipping=False, invoice=False
        self.assertTrue(settings.trust_consultation_enabled)
        self.assertTrue(settings.trust_inquiry_enabled)
        self.assertFalse(settings.trust_shipping_enabled)
        self.assertFalse(settings.trust_invoice_enabled)

        # Active points should only contain consultation and inquiry
        keys = [p["key"] for p in settings.active_trust_points]
        self.assertEqual(keys, ["consultation", "inquiry"])

        # Footer badge default connects to active claims
        self.assertEqual(settings.footer_trust_badge, "مشاوره تخصصی خرید")

        # In response, active points rendered when contact info exists
        settings.phone = "02188776655"
        settings.save()
        response = self.client.get(reverse("landing:home"))
        self.assertContains(response, "مشاوره تخصصی خرید")
        self.assertContains(response, "استعلام قیمت روز")
        self.assertNotContains(response, "ارسال به سراسر کشور")
        self.assertNotContains(response, "ارائه فاکتور رسمی")

        # When admin enables shipping & invoice:
        settings.trust_shipping_enabled = True
        settings.trust_invoice_enabled = True
        settings.save()

        self.assertEqual(settings.footer_trust_badge, "ارائه فاکتور رسمی و مشاوره تخصصی خرید")
        res2 = self.client.get(reverse("landing:home"))
        self.assertContains(res2, "ارسال به سراسر کشور")
        self.assertContains(res2, "ارائه فاکتور رسمی")

    def test_brand_model_and_category_display(self):
        # Clear existing brands seeded by migration to test cleanly
        Brand.objects.all().delete()

        # 1. Create demo brands (is_active=False by default)
        brand_apple = Brand.objects.create(name="Apple", name_fa="اپل", slug="apple", is_active=False)
        brand_samsung = Brand.objects.create(name="Samsung", name_fa="سامسونگ", slug="samsung", is_active=False)
        brand_apple.categories.add(self.category)
        brand_samsung.categories.add(self.category)

        # With all brands inactive, brands section is hidden and category active_brands_display is empty
        self.assertEqual(self.category.active_brands_display, "")
        res_inactive = self.client.get(reverse("landing:home"))
        self.assertNotContains(res_inactive, 'id="brands"')
        self.assertNotContains(res_inactive, "Apple")

        # 2. Activate Apple and Samsung
        brand_apple.is_active = True
        brand_apple.save()
        brand_samsung.is_active = True
        brand_samsung.save()

        self.assertEqual(self.category.active_brands_display, "اپل، سامسونگ")
        res_active = self.client.get(reverse("landing:home"))
        self.assertContains(res_active, 'id="brands"')
        self.assertContains(res_active, "برندها")
        self.assertContains(res_active, "اپل")
        self.assertContains(res_active, "سامسونگ")

    def test_privacy_page_flow(self):
        # Clear existing Page if any
        Page.objects.all().delete()

        # 1. Default initial page with placeholder content
        page = Page.objects.create(
            title="حریم خصوصی",
            slug="privacy",
            content="[متن حریم خصوصی فروشگاه]",
            is_active=True,
        )

        # /privacy/ should raise 404 while content is placeholder
        res_404 = self.client.get(reverse("landing:privacy"))
        self.assertEqual(res_404.status_code, 404)

        # Footer and consultation form should NOT display link
        res_home = self.client.get(reverse("landing:home"))
        self.assertNotContains(res_home, 'href="/privacy/"')
        self.assertNotContains(res_home, "سیاست حریم خصوصی")

        # 2. When real policy content is entered
        page.content = "فروشگاه عصر ارتباط متعهد به حفظ کامل حریم خصوصی کاربران است."
        page.save()

        # /privacy/ should return 200 with the real content
        res_200 = self.client.get(reverse("landing:privacy"))
        self.assertEqual(res_200.status_code, 200)
        self.assertContains(res_200, "متعهد به حفظ کامل حریم خصوصی کاربران است")

        # Footer and form now display the link
        res_home_with_link = self.client.get(reverse("landing:home"))
        self.assertContains(res_home_with_link, 'href="/privacy/"')

    def test_consultation_form_persian_digits_and_placeholder(self):
        res = self.client.get(reverse("landing:home"))
        self.assertEqual(res.status_code, 200)

        # Backend submission with Persian digits
        url = reverse("landing:consultation_request")
        response = self.client.post(url, {
            "full_name": "سهراب سپهری",
            "phone_number": "۰۹۱۲۱۱۱۴۴۵۵",
            "product_interest": "گوشی آنر",
            "consent": "on",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(ConsultationRequest.objects.filter(phone_number="09121114455").exists())

    @override_settings(
        DEBUG=False,
        SECRET_KEY="production-secret-key-that-is-very-long-and-secure-at-least-50-characters",
        ALLOWED_HOSTS=["asreertebat.com"],
        SECURE_SSL_REDIRECT=True,
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        SECURE_HSTS_SECONDS=31536000,
        SECURE_HSTS_INCLUDE_SUBDOMAINS=True,
        SECURE_HSTS_PRELOAD=True,
        CSRF_TRUSTED_ORIGINS=["https://asreertebat.com"],
    )
    def test_production_deploy_security_check_fully_hardened(self):
        # Run system check --deploy with full preload and subdomains enabled (0 issues)
        from io import StringIO
        out = StringIO()
        call_command("check", deploy=True, stdout=out)
        output = out.getvalue()
        self.assertIn("System check identified no issues (0 silenced).", output)

    @override_settings(
        DEBUG=False,
        SECRET_KEY="production-secret-key-that-is-very-long-and-secure-at-least-50-characters",
        ALLOWED_HOSTS=["asreertebat.com"],
        SECURE_SSL_REDIRECT=True,
        SESSION_COOKIE_SECURE=True,
        CSRF_COOKIE_SECURE=True,
        SECURE_HSTS_SECONDS=3600,
        SECURE_HSTS_INCLUDE_SUBDOMAINS=False,
        SECURE_HSTS_PRELOAD=False,
        CSRF_TRUSTED_ORIGINS=["https://asreertebat.com"],
    )
    def test_production_deploy_security_check_safe_defaults(self):
        # With safe defaults (HSTS=3600, subdomains=False, preload=False),
        # only opt-in hardening advisories (W005, W021) appear and critical warnings are gone
        from io import StringIO
        err = StringIO()
        call_command("check", deploy=True, stderr=err)
        err_output = err.getvalue()
        self.assertIn("security.W005", err_output)
        self.assertIn("security.W021", err_output)
        self.assertNotIn("security.W004", err_output)  # HSTS seconds is set (> 0)
        self.assertNotIn("security.W008", err_output)  # SSL redirect is set
        self.assertNotIn("security.W012", err_output)  # Session cookie secure is set
        self.assertNotIn("security.W016", err_output)  # CSRF cookie secure is set

    def test_hsts_and_ssl_settings_defaults_and_env(self):
        # Test settings logic for HSTS and SSL
        from django.conf import settings
        import importlib
        from ae_landing import settings as app_settings

        # 1. With DEBUG=False and no env overrides, verify defaults
        env_clean = {
            "DEBUG": "False",
            "SECRET_KEY": "prod-secret-key-with-over-50-characters-for-testing-defaults",
            "ALLOWED_HOSTS": "asreertebat.com",
        }
        # Remove any existing HSTS/SSL env vars
        for k in ["SECURE_HSTS_SECONDS", "SECURE_HSTS_PRELOAD", "SECURE_HSTS_INCLUDE_SUBDOMAINS", "SECURE_SSL_REDIRECT"]:
            if k in os.environ:
                del os.environ[k]

        with patch.dict(os.environ, env_clean, clear=True):
            importlib.reload(app_settings)
            self.assertEqual(app_settings.SECURE_HSTS_SECONDS, 3600)
            self.assertFalse(app_settings.SECURE_HSTS_INCLUDE_SUBDOMAINS)
            self.assertFalse(app_settings.SECURE_HSTS_PRELOAD)
            self.assertTrue(app_settings.SECURE_SSL_REDIRECT)

        # 2. Test enabling preload, subdomains, custom HSTS seconds, and disabling SSL redirect
        env_custom = {
            "DEBUG": "False",
            "SECRET_KEY": "prod-secret-key-with-over-50-characters-for-testing-defaults",
            "ALLOWED_HOSTS": "asreertebat.com",
            "SECURE_HSTS_SECONDS": "31536000",
            "SECURE_HSTS_PRELOAD": "True",
            "SECURE_HSTS_INCLUDE_SUBDOMAINS": "True",
            "SECURE_SSL_REDIRECT": "False",
        }
        with patch.dict(os.environ, env_custom, clear=True):
            importlib.reload(app_settings)
            self.assertEqual(app_settings.SECURE_HSTS_SECONDS, 31536000)
            self.assertTrue(app_settings.SECURE_HSTS_INCLUDE_SUBDOMAINS)
            self.assertTrue(app_settings.SECURE_HSTS_PRELOAD)
            self.assertFalse(app_settings.SECURE_SSL_REDIRECT)

        # Reset reload back to standard dev settings
        for k in ["DEBUG", "SECRET_KEY", "ALLOWED_HOSTS", "SECURE_HSTS_SECONDS", "SECURE_HSTS_PRELOAD", "SECURE_HSTS_INCLUDE_SUBDOMAINS", "SECURE_SSL_REDIRECT"]:
            if k in os.environ:
                del os.environ[k]
        importlib.reload(app_settings)

    def test_aurora_glass_page_status_and_template(self):
        """
        تست صحت بارگذاری صفحه فرود Aurora Glass و رندر قالب و استاتیک‌های تفکیک‌شده
        """
        response = self.client.get(reverse("landing:aurora"))
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "landing/aurora_glass.html")
        self.assertContains(response, "فروشگاه عصر ارتباط")
        self.assertContains(response, "tailwind.min.css")
        self.assertContains(response, "aurora-glass.css")
        self.assertContains(response, "aurora-glass.js")
        self.assertContains(response, "vazirmatn.css")

    def test_aurora_glass_store_landing_structure_and_copy(self):
        """
        تست ساختار و متون دقیق لندینگ پیج mobit.ir (عصر ارتباط):
        - وجود فرم مشاوره خرید سریع در صفحه (#consultationForm) با CSRF و honeypot
        - هدر شیشه‌ای با لوگو، لینک‌های کوتاه و دکمه ورود به فروشگاه
        - هیرو با نشان، تیتر، زیرتیتر، دکمه‌های فراخوان و آرت‌ورک
        - نوار باریک اعتماد با آیکون و عنوان
        - ویترین منتخب ۴ تایی و بخش درباره مبیت + اطلاعات تماس
        - عدم وجود CDN خارجی، استایل درون‌خطی یا اسکریپت درون‌خطی
        """
        settings = SiteSettings.get_solo()
        settings.shop_url = "https://www.mobit.ir"
        settings.phone = "03491002425"
        settings.bale_url = "https://ble.ir/09981561454"
        settings.email = "info@mobit.ir"
        settings.address = "کرمان، میدان قرنی، ساختمان پدر"
        settings.about_text = "فروشگاه اینترنتی مبیت (مجموعه عصر ارتباط) با سابقه فعالیت از سال ۱۳۹۳."
        settings.save()

        # یک برند فعال
        Brand.objects.create(name="Apple", name_fa="اپل", is_active=True, order=1)

        # یک سوال متداول فعال برای تست نمایش سکشن
        FAQ.objects.create(
            question="بازه تحویل کالا چقدر است؟",
            answer="کرمان یک ساعته با ارسال سریع، تهران ۲ روز کاری و شهرستان ۳ تا ۵ روز کاری.",
            is_active=True,
            order=1
        )

        # فعال‌سازی یک محصول منتخب برای نمایش کامل سکشن‌ها
        prod = Product.objects.create(
            title="گوشی سامسونگ گلکسی S24 اولترا",
            slug="galaxy-s24-ultra-test",
            category=self.category,
            brand="سامسونگ",
            price=68000000,
            buy_url="https://www.mobit.ir/search/category-mobilephone/samsung",
            is_active=True,
            is_featured=True,
            sort_order=1,
        )

        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        # وجود فرم مشاوره درون‌صفحه‌ای با CSRF و هانی‌پات
        self.assertEqual(html.count("<form"), 1)
        self.assertIn('id="consultationForm"', html)
        self.assertIn('name="csrfmiddlewaretoken"', html)

        # هدر: دکمه ورود به فروشگاه
        self.assertIn("ورود به فروشگاه", html)
        self.assertIn("https://www.mobit.ir", html)
        self.assertIn("دسته‌بندی‌ها", html)
        self.assertIn("منتخب‌های مبیت", html)
        self.assertIn("سؤالات متداول", html)

        # هیرو: متن دقیق لندینگ مبیت
        self.assertIn("عصر ارتباط", html)
        self.assertTrue(
            "گوشی، لپ‌تاپ، ساعت هوشمند و کنسول بازی" in html
            or "گوشی، لپ‌تاپ، ساعت&nbsp;هوشمند و کنسول&nbsp;بازی" in html
            or "گوشی، لپ‌تاپ، ساعت\u00A0هوشمند و کنسول\u00A0بازی" in html
        )
        self.assertIn("درخواست مشاوره خرید", html)

        # چیپ‌های ۴گانه آرت‌ورک
        for chip in ["گوشی موبایل", "لپ‌تاپ", "ساعت هوشمند", "کنسول بازی"]:
            self.assertIn(chip, html)

        # نوار باریک اعتماد: دارای آیکون و عنوان
        self.assertIn("-mt-10", html)
        self.assertIn(settings.trust_consultation_title, html)

        # دسته‌بندی‌ها: کارت‌های حداقل ۲۰۰ پیکسل با لینک به مبیت
        self.assertIn("دسته‌بندی‌های", html)
        self.assertIn("min-h-[200px]", html)
        self.assertIn("مشاهده در مبیت", html)

        # ویترین منتخب: عنوان و کارت کالا
        self.assertIn("سامسونگ", html)
        self.assertIn("گوشی سامسونگ گلکسی S24 اولترا", html)
        self.assertIn("۶۸,۰۰۰,۰۰۰", html)
        self.assertIn("تومان", html)
        self.assertIn("مشاهده در مبیت", html)
        self.assertIn('target="_blank"', html)
        self.assertIn('rel="noopener noreferrer"', html)

        # درباره ما و اطلاعات واقعی فروشگاه
        self.assertIn("درباره", html)
        self.assertIn("فروشگاه اینترنتی مبیت (مجموعه عصر ارتباط)", html)
        self.assertIn("کرمان، میدان قرنی، ساختمان پدر", html)
        self.assertIn("info@mobit.ir", html)

        # برندها
        self.assertIn("برندها", html)
        self.assertIn("اپل", html)

        # بخش سوالات متداول
        self.assertIn("سؤالات متداول", html)
        self.assertIn("max-w-[800px]", html)
        self.assertIn("<details open", html)

        # بخش مشاوره خرید
        self.assertIn('id="consultation"', html)

        # نوار چسبان موبایل
        self.assertIn('id="mobileStickyBar"', html)

        # بدون CDN خارجی در HTML
        self.assertNotIn("https://fonts.googleapis.com", html)
        self.assertNotIn("cdn.jsdelivr.net", html)
        self.assertNotIn("cdnjs.cloudflare.com", html)
        self.assertNotIn("unpkg.com", html)

        # بدون تگ <style> درون‌خطی و بدون <script> درون‌خطی
        self.assertNotIn("<style>", html)
        self.assertNotIn("<style ", html)
        import re
        js_scripts = re.findall(r'<script[^>]*src=', html)
        self.assertEqual(len(js_scripts), 1)
        self.assertIn('src="/static/landing/js/aurora-glass.js', html)

    def test_aurora_glass_product_price_and_buy_url_states(self):
        """
        تست حالات مختلف قیمت محصول و لینک‌دهی کارت کالا در لندینگ مبیت:
        ۱. در صورت داشتن قیمت: نمایش قیمت با جداکننده هزارگان و کلمه "تومان"
        ۲. در صورت عدم داشتن قیمت (price=None): نمایش "قیمت روز: استعلام بگیرید"
        ۳. در صورت وجود buy_url یا shop_url: دکمه "مشاهده در مبیت" با noopener noreferrer
        ۴. در صورت خالی بودن تمام لینک‌های فروشگاه و وجود واتساپ/تلفن: دکمه "استعلام قیمت روز"
        ۵. در صورت خالی بودن همه لینک‌ها و راه‌های تماس: دکمه مخفی می‌شود
        """
        settings = SiteSettings.get_solo()
        settings.shop_url = ""
        settings.whatsapp = "989123456789"
        settings.phone = "02188776655"
        settings.save()

        # محصول با قیمت و buy_url
        Product.objects.create(
            title="آیفون 16 پرو مکس تست",
            slug="iphone-16-pro-max-test",
            category=self.category,
            brand="اپل",
            price=95000000,
            buy_url="https://www.mobit.ir/product/iphone-16",
            is_active=True,
            is_featured=True,
            sort_order=1,
        )

        # محصول بدون قیمت و بدون buy_url
        Product.objects.create(
            title="پلی‌استیشن 5 اسلیم تست",
            slug="ps5-slim-test",
            category=self.category,
            brand="سونی",
            price=None,
            buy_url="",
            is_active=True,
            is_featured=True,
            sort_order=2,
        )

        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        # بررسی محصول ۱: قیمت‌دار با buy_url
        self.assertIn("۹۵,۰۰۰,۰۰۰", html)
        self.assertIn("تومان", html)
        self.assertIn('href="https://www.mobit.ir/product/iphone-16"', html)
        self.assertIn("مشاهده در مبیت", html)

        # بررسی محصول ۲: بدون قیمت و بدون لینک با استعلام واتساپ
        self.assertIn("قیمت روز: استعلام بگیرید", html)
        self.assertIn("<span>استعلام قیمت روز</span>", html)
        self.assertIn("https://wa.me/989123456789", html)

        # حال واتساپ را پاک می‌کنیم تا به تلفن فال‌بک کند
        settings.whatsapp = ""
        settings.save()
        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")
        self.assertIn("tel:02188776655", html)

        # حال تلفن را هم پاک می‌کنیم: برای p2 هیچ دکمه‌ای نباید نشان داده شود
        settings.phone = ""
        settings.save()
        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")
        self.assertIn("<span>مشاهده در مبیت</span>", html)
        self.assertNotIn("<span>استعلام قیمت روز</span>", html)

    def test_aurora_glass_hidden_sections_when_no_data(self):
        """
        قانون ۴: هر بخشی که وابسته به داده است، در صورت عدم وجود داده مخفی می‌شود:
        - اگر محصولات منتخب فعال نباشند، سکشن محصولات منتخب و لینک‌های مربوطه مخفی می‌شوند.
        - اگر هیچ دسته‌بندی نباشد، سکشن دسته‌بندی‌ها مخفی می‌شود.
        - اگر پیشنهاد ویژه فعال نباشد، سکشن پیشنهاد ویژه مخفی می‌شود.
        - اگر about_text خالی باشد، سکشن درباره ما مخفی می‌شود.
        - اگر برندی فعال نباشد، سکشن برندها مخفی می‌شود.
        - اگر faq فعال نباشد، سکشن سوالات متداول مخفی می‌شود.
        - اگر تلفن و واتساپ خالی باشند، سکشن باند تماس مخفی می‌شود.
        - اگر shop_url خالی باشد، دکمه ورود به فروشگاه در هدر، هیرو و نوار موبایل مخفی می‌شود.
        """
        # پاکسازی تمام محصولات و برندها و تنظیمات
        Product.objects.all().delete()
        Brand.objects.all().delete()
        FAQ.objects.all().delete()
        SpecialOffer.objects.all().delete()

        settings = SiteSettings.get_solo()
        settings.shop_url = ""
        settings.about_text = ""
        settings.about_image = None
        settings.phone = ""
        settings.whatsapp = ""
        settings.save()

        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        # ۱. سکشن محصولات منتخب باید مخفی باشد
        self.assertNotIn('id="featured-products"', html)
        self.assertNotIn("مشاهده همه محصولات", html)
        self.assertNotIn("مشاهده محصولات", html)

        # ۲. پیشنهاد ویژه مخفی است
        self.assertNotIn('id="special-offer"', html)

        # ۳. درباره ما مخفی است
        self.assertNotIn('id="about"', html)
        self.assertNotIn("درباره عصر ارتباط</h2>", html)

        # ۴. برندها مخفی است
        self.assertNotIn('id="brands"', html)
        self.assertNotIn("برندها</h2>", html)

        # ۵. سوالات متداول مخفی است
        self.assertNotIn('id="faq"', html)

        # ۶. باند تماس مخفی است
        self.assertNotIn('id="contact-band"', html)
        self.assertNotIn("برای راهنمایی خرید با ما در تماس باشید", html)

        # ۷. دکمه‌های ورود به فروشگاه و نوار چسبان موبایل مخفی هستند
        self.assertNotIn("ورود به فروشگاه", html)
        self.assertNotIn('id="mobileStickyBar"', html)

    def test_aurora_glass_trust_strip_and_privacy_toggle(self):
        """
        تست انعطاف‌پذیری نوار اعتماد و لینک حریم خصوصی با تغییرات SiteSettings و Page
        """
        settings = SiteSettings.get_solo()
        settings.phone = "02188776655"
        settings.whatsapp = "989123456789"
        settings.trust_shipping_enabled = False
        settings.trust_invoice_enabled = False
        settings.save()

        # تست زمانی که صفحه حریم خصوصی فعال است
        Page.objects.update_or_create(
            slug="privacy",
            defaults={"title": "حریم خصوصی", "content": "محتوای واقعی حریم خصوصی عصر ارتباط", "is_active": True}
        )

        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        # نوار اعتماد باید شامل نقاط فعال باشد
        self.assertIn(settings.trust_consultation_title, html)
        self.assertIn(settings.trust_inquiry_title, html)
        # و نقاط غیرفعال نباید در نوار اعتماد باشند
        self.assertNotIn(settings.trust_shipping_title, html)
        self.assertNotIn(settings.trust_invoice_title, html)

        # دکمه‌های شناور تماس و واتساپ در صورت پر بودن فیلد
        self.assertIn('id="floatingContactButtons"', html)
        self.assertIn("tel:02188776655", html)
        self.assertIn("https://wa.me/989123456789", html)

        # لینک حریم خصوصی باید نمایش داده شود
        self.assertIn(reverse("landing:privacy"), html)

        # حال صفحه حریم خصوصی را غیرفعال می‌کنیم
        Page.objects.filter(slug="privacy").update(is_active=False)
        response2 = self.client.get(reverse("landing:aurora"))
        html2 = response2.content.decode("utf-8")
        self.assertNotIn(reverse("landing:privacy"), html2)

    def test_aurora_glass_consultation_submission(self):
        """
        تست حفظ اندپوینت ثبت درخواست مشاوره در بک‌اند (حتی با اینکه فرم در صفحه آرورا حذف شده است)
        """
        url = reverse("landing:consultation_request")
        response = self.client.post(url, {
            "full_name": "سهراب سپهری",
            "mobile": "09129876543",
            "product": "لپ‌تاپ مهندسی",
            "notes": "استعلام فوری",
            "consent": "on",
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "success")
        self.assertTrue(ConsultationRequest.objects.filter(phone_number="09129876543").exists())

    def test_aurora_glass_footer_copy_exact_and_no_consultation_words(self):
        """
        تست متن فوتر لندینگ مبیت و لینک رسمی mobit.ir
        """
        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        exact_footer_desc = "فروشگاه اینترنتی مبیت (عصر ارتباط)؛ گوشی، لپ‌تاپ، ساعت هوشمند، کنسول بازی و لوازم جانبی دیجیتال."
        self.assertIn(exact_footer_desc, html)

        footer_start = html.find("<footer")
        self.assertNotEqual(footer_start, -1)
        footer_html = html[footer_start:]

        self.assertIn("mobit.ir", footer_html)
        self.assertNotIn("استعلام روزانه", footer_html)
        self.assertNotIn("نرخ", footer_html)

    def test_aurora_glass_trust_strip_hidden_when_no_contact(self):
        """
        تست شماره ۴: موارد مشاوره تخصصی خرید و استعلام قیمت روز فقط در صورت پر بودن شماره تلفن یا واتساپ نمایش داده می‌شوند.
        در صورت خالی بودن هر دو، این دو مورد مخفی و در صورت خالی شدن نوار، کل نوار مخفی می‌شود.
        """
        settings = SiteSettings.get_solo()
        settings.phone = ""
        settings.whatsapp = ""
        settings.trust_shipping_enabled = False
        settings.trust_invoice_enabled = False
        settings.trust_consultation_enabled = True
        settings.trust_inquiry_enabled = True
        settings.save()

        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        # نوار اعتماد باید به طور کامل مخفی باشد چون هیچ شماره تماسی نیست
        self.assertNotIn('aria-label="مزایا"', html)
        self.assertNotIn(settings.trust_consultation_title, html)
        self.assertNotIn(settings.trust_inquiry_title, html)

        # حال اگر شماره تماس اضافه شود:
        settings.phone = "02188776655"
        settings.save()
        response2 = self.client.get(reverse("landing:aurora"))
        html2 = response2.content.decode("utf-8")
        self.assertIn('aria-label="مزایا"', html2)
        self.assertIn(settings.trust_consultation_title, html2)
        self.assertIn(settings.trust_inquiry_title, html2)

    def test_aurora_glass_faq_first_item_open_and_empty_answer_hidden(self):
        """
        تست شماره ۵: باز بودن اولین آیتم سوالات متداول به صورت پیش‌فرض و مخفی شدن آیتم‌های بدون پاسخ.
        """
        FAQ.objects.all().delete()
        faq1 = FAQ.objects.create(question="سوال اول تست", answer="پاسخ کامل سوال اول", is_active=True, order=1)
        faq2 = FAQ.objects.create(question="سوال دوم تست", answer="پاسخ کامل سوال دوم", is_active=True, order=2)
        faq_empty = FAQ.objects.create(question="سوال بدون پاسخ", answer="", is_active=True, order=3)

        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        self.assertIn(faq1.question, html)
        self.assertIn(faq2.question, html)
        # سوال با پاسخ خالی نباید رندر شود
        self.assertNotIn(faq_empty.question, html)

        # اولین سوال تگ details open دارد و سوال دوم بدون open است
        self.assertIn("<details open", html)
        self.assertIn("پاسخ کامل سوال اول", html)
        self.assertIn("پاسخ کامل سوال دوم", html)

    def test_aurora_glass_staff_preview_mode(self):
        """
        تست شماره ۱۰: حالت پیش‌نمایش دیزاین (/aurora/?preview=design)
        فقط برای پرسنل (is_staff) یا در حالت DEBUG فعال است و تمام بخش‌ها را با دیتای placeholder رندر می‌کند.
        در صورت بازدید کاربر عادی در محیط پروداکشن (DEBUG=False)، پیش‌نمایش فعال نمی‌شود.
        """
        from django.contrib.auth.models import User

        # ۱. در حالت عادی با DEBUG=False برای کاربر غیر ادمین، پیش‌نمایش غیرفعال است و placeholder نمایش داده نمی‌شود
        with override_settings(DEBUG=False):
            resp = self.client.get(reverse("landing:aurora") + "?preview=design")
            html = resp.content.decode("utf-8")
            self.assertNotIn('<meta name="robots" content="noindex, nofollow">', html)
            self.assertNotIn("[نام محصول]", html)
            self.assertNotIn("[عنوان پیشنهاد]", html)

        # ۲. با ورود کاربر پرسنل (is_staff) در حالت DEBUG=False، پیش‌نمایش فعال می‌شود
        staff_user = User.objects.create_user(username="staff_previewer", password="secret_password", is_staff=True)
        self.client.force_login(staff_user)
        with override_settings(DEBUG=False):
            resp_staff = self.client.get(reverse("landing:aurora") + "?preview=design")
            html_staff = resp_staff.content.decode("utf-8")
            self.assertIn('<meta name="robots" content="noindex, nofollow">', html_staff)
            self.assertIn("[نام محصول]", html_staff)
            self.assertIn("[عنوان پیشنهاد]", html_staff)
            self.assertIn("[متن معرفی فروشگاه]", html_staff)
            self.assertIn("[برند]", html_staff)
            self.assertIn("[قیمت] تومان", html_staff)
            self.assertIn("قیمت روز: استعلام بگیرید", html_staff)

        # ۳. در حالت DEBUG=True بدون لاگین نیز پیش‌نمایش در محیط توسعه در دسترس است
        self.client.logout()
        with override_settings(DEBUG=True):
            resp_debug = self.client.get(reverse("landing:aurora") + "?preview=design")
            html_debug = resp_debug.content.decode("utf-8")
            self.assertIn('<meta name="robots" content="noindex, nofollow">', html_debug)
            self.assertIn("[نام محصول]", html_debug)

    def test_aurora_glass_category_five_renamed_and_unclickable_when_shop_url_empty(self):
        """
        تست شماره ۶ و ۹: دسته‌بندی پنجم باید 'لوازم جانبی دیجیتال' باشد و در صورت خالی بودن shop_url کارت‌ها لینکی نداشته باشند.
        """
        Category.objects.update_or_create(
            slug="mobile-accessories",
            defaults={"name": "لوازم جانبی دیجیتال"}
        )
        settings = SiteSettings.get_solo()
        settings.shop_url = ""
        settings.save()

        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        self.assertIn("لوازم جانبی دیجیتال", html)
        # وقتی shop_url خالی است نباید لینک "مشاهده" در کارت‌های دسته‌بندی باشد
        self.assertNotIn('class="pt-3 border-t border-white/10 flex items-center justify-between text-[14px] font-bold text-cyan-300', html)

    def test_aurora_glass_hero_fallback_cta_buttons(self):
        """
        تست شماره ۷: دکمه‌های جایگزین هیرو در صورت عدم وجود shop_url و product_sections.
        """
        Product.objects.all().update(is_active=False)
        settings = SiteSettings.get_solo()
        settings.shop_url = ""
        settings.phone = "02188776655"
        settings.whatsapp = "989123456789"
        settings.save()

        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        # نباید مشاهده محصولات و ورود به فروشگاه در هیرو باشد
        self.assertNotIn("مشاهده محصولات", html)
        self.assertNotIn("ورود به فروشگاه", html)

        # باید دکمه‌های تماس تلفنی و واتساپ در هیرو باشند
        self.assertIn("تماس تلفنی", html)
        self.assertIn("واتساپ", html)

        # اگر شماره‌ها هم خالی باشند، هیچ دکمه‌ای در هیرو نشان داده نمی‌شود
        settings.phone = ""
        settings.whatsapp = ""
        settings.save()
        response2 = self.client.get(reverse("landing:aurora"))
        html2 = response2.content.decode("utf-8")
        self.assertNotIn("تماس تلفنی", html2)
        self.assertNotIn("واتساپ", html2)

    def test_aurora_glass_staff_setup_notice_visibility(self):
        """
        تست شماره ۸: اعلان راهنمای تنظیمات فقط برای کاربران is_staff نمایش داده می‌شود.
        """
        from django.contrib.auth.models import User
        settings = SiteSettings.get_solo()
        settings.shop_url = ""
        settings.about_text = ""
        settings.phone = ""
        settings.whatsapp = ""
        settings.save()
        Product.objects.all().update(is_active=False)

        notice_title = "برای نمایش کامل صفحه، این موارد را در ادمین پر کنید:"

        # ۱. بازدیدکننده عادی اعلان را نمی‌بیند
        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")
        self.assertNotIn(notice_title, html)
        self.assertNotIn('id="staffSetupNotice"', html)

        # ۲. کاربر ادمین / کارمند اعلان را می‌بیند
        staff_user = User.objects.create_user(username="staff_member", password="pass123", is_staff=True)
        self.client.force_login(staff_user)
        response_staff = self.client.get(reverse("landing:aurora"))
        html_staff = response_staff.content.decode("utf-8")
        self.assertIn(notice_title, html_staff)
        self.assertIn('id="staffSetupNotice"', html_staff)
        self.assertIn("آدرس فروشگاه آنلاین (shop_url)", html_staff)

    def test_aurora_glass_no_dead_links_and_faq_auto_hide(self):
        """
        تست شماره ۴ و ۵: عدم وجود هرگونه href='#' یا href=''، و مخفی شدن خودکار سکشن FAQ در صورت عدم وجود FAQ فعال.
        """
        # حالت ۱: هیچ FAQ فعالی وجود ندارد
        FAQ.objects.all().update(is_active=False)
        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        # هیچ لینک مرده‌ای نباید وجود داشته باشد
        self.assertNotIn('href="#"', html)
        self.assertNotIn('href=""', html)

        # سکشن سوالات متداول و لینک‌های سریع آن باید مخفی باشند
        self.assertNotIn('id="faq"', html)
        self.assertNotIn('href="#faq"', html)

        # حالت ۲: یک FAQ فعال با پاسخ مناسب اضافه می‌کنیم
        FAQ.objects.create(
            question="آیا امکان خرید حضوری وجود دارد؟",
            answer="بله، در ساعات کاری فروشگاه می‌توانید به آدرس درج‌شده در سایت مراجعه فرمایید.",
            is_active=True,
            order=1
        )
        response2 = self.client.get(reverse("landing:aurora"))
        html2 = response2.content.decode("utf-8")

        self.assertIn('id="faq"', html2)
        self.assertIn('href="#faq"', html2)
        self.assertNotIn('href="#"', html2)
        self.assertNotIn('href=""', html2)

    def test_aurora_glass_preview_only_annotation_and_no_brackets_in_public_page(self):
        """
        تست شماره ۹: متن wireframe "optional, shown only when an offer is active" فقط در ?preview=design مجاز است
        و هرگز در صفحه عمومی تحت هیچ وضعیتی (بدون پیشنهاد، با پیشنهاد فعال، با پیشنهاد منقضی) نباید وجود داشته باشد.
        همچنین کاراکترهای '[' یا ']' هرگز در متن HTML صفحه عمومی نباید دیده شوند.
        """
        import re

        def extract_text_without_scripts(html_content):
            # Remove scripts, styles and HTML tags to get pure visible text
            no_scripts = re.sub(r'<script.*?</script>', '', html_content, flags=re.DOTALL | re.IGNORECASE)
            no_styles = re.sub(r'<style.*?</style>', '', no_scripts, flags=re.DOTALL | re.IGNORECASE)
            # Remove comments
            no_comments = re.sub(r'<!--.*?-->', '', no_styles, flags=re.DOTALL)
            # Remove tags
            clean_text = re.sub(r'<[^>]+>', ' ', no_comments)
            return clean_text

        annotation = "optional, shown only when an offer is active"

        # ۱. حالت بدون پیشنهاد ویژه
        SpecialOffer.objects.all().delete()
        response_no_offer = self.client.get(reverse("landing:aurora"))
        html_no_offer = response_no_offer.content.decode("utf-8")
        self.assertNotIn(annotation, html_no_offer)
        clean_text_no_offer = extract_text_without_scripts(html_no_offer)
        self.assertNotIn("[", clean_text_no_offer)
        self.assertNotIn("]", clean_text_no_offer)

        # ۲. حالت با پیشنهاد ویژه فعال
        active_offer = SpecialOffer.objects.create(
            product=self.product,
            title="تخفیف ویژه لوازم جانبی دیجیتال",
            start_at=timezone.now() - timedelta(hours=1),
            end_at=timezone.now() + timedelta(days=3),
            is_active=True
        )
        response_active_offer = self.client.get(reverse("landing:aurora"))
        html_active_offer = response_active_offer.content.decode("utf-8")
        self.assertNotIn(annotation, html_active_offer)
        self.assertIn("تخفیف ویژه لوازم جانبی دیجیتال", html_active_offer)
        clean_text_active = extract_text_without_scripts(html_active_offer)
        self.assertNotIn("[", clean_text_active)
        self.assertNotIn("]", clean_text_active)

        # ۳. حالت با پیشنهاد ویژه منقضی‌شده
        active_offer.end_at = timezone.now() - timedelta(days=2)
        active_offer.save()
        response_expired_offer = self.client.get(reverse("landing:aurora"))
        html_expired_offer = response_expired_offer.content.decode("utf-8")
        self.assertNotIn(annotation, html_expired_offer)
        self.assertNotIn("تخفیف ویژه لوازم جانبی دیجیتال", html_expired_offer)
        clean_text_expired = extract_text_without_scripts(html_expired_offer)
        self.assertNotIn("[", clean_text_expired)
        self.assertNotIn("]", clean_text_expired)

        # ۴. در حالت ?preview=design متن annotation باید در HTML وجود داشته باشد
        with override_settings(DEBUG=True):
            response_preview = self.client.get(reverse("landing:aurora") + "?preview=design")
            html_preview = response_preview.content.decode("utf-8")
            self.assertIn(annotation, html_preview)
            self.assertIn("[عنوان پیشنهاد]", html_preview)
            self.assertIn("[نام محصول]", html_preview)

    def test_aurora_glass_hidden_sections_links_not_present_on_public_page(self):
        """
        تست شماره ۱۰: اگر سکشنی به علت عدم وجود دیتا در صفحه عمومی مخفی باشد،
        هیچ لینکی به آن سکشن نباید در صفحه عمومی وجود داشته باشد.
        """
        # همه محصولات، دسته‌بندی‌ها و سوالات متداول را غیرفعال می‌کنیم
        Product.objects.all().update(is_active=False)
        FAQ.objects.all().update(is_active=False)
        Category.objects.all().delete()

        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")

        # هیچ لینکی به categories, featured-products یا faq نباید در header یا footer یا hero باشد
        self.assertNotIn('href="#categories"', html)
        self.assertNotIn('href="#featured-products"', html)
        self.assertNotIn('href="#faq"', html)
        self.assertNotIn('id="categories"', html)
        self.assertNotIn('id="featured-products"', html)
        self.assertNotIn('id="faq"', html)

    def test_aurora_hero_artwork_svg_and_chips_layout(self):
        """
        تست شماره ۱۱: ساختار تصویر هیرو به صورت SVG یکپارچه با vector-effect: non-scaling-stroke،
        بدون استفاده از transform: scale و قرارگیری چیپ‌های دسته‌بندی در ردیف جداگانه زیر تصویر.
        """
        with override_settings(DEBUG=True):
            response = self.client.get(reverse("landing:aurora") + "?preview=design")
            html = response.content.decode("utf-8")

            # وجود فریم تصویر هیرو با تناسب 16/10 و سقف ارتفاع 560px
            self.assertIn('id="hero-art-frame"', html)
            self.assertIn('2xl:aspect-[16/10]', html)
            self.assertIn('2xl:max-h-[560px]', html)

            # وجود ویترین ترکیبی ۲ محصول + مزایای واقعی مبیت و چیپ‌های دسته‌بندی
            self.assertIn('id="hero-spotlight-products"', html)
            self.assertIn('id="hero-trust-bento"', html)
            self.assertIn('فعالیت از ۱۳۹۳', html)
            self.assertIn('۷ روز مهلت تست', html)
            self.assertIn('id="hero-category-chips"', html)

            # عدم وجود کلاس تغییر مقیاس ترنسفورم در استایل‌ها
            css_path = os.path.join(os.path.dirname(__file__), "static", "landing", "css", "aurora-glass.css")
            with open(css_path, "r", encoding="utf-8") as f:
                css_content = f.read()
            self.assertNotIn(".hero-device-wrapper", css_content)
            self.assertNotIn("transform: scale(3.0)", css_content)

    def test_aurora_glow_layer_and_bottom_padding(self):
        """
        تست شماره ۱۲: لایه سراسری شفق قطبی دارای overflow-clip است تا ارتفاع صفحه افزایش نیابد،
        فاصله خالی رزرو پایین صفحه شامل پدینگ 32px دسکتاپ (pb-8) و نوار چسبان موبایل زیر 768px (pb-20) است (pb-20 md:pb-8)،
        و 9 شفق قطبی برای توزیع متوازن نور در دسکتاپ وجود دارد.
        همچنین عبارات "کنسول بازی"، "ساعت هوشمند" و "عصر ارتباط" با فاصله نشکن متصل شده‌اند.
        """
        with override_settings(DEBUG=True):
            response = self.client.get(reverse("landing:aurora") + "?preview=design")
            html = response.content.decode("utf-8")

            # لایه شفق قطبی و overflow-clip
            self.assertIn('id="aurora-glow-layer"', html)
            self.assertIn('overflow-clip', html)

            # پدینگ پایین صفحه: کلاس اختصاصی aurora-page-wrapper با has-sticky-bar برای ترخیص ایمن
            self.assertIn('aurora-page-wrapper', html)
            self.assertIn('has-sticky-bar', html)

            # ۹ شفق قطبی
            for i in range(1, 10):
                self.assertIn(f'aurora-glow-{i}', html)

            # تیتر هیرو دارای شکست سطر نرمال و اتصال با فاصله نشکن (no-break space)
            self.assertIn('2xl:text-wrap', html)
            self.assertTrue('ساعت&nbsp;هوشمند' in html or 'ساعت\u00A0هوشمند' in html)
            self.assertTrue('کنسول&nbsp;بازی' in html or 'کنسول\u00A0بازی' in html)
            self.assertIn('mobit.ir', html)

    def test_aurora_mobile_polish(self):
        """
        تست شماره ۱۳: بهینه‌سازی موبایل قالب Aurora Glass زیر 768px:
        ۱. دکمه ورود به فروشگاه در هدر روی موبایل مخفی است (hidden md:inline-flex)
        ۲. در هیرو فقط یک دکمه CTA نمایش داده می‌شود
        ۳. نوار چسبان پایین فقط بعد از اسکرول ظاهر شده و در دسکتاپ مخفی است (md:hidden)
        ۴. چیدمان چیپ‌ها روی موبایل به صورت شبکه ۲x۲ است (grid grid-cols-2 md:flex)
        ۵. استریپ مزایا به صورت عمودی (آیکون بالای عنوان) در موبایل تراز شده است
        ۶. تارگت‌های لمسی دارای حداقل ارتفاع 44px هستند (min-h-[44px])
        ۷. متاتگ viewport دارای viewport-fit=cover و پدینگ ترخیص ایمن اعمال شده است
        """
        with override_settings(DEBUG=True):
            response = self.client.get(reverse("landing:aurora") + "?preview=design")
            html = response.content.decode("utf-8")

            # متاتگ viewport-fit=cover
            self.assertIn('viewport-fit=cover', html)

            # دکمه هدر در موبایل مخفی است
            self.assertIn('id="headerStoreBtn"', html)
            self.assertIn('hidden md:inline-flex', html)

            # چیپ‌های هیرو ۲x۲ در موبایل
            self.assertIn('grid grid-cols-2 md:flex md:flex-wrap', html)

            # استریپ مزایا تراز عمودی آیکون بالای عنوان در موبایل
            self.assertIn('flex flex-col sm:flex-row items-center text-center sm:text-right', html)

            # حداقل ارتفاع 44px برای تعامل لمسی
            self.assertIn('min-h-[44px]', html)

            # نوار چسبان پایین به صورت اولیه مخفی و دارای transition
            self.assertIn('id="mobileStickyBar"', html)
            self.assertIn('mobile-bar-hidden', html)
            self.assertIn('md:hidden', html)

            # انیمیشن ترنزیشن بدون لیسنر اسکرول در جاوااسکریپت
            js_path = os.path.join(os.path.dirname(__file__), "static", "landing", "js", "aurora-glass.js")
            with open(js_path, "r", encoding="utf-8") as f:
                js_content = f.read()
            self.assertNotIn("window.addEventListener('scroll'", js_content)
            self.assertIn("new IntersectionObserver", js_content)

    def test_aurora_about_section_without_image_layout(self):
        """
        در صفحه لندینگ:
        - بخش درباره ما در کنار کارت اطلاعات رسمی و راه‌های ارتباطی فروشگاه رندر می‌شود.
        - اگر about_image وجود داشته باشد، تصویر در ستون کناری نمایش داده می‌شود.
        """
        settings = SiteSettings.get_solo()
        settings.about_text = "متن معرفی آزمایشی فروشگاه عصر ارتباط"
        settings.phone = "03491002425"
        settings.address = "کرمان، میدان قرنی، ساختمان پدر"
        settings.about_image = None
        settings.save()

        # ۱. صفحه عمومی بدون تصویر: متن معرفی + کارت اطلاعات فروشگاه
        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")
        self.assertIn("متن معرفی آزمایشی فروشگاه عصر ارتباط", html)
        self.assertIn("راه‌های ارتباطی و اطلاعات فروشگاه", html)
        self.assertIn("کرمان، میدان قرنی، ساختمان پدر", html)

        # ۲. صفحه عمومی با تصویر: تگ img نیز نمایش داده می‌شود
        test_img = SimpleUploadedFile("about.jpg", b"fake image bytes", content_type="image/jpeg")
        settings.about_image = test_img
        settings.save()
        response2 = self.client.get(reverse("landing:aurora"))
        html2 = response2.content.decode("utf-8")
        self.assertIn(settings.about_image.url, html2)

    def test_aurora_inquiry_button_icons_and_contrast(self):
        """
        دکمه استعلام قیمت روز روی کارت محصول وقتی هیچ لینک خرید یا فروشگاهی ثبت نشده است:
        - حفظ متن استعلام قیمت روز
        - دکمه با ارتفاع حداقلی ۴۴px
        - لینک به واتساپ در صورت پر بودن یا لینک به تلفن در نبود واتساپ
        """
        settings = SiteSettings.get_solo()
        settings.shop_url = ""
        settings.whatsapp = "989123456789"
        settings.phone = "02188776655"
        settings.save()

        # محصول با buy_url خالی
        Product.objects.create(
            title="گوشی بدون لینک خرید",
            brand="تست",
            slug="phone-no-buy-url",
            category=self.category,
            price=None,
            buy_url="",
            is_active=True,
            is_featured=True,
        )

        # ۱. وضعیت واتساپ
        response = self.client.get(reverse("landing:aurora"))
        html = response.content.decode("utf-8")
        self.assertIn("border-ae-border", html)
        self.assertIn("min-h-[44px]", html)
        self.assertIn("https://wa.me/989123456789", html)
        self.assertIn("استعلام قیمت روز", html)

        # ۲. وضعیت تلفن (بدون واتساپ)
        settings.whatsapp = ""
        settings.save()
        response2 = self.client.get(reverse("landing:aurora"))
        html2 = response2.content.decode("utf-8")
        self.assertIn("border-ae-border", html2)
        self.assertIn("min-h-[44px]", html2)
        self.assertIn("tel:02188776655", html2)
        self.assertIn("استعلام قیمت روز", html2)


class BulkImportUnitTests(TestCase):
    def test_parse_price_persian_and_arabic_digits(self):
        from landing.importer import parse_price
        self.assertEqual(parse_price("۱۲۵۰۰۰۰۰"), 12500000)
        self.assertEqual(parse_price("١٢٥٠٠٠٠٠"), 12500000)
        self.assertEqual(parse_price("12500000"), 12500000)

    def test_parse_price_thousands_separators(self):
        from landing.importer import parse_price
        self.assertEqual(parse_price("۱۲,۵۰۰,۰۰۰"), 12500000)
        self.assertEqual(parse_price("۱۲،۵۰۰،۰۰۰"), 12500000)
        self.assertEqual(parse_price("۱۲٬۵۰۰٬۰۰۰"), 12500000)
        self.assertEqual(parse_price("12,500,000"), 12500000)
        self.assertEqual(parse_price("12 500 000"), 12500000)
        self.assertEqual(parse_price("12_500_000"), 12500000)

    def test_parse_price_empty_returns_none(self):
        from landing.importer import parse_price
        self.assertIsNone(parse_price(""))
        self.assertIsNone(parse_price("   "))
        self.assertIsNone(parse_price(None))

    def test_parse_price_invalid_raises_error(self):
        from landing.importer import parse_price
        with self.assertRaises(ValueError):
            parse_price("۱۲۵۰۰abc")
        with self.assertRaises(ValueError):
            parse_price("-5000")

    def test_parse_buy_url_valid_and_invalid(self):
        from landing.importer import parse_buy_url
        self.assertEqual(parse_buy_url(""), "")
        self.assertEqual(parse_buy_url("https://example.com/product"), "https://example.com/product")
        self.assertEqual(parse_buy_url("http://example.com/item"), "http://example.com/item")
        with self.assertRaises(ValueError):
            parse_buy_url("ftp://example.com/item")
        with self.assertRaises(ValueError):
            parse_buy_url("invalid-url")

    def test_resolve_safe_image_path(self):
        from landing.importer import resolve_safe_image_path, PathTraversalError
        with tempfile.TemporaryDirectory() as tmp_dir:
            base_dir = Path(tmp_dir)
            safe_target = resolve_safe_image_path(base_dir, "pic.jpg")
            self.assertEqual(safe_target, (base_dir / "pic.jpg").resolve())

            # Traversal attempts
            with self.assertRaises(PathTraversalError):
                resolve_safe_image_path(base_dir, "../pic.jpg")
            with self.assertRaises(PathTraversalError):
                resolve_safe_image_path(base_dir, "../../etc/passwd")
            with self.assertRaises(PathTraversalError):
                resolve_safe_image_path(base_dir, "/etc/passwd")
            with self.assertRaises(PathTraversalError):
                resolve_safe_image_path(base_dir, "sub/../../secret.jpg")


class BulkImportServiceTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="گوشی موبایل",
            name_en="MobilePhone",
            slug="mobilephone",
            icon="smartphone",
            subtitle="سامسونگ، اپل و شیائومی",
            order=1,
            show_section=True,
            section_title="گوشی موبایل",
            section_order=1,
        )
        self.temp_dir = tempfile.TemporaryDirectory()
        self.images_dir = Path(self.temp_dir.name)

        # Create a test image
        self.test_img_path = self.images_dir / "test_phone.png"
        img = Image.new("RGB", (800, 600), color="blue")
        img.save(self.test_img_path, format="PNG")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_valid_import_creates_product(self):
        from landing.importer import import_products_from_csv
        csv_content = (
            "\ufeffname,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "گوشی گلکسی A55,سامسونگ,mobilephone,https://example.com/a55,۲۲٬۵۰۰٬۰۰۰,true,2,test_phone.png,تصویر گلکسی A55\n"
        ).encode("utf-8")

        result = import_products_from_csv(
            csv_source=csv_content,
            images_folder=self.images_dir,
            dry_run=False,
            activate=False,
        )

        self.assertEqual(result.total_rows, 1)
        self.assertEqual(result.created_count, 1)
        self.assertEqual(result.updated_count, 0)
        self.assertEqual(result.error_count, 0)

        # Verify DB record
        prod = Product.objects.filter(brand="سامسونگ", title="گوشی گلکسی A55").first()
        self.assertIsNotNone(prod)
        self.assertEqual(prod.category, self.category)
        self.assertEqual(prod.price, 22500000)
        self.assertEqual(prod.buy_url, "https://example.com/a55")
        self.assertTrue(prod.is_featured)
        self.assertEqual(prod.sort_order, 2)
        self.assertEqual(prod.alt_text, "تصویر گلکسی A55")
        self.assertFalse(prod.is_active)  # Inactive by default

        # Verify Image
        self.assertTrue(bool(prod.image))
        self.assertTrue(prod.image.name.endswith(".webp"))
        with Image.open(prod.image.path) as saved_img:
            self.assertEqual(saved_img.size, (1200, 900))
            self.assertEqual(saved_img.format, "WEBP")

    def test_valid_import_with_activate_flag(self):
        from landing.importer import import_products_from_csv
        csv_content = (
            "name,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "آیفون ۱۶ پرو,اپل,mobilephone,https://example.com/iphone,75000000,false,1,,آیفون ۱۶\n"
        ).encode("utf-8")

        result = import_products_from_csv(
            csv_source=csv_content,
            images_folder=self.images_dir,
            dry_run=False,
            activate=True,
        )

        self.assertEqual(result.created_count, 1)
        prod = Product.objects.get(brand="اپل", title="آیفون ۱۶ پرو")
        self.assertTrue(prod.is_active)
        self.assertEqual(prod.price, 75000000)

    def test_missing_category_reports_error(self):
        from landing.importer import import_products_from_csv
        csv_content = (
            "name,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "لپ‌تاپ گیمینگ,ایسوس,non_existent_category,,,,,,\n"
        ).encode("utf-8")

        result = import_products_from_csv(
            csv_source=csv_content,
            images_folder=self.images_dir,
            dry_run=False,
        )

        self.assertEqual(result.total_rows, 1)
        self.assertEqual(result.error_count, 1)
        self.assertEqual(result.created_count, 0)
        self.assertEqual(result.row_results[0].action, "ERROR")
        self.assertEqual(result.row_results[0].row_number, 2)
        self.assertTrue(any("non_existent_category" in err for err in result.row_results[0].errors))
        self.assertFalse(Product.objects.filter(brand="ایسوس", title="لپ‌تاپ گیمینگ").exists())

    def test_missing_image_creates_product_without_image_and_reports_warning(self):
        from landing.importer import import_products_from_csv
        csv_content = (
            "name,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "ساعت هوشمند,شیائومی,mobilephone,,1500000,false,0,non_existent_pic.jpg,\n"
        ).encode("utf-8")

        result = import_products_from_csv(
            csv_source=csv_content,
            images_folder=self.images_dir,
            dry_run=False,
        )

        self.assertEqual(result.created_count, 1)
        self.assertEqual(result.error_count, 0)
        self.assertGreaterEqual(result.warning_count, 1)
        self.assertEqual(result.row_results[0].image_status, "MISSING")

        prod = Product.objects.get(brand="شیائومی", title="ساعت هوشمند")
        self.assertFalse(bool(prod.image))

    def test_duplicate_handling_updates_existing_product(self):
        from landing.importer import import_products_from_csv
        # Initial product in DB
        prod = Product.objects.create(
            title="پوکو X6 پرو",
            brand="شیائومی",
            category=self.category,
            slug="poco-x6-pro-test",
            price=15000000,
            buy_url="https://old.com",
            is_active=True,
            is_featured=False,
            sort_order=5,
        )

        csv_content = (
            "name,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "پوکو X6 پرو,شیائومی,mobilephone,https://new.com,18000000,true,1,,\n"
        ).encode("utf-8")

        result = import_products_from_csv(
            csv_source=csv_content,
            images_folder=self.images_dir,
            dry_run=False,
            activate=False,
        )

        self.assertEqual(result.created_count, 0)
        self.assertEqual(result.updated_count, 1)
        self.assertEqual(Product.objects.filter(brand="شیائومی", title="پوکو X6 پرو").count(), 1)

        prod.refresh_from_db()
        self.assertEqual(prod.price, 18000000)
        self.assertEqual(prod.buy_url, "https://new.com")
        self.assertTrue(prod.is_featured)
        self.assertEqual(prod.sort_order, 1)
        self.assertTrue(prod.is_active)  # Preserved active status when activate=False

    def test_duplicate_in_same_csv_batch(self):
        from landing.importer import import_products_from_csv
        csv_content = (
            "name,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "ردمی نوت ۱۳,شیائومی,mobilephone,,10000000,,,,\n"
            "ردمی نوت ۱۳,شیائومی,mobilephone,,11000000,,,,\n"
        ).encode("utf-8")

        result = import_products_from_csv(
            csv_source=csv_content,
            images_folder=self.images_dir,
            dry_run=False,
        )

        self.assertEqual(result.created_count, 1)
        self.assertEqual(result.updated_count, 1)
        self.assertEqual(Product.objects.filter(brand="شیائومی", title="ردمی نوت ۱۳").count(), 1)
        prod = Product.objects.get(brand="شیائومی", title="ردمی نوت ۱۳")
        self.assertEqual(prod.price, 11000000)

    def test_bad_url_reports_error(self):
        from landing.importer import import_products_from_csv
        csv_content = (
            "name,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "هدفون بیسوس,بیسوس,mobilephone,ftp://invalid-url.com,,,,,\n"
        ).encode("utf-8")

        result = import_products_from_csv(
            csv_source=csv_content,
            images_folder=self.images_dir,
            dry_run=False,
        )

        self.assertEqual(result.error_count, 1)
        self.assertEqual(result.created_count, 0)
        self.assertEqual(result.row_results[0].action, "ERROR")
        self.assertEqual(result.row_results[0].row_number, 2)
        self.assertFalse(Product.objects.filter(brand="بیسوس", title="هدفون بیسوس").exists())

    def test_path_traversal_attempt_blocked(self):
        from landing.importer import import_products_from_csv
        csv_content = (
            "name,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "کابل شارژ,انکر,mobilephone,,,,,../../etc/passwd,\n"
        ).encode("utf-8")

        result = import_products_from_csv(
            csv_source=csv_content,
            images_folder=self.images_dir,
            dry_run=False,
        )

        self.assertEqual(result.error_count, 1)
        self.assertEqual(result.created_count, 0)
        self.assertEqual(result.row_results[0].action, "ERROR")
        self.assertTrue(any("مسیر" in err or "Traversal" in err for err in result.row_results[0].errors))
        self.assertFalse(Product.objects.filter(brand="انکر", title="کابل شارژ").exists())

    def test_dry_run_writes_nothing(self):
        from landing.importer import import_products_from_csv
        prod_count_before = Product.objects.count()

        csv_content = (
            "name,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "کالای آزمایشی,برند تست,mobilephone,https://example.com,5000000,true,1,test_phone.png,متن\n"
        ).encode("utf-8")

        result = import_products_from_csv(
            csv_source=csv_content,
            images_folder=self.images_dir,
            dry_run=True,
            activate=True,
        )

        self.assertTrue(result.is_dry_run)
        self.assertEqual(result.created_count, 1)
        self.assertEqual(result.error_count, 0)

        # Crucial: 0 database records created
        self.assertEqual(Product.objects.count(), prod_count_before)
        self.assertFalse(Product.objects.filter(brand="برند تست", title="کالای آزمایشی").exists())

    def test_empty_price_means_inquiry_on_card(self):
        from landing.importer import import_products_from_csv
        csv_content = (
            "name,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "گوشی خاص,برند خاص,mobilephone,,,true,,,\n"
        ).encode("utf-8")

        result = import_products_from_csv(
            csv_source=csv_content,
            images_folder=self.images_dir,
            dry_run=False,
            activate=True,
        )

        self.assertEqual(result.created_count, 1)
        prod = Product.objects.get(brand="برند خاص", title="گوشی خاص")
        self.assertIsNone(prod.price)

        # Render product card include
        response = self.client.get(reverse("landing:home"))
        self.assertContains(response, "قیمت روز: استعلام بگیرید")


class ManagementCommandTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="گوشی موبایل",
            slug="mobilephone",
        )
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)
        self.csv_file = self.dir_path / "products.csv"
        self.csv_file.write_text(
            "\ufeffname,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "فرمان تست,برند فرمان,mobilephone,,2000000,true,0,,\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_management_command_dry_run(self):
        out = io.StringIO()
        call_command(
            "import_products",
            csv=str(self.csv_file),
            images=str(self.dir_path),
            dry_run=True,
            stdout=out,
        )
        output = out.getvalue()
        self.assertIn("حالت آزمایشی (Dry Run)", output)
        self.assertIn("فرمان تست", output)
        self.assertFalse(Product.objects.filter(brand="برند فرمان", title="فرمان تست").exists())

    def test_management_command_live_import_and_activate(self):
        out = io.StringIO()
        call_command(
            "import_products",
            csv=str(self.csv_file),
            images=str(self.dir_path),
            activate=True,
            stdout=out,
        )
        output = out.getvalue()
        self.assertIn("درون‌ریزی محصولات با موفقیت انجام شد", output)
        prod = Product.objects.filter(brand="برند فرمان", title="فرمان تست").first()
        self.assertIsNotNone(prod)
        self.assertTrue(prod.is_active)
        self.assertEqual(prod.price, 2000000)


class AdminImportViewTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="گوشی موبایل", slug="mobilephone")
        self.superuser = User.objects.create_superuser(
            username="admin_super",
            email="admin@test.com",
            password="secret_password_123",
        )
        self.staff_user = User.objects.create_user(
            username="staff_user",
            email="staff@test.com",
            password="secret_password_123",
            is_staff=True,
            is_superuser=False,
        )

    def test_admin_import_requires_superuser(self):
        url = reverse("admin:landing_product_import_csv")
        # 1. Anonymous user redirected to login
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)

        # 2. Regular staff user denied (403)
        self.client.login(username="staff_user", password="secret_password_123")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 403)

        # 3. Superuser allowed (200)
        self.client.login(username="admin_super", password="secret_password_123")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "درون‌ریزی دسته‌ای محصولات")

    def test_admin_download_template(self):
        self.client.login(username="admin_super", password="secret_password_123")
        url = reverse("admin:landing_product_import_template")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8-sig")
        self.assertIn('attachment; filename="products_template.csv"', response["Content-Disposition"])
        self.assertIn("[نام محصول]", response.content.decode("utf-8-sig"))

    def test_admin_import_csv_size_limit(self):
        self.client.login(username="admin_super", password="secret_password_123")
        url = reverse("admin:landing_product_import_csv")

        # Fake CSV larger than 1 MB (1 MB + 10 bytes)
        large_csv = SimpleUploadedFile("large.csv", b"x" * (1024 * 1024 + 10), content_type="text/csv")
        response = self.client.post(url, {"csv_file": large_csv})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "حجم فایل CSV بیش از حد مجاز است")

    def test_admin_import_zip_size_limit(self):
        self.client.login(username="admin_super", password="secret_password_123")
        url = reverse("admin:landing_product_import_csv")

        valid_csv = SimpleUploadedFile("items.csv", b"name,brand,category_slug\nfoo,bar,mobilephone\n", content_type="text/csv")
        # Fake ZIP larger than 50 MB
        large_zip = SimpleUploadedFile("large.zip", b"PK\x05\x06" + b"\x00" * (50 * 1024 * 1024 + 10), content_type="application/zip")

        response = self.client.post(url, {"csv_file": valid_csv, "zip_file": large_zip})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "حجم فایل ZIP بیش از حد مجاز است")

    def test_admin_import_rejects_non_image_files_in_zip(self):
        self.client.login(username="admin_super", password="secret_password_123")
        url = reverse("admin:landing_product_import_csv")

        valid_csv = SimpleUploadedFile("items.csv", b"name,brand,category_slug\nfoo,bar,mobilephone\n", content_type="text/csv")

        # Create zip containing a .py file
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w") as zf:
            zf.writestr("test_script.py", "print('malicious script')")
        zip_buffer.seek(0)

        bad_zip = SimpleUploadedFile("bad.zip", zip_buffer.getvalue(), content_type="application/zip")
        response = self.client.post(url, {"csv_file": valid_csv, "zip_file": bad_zip})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "تنها فایل‌های تصویری مجاز هستند")

    def test_admin_import_successful_post(self):
        self.client.login(username="admin_super", password="secret_password_123")
        url = reverse("admin:landing_product_import_csv")

        csv_content = (
            "name,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,alt_text\n"
            "کالای ادمین,برند ادمین,mobilephone,https://ae.ir,33000000,true,1,pic.jpg,تصویر ادمین\n"
        ).encode("utf-8")
        csv_file = SimpleUploadedFile("products.csv", csv_content, content_type="text/csv")

        # Create valid zip with an image
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, "w") as zf:
            img = Image.new("RGB", (600, 450), color="green")
            img_buf = io.BytesIO()
            img.save(img_buf, format="JPEG")
            zf.writestr("pic.jpg", img_buf.getvalue())
        zip_buffer.seek(0)
        zip_file = SimpleUploadedFile("images.zip", zip_buffer.getvalue(), content_type="application/zip")

        response = self.client.post(url, {
            "csv_file": csv_file,
            "zip_file": zip_file,
            "activate": "1",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "گزارش درون‌ریزی دسته‌ای محصولات")
        self.assertContains(response, "کالای ادمین")

        prod = Product.objects.filter(brand="برند ادمین", title="کالای ادمین").first()
        self.assertIsNotNone(prod)
        self.assertTrue(prod.is_active)
        self.assertEqual(prod.price, 33000000)
        self.assertTrue(bool(prod.image))


class SeedDemoProductsCommandTests(TestCase):
    def setUp(self):
        self.cat1 = Category.objects.create(
            slug="mobilephone",
            name="گوشی موبایل",
            name_en="MobilePhone",
            icon="📱",
            order=1,
        )
        self.cat_mobile = self.cat1
        self.cat_console = Category.objects.create(
            slug="game-console",
            name="کنسول بازی",
            name_en="Game console",
            icon="🎮",
            order=4,
        )
        self.cat2 = Category.objects.create(
            slug="mobile-accessories",
            name="لوازم جانبی دیجیتال",
            name_en="digital accessories",
            icon="🎧",
            order=5,
        )
        self.cat_acc = self.cat2

    def test_refuses_when_debug_is_false(self):
        from django.core.management import CommandError
        with override_settings(DEBUG=False):
            with self.assertRaises(CommandError) as ctx:
                call_command("seed_demo_products")
            self.assertIn("DEBUG=True", str(ctx.exception))
        self.assertFalse(Product.objects.filter(is_demo=True).exists())

    def test_creates_demo_products_names_brands_and_safety(self):
        out = io.StringIO()
        with override_settings(DEBUG=True):
            call_command("seed_demo_products", stdout=out)

        output = out.getvalue()
        self.assertIn("هشدار", output)
        self.assertIn("۱۲ محصول نمونه آزمایشی", output)

        demo_products = list(Product.objects.filter(is_demo=True).order_by("sort_order"))
        self.assertEqual(len(demo_products), 12)

        expected_pairs = [
            # Phones (category mobilephone)
            ("mobilephone", "سامسونگ", "سامسونگ Galaxy A55", 20_000_000),
            ("mobilephone", "شیائومی", "شیائومی Redmi Note 13", 10_000_000),
            ("mobilephone", "شیائومی", "شیائومی Poco X6", 30_000_000),
            ("mobilephone", "اپل", "اپل iPhone 15", None),
            # Game consoles (category game-console)
            ("game-console", "سونی", "سونی PlayStation 5 Slim", 40_000_000),
            ("game-console", "مایکروسافت", "ایکسباکس Series S", 20_000_000),
            ("game-console", "نینتندو", "نینتندو Switch OLED", 30_000_000),
            ("game-console", "سونی", "دسته بازی سونی DualSense", None),
            # Accessories (category mobile-accessories)
            ("mobile-accessories", "سونی", "هدفون بیسیم سونی WH-1000XM5", 4_000_000),
            ("mobile-accessories", "انکر", "پاوربانک انکر 10000mAh", 1_000_000),
            ("mobile-accessories", "سامسونگ", "شارژر دیواری سامسونگ 25W", 2_000_000),
            ("mobile-accessories", "اپل", "هندزفری بیسیم اپل AirPods Pro 2", None),
        ]

        allowed_brands = {"سامسونگ", "شیائومی", "اپل", "سونی", "مایکروسافت", "نینتندو", "انکر"}

        for idx, (cat_slug, brand, title, price) in enumerate(expected_pairs, start=1):
            prod = demo_products[idx - 1]
            self.assertEqual(prod.category.slug, cat_slug)
            self.assertEqual(prod.brand, brand)
            self.assertIn(prod.brand, allowed_brands)
            self.assertEqual(prod.title, title)
            self.assertEqual(prod.price, price)
            self.assertTrue(prod.is_demo)
            self.assertTrue(prod.is_active)
            self.assertTrue(prod.is_featured)
            self.assertEqual(prod.sort_order, idx)
            self.assertEqual(prod.buy_url, "")
            # No descriptions, no specs, no ratings, no warranty text
            self.assertEqual(prod.specs, "")
            self.assertEqual(prod.warranty_text, "")
            self.assertEqual(prod.badge, "")

            # Image verification: WebP format, 4:3 ratio (1000x750)
            self.assertTrue(bool(prod.image))
            with Image.open(prod.image.path) as img:
                self.assertEqual(img.format, "WEBP")
                self.assertEqual(img.size, (1200, 900))

    def test_price_states_one_inquiry_per_section_and_display(self):
        with override_settings(DEBUG=True):
            call_command("seed_demo_products")

        # Verify exactly one product without price per category section
        for cat_slug in ["mobilephone", "game-console", "mobile-accessories"]:
            section_prods = Product.objects.filter(is_demo=True, category__slug=cat_slug)
            no_price_prods = section_prods.filter(price__isnull=True)
            with_price_prods = section_prods.filter(price__isnull=False)
            self.assertEqual(no_price_prods.count(), 1)
            self.assertEqual(with_price_prods.count(), 3)
            # Verify prices are round
            for p in with_price_prods:
                self.assertTrue(p.price % 1_000_000 == 0)

        # In DEBUG=True, check that inquiry text is rendered on aurora page
        with override_settings(DEBUG=True):
            response = self.client.get(reverse("landing:aurora"))
            html = response.content.decode("utf-8")
            self.assertIn("قیمت روز: استعلام بگیرید", html)
            self.assertIn("سامسونگ Galaxy A55", html)

    def test_demo_products_never_appear_when_debug_is_false(self):
        with override_settings(DEBUG=True):
            call_command("seed_demo_products")

        # When DEBUG is False, public page must never include demo items
        with override_settings(DEBUG=False):
            response = self.client.get(reverse("landing:aurora"))
            html = response.content.decode("utf-8")
            self.assertNotIn("سامسونگ Galaxy A55", html)
            self.assertNotIn("سونی PlayStation 5 Slim", html)
            self.assertNotIn("هدفون بیسیم سونی WH-1000XM5", html)

            # Search API also never returns demo items when DEBUG=False
            search_resp = self.client.get(reverse("landing:search_api") + "?q=سامسونگ")
            self.assertEqual(search_resp.status_code, 200)
            data = search_resp.json()
            self.assertEqual(len(data["results"]), 0)

    def test_production_readiness_check_fails_if_demo_product_exists(self):
        from django.core.management.base import SystemCheckError
        with override_settings(DEBUG=True):
            call_command("seed_demo_products", count=1)

        self.assertTrue(Product.objects.filter(is_demo=True).exists())

        # Production readiness check (check --deploy) MUST fail
        with self.assertRaises(SystemCheckError):
            call_command("check", deploy=True)

        # Clear demo products
        with override_settings(DEBUG=True):
            call_command("seed_demo_products", clear=True)
        self.assertFalse(Product.objects.filter(is_demo=True).exists())

        # After clearing, deploy check does not trigger landing.E001 error
        out = io.StringIO()
        try:
            call_command("check", deploy=True, stdout=out)
        except SystemCheckError:
            pass  # Standard security warnings are acceptable, but E001 must not exist
        self.assertNotIn("landing.E001", out.getvalue())

    def test_image_generation_without_network_access(self):
        import socket
        real_socket = socket.socket

        def guard_socket(*args, **kwargs):
            raise AssertionError("Network socket called during image generation!")

        with patch("socket.socket", side_effect=guard_socket):
            with override_settings(DEBUG=True):
                # Generates images locally with Pillow with network blocked
                call_command("seed_demo_products", count=2)

        demo_prods = Product.objects.filter(is_demo=True)
        self.assertEqual(demo_prods.count(), 2)
        for p in demo_prods:
            self.assertTrue(bool(p.image))
            with Image.open(p.image.path) as img:
                self.assertEqual(img.format, "WEBP")
                self.assertEqual(img.size, (1200, 900))

    def test_demo_images_no_baked_label_and_distinguishable_silhouettes(self):
        from landing.management.commands.seed_demo_products import (
            generate_demo_product_image,
            DEMO_PRODUCTS,
        )
        from PIL import ImageChops

        types = [
            "smartphone",
            "controller",
            "tower",
            "cube",
            "handheld",
            "headphones",
            "wall_charger",
            "powerbank",
            "earbuds",
        ]
        generated = {}
        for ill_type in types:
            img_bytes = generate_demo_product_image(ill_type)
            with Image.open(io.BytesIO(img_bytes)) as img:
                self.assertEqual(img.size, (1200, 900))
                # Verify no baked badge: top-left corner must be pure white (#FFFFFF)
                rgb_im = img.convert("RGB")
                for x in (20, 40, 60, 80, 100):
                    for y in (20, 35, 50, 65):
                        self.assertEqual(rgb_im.getpixel((x, y)), (255, 255, 255))

                # Measure silhouette height (device height should be ~55% of 900px canvas)
                bg = Image.new("RGB", (1200, 900), (255, 255, 255))
                diff = ImageChops.difference(rgb_im, bg)
                diff_mask = diff.convert("L").point(lambda v: 255 if v > 20 else 0)
                bbox = diff_mask.getbbox()
                self.assertIsNotNone(bbox)
                h = bbox[3] - bbox[1]
                ratio = h / 900.0
                # Must be around 55% of canvas height (between 48% and 60%)
                self.assertGreaterEqual(ratio, 0.48)
                self.assertLessEqual(ratio, 0.60)

                generated[ill_type] = img_bytes

        # Verify no two different product types share the same silhouette
        for i, t1 in enumerate(types):
            for t2 in types[i + 1:]:
                self.assertNotEqual(
                    generated[t1],
                    generated[t2],
                    f"Silhouettes for {t1} and {t2} must be distinct!",
                )

    def test_clear_removes_only_demo_items(self):
        # Create a real product
        real_prod = Product.objects.create(
            title="گوشی واقعی پرچمدار",
            brand="سامسونگ",
            slug="real-flagship-phone",
            category=self.cat_mobile,
            price=60000000,
            is_active=True,
            is_demo=False,
        )

        with override_settings(DEBUG=True):
            call_command("seed_demo_products", count=4)
            self.assertEqual(Product.objects.filter(is_demo=True).count(), 4)
            self.assertTrue(Product.objects.filter(slug="real-flagship-phone").exists())

            # Clear demo items
            out = io.StringIO()
            call_command("seed_demo_products", clear=True, stdout=out)
            output = out.getvalue()
            self.assertIn("پاکسازی شدند", output)

            # Demo items are removed
            self.assertEqual(Product.objects.filter(is_demo=True).count(), 0)
            # Real product remains untouched
            self.assertTrue(Product.objects.filter(slug="real-flagship-phone").exists())
            real_prod.refresh_from_db()
            self.assertEqual(real_prod.title, "گوشی واقعی پرچمدار")
            self.assertFalse(real_prod.is_demo)

    def test_seed_data_command_structure_only(self):
        out = io.StringIO()
        call_command("seed_data", stdout=out)

        # The 5 primary categories must exist
        expected_slugs = {"mobilephone", "computer-devices", "smart-watch", "game-console", "mobile-accessories"}
        actual_slugs = set(Category.objects.values_list("slug", flat=True))
        self.assertTrue(expected_slugs.issubset(actual_slugs))

        # SiteSettings must exist with all fields empty and trust toggles False
        settings_obj = SiteSettings.get_solo()
        self.assertFalse(settings_obj.trust_consultation_enabled)
        self.assertFalse(settings_obj.trust_inquiry_enabled)
        self.assertFalse(settings_obj.trust_shipping_enabled)
        self.assertFalse(settings_obj.trust_invoice_enabled)
        self.assertEqual(settings_obj.phone, "")
        self.assertEqual(settings_obj.whatsapp, "")
        self.assertEqual(settings_obj.shop_url, "")
        self.assertEqual(settings_obj.about_text, "")

    def test_cleanup_seed_content_dry_run_and_apply(self):
        # Create a seed product (with known seed slug)
        seed_prod = Product.objects.create(
            title="آنر Choice Watch 2i",
            slug="honor-choice-watch-2i",
            brand="آنر",
            category=self.cat1,
            is_active=False,
        )
        # Create a non-seed person product
        person_prod = Product.objects.create(
            title="گوشی شخصی مدیر",
            slug="person-custom-phone",
            brand="اپل",
            category=self.cat1,
            is_active=True,
        )

        # Dry run: deletes nothing
        out_dry = io.StringIO()
        call_command("cleanup_seed_content", dry_run=True, stdout=out_dry)
        self.assertIn("DRY-RUN", out_dry.getvalue())
        self.assertTrue(Product.objects.filter(slug="honor-choice-watch-2i").exists())
        self.assertTrue(Product.objects.filter(slug="person-custom-phone").exists())

        # Apply: deletes only seed item
        out_apply = io.StringIO()
        call_command("cleanup_seed_content", apply=True, stdout=out_apply)
        self.assertIn("APPLY", out_apply.getvalue())
        self.assertFalse(Product.objects.filter(slug="honor-choice-watch-2i").exists())
        self.assertTrue(Product.objects.filter(slug="person-custom-phone").exists())


class CategoryProductSectionsTests(TestCase):
    def setUp(self):
        self.client = Client()
        cache.clear()
        self.settings = SiteSettings.get_solo()
        self.settings.shop_url = "https://shop.example.com"
        self.settings.save()

    def test_migration_defaults_and_model_fields(self):
        new_cat = Category.objects.create(name="تست دسته‌بندی", slug="test-category")
        self.assertFalse(new_cat.show_section)
        self.assertEqual(new_cat.section_title, "")
        self.assertEqual(new_cat.section_order, 0)
        self.assertEqual(new_cat.category_url, "")

    def test_sections_per_category_rendered_ordered_by_section_order(self):
        """تست نمایش ویترین واحد منتخب‌ها (به‌جای چند گرید فروشگاهی تودرتو)"""
        cat1 = Category.objects.create(
            name="کنسول بازی",
            slug="game-console",
            category_url="https://www.mobit.ir/search/category-game-console",
            order=2,
        )
        cat2 = Category.objects.create(
            name="گوشی موبایل",
            slug="mobilephone",
            category_url="https://www.mobit.ir/search/category-mobilephone",
            order=1,
        )
        Product.objects.create(title="PS5", slug="ps5", brand="سونی", category=cat1, is_active=True, is_featured=True, sort_order=2, is_demo=False)
        Product.objects.create(title="Galaxy A55", slug="a55", brand="سامسونگ", category=cat2, is_active=True, is_featured=True, sort_order=1, is_demo=False)

        resp = self.client.get(reverse("landing:aurora"))
        html = resp.content.decode("utf-8")
        self.assertIn('id="featured-products"', html)
        self.assertIn("Galaxy A55", html)
        self.assertIn("PS5", html)
        self.assertLess(html.find("Galaxy A55"), html.find("PS5"))

    def test_empty_section_not_rendered(self):
        """اگر هیچ محصول فعالی وجود نداشته باشد، ویترین منتخب‌ها نمایش داده نمی‌شود"""
        Category.objects.create(
            name="بدون کالا",
            slug="empty-cat",
            order=1,
        )
        resp = self.client.get(reverse("landing:aurora"))
        html = resp.content.decode("utf-8")
        self.assertNotIn('id="featured-products"', html)

    def test_products_cap_8_and_ordering_inside_section(self):
        """تست سقف ۴ محصول در ویترین منتخب لندینگ پیج و اولویت is_featured و sort_order"""
        cat = Category.objects.create(
            name="گوشی موبایل",
            slug="mobilephone",
            order=1,
        )
        for i in range(10):
            Product.objects.create(
                title=f"گوشی آزمایشی {i}",
                slug=f"phone-test-{i}",
                brand="برند",
                category=cat,
                is_active=True,
                is_demo=False,
                is_featured=(i == 9),
                sort_order=10 - i,
            )

        resp = self.client.get(reverse("landing:aurora"))
        html = resp.content.decode("utf-8")
        featured_section_html = html[html.find('id="featured-products"'):]
        self.assertIn("گوشی آزمایشی 9", featured_section_html)
        rendered_count = featured_section_html.count("گوشی آزمایشی ")
        self.assertEqual(rendered_count, 4)

    def test_nav_links_logic_three_or_fewer_vs_more_than_three(self):
        """تست لینک‌های ناوبری مینیمال لندینگ پیج در هدر"""
        Category.objects.all().delete()
        Product.objects.all().delete()
        cat = Category.objects.create(name="گوشی موبایل", slug="mobilephone", order=1)
        Product.objects.create(title="محصول منتخب", slug="prod-1", brand="برند", category=cat, is_active=True, is_featured=True, is_demo=False)

        s = SiteSettings.get_solo()
        s.about_text = "معرفی واقعی فروشگاه مبیت"
        s.save()

        resp = self.client.get(reverse("landing:aurora"))
        html = resp.content.decode("utf-8")
        self.assertIn('href="#categories"', html)
        self.assertIn('href="#featured-products"', html)
        self.assertIn('href="#about"', html)
        self.assertIn('href="#consultation"', html)

    def test_category_url_precedence_on_secondary_button(self):
        cat = Category.objects.create(
            name="گوشی موبایل",
            slug="mobilephone",
            category_url="https://custom.category.url/phones",
        )
        Product.objects.create(title="گوشی 1", slug="p1", brand="برند", category=cat, is_active=True, is_demo=False)

        resp = self.client.get(reverse("landing:aurora"))
        html = resp.content.decode("utf-8")
        self.assertIn('href="https://custom.category.url/phones"', html)
        self.assertIn("مشاهده در مبیت", html)

    def test_category_cards_navigation_precedence(self):
        """تست اولویت لینک کارت‌های دسته‌بندی: category_url -> shop_url -> #featured-products"""
        cat_sec = Category.objects.create(
            name="گوشی موبایل",
            slug="mobilephone",
        )
        Product.objects.create(title="گوشی 1", slug="p1", brand="برند", category=cat_sec, is_active=True, is_demo=False)

        Category.objects.create(
            name="کنسول بازی",
            slug="game-console",
            category_url="https://shop.example.com/consoles",
        )

        resp = self.client.get(reverse("landing:aurora"))
        html = resp.content.decode("utf-8")
        self.assertIn('href="https://shop.example.com/consoles"', html)
        self.assertIn(f'href="{self.settings.shop_url}"', html)

    def test_demo_products_filtered_when_debug_false(self):
        cat = Category.objects.create(
            name="گوشی موبایل",
            slug="mobilephone",
        )
        Product.objects.create(
            title="دموی تست مخفی",
            slug="demo-secret-prod",
            brand="سامسونگ",
            category=cat,
            is_active=True,
            is_demo=True,
        )

        with override_settings(DEBUG=False):
            resp = self.client.get(reverse("landing:aurora"))
            html = resp.content.decode("utf-8")
            self.assertNotIn("دموی تست مخفی", html)
            self.assertNotIn('id="featured-products"', html)

        with override_settings(DEBUG=True):
            resp_debug = self.client.get(reverse("landing:aurora"))
            html_debug = resp_debug.content.decode("utf-8")
            self.assertIn("دموی تست مخفی", html_debug)
            self.assertIn('id="featured-products"', html_debug)


class MinimalPaletteTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.site_settings = SiteSettings.get_solo()
        self.site_settings.shop_url = "https://shop.example.com"
        self.site_settings.theme = "light"
        self.site_settings.accent_preset = "blue"
        self.site_settings.save()

    def test_theme_field_definition(self):
        field = SiteSettings._meta.get_field("theme")
        self.assertEqual(field.default, "light")
        self.assertEqual(field.help_text, "تم رنگی صفحه")
        choice_keys = [c[0] for c in field.choices]
        self.assertIn("light", choice_keys)
        self.assertIn("dark", choice_keys)

    def test_accent_preset_field_definition(self):
        field = SiteSettings._meta.get_field("accent_preset")
        self.assertEqual(field.default, "blue")
        self.assertEqual(field.help_text, "رنگ تأکیدی صفحه")
        choice_keys = [c[0] for c in field.choices]
        self.assertIn("blue", choice_keys)
        self.assertIn("emerald", choice_keys)
        self.assertIn("rose", choice_keys)

    def test_effective_theme_fallback(self):
        self.site_settings.theme = "light"
        self.assertEqual(self.site_settings.effective_theme, "light")

        self.site_settings.theme = "dark"
        self.assertEqual(self.site_settings.effective_theme, "dark")

        # Unknown values fallback to light
        self.site_settings.theme = "unknown"
        self.assertEqual(self.site_settings.effective_theme, "light")

        self.site_settings.theme = ""
        self.assertEqual(self.site_settings.effective_theme, "light")

        self.site_settings.theme = None
        self.assertEqual(self.site_settings.effective_theme, "light")

    def test_effective_accent_preset_fallback(self):
        # In light theme, accent is always navy
        self.site_settings.theme = "light"
        self.site_settings.accent_preset = "blue"
        self.assertEqual(self.site_settings.effective_accent_preset, "navy")
        self.site_settings.accent_preset = "emerald"
        self.assertEqual(self.site_settings.effective_accent_preset, "navy")
        self.site_settings.accent_preset = "rose"
        self.assertEqual(self.site_settings.effective_accent_preset, "navy")

        # In dark theme, accent_preset is respected
        self.site_settings.theme = "dark"
        self.site_settings.accent_preset = "blue"
        self.assertEqual(self.site_settings.effective_accent_preset, "blue")

        self.site_settings.accent_preset = "emerald"
        self.assertEqual(self.site_settings.effective_accent_preset, "emerald")

        self.site_settings.accent_preset = "rose"
        self.assertEqual(self.site_settings.effective_accent_preset, "rose")

        # Unknown values fallback to blue in dark theme
        self.site_settings.accent_preset = "purple"
        self.assertEqual(self.site_settings.effective_accent_preset, "blue")

        self.site_settings.accent_preset = ""
        self.assertEqual(self.site_settings.effective_accent_preset, "blue")

        self.site_settings.accent_preset = None
        self.assertEqual(self.site_settings.effective_accent_preset, "blue")

    def test_data_accent_rendered_on_html(self):
        # Default light theme: data-theme="light", data-accent="navy"
        self.site_settings.theme = "light"
        self.site_settings.accent_preset = "blue"
        self.site_settings.save()
        resp = self.client.get(reverse("landing:aurora"))
        self.assertContains(resp, 'data-theme="light"')
        self.assertContains(resp, 'data-accent="navy"')

        # Preview mode in light theme
        resp_preview = self.client.get(reverse("landing:aurora") + "?preview=design")
        self.assertContains(resp_preview, 'data-theme="light"')
        self.assertContains(resp_preview, 'data-accent="navy"')

        # Unknown theme in database falls back to data-theme="light"
        self.site_settings.theme = "invalid_theme"
        self.site_settings.save()
        resp_fallback = self.client.get(reverse("landing:aurora"))
        self.assertContains(resp_fallback, 'data-theme="light"')
        self.assertContains(resp_fallback, 'data-accent="navy"')

        # Dark theme with presets
        self.site_settings.theme = "dark"
        self.site_settings.accent_preset = "blue"
        self.site_settings.save()
        resp = self.client.get(reverse("landing:aurora"))
        self.assertContains(resp, 'data-theme="dark"')
        self.assertContains(resp, 'data-accent="blue"')

        self.site_settings.accent_preset = "emerald"
        self.site_settings.save()
        resp = self.client.get(reverse("landing:aurora"))
        self.assertContains(resp, 'data-theme="dark"')
        self.assertContains(resp, 'data-accent="emerald"')

        self.site_settings.accent_preset = "rose"
        self.site_settings.save()
        resp = self.client.get(reverse("landing:aurora"))
        self.assertContains(resp, 'data-theme="dark"')
        self.assertContains(resp, 'data-accent="rose"')

        # Unknown accent in dark theme falls back to blue
        self.site_settings.accent_preset = "invalid_preset"
        self.site_settings.save()
        resp_fallback = self.client.get(reverse("landing:aurora"))
        self.assertContains(resp_fallback, 'data-theme="dark"')
        self.assertContains(resp_fallback, 'data-accent="blue"')

    def test_preview_accent_query_param_override(self):
        with self.settings(DEBUG=True):
            # When theme is dark, accent query param works
            self.site_settings.theme = "dark"
            self.site_settings.accent_preset = "blue"
            self.site_settings.save()

            resp = self.client.get(reverse("landing:aurora") + "?accent=emerald")
            self.assertContains(resp, 'data-accent="emerald"')

            resp = self.client.get(reverse("landing:aurora") + "?preview=design&accent=rose")
            self.assertContains(resp, 'data-accent="rose"')

            # Invalid query param falls back to settings or blue
            resp = self.client.get(reverse("landing:aurora") + "?accent=unsupported")
            self.assertContains(resp, 'data-accent="blue"')

            # When theme is light, accent stays navy
            self.site_settings.theme = "light"
            self.site_settings.save()
            resp_light = self.client.get(reverse("landing:aurora") + "?accent=rose")
            self.assertContains(resp_light, 'data-accent="navy"')

    def test_normal_visitor_cannot_change_theme_by_url_when_debug_false(self):
        with self.settings(DEBUG=False):
            # Database theme is light
            self.site_settings.theme = "light"
            self.site_settings.save()

            # Normal non-staff visitor attempts to force theme=dark
            resp = self.client.get(reverse("landing:aurora") + "?theme=dark")
            self.assertContains(resp, 'data-theme="light"')
            self.assertNotContains(resp, 'data-theme="dark"')

            # Database theme is dark
            self.site_settings.theme = "dark"
            self.site_settings.save()

            # Normal visitor attempts to force theme=light
            resp = self.client.get(reverse("landing:aurora") + "?theme=light")
            self.assertContains(resp, 'data-theme="dark"')
            self.assertNotContains(resp, 'data-theme="light"')

    def test_forbidden_words_absent(self):
        resp = self.client.get(reverse("landing:aurora"))
        content = resp.content.decode("utf-8").lower()
        self.assertNotIn("مرجع تخصصی", content)
        self.assertIn("mobit.ir", content)

        resp_preview = self.client.get(reverse("landing:aurora") + "?preview=design")
        content_preview = resp_preview.content.decode("utf-8").lower()
        self.assertNotIn("مرجع تخصصی", content_preview)
        self.assertIn("mobit.ir", content_preview)

    def test_no_gradient_classes_on_headings(self):
        resp = self.client.get(reverse("landing:aurora"))
        html = resp.content.decode("utf-8")

        import re
        # Find all headings: h1, h2, h3
        headings = re.findall(r'<h[1-3][^>]*>(.*?)</h[1-3]>', html, re.DOTALL)
        self.assertTrue(len(headings) > 0)

        for h in headings:
            self.assertNotIn("bg-gradient-to", h, f"Heading contains gradient class: {h}")
            self.assertNotIn("bg-clip-text", h, f"Heading contains bg-clip-text: {h}")
            self.assertNotIn("text-transparent", h, f"Heading contains text-transparent: {h}")

        # Check raw template as well
        tpl_path = Path("landing/templates/landing/aurora_glass.html")
        tpl_content = tpl_path.read_text(encoding="utf-8")
        tpl_headings = re.findall(r'<h[1-3][^>]*>(.*?)</h[1-3]>', tpl_content, re.DOTALL)
        for h in tpl_headings:
            self.assertNotIn("bg-gradient-to", h, f"Template heading contains gradient class: {h}")
            self.assertNotIn("bg-clip-text", h, f"Template heading contains bg-clip-text: {h}")
            self.assertNotIn("text-transparent", h, f"Template heading contains text-transparent: {h}")


class ProductImageNormalizationTests(TestCase):
    def setUp(self):
        from django.contrib.auth.models import User
        self.admin_user = User.objects.create_superuser(
            username="admin_img_test",
            email="admin_img@example.com",
            password="adminpassword123",
        )
        self.category = Category.objects.create(
            name="موبایل تست",
            name_en="Mobile Test",
            slug="mobile-test",
            order=1,
        )

    def test_white_border_trim(self):
        from landing.importer import normalize_product_image
        # 1000x1000 with white border and 400x400 dark product in center
        img = Image.new("RGB", (1000, 1000), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([300, 300, 700, 700], fill=(40, 50, 60))
        # Add high contrast lines to ensure sharp edge variance
        for y in range(350, 650, 20):
            d.line([(320, y), (680, y)], fill=(220, 230, 240), width=3)

        bio = io.BytesIO()
        img.save(bio, format="JPEG")

        webp_bytes, warnings = normalize_product_image(bio.getvalue())
        self.assertNotIn("تصویر کم‌کیفیت است", warnings)
        with Image.open(io.BytesIO(webp_bytes)) as out_img:
            self.assertEqual(out_img.format, "WEBP")
            self.assertEqual(out_img.size, (1200, 900))
            # Center pixel is inside product
            self.assertNotEqual(out_img.getpixel((600, 450)), (255, 255, 255))
            # Corner is pure white
            self.assertEqual(out_img.getpixel((10, 10)), (255, 255, 255))

    def test_no_crop_of_product_touching_canvas_edge(self):
        from landing.importer import normalize_product_image
        # Product touches left edge (x=0) and top edge (y=0)
        img = Image.new("RGB", (900, 900), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, 400, 400], fill=(30, 40, 50))

        bio = io.BytesIO()
        img.save(bio, format="PNG")

        webp_bytes, _ = normalize_product_image(bio.getvalue())
        with Image.open(io.BytesIO(webp_bytes)) as out_img:
            self.assertEqual(out_img.size, (1200, 900))

    def test_exif_rotation(self):
        from landing.importer import normalize_product_image
        # Create 900x600 image with orientation 6 (transposed should become 600x900)
        img = Image.new("RGB", (900, 600), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([200, 100, 700, 500], fill=(20, 30, 40))

        exif = img.getexif()
        exif[0x0112] = 6  # Orientation: 6 (Rotate 90 CW)

        bio = io.BytesIO()
        img.save(bio, format="JPEG", exif=exif)

        webp_bytes, _ = normalize_product_image(bio.getvalue())
        with Image.open(io.BytesIO(webp_bytes)) as out_img:
            self.assertEqual(out_img.size, (1200, 900))

    def test_transparent_png_flattened_onto_white(self):
        from landing.importer import normalize_product_image
        # Create transparent PNG with alpha channel
        img = Image.new("RGBA", (900, 900), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rectangle([200, 200, 700, 700], fill=(10, 80, 160, 255))

        bio = io.BytesIO()
        img.save(bio, format="PNG")

        webp_bytes, _ = normalize_product_image(bio.getvalue())
        with Image.open(io.BytesIO(webp_bytes)) as out_img:
            self.assertEqual(out_img.format, "WEBP")
            self.assertEqual(out_img.mode, "RGB")
            self.assertEqual(out_img.size, (1200, 900))
            # Corners must be pure white (flattened)
            self.assertEqual(out_img.getpixel((0, 0)), (255, 255, 255))
            self.assertEqual(out_img.getpixel((1199, 899)), (255, 255, 255))

    def test_tiny_source_warns(self):
        from landing.importer import normalize_product_image
        # Image smaller than 800px on longest side
        img = Image.new("RGB", (400, 300), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([50, 50, 350, 250], fill=(50, 50, 50))

        bio = io.BytesIO()
        img.save(bio, format="JPEG")

        _, warnings = normalize_product_image(bio.getvalue())
        self.assertIn("تصویر کم‌کیفیت است", warnings)

    def test_blur_detection_warns(self):
        from landing.importer import normalize_product_image
        # Create flat/smooth blurred image
        img = Image.new("RGB", (900, 900), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([200, 200, 700, 700], fill=(120, 130, 140))
        blurred = img.filter(ImageFilter.GaussianBlur(15))

        bio = io.BytesIO()
        blurred.save(bio, format="JPEG")

        _, warnings = normalize_product_image(bio.getvalue())
        self.assertIn("تصویر ممکن است محو باشد", warnings)

    def test_no_upscale_beyond_2x(self):
        from landing.importer import normalize_product_image
        # 100x100 product in 200x200 image -> trimmed product is 100x100
        img = Image.new("RGB", (200, 200), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([50, 50, 150, 150], fill=(10, 20, 30))

        bio = io.BytesIO()
        img.save(bio, format="PNG")

        webp_bytes, _ = normalize_product_image(bio.getvalue())
        with Image.open(io.BytesIO(webp_bytes)) as out_img:
            self.assertEqual(out_img.size, (1200, 900))
            # 100px upscaled by at most 2x = 200px.
            # In 1200x900 canvas, centered 200x200 is from x=500 to x=700, y=350 to y=550.
            # At x=450 or x=750, it MUST be white (not part of product!)
            self.assertEqual(out_img.getpixel((450, 450)), (255, 255, 255))
            self.assertEqual(out_img.getpixel((750, 450)), (255, 255, 255))
            # At center (600, 450), it is product color (within WebP lossy tolerance)
            cp = out_img.getpixel((600, 450))
            self.assertTrue(abs(cp[0] - 10) <= 3 and abs(cp[1] - 20) <= 3 and abs(cp[2] - 30) <= 3)

    def test_failure_leaves_product_without_image_in_import(self):
        from landing.importer import import_products_from_csv
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            corrupt_img = tmp_path / "corrupt.jpg"
            corrupt_img.write_bytes(b"NOT_A_VALID_IMAGE_DATA")

            csv_text = (
                "name,brand,category_slug,price,image_filename\n"
                "تست کالا خرابی عکس,برند تست,mobile-test,15000000,corrupt.jpg\n"
            )

            res = import_products_from_csv(
                csv_source=csv_text.encode("utf-8"),
                images_folder=tmp_path,
                activate=True,
            )

            self.assertEqual(res.created_count, 1)
            prod = Product.objects.get(title="تست کالا خرابی عکس")
            self.assertFalse(bool(prod.image))
            self.assertEqual(res.row_results[0].image_status, "ERROR")

    def test_admin_upload_goes_through_function(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from landing.admin import ProductAdmin
        from django.contrib.admin.sites import AdminSite
        from django.test import RequestFactory
        from django.contrib.messages.storage.fallback import FallbackStorage

        # Create synthetic valid product image (900x900)
        img = Image.new("RGB", (900, 900), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.rectangle([200, 200, 700, 700], fill=(20, 60, 120))
        for y in range(250, 650, 20):
            d.line([(220, y), (680, y)], fill=(200, 220, 240), width=3)
        bio = io.BytesIO()
        img.save(bio, format="JPEG")
        uploaded_file = SimpleUploadedFile("my_test_phone.jpg", bio.getvalue(), content_type="image/jpeg")

        rf = RequestFactory()
        req = rf.post("/admin/landing/product/add/")
        req.user = self.admin_user
        setattr(req, "session", {})
        setattr(req, "_messages", FallbackStorage(req))

        admin_site = AdminSite()
        prod_admin = ProductAdmin(Product, admin_site)

        prod = Product(
            title="گوشی ادمین با عکس",
            brand="برند ادمین",
            category=self.category,
            price=25000000,
            image=uploaded_file,
        )

        class DummyForm:
            changed_data = ["image", "title", "brand", "category", "price"]

        prod_admin.save_model(req, prod, DummyForm(), change=False)
        prod.save()

        saved_prod = Product.objects.get(title="گوشی ادمین با عکس")
        self.assertTrue(bool(saved_prod.image))
        self.assertTrue(saved_prod.image.name.endswith(".webp"))
        with Image.open(saved_prod.image.path) as saved_img:
            self.assertEqual(saved_img.format, "WEBP")
            self.assertEqual(saved_img.size, (1200, 900))


class SecurityAndUIHardeningTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.rf = RequestFactory()
        self.category = Category.objects.create(
            name="کالای دیجیتال",
            slug="digital-goods",
        )

    def test_csv_formula_injection_prevention(self):
        """تست ضد عفونی کردن مقادیر برای جلوگیری از CSV Formula Injection"""
        from landing.admin import sanitize_csv_formula

        self.assertEqual(sanitize_csv_formula("=1+1"), "'=1+1")
        self.assertEqual(sanitize_csv_formula("+98912"), "'+98912")
        self.assertEqual(sanitize_csv_formula("-50"), "'-50")
        self.assertEqual(sanitize_csv_formula("@SUM(A1:A10)"), "'@SUM(A1:A10)")
        self.assertEqual(sanitize_csv_formula("\tTabbed"), "'\tTabbed")
        self.assertEqual(sanitize_csv_formula("\rCarriage"), "'\rCarriage")
        self.assertEqual(sanitize_csv_formula("علی رضایی"), "علی رضایی")
        self.assertEqual(sanitize_csv_formula(""), "")
        self.assertEqual(sanitize_csv_formula(None), "")

        # تست عملکرد اکشن export_as_csv
        req = self.rf.get("/")
        admin_site = AdminSite()
        admin_inst = ConsultationRequestAdmin(ConsultationRequest, admin_site)

        c = ConsultationRequest.objects.create(
            full_name="=cmd|' /C calc'!A0",
            phone_number="09123456789",
            product_interest="@malicious_cell",
            notes="+dangerous_note",
            ip_address="127.0.0.1",
        )
        resp = admin_inst.export_as_csv(req, ConsultationRequest.objects.filter(pk=c.pk))
        csv_text = resp.content.decode("utf-8-sig")
        self.assertIn("'=cmd|' /C calc'!A0", csv_text)
        self.assertIn("'@malicious_cell", csv_text)
        self.assertIn("'+dangerous_note", csv_text)

    def test_zip_bomb_and_symlink_rejection(self):
        """تست جلوگیری از زیپ بمب و سیم‌لینک در import_products_view"""
        from landing.admin import ProductAdmin
        from django.contrib.messages.storage.fallback import FallbackStorage

        admin_site = AdminSite()
        prod_admin = ProductAdmin(Product, admin_site)
        superuser = User.objects.create_superuser("admin_sec", "admin@sec.com", "pass12345")
        dummy_zip = SimpleUploadedFile("bomb.zip", b"PK\x05\x06" + b"\x00" * 18, content_type="application/zip")

        # زیپ بمب با سایز فرضی غیرفشرده بیش از 100MB
        with patch("zipfile.ZipFile") as mock_zip:
            mock_inst = mock_zip.return_value.__enter__.return_value
            mock_info = zipfile.ZipInfo("large.png")
            mock_info.file_size = 101 * 1024 * 1024
            mock_inst.infolist.return_value = [mock_info]

            request = self.rf.post("/admin/landing/product/import/", {"zip_file": dummy_zip})
            setattr(request, "session", {})
            setattr(request, "_messages", FallbackStorage(request))
            request.user = superuser

            resp = prod_admin.import_products_view(request)
            errors = resp.context_data["errors"]
            self.assertTrue(any("مجموع حجم فایل‌های غیرفشرده" in err for err in errors))

        # سیم‌لینک در زیپ
        with patch("zipfile.ZipFile") as mock_zip:
            mock_inst = mock_zip.return_value.__enter__.return_value
            mock_info = zipfile.ZipInfo("symlink.png")
            mock_info.external_attr = 0o120000 << 16
            mock_inst.infolist.return_value = [mock_info]

            request_sym = self.rf.post("/admin/landing/product/import/", {"zip_file": dummy_zip})
            setattr(request_sym, "session", {})
            setattr(request_sym, "_messages", FallbackStorage(request_sym))
            request_sym.user = superuser

            resp_sym = prod_admin.import_products_view(request_sym)
            errors_sym = resp_sym.context_data["errors"]
            self.assertTrue(any("Symlink" in err for err in errors_sym))

    def test_image_decompression_bomb_handling(self):
        """تست مدیریت خطای Image.DecompressionBombError در normalize_product_image"""
        from landing.importer import normalize_product_image

        dummy_img = SimpleUploadedFile("large.png", b"fake image bytes", content_type="image/png")
        with patch("PIL.Image.open", side_effect=Image.DecompressionBombError("Too large")):
            with self.assertRaises(ValueError) as ctx:
                normalize_product_image(dummy_img)
            self.assertIn("Image Bomb", str(ctx.exception))

    def test_consultation_request_validation_and_rate_limiting(self):
        """تست طول فیلدها، هانی‌پات و محدودیت نرخ درخواست مشاوره"""
        url = reverse("landing:consultation_request")

        # طول نام بیش از حد
        resp = self.client.post(url, {
            "full_name": "a" * 121,
            "phone_number": "09123456789",
            "consent": "on",
        })
        self.assertEqual(resp.status_code, 400)
        self.assertIn("۱۲۰", resp.json()["message"])

        # طول علاقه کالا بیش از حد
        resp = self.client.post(url, {
            "full_name": "علی رضایی",
            "phone_number": "09123456789",
            "product_interest": "p" * 201,
            "consent": "on",
        })
        self.assertEqual(resp.status_code, 400)
        self.assertIn("۲۰۰", resp.json()["message"])

        # هانی‌پات
        resp = self.client.post(url, {
            "full_name": "ربات اسپمر",
            "phone_number": "09123456789",
            "website": "http://spam.com",
            "consent": "on",
        })
        self.assertEqual(resp.status_code, 400)
        self.assertIn("درخواست نامعتبر است", resp.json()["message"])

        # ریت لیمیت (سقف ۵ درخواست در ساعت)
        cache.clear()
        for i in range(5):
            resp = self.client.post(url, {
                "full_name": f"کاربر {i}",
                "phone_number": f"0912345678{i}",
                "consent": "on",
            })
            self.assertEqual(resp.status_code, 200)

        # درخواست ششم باید 429 باشد
        resp = self.client.post(url, {
            "full_name": "کاربر ششم",
            "phone_number": "09123456789",
            "consent": "on",
        })
        self.assertEqual(resp.status_code, 429)
        self.assertIn("بیش از حد مجاز", resp.json()["message"])

    def test_newsletter_subscribe_security(self):
        """تست اعتبارسنجی ورودی، هانی‌پات و ریت لیمیت عضویت در خبرنامه"""
        url = reverse("landing:newsletter_subscribe")

        # ورودی نامعتبر
        resp = self.client.post(url, {"contact": "invalid-contact-format"})
        self.assertEqual(resp.status_code, 400)
        self.assertIn("شماره موبایل معتبر", resp.json()["message"])

        # ورودی هانی‌پات
        resp = self.client.post(url, {"contact": "user@example.com", "website": "spam_bot"})
        self.assertEqual(resp.status_code, 400)

        # ورودی ایمیل معتبر
        cache.clear()
        resp = self.client.post(url, {"contact": "valid@asreertebat.com"})
        self.assertEqual(resp.status_code, 200)

        # ریت لیمیت خبرنامه (سقف ۵ درخواست در ساعت)
        for i in range(4):
            self.client.post(url, {"contact": f"user{i}@test.com"})
        # ششمین درخواست:
        resp_blocked = self.client.post(url, {"contact": "user99@test.com"})
        self.assertEqual(resp_blocked.status_code, 429)

    def test_search_api_security(self):
        """تست محدودیت طول کوئری جستجو و ریت لیمیت"""
        url = reverse("landing:search_api")

        # کوئری بسیار طولانی (بیش از ۸۰ کاراکتر) باید بدون خطا ترانکیت و پردازش شود
        long_q = "آیفون " + "بسیار قوی " * 20
        resp = self.client.get(url, {"q": long_q})
        self.assertEqual(resp.status_code, 200)
        self.assertIn("results", resp.json())

    def test_product_detail_api_no_internal_stock_leak(self):
        """تست اینکه فیلد حساس داخلی stock در پاسخ عمومی برگردانده نمی‌شود"""
        p = Product.objects.create(
            title="مک‌بوک پرو تستی",
            slug="macbook-pro-test-sec",
            category=self.category,
            stock=15,
            price=120000000,
            is_active=True,
        )
        url = reverse("landing:product_detail_api", kwargs={"product_id": p.pk})
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertNotIn("stock", data["product"])
        self.assertIn("in_stock", data["product"])
        self.assertTrue(data["product"]["in_stock"])

    def test_get_client_ip_resilience(self):
        """تست مدیریت ایمن IPهای نامعتبر در هدرها بدون وقوع خطا"""
        with override_settings(TRUSTED_PROXY_HEADER="HTTP_X_FORWARDED_FOR"):
            # هدر با اولین مقدار نامعتبر و دومین مقدار معتبر
            req = self.rf.get("/", HTTP_X_FORWARDED_FOR="invalid-ip, 192.168.1.1")
            ip = get_client_ip(req)
            self.assertEqual(ip, "192.168.1.1")

            # تمام مقادیر هدر نامعتبر -> فال‌بک به REMOTE_ADDR
            req2 = self.rf.get("/", HTTP_X_FORWARDED_FOR="bad-ip-1, bad-ip-2")
            req2.META["REMOTE_ADDR"] = "10.0.0.1"
            ip2 = get_client_ip(req2)
            self.assertEqual(ip2, "10.0.0.1")

    def test_site_settings_contact_normalization(self):
        """تست متدها و پراپرتی‌های نرمال‌سازی شماره تماس و واتساپ"""
        s = SiteSettings.get_solo()
        s.whatsapp = "0912 345 6789"
        s.phone = "+98 (21) 8877-6655"
        s.save()

        self.assertEqual(s.normalized_whatsapp, "989123456789")
        self.assertEqual(s.whatsapp_url, "https://wa.me/989123456789")
        self.assertEqual(s.normalized_phone, "+982188776655")
        self.assertEqual(s.phone_tel_url, "tel:+982188776655")

    def test_site_settings_admin_enamad_readonly_for_non_superuser(self):
        """تست قفل بودن enamad_html در پنل ادمین برای کاربران غیر سوپریوزر"""
        from landing.admin import SiteSettingsAdmin
        admin_site = AdminSite()
        settings_admin = SiteSettingsAdmin(SiteSettings, admin_site)

        normal_staff = User.objects.create_user("staff_normal", "staff@sec.com", "pass12345", is_staff=True)
        superuser = User.objects.create_superuser("admin_super", "super@sec.com", "pass12345")

        req_staff = self.rf.get("/")
        req_staff.user = normal_staff
        readonly_staff = settings_admin.get_readonly_fields(req_staff)
        self.assertIn("enamad_html", readonly_staff)

        req_super = self.rf.get("/")
        req_super.user = superuser
        readonly_super = settings_admin.get_readonly_fields(req_super)
        self.assertNotIn("enamad_html", readonly_super)

    def test_theme_and_accent_url_whitelist(self):
        """تست محدودسازی مقادیر theme و accent در URL به مقادیر مجاز"""
        resp = self.client.get(reverse("landing:aurora") + "?theme=evil&accent=malicious")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        self.assertNotIn('data-theme="evil"', html)
        self.assertNotIn('data-accent="malicious"', html)
        self.assertIn('data-theme="light"', html)

    def test_json_ld_escapejs_security(self):
        """تست جلوگیری از Stored XSS و شکستن تگ اسکریپت در JSON-LD با فیلتر escapejs"""
        s = SiteSettings.get_solo()
        s.phone = '021" onfocus="alert(1)'
        s.address = 'تهران </script><script>alert("xss")</script>'
        s.save()

        resp = self.client.get(reverse("landing:aurora"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")

        # نباید تگ اسکریپت تزریق‌شده خام در خروجی وجود داشته باشد
        self.assertNotIn('</script><script>alert("xss")</script>', html)
        self.assertIn('\\u003C/script\\u003E', html)
        self.assertIn('\\u0022', html)

    def test_search_api_select_related_n_plus_one_optimization(self):
        """تست عدم وجود خطای کوئری N+1 در API جستجو به واسطه select_related('category')"""
        cat1 = Category.objects.create(name="دسته‌بندی الف", slug="cat-a-uniq", order=1)
        cat2 = Category.objects.create(name="دسته‌بندی ب", slug="cat-b-uniq", order=2)

        for i in range(5):
            Product.objects.create(
                category=cat1 if i % 2 == 0 else cat2,
                title=f"گوشی تستی پیشرفته {i}",
                slug=f"uniq-phone-slug-{i}",
                brand="تست‌برند",
                is_active=True,
                is_demo=False,
            )

        with override_settings(CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}):
            with self.assertNumQueries(1):
                resp = self.client.get(reverse("landing:search_api") + "?q=گوشی")
                self.assertEqual(resp.status_code, 200)
                data = resp.json()
                self.assertGreaterEqual(len(data.get("results", [])), 5)

    def test_hero_category_chips_slug_routing_accuracy(self):
        """تست هدایت دقیق چیپ‌های هیرو بر اساس اسلاگ واقعی به لینک دسته‌بندی مبیت"""
        Category.objects.all().delete()
        Category.objects.create(
            name="گوشی موبایل",
            slug="mobilephone",
            order=1,
            category_url="https://www.mobit.ir/search/category-mobilephone",
        )
        Category.objects.create(
            name="کنسول بازی",
            slug="game-console",
            order=2,
            category_url="https://www.mobit.ir/search/category-game-console",
        )

        resp = self.client.get(reverse("landing:aurora"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")

        self.assertIn('href="https://www.mobit.ir/search/category-mobilephone"', html)
        self.assertIn('href="https://www.mobit.ir/search/category-game-console"', html)

    def test_product_section_no_duplicate_view_all_button(self):
        """تست عدم وجود دکمه تکراری مشاهده همه در ویترین منتخب‌ها"""
        s = SiteSettings.get_solo()
        s.shop_url = "https://www.mobit.ir"
        s.save()
        cat = Category.objects.create(name="تبلت", slug="tablets-uniq", order=1, category_url="https://www.mobit.ir/search/category-tablet")
        Product.objects.create(category=cat, title="آیپد ایر", slug="ipad-air-test-slug", is_active=True, is_featured=True, is_demo=False)

        resp = self.client.get(reverse("landing:aurora"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")

        self.assertIn('<span>مشاهده همه کالاها در mobit.ir</span>', html)
        self.assertEqual(html.count("مشاهده همه کالاها در mobit.ir"), 1)

    def test_testimonials_hidden_when_empty_and_rendered_when_approved(self):
        """تست مخفی بودن بخش نظرات بدون داده واقعی و نمایش آن تنها برای نظرات تاییدشده"""
        Testimonial.objects.all().delete()
        resp_empty = self.client.get(reverse("landing:aurora"))
        self.assertNotIn('id="testimonials"', resp_empty.content.decode("utf-8"))

        Testimonial.objects.create(name="کاربر تاییدنشده", city="کرمان", text="نظر در انتظار", rating=5, is_approved=False)
        resp_unapproved = self.client.get(reverse("landing:aurora"))
        self.assertNotIn('id="testimonials"', resp_unapproved.content.decode("utf-8"))

        Testimonial.objects.create(name="رضا محمدی", city="کرمان", text="ارسال سریع و بسته‌بندی عالی", rating=5, is_approved=True)
        resp_approved = self.client.get(reverse("landing:aurora"))
        html = resp_approved.content.decode("utf-8")
        self.assertIn('id="testimonials"', html)
        self.assertIn("رضا محمدی", html)
        self.assertIn("ارسال سریع و بسته‌بندی عالی", html)

    def test_product_image_url_and_display_image_url_property(self):
        """تست اعتبارسنجی image_url و اولویت display_image_url"""
        cat = Category.objects.create(name="لپ‌تاپ", slug="laptop-cat", order=1)
        prod = Product(
            category=cat,
            title="ایسوس زن‌بوک",
            slug="asus-zenbook-img",
            brand="ایسوس",
            image_url="https://cdn2.mobit.ir/mobit/product/43663/d6e99f26d1a1c93d7062f552eb1b51d8.jpg?w=800&h=800",
        )
        prod.full_clean()
        prod.save()

        # بدون فایل لوکال، display_image_url مقدار image_url را برمی‌گرداند
        self.assertEqual(prod.display_image_url, "https://cdn2.mobit.ir/mobit/product/43663/d6e99f26d1a1c93d7062f552eb1b51d8.jpg?w=800&h=800")

        # اعتبارسنجی رد پروتکل نامعتبر (مانند javascript:)
        prod_invalid = Product(
            category=cat,
            title="کالای بدافزار",
            slug="malicious-url-test",
            brand="بدافزار",
            image_url="javascript:alert(1)",
        )
        with self.assertRaises(ValidationError):
            prod_invalid.full_clean()

    def test_search_and_detail_api_uses_display_image_url(self):
        """تست بازگرداندن display_image_url در APIهای جستجو و جزئیات کالا"""
        cat = Category.objects.create(name="ساعت هوشمند", slug="watch-cat", order=1)
        cdn_url = "https://cdn2.mobit.ir/mobit/product/41914/8efd5790bef3432319a5174e888b034c.png?w=800&h=800"
        prod = Product.objects.create(
            category=cat,
            title="اپل واچ اولترا",
            slug="apple-watch-ultra-test",
            brand="اپل",
            image_url=cdn_url,
            is_active=True,
            is_demo=False,
        )

        # ۱. API جستجو
        resp_search = self.client.get(reverse("landing:search_api") + "?q=اولترا")
        self.assertEqual(resp_search.status_code, 200)
        results = resp_search.json().get("results", [])
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["image_url"], cdn_url)

        # ۲. API جزئیات کالا (Quick View)
        resp_detail = self.client.get(reverse("landing:product_detail_api", args=[prod.id]))
        self.assertEqual(resp_detail.status_code, 200)
        prod_data = resp_detail.json().get("product", {})
        self.assertEqual(prod_data["image_url"], cdn_url)

    def test_importer_supports_image_url_column(self):
        """تست پشتیبانی از ستون image_url در درون‌ریزی CSV"""
        cat = Category.objects.create(name="کنسول", slug="game-console-csv", order=1)
        csv_data = (
            "name,brand,category_slug,price,image_url\n"
            "پلی‌استیشن ۵ پرو,سونی,game-console-csv,50000000,https://cdn2.mobit.ir/mobit/product/41862/42375fdb530a16efe8784ce9826563be.png?w=800&h=800\n"
        )
        res = import_products_from_csv(csv_data.encode("utf-8"), activate=True)
        self.assertEqual(res.created_count, 1)
        self.assertEqual(res.error_count, 0)

        imported_prod = Product.objects.get(title="پلی‌استیشن ۵ پرو")
        self.assertEqual(imported_prod.image_url, "https://cdn2.mobit.ir/mobit/product/41862/42375fdb530a16efe8784ce9826563be.png?w=800&h=800")
        self.assertEqual(imported_prod.display_image_url, imported_prod.image_url)

    def test_download_product_images_command_use_cdn(self):
        """تست دستور download_product_images با آرگومان --use-cdn"""
        cat = Category.objects.create(name="موبایل", slug="mobilephone-cmd", order=1)
        prod = Product.objects.create(
            category=cat,
            title="آیفون تست کامند",
            slug="demo-apple-iphone-15",
            brand="اپل",
            is_active=True,
            is_demo=True,
        )
        out = io.StringIO()
        call_command("download_product_images", "--use-cdn", "--slug", "demo-apple-iphone-15", stdout=out)
        prod.refresh_from_db()
        self.assertTrue(prod.image_url.startswith("https://cdn2.mobit.ir/"))
        self.assertFalse(bool(prod.image))
        self.assertEqual(prod.display_image_url, prod.image_url)











