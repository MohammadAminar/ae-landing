import re
from django.core.validators import URLValidator
from django.db import models
from django.utils import timezone

http_https_url_validator = URLValidator(schemes=["http", "https"])

PERSIAN_ARABIC_DIGITS_MAP = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)


class Category(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام دسته‌بندی")
    name_en = models.CharField(max_length=100, blank=True, verbose_name="نام انگلیسی")
    slug = models.SlugField(max_length=100, unique=True, allow_unicode=True, verbose_name="نامک (Slug)")
    icon = models.CharField(max_length=50, default="smartphone", verbose_name="آیکون (نام نماد یا کد)")
    icon_url = models.URLField(max_length=500, blank=True, validators=[http_https_url_validator], verbose_name="آدرس آیکون وب‌پی (اختیاری)")
    subtitle = models.CharField(max_length=150, blank=True, verbose_name="توضیح کوتاه زیر عنوان")
    color_class = models.CharField(
        max_length=50,
        default="blue",
        choices=[
            ("blue", "آبی سازمانی"),
            ("orange", "نارنجی"),
            ("purple", "بنفش"),
            ("emerald", "سبز زمردی"),
            ("rose", "قرمز تخفیف"),
            ("amber", "کهربایی"),
            ("cyan", "فیروزه‌ای"),
        ],
        verbose_name="تم رنگی کارت",
    )
    order = models.PositiveIntegerField(default=0, verbose_name="ترتیب نمایش")

    show_section = models.BooleanField(
        default=False,
        verbose_name="نمایش بخش اختصاصی محصولات",
        help_text="اگر تیک بخورد، این دسته یک بخش محصولات جدا در صفحه دارد",
    )
    section_title = models.CharField(
        max_length=150,
        blank=True,
        default="",
        verbose_name="عنوان بخش اختصاصی",
        help_text="عنوان نمایشی بخش محصولات این دسته (اختیاری؛ در صورت خالی بودن از نام دسته استفاده می‌شود)",
    )
    section_order = models.PositiveIntegerField(
        default=0,
        verbose_name="ترتیب نمایش بخش",
        help_text="اولویت و ترتیب قرارگیری بخش این دسته در صفحه",
    )
    category_url = models.URLField(
        max_length=500,
        blank=True,
        default="",
        validators=[http_https_url_validator],
        verbose_name="لینک اختصاصی دسته‌بندی (اختیاری)",
        help_text="آدرس مقصد دکمه مشاهده همه یا کلیک روی کارت دسته‌بندی",
    )

    class Meta:
        verbose_name = "دسته‌بندی"
        verbose_name_plural = "دسته‌بندی‌ها"
        ordering = ["order", "id"]

    def __str__(self):
        return self.name

    @property
    def active_brands_display(self):
        active_brands = self.category_brands.filter(is_active=True).order_by("order", "id")
        if active_brands.exists():
            return "، ".join([b.name_fa for b in active_brands[:4]])
        return ""


class Product(models.Model):
    title = models.CharField(max_length=255, verbose_name="عنوان فارسی محصول")
    title_en = models.CharField(max_length=255, blank=True, verbose_name="عنوان انگلیسی")
    slug = models.SlugField(max_length=255, unique=True, allow_unicode=True, verbose_name="نامک (Slug)")
    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="products",
        verbose_name="دسته‌بندی",
    )
    brand = models.CharField(max_length=100, verbose_name="برند کالا")
    price = models.BigIntegerField(null=True, blank=True, verbose_name="قیمت اصلی (تومان) - اختیاری")
    stock = models.PositiveIntegerField(default=15, verbose_name="تعداد در انبار")
    warranty_text = models.CharField(max_length=150, blank=True, default="", verbose_name="گارانتی (اختیاری)")
    image = models.ImageField(
        upload_to="products/",
        null=True,
        blank=True,
        verbose_name="تصویر محصول",
        help_text="عکس محصول با پس‌زمینه سفید یا شفاف، حداقل ۸۰۰ پیکسل از ضلع بلند، محصول در مرکز. نیازی به برش نیست.",
    )
    image_url = models.URLField(
        max_length=500,
        blank=True,
        default="",
        validators=[http_https_url_validator],
        verbose_name="لینک تصویر محصول (اختیاری)",
        help_text="آدرس مستقیم تصویر محصول از CDN یا منبع معتبر (http/https)",
    )
    alt_text = models.CharField(
        max_length=255,
        blank=True,
        default="",
        verbose_name="متن جایگزین تصویر (Alt)",
    )
    badge = models.CharField(max_length=80, blank=True, default="", verbose_name="برچسب کارت (اختیاری)")
    specs = models.TextField(
        blank=True,
        help_text="هر مشخصه را در یک سطر جدید وارد کنید (با علامت - یا بولت)",
        verbose_name="مشخصات کلیدی",
    )

    # تب‌ها و جایگاه‌های نمایش
    is_active = models.BooleanField(default=False, verbose_name="فعال باشد؟")
    is_demo = models.BooleanField(default=False, db_index=True, verbose_name="محصول آزمایشی (دِمو)")
    fast_delivery = models.BooleanField(default=True, verbose_name="ارسال سریع")
    is_deal = models.BooleanField(default=False, verbose_name="پیشنهاد شگفت‌انگیز عصر ارتباط")
    is_featured = models.BooleanField(default=False, verbose_name="محصول منتخب عصر ارتباط")
    is_viewed = models.BooleanField(default=False, verbose_name="پربازدیدترین کالاها")
    is_new = models.BooleanField(default=False, verbose_name="جدیدترین کالاها")
    is_gaming = models.BooleanField(default=False, verbose_name="منتخب گیمرها")
    is_accessory = models.BooleanField(default=False, verbose_name="لوازم جانبی پرطرفدار")

    buy_url = models.URLField(max_length=500, blank=True, default="", validators=[http_https_url_validator], verbose_name="لینک خرید کالا (اختیاری)")
    sort_order = models.IntegerField(default=0, verbose_name="ترتیب نمایش")

    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")

    class Meta:
        verbose_name = "محصول"
        verbose_name_plural = "محصولات"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.title} ({self.brand})"

    @property
    def warranty(self):
        return self.warranty_text

    @warranty.setter
    def warranty(self, value):
        self.warranty_text = value or ""

    @property
    def current_price(self):
        return self.price

    @property
    def display_image_url(self):
        if self.image:
            try:
                return self.image.url
            except Exception:
                pass
        return self.image_url or ""

    @property
    def specs_list(self):
        if not self.specs:
            return []
        lines = [line.strip().lstrip("-•* ") for line in self.specs.splitlines() if line.strip()]
        return lines


