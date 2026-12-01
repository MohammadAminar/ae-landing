import csv
import tempfile
import zipfile
from pathlib import Path
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.core.files.base import ContentFile
from django.http import HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from .importer import ALLOWED_IMAGE_EXTENSIONS, import_products_from_csv, normalize_product_image
from .models import (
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


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "show_section", "section_order", "section_title", "category_url", "order")
    list_editable = ("show_section", "section_order", "order")
    prepopulated_fields = {"slug": ("name",)}
    search_fields = ("name", "name_en", "subtitle", "section_title")
    fieldsets = (
        (None, {
            "fields": ("name", "name_en", "slug", "icon", "icon_url", "subtitle", "color_class", "order"),
        }),
        ("بخش اختصاصی محصولات در صفحه فرود", {
            "fields": ("show_section", "section_title", "section_order", "category_url"),
            "description": "تنظیمات نمایش سکشن اختصاصی کالاهای این دسته‌بندی در صفحه فرود",
        }),
    )


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    change_list_template = "admin/landing/product/change_list.html"
    list_display = (
        "title",
        "brand",
        "category",
        "price",
        "stock",
        "is_active",
        "is_featured",
        "sort_order",
        "is_deal",
        "is_viewed",
        "is_new",
        "is_gaming",
        "is_accessory",
        "fast_delivery",
    )
    list_filter = (
        "is_active",
        "is_featured",
        "category",
        "brand",
        "is_deal",
        "is_viewed",
        "is_new",
        "is_gaming",
        "is_accessory",
        "fast_delivery",
    )
    list_editable = ("is_active", "price", "stock", "is_featured", "sort_order", "is_deal", "is_viewed")
    prepopulated_fields = {"slug": ("title",)}
    search_fields = ("title", "title_en", "brand", "specs", "badge", "warranty_text", "buy_url", "alt_text")
    actions = ["import_products_action"]

    def save_model(self, request, obj, form, change):
        """Applies normalize_product_image when a new image file is uploaded."""
        if obj.image and ("image" in form.changed_data or not change):
            try:
                webp_bytes, img_warnings = normalize_product_image(obj.image)
                stem = Path(obj.image.name).stem
                file_name = f"{stem}.webp"
                obj.image.save(file_name, ContentFile(webp_bytes), save=False)
                for w in img_warnings:
                    messages.warning(request, f"هشدار تصویر برای «{obj.title}»: {w}")
            except Exception as e:
                obj.image = None
                messages.warning(request, f"خطا در پردازش تصویر: {e}. محصول بدون تصویر ذخیره شد.")
        super().save_model(request, obj, form, change)

    @admin.action(description="درون‌ریزی دسته‌ای محصولات از فایل CSV و تصاویر")
    def import_products_action(self, request, queryset):
        return HttpResponseRedirect(reverse("admin:landing_product_import_csv"))

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            path(
                "import-csv/",
                self.admin_site.admin_view(self.import_products_view),
                name="landing_product_import_csv",
            ),
            path(
                "import-csv/template/",
                self.admin_site.admin_view(self.download_template_view),
                name="landing_product_import_template",
            ),
        ]
        return custom_urls + urls

    def download_template_view(self, request):
        if not request.user.is_superuser:
            raise PermissionDenied("دسترسی تنها برای مدیران ارشد مجاز است.")
        template_path = Path(__file__).resolve().parent.parent / "products_template.csv"
        if not template_path.is_file():
            # Fallback content if file not found
            content = (
                "\ufeffname,brand,category_slug,buy_url,price,is_featured,sort_order,image_filename,image_url,alt_text\n"
                "[نام محصول],[برند],mobilephone,https://example.com/product,15000000,true,1,sample.webp,https://cdn2.mobit.ir/mobit/product/sample.jpg,[متن جایگزین تصویر]\n"
            ).encode("utf-8")
        else:
            with open(template_path, "rb") as f:
                content = f.read()

        response = HttpResponse(content, content_type="text/csv; charset=utf-8-sig")
        response["Content-Disposition"] = 'attachment; filename="products_template.csv"'
        return response

    def import_products_view(self, request):
        if not request.user.is_superuser:
            raise PermissionDenied("دسترسی به بخش درون‌ریزی دسته‌ای محصولات تنها برای مدیران ارشد (Superuser) مجاز است.")

        errors = []
        if request.method == "POST":
            csv_file = request.FILES.get("csv_file")
            zip_file = request.FILES.get("zip_file")
            dry_run = bool(request.POST.get("dry_run"))
            activate = bool(request.POST.get("activate"))

            # 1. Validate CSV
            if not csv_file:
                errors.append("لطفاً فایل CSV را انتخاب و بارگذاری نمایید.")
            elif csv_file.size > 1 * 1024 * 1024:
                errors.append(f"حجم فایل CSV بیش از حد مجاز است ({csv_file.size / (1024 * 1024):.2f} مگابایت). حداکثر حجم مجاز ۱ مگابایت می‌باشد.")

            # 2. Validate ZIP
            if zip_file:
                if zip_file.size > 50 * 1024 * 1024:
                    errors.append(f"حجم فایل ZIP بیش از حد مجاز است ({zip_file.size / (1024 * 1024):.2f} مگابایت). حداکثر حجم مجاز ۵۰ مگابایت می‌باشد.")
                else:
                    try:
                        with zipfile.ZipFile(zip_file) as zf:
                            total_uncompressed_size = 0
                            MAX_UNCOMPRESSED_LIMIT = 100 * 1024 * 1024  # 100 MB
                            for info in zf.infolist():
                                if info.is_dir():
                                    continue
                                # Symlink check: Unix file mode in high 16 bits of external_attr (0o120000)
                                if (info.external_attr >> 16) & 0o170000 == 0o120000:
                                    errors.append(f"پیوند نمادین (Symlink) در فایل زیپ غیرمجاز است: '{info.filename}'")
                                    break
                                total_uncompressed_size += info.file_size
                                if total_uncompressed_size > MAX_UNCOMPRESSED_LIMIT:
                                    errors.append("مجموع حجم فایل‌های غیرفشرده زیپ بیش از حد مجاز (حداکثر ۱۰۰ مگابایت) است.")
                                    break
                                fname = info.filename
                                # Ignore macOS metadata
                                if fname.startswith("__MACOSX/") or fname.endswith(".DS_Store") or fname.endswith("Thumbs.db"):
                                    continue
                                # Check path traversal in zip entry
                                if fname.startswith("/") or fname.startswith("\\") or ".." in Path(fname).parts:
                                    errors.append(f"مسیر ناامن در فایل فشرده شناسایی شد: '{fname}'")
                                    break
                                # Check extension
                                ext = Path(fname).suffix.lower()
                                if ext not in ALLOWED_IMAGE_EXTENSIONS:
                                    errors.append(
                                        f"فایل غیرمجاز در فایل زیپ شناسایی شد: '{fname}'. تنها فایل‌های تصویری مجاز هستند."
                                    )
                                    break
                    except zipfile.BadZipFile:
                        errors.append("فایل فشرده ارسالی معتبر نیست یا آسیب دیده است.")

            # 3. If valid, process import
            if not errors and csv_file:
                csv_bytes = csv_file.read()
                temp_dir_obj = None
                images_dir_path = None

                if zip_file:
                    temp_dir_obj = tempfile.TemporaryDirectory()
                    images_dir_path = Path(temp_dir_obj.name)
                    with zipfile.ZipFile(zip_file) as zf:
                        # Extract only safe, non-system, non-symlink files
                        for member in zf.infolist():
                            if member.is_dir():
                                continue
                            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                                continue
                            m_name = member.filename
                            if m_name.startswith("__MACOSX/") or m_name.endswith(".DS_Store") or m_name.endswith("Thumbs.db"):
                                continue
                            zf.extract(member, path=temp_dir_obj.name)

                try:
                    result = import_products_from_csv(
                        csv_source=csv_bytes,
                        images_folder=images_dir_path,
                        dry_run=dry_run,
                        activate=activate,
                    )
                finally:
                    if temp_dir_obj:
                        temp_dir_obj.cleanup()

                context = {
                    **self.admin_site.each_context(request),
                    "title": "گزارش درون‌ریزی دسته‌ای محصولات",
                    "result": result,
                    "opts": self.model._meta,
                }
                return TemplateResponse(request, "admin/landing/product/import_result.html", context)

        context = {
            **self.admin_site.each_context(request),
            "title": "درون‌ریزی دسته‌ای محصولات",
            "errors": errors,
            "opts": self.model._meta,
        }
        return TemplateResponse(request, "admin/landing/product/import_products.html", context)