class SpecialOffer(models.Model):
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="special_offers",
        verbose_name="محصول",
    )
    title = models.CharField(max_length=200, verbose_name="عنوان پیشنهاد ویژه")
    start_at = models.DateTimeField(verbose_name="زمان شروع")
    end_at = models.DateTimeField(verbose_name="زمان پایان")
    is_active = models.BooleanField(default=True, verbose_name="فعال باشد؟")

    class Meta:
        verbose_name = "پیشنهاد ویژه"
        verbose_name_plural = "پیشنهادهای ویژه"
        ordering = ["-end_at"]

    def __str__(self):
        return f"{self.title} - {self.product.title}"

    @property
    def is_currently_active(self):
        now = timezone.now()
        return self.is_active and self.start_at <= now <= self.end_at


class Testimonial(models.Model):
    name = models.CharField(max_length=120, verbose_name="نام و نام خانوادگی")
    city = models.CharField(max_length=100, blank=True, verbose_name="شهر")
    text = models.TextField(verbose_name="متن نظر")
    rating = models.PositiveSmallIntegerField(default=5, verbose_name="امتیاز (از ۵)")
    is_approved = models.BooleanField(default=False, verbose_name="تأیید شده برای نمایش؟")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")

    class Meta:
        verbose_name = "نظر مشتری"
        verbose_name_plural = "نظرات مشتریان"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.city})" if self.city else self.name


class FAQ(models.Model):
    question = models.CharField(max_length=255, verbose_name="پرسش")
    answer = models.TextField(verbose_name="پاسخ")
    order = models.PositiveIntegerField(default=0, verbose_name="ترتیب نمایش")
    is_active = models.BooleanField(default=True, verbose_name="فعال باشد؟")

    class Meta:
        verbose_name = "پرسش متداول"
        verbose_name_plural = "پرسش‌های متداول"
        ordering = ["order", "id"]

    def __str__(self):
        return self.question