@admin.register(SpecialOffer)
class SpecialOfferAdmin(admin.ModelAdmin):
    list_display = ("title", "product", "start_at", "end_at", "is_active")
    list_filter = ("is_active", "start_at", "end_at")
    list_editable = ("is_active",)
    search_fields = ("title", "product__title", "product__brand")


@admin.register(Testimonial)
class TestimonialAdmin(admin.ModelAdmin):
    list_display = ("name", "city", "rating", "is_approved", "created_at")
    list_filter = ("is_approved", "rating", "created_at")
    list_editable = ("is_approved",)
    search_fields = ("name", "city", "text")


@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ("question", "order", "is_active")
    list_editable = ("order", "is_active")
    search_fields = ("question", "answer")


@admin.register(SiteSettings)
class SiteSettingsAdmin(admin.ModelAdmin):
    list_display = ("__str__", "theme", "accent_preset", "phone", "whatsapp", "address", "email", "working_hours", "shop_url")
    fieldsets = (
        ("رنگ‌بندی و هویت بصری", {
            "fields": ("theme", "accent_preset")
        }),
        ("اطلاعات تماس و هویت", {
            "fields": ("shop_url", "phone", "whatsapp", "bale_url", "instagram_url", "address", "email", "working_hours", "enamad_html", "hero_image")
        }),
        ("درباره عصر ارتباط", {
            "fields": ("about_text", "about_image")
        }),
        ("تنظیمات نوار اعتماد (Trust Points)", {
            "description": "روشن یا خاموش کردن و ویرایش عناوین و توضیحات کارت‌های اعتماد و نماد فوتر",
            "fields": (
                ("trust_consultation_enabled", "trust_consultation_title", "trust_consultation_text"),
                ("trust_inquiry_enabled", "trust_inquiry_title", "trust_inquiry_text"),
                ("trust_shipping_enabled", "trust_shipping_title", "trust_shipping_text"),
                ("trust_invoice_enabled", "trust_invoice_title", "trust_invoice_text"),
            )
        }),
    )

    def has_add_permission(self, request):
        return not SiteSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj))
        if not request.user.is_superuser:
            if "enamad_html" not in readonly:
                readonly.append("enamad_html")
        return readonly


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ("name", "name_fa", "order", "is_active")
    list_editable = ("order", "is_active")
    list_filter = ("is_active", "categories")
    search_fields = ("name", "name_fa")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("categories",)