class SiteSettings(models.Model):
    THEME_CHOICES = [
        ("light", "روشن"),
        ("dark", "تاریک"),
    ]

    ACCENT_PRESET_CHOICES = [
        ("blue", "آبی"),
        ("emerald", "زمردی"),
        ("rose", "رز"),
    ]

    theme = models.CharField(
        max_length=10,
        choices=THEME_CHOICES,
        default="light",
        verbose_name="تم رنگی صفحه",
        help_text="تم رنگی صفحه",
    )
    accent_preset = models.CharField(
        max_length=20,
        choices=ACCENT_PRESET_CHOICES,
        default="blue",
        verbose_name="رنگ تأکیدی صفحه",
        help_text="رنگ تأکیدی صفحه",
    )
    phone = models.CharField(max_length=50, blank=True, verbose_name="شماره تلفن")
    whatsapp = models.CharField(max_length=50, blank=True, verbose_name="شماره یا لینک واتساپ")
    bale_url = models.URLField(max_length=500, blank=True, default="", validators=[http_https_url_validator], verbose_name="لینک پیام‌رسان بله (اختیاری)")
    instagram_url = models.URLField(max_length=500, blank=True, default="", validators=[http_https_url_validator], verbose_name="لینک اینستاگرام (اختیاری)")
    address = models.CharField(max_length=255, blank=True, verbose_name="آدرس فروشگاه")
    email = models.EmailField(blank=True, verbose_name="ایمیل فروشگاه")
    working_hours = models.CharField(max_length=150, blank=True, verbose_name="ساعات کاری و پاسخگویی")
    enamad_html = models.TextField(blank=True, verbose_name="کد اینماد (HTML)")
    hero_image = models.ImageField(upload_to="site/", null=True, blank=True, verbose_name="تصویر بخش هیرو (اختیاری)")
    shop_url = models.URLField(max_length=500, blank=True, default="", validators=[http_https_url_validator], verbose_name="آدرس فروشگاه آنلاین (اختیاری)")
    about_text = models.TextField(blank=True, default="", verbose_name="متن درباره عصر ارتباط (اختیاری)")
    about_image = models.ImageField(upload_to="site/", null=True, blank=True, verbose_name="تصویر درباره ما (اختیاری)")

    # بخش قابل ویرایش نوار اعتماد (Trust Points)
    trust_consultation_enabled = models.BooleanField(
        default=True,
        verbose_name="نمایش مشاوره تخصصی خرید",
    )
    trust_consultation_title = models.CharField(
        max_length=100,
        default="مشاوره تخصصی خرید",
        verbose_name="عنوان مشاوره تخصصی",
    )
    trust_consultation_text = models.CharField(
        max_length=150,
        default="راهنمایی فنی متناسب با نیاز شما",
        verbose_name="توضیح مشاوره تخصصی",
    )

    trust_shipping_enabled = models.BooleanField(
        default=False,
        verbose_name="نمایش ارسال به سراسر کشور",
    )
    trust_shipping_title = models.CharField(
        max_length=100,
        default="ارسال به سراسر کشور",
        verbose_name="عنوان ارسال به سراسر کشور",
    )
    trust_shipping_text = models.CharField(
        max_length=150,
        default="بسته‌بندی ایمن و تحویل مطمئن",
        verbose_name="توضیح ارسال سراسری",
    )

    trust_invoice_enabled = models.BooleanField(
        default=False,
        verbose_name="نمایش ارائه فاکتور رسمی",
    )
    trust_invoice_title = models.CharField(
        max_length=100,
        default="ارائه فاکتور رسمی",
        verbose_name="عنوان ارائه فاکتور رسمی",
    )
    trust_invoice_text = models.CharField(
        max_length=150,
        default="صدور فاکتور معتبر همراه با کالا",
        verbose_name="توضیح ارائه فاکتور",
    )

    trust_inquiry_enabled = models.BooleanField(
        default=True,
        verbose_name="نمایش استعلام قیمت روز",
    )
    trust_inquiry_title = models.CharField(
        max_length=100,
        default="استعلام قیمت روز",
        verbose_name="عنوان استعلام قیمت روز",
    )
    trust_inquiry_text = models.CharField(
        max_length=150,
        default="اطلاع سریع از موجودی و قیمت دقیق",
        verbose_name="توضیح استعلام قیمت روز",
    )

    class Meta:
        verbose_name = "تنظیمات اطلاعات تماس و اعتماد سایت"
        verbose_name_plural = "تنظیمات اطلاعات تماس و اعتماد سایت"

    def __str__(self):
        return "تنظیمات اطلاعات تماس و اعتماد سایت"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(id=1)
        return obj

    @property
    def normalized_whatsapp(self):
        """
        شماره واتساپ نرمال‌شده با کد ۹۸ (مثلاً 989123456789).
        اگر آدرس اینترنتی کامل باشد، دست‌نخورده بازگردانده می‌شود.
        """
        if not self.whatsapp:
            return ""
        val = str(self.whatsapp).translate(PERSIAN_ARABIC_DIGITS_MAP).strip()
        if val.startswith("http://") or val.startswith("https://"):
            return val
        digits = re.sub(r"\D", "", val)
        if digits.startswith("0098"):
            digits = "98" + digits[4:]
        elif digits.startswith("09"):
            digits = "98" + digits[1:]
        elif digits.startswith("98"):
            digits = digits
        elif digits.startswith("9") and len(digits) == 10:
            digits = "98" + digits
        return digits

    @property
    def whatsapp_url(self):
        """
        لینک معتبر wa.me با شماره نرمال‌شده یا لینک اختصاصی واتساپ.
        """
        norm = self.normalized_whatsapp
        if not norm:
            return ""
        if norm.startswith("http://") or norm.startswith("https://"):
            return norm
        return f"https://wa.me/{norm}"

    @property
    def normalized_phone(self):
        """
        شماره تلفن نرمال‌شده شامل ارقام انگلیسی و علامت + اختیاری.
        """
        if not self.phone:
            return ""
        val = str(self.phone).translate(PERSIAN_ARABIC_DIGITS_MAP).strip()
        return re.sub(r"[^\d+]", "", val)

    @property
    def phone_tel_url(self):
        """
        آدرس لینک تماس تلفنی معتبر (tel:...).
        """
        norm = self.normalized_phone
        return f"tel:{norm}" if norm else ""

    @property
    def effective_theme(self):
        if self.theme in ("light", "dark"):
            return self.theme
        return "light"

    @property
    def effective_accent_preset(self):
        if self.effective_theme == "light":
            return "navy"
        if self.accent_preset in ("blue", "emerald", "rose"):
            return self.accent_preset
        return "blue"

    @property
    def active_trust_points(self):
        items = []
        if self.trust_consultation_enabled:
            items.append({
                "key": "consultation",
                "title": self.trust_consultation_title,
                "text": self.trust_consultation_text,
                "bg_class": "bg-ae-surface-high text-ae-accent-text",
                "icon": "headset",
            })
        if self.trust_shipping_enabled:
            items.append({
                "key": "shipping",
                "title": self.trust_shipping_title,
                "text": self.trust_shipping_text,
                "bg_class": "bg-ae-surface-high text-ae-accent-text",
                "icon": "truck",
            })
        if self.trust_invoice_enabled:
            items.append({
                "key": "invoice",
                "title": self.trust_invoice_title,
                "text": self.trust_invoice_text,
                "bg_class": "bg-ae-surface-high text-ae-accent-text",
                "icon": "invoice",
            })
        if self.trust_inquiry_enabled:
            items.append({
                "key": "inquiry",
                "title": self.trust_inquiry_title,
                "text": self.trust_inquiry_text,
                "bg_class": "bg-ae-surface-high text-ae-accent-text",
                "icon": "clock",
            })
        return items

    @property
    def footer_trust_badge(self):
        badges = []
        if self.trust_invoice_enabled:
            badges.append(self.trust_invoice_title)
        if self.trust_consultation_enabled:
            badges.append(self.trust_consultation_title)
        elif self.trust_inquiry_enabled:
            badges.append(self.trust_inquiry_title)
        if badges:
            return " و ".join(badges)
        return ""