@admin.register(Page)
class PageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "is_active", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("title", "content")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(Banner)
class BannerAdmin(admin.ModelAdmin):
    list_display = ("title", "banner_type", "badge", "order", "is_active")
    list_filter = ("banner_type", "is_active")
    list_editable = ("order", "is_active")
    search_fields = ("title", "subtitle")


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "category_name", "author", "read_time", "created_at")
    prepopulated_fields = {"slug": ("title",)}
    search_fields = ("title", "excerpt", "category_name")


@admin.register(Newsletter)
class NewsletterAdmin(admin.ModelAdmin):
    list_display = ("contact", "created_at")
    search_fields = ("contact",)


def sanitize_csv_formula(val):
    """
    جلوگیری از حمله CSV Formula Injection (تزریق فرمول در اکسل و شیتس).
    اگر مقدار متنی با کاراکترهای =, +, -, @, \t, \r شروع شود، با کاراکتر ' امن‌سازی می‌شود.
    """
    if val is None:
        return ""
    val_str = str(val)
    if val_str and val_str[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{val_str}"
    return val_str


@admin.register(ConsultationRequest)
class ConsultationRequestAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone_number", "product_interest", "created_at", "is_called")
    list_filter = ("is_called", "created_at")
    list_editable = ("is_called",)
    search_fields = ("full_name", "phone_number", "product_interest", "notes", "ip_address")
    actions = ["export_as_csv"]

    @admin.action(description="خروجی فایل CSV از درخواست‌های انتخاب‌شده")
    def export_as_csv(self, request, queryset):
        response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
        response["Content-Disposition"] = 'attachment; filename="consultation_requests.csv"'
        response.write("\ufeff".encode("utf-8"))
        writer = csv.writer(response)
        writer.writerow([
            "شناسه",
            "نام و نام خانوادگی",
            "شماره تماس",
            "کالای مورد نظر",
            "توضیحات",
            "آدرس IP",
            "زمان ثبت",
            "تماس گرفته شد؟",
        ])
        for req in queryset:
            writer.writerow([
                req.id,
                sanitize_csv_formula(req.full_name),
                sanitize_csv_formula(req.phone_number),
                sanitize_csv_formula(req.product_interest),
                sanitize_csv_formula(req.notes),
                sanitize_csv_formula(req.ip_address or ""),
                req.created_at.strftime("%Y-%m-%d %H:%M:%S") if req.created_at else "",
                "بله" if req.is_called else "خیر",
            ])
        return response