class Brand(models.Model):
    name = models.CharField(max_length=100, verbose_name="نام برند (انگلیسی)")
    name_fa = models.CharField(max_length=100, verbose_name="نام فارسی برند")
    slug = models.SlugField(max_length=100, unique=True, allow_unicode=True, verbose_name="نامک (Slug)")
    categories = models.ManyToManyField(
        Category,
        blank=True,
        related_name="category_brands",
        verbose_name="دسته‌بندی‌های مرتبط",
    )
    order = models.PositiveIntegerField(default=0, verbose_name="ترتیب نمایش")
    is_active = models.BooleanField(default=False, verbose_name="فعال باشد؟")

    class Meta:
        verbose_name = "برند"
        verbose_name_plural = "برندها"
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.name} ({self.name_fa})"


class Page(models.Model):
    title = models.CharField(max_length=200, verbose_name="عنوان صفحه")
    slug = models.SlugField(max_length=100, unique=True, allow_unicode=True, verbose_name="نامک (Slug)")
    content = models.TextField(blank=True, verbose_name="محتوای صفحه")
    is_active = models.BooleanField(default=True, verbose_name="فعال باشد؟")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ ثبت")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="آخرین بروزرسانی")

    class Meta:
        verbose_name = "برگه متنی"
        verbose_name_plural = "برگه‌های متنی"

    def __str__(self):
        return self.title


class Banner(models.Model):
    BANNER_TYPES = (
        ("slider", "اسلایدر بزرگ بالای صفحه (Hero Slider)"),
        ("hero_side", "بنر کناری اسلایدر"),
        ("mid_banner", "بنر میانی دوتایی"),
        ("quad_banner", "بنر چهارگانه شبکه‌ای"),
    )

    title = models.CharField(max_length=200, verbose_name="عنوان اصلی بنر")
    subtitle = models.CharField(max_length=255, blank=True, verbose_name="زیرعنوان یا توضیح بنر")
    badge = models.CharField(max_length=80, blank=True, verbose_name="برچسب بالای بنر")
    button_text = models.CharField(max_length=60, default="مشاهده و استعلام", verbose_name="متن دکمه")
    button_url = models.CharField(max_length=255, default="#", verbose_name="لینک دکمه")
    banner_type = models.CharField(max_length=30, choices=BANNER_TYPES, default="slider", verbose_name="نوع بنر")
    icon = models.CharField(max_length=50, default="smartphone", verbose_name="نام نماد")
    image_desktop_url = models.URLField(max_length=500, blank=True, validators=[http_https_url_validator], verbose_name="آدرس تصویر دسکتاپ")
    image_mobile_url = models.URLField(max_length=500, blank=True, validators=[http_https_url_validator], verbose_name="آدرس تصویر موبایل")
    gradient = models.CharField(
        max_length=120,
        default="from-slate-900 to-blue-950",
        verbose_name="کلاس‌های گرادینت پس‌زمینه",
    )
    order = models.PositiveIntegerField(default=0, verbose_name="ترتیب نمایش")
    is_active = models.BooleanField(default=True, verbose_name="فعال باشد؟")

    class Meta:
        verbose_name = "بنر و اسلایدر"
        verbose_name_plural = "بنرها و اسلایدرها"
        ordering = ["order", "id"]

    def __str__(self):
        return f"[{self.get_banner_type_display()}] {self.title}"


class Article(models.Model):
    title = models.CharField(max_length=255, verbose_name="عنوان مقاله")
    slug = models.SlugField(max_length=255, unique=True, allow_unicode=True, verbose_name="نامک (Slug)")
    excerpt = models.TextField(verbose_name="خلاصه مقاله")
    author = models.CharField(max_length=100, default="تحریریه عصر ارتباط", verbose_name="نویسنده")
    read_time = models.CharField(max_length=50, default="۵ دقیقه مطالعه", verbose_name="زمان مطالعه")
    icon = models.CharField(max_length=50, default="newspaper", verbose_name="نام نماد")
    category_name = models.CharField(max_length=80, default="راهنمای خرید", verbose_name="دسته‌بندی مقاله")
    image_url = models.URLField(max_length=500, blank=True, validators=[http_https_url_validator], verbose_name="آدرس تصویر مقاله")
    image = models.FileField(upload_to="articles/", null=True, blank=True, verbose_name="تصویر مقاله")
    created_at = models.DateField(auto_now_add=True, verbose_name="تاریخ انتشار")

    class Meta:
        verbose_name = "مقاله و راهنمای خرید"
        verbose_name_plural = "مقالات مجله عصر ارتباط"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.title


class Newsletter(models.Model):
    contact = models.CharField(max_length=150, unique=True, verbose_name="شماره تماس یا ایمیل")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="تاریخ عضویت")

    class Meta:
        verbose_name = "عضو خبرنامه"
        verbose_name_plural = "اعضای خبرنامه عصر ارتباط"
        ordering = ["-created_at"]

    def __str__(self):
        return self.contact


class ConsultationRequest(models.Model):
    full_name = models.CharField(max_length=120, verbose_name="نام و نام خانوادگی")
    phone_number = models.CharField(max_length=20, verbose_name="شماره تماس / موبایل")
    product_interest = models.CharField(
        max_length=200,
        blank=True,
        default="مشاوره عمومی کالای دیجیتال",
        verbose_name="کالای مورد نظر یا زمینه مشاوره",
    )
    notes = models.TextField(blank=True, verbose_name="توضیحات تکمیلی یا پرسش")
    ip_address = models.GenericIPAddressField(null=True, blank=True, verbose_name="آدرس IP")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ثبت")
    is_called = models.BooleanField(default=False, verbose_name="تماس گرفته شد؟")

    class Meta:
        verbose_name = "درخواست مشاوره خرید"
        verbose_name_plural = "درخواست‌های مشاوره خرید"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.full_name} ({self.phone_number})"
