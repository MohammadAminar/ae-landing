import os
import time
import re
import ipaddress
from django.conf import settings
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db.models import Q
from django.utils import timezone
from django.core.cache import cache
from django.core.validators import EmailValidator, ValidationError
from .models import (
    Category,
    Product,
    SpecialOffer,
    Testimonial,
    FAQ,
    Banner,
    Article,
    Newsletter,
    ConsultationRequest,
    Brand,
    Page,
    SiteSettings,
)

PERSIAN_ARABIC_DIGITS_MAP = str.maketrans(
    "۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩",
    "01234567890123456789",
)


def get_client_ip(request):
    """
    دریافت و اعتبارسنجی آدرس IP کلاینت با ماژول استاندارد ipaddress:
    فقط در صورتی که TRUSTED_PROXY_HEADER در تنظیمات ست شده باشد خوانده می‌شود،
    در غیر این صورت صرفاً REMOTE_ADDR خوانده شده و برای جلوگیری از خطای ۵۰۰ یا جعل هدر
    به‌صورت امن اعتبارسنجی می‌شود.
    """
    trusted_header = os.getenv("TRUSTED_PROXY_HEADER") or getattr(settings, "TRUSTED_PROXY_HEADER", "")
    trusted_header = str(trusted_header).strip() if trusted_header else ""
    ip_candidate = ""

    if trusted_header:
        meta_key = (
            trusted_header
            if trusted_header.startswith("HTTP_")
            else f"HTTP_{trusted_header.upper().replace('-', '_')}"
        )
        val = request.META.get(meta_key) or request.META.get(trusted_header)
        if val:
            for part in str(val).split(","):
                part_clean = part.strip()
                try:
                    ipaddress.ip_address(part_clean)
                    ip_candidate = part_clean
                    break
                except (ValueError, TypeError):
                    continue

    if not ip_candidate:
        ip_candidate = request.META.get("REMOTE_ADDR", "127.0.0.1")

    try:
        return str(ipaddress.ip_address(ip_candidate))
    except (ValueError, TypeError):
        fallback = request.META.get("REMOTE_ADDR", "127.0.0.1")
        try:
            return str(ipaddress.ip_address(fallback))
        except (ValueError, TypeError):
            return "127.0.0.1"


def landing_page(request):
    """
    صفحه اصلی فروشگاه عصر ارتباط
    نمایش همان صفحه فرود مدرن Aurora Glass بدون حالت پیش‌نمایش (preview mode)
    """
    return aurora_glass_page(request, force_no_preview=True)


ALLOWED_THEMES = ("light", "dark")
ALLOWED_ACCENTS = ("blue", "emerald", "rose")


def aurora_glass_page(request, force_no_preview=False):
    """
    نمایش صفحه فرود فروشگاهی اختصاصی با طراحی مدرن Aurora Glass
    پشتیبانی از پیش‌نمایش طرح برای مدیران: /aurora/?preview=design
    """
    preview_requested = request.GET.get("preview") == "design" and not force_no_preview
    is_staff_or_debug = getattr(request.user, "is_staff", False) or getattr(settings, "DEBUG", False)
    is_preview_mode = preview_requested and is_staff_or_debug

    primary_slugs = ["mobilephone", "computer-devices", "smart-watch", "game-console", "mobile-accessories"]
    cat_qs = list(Category.objects.filter(slug__in=primary_slugs))
    cat_dict = {c.slug: c for c in cat_qs}
    categories = [cat_dict[s] for s in primary_slugs if s in cat_dict]
    if len(categories) < 5:
        existing_ids = {c.id for c in categories}
        for c in Category.objects.exclude(id__in=existing_ids).order_by("order", "id"):
            categories.append(c)
            if len(categories) == 5:
                break

    # SiteSettings & Trust points logic:
    # "مشاوره تخصصی خرید" و "استعلام قیمت روز" فقط در صورت پر بودن تلفن یا واتساپ نمایش داده می‌شوند
    site_settings = SiteSettings.get_solo()
    if is_staff_or_debug and site_settings:
        theme_param = request.GET.get("theme")
        if theme_param in ALLOWED_THEMES:
            site_settings.theme = theme_param
        accent_param = request.GET.get("accent")
        if accent_param in ALLOWED_ACCENTS:
            site_settings.accent_preset = accent_param
    has_contact = bool(site_settings and (site_settings.phone or site_settings.whatsapp or site_settings.bale_url))

    def _attach_product_url(prod):
        if prod.buy_url:
            prod.resolved_url = prod.buy_url
        elif prod.category and prod.category.category_url:
            prod.resolved_url = prod.category.category_url
        elif site_settings and site_settings.shop_url:
            prod.resolved_url = site_settings.shop_url
        else:
            prod.resolved_url = ""
        prod.is_external_url = bool(prod.resolved_url and prod.resolved_url.startswith(("http://", "https://")))

    # Curated 4-item showcase for Landing Page (funneling visitors to mobit.ir)
    featured_qs = Product.objects.filter(is_active=True).select_related("category")
    if not getattr(settings, "DEBUG", False):
        featured_qs = featured_qs.filter(is_demo=False)
    featured_products = list(featured_qs.order_by("-is_featured", "sort_order", "id")[:4])
    for prod in featured_products:
        _attach_product_url(prod)

    # Single bestselling spotlight product for Hero Showcase
    bestseller_product = featured_qs.order_by("-is_viewed", "-is_featured", "sort_order", "id").first()
    if bestseller_product:
        _attach_product_url(bestseller_product)

    featured_view_all_url = site_settings.shop_url if (site_settings and site_settings.shop_url) else ""

    # Landing Page navigation links (concise, section-oriented)
    nav_section_links = []
    if featured_products:
        nav_section_links.append({"title": "منتخب‌های مبیت", "url": "#featured-products"})
    if site_settings and site_settings.about_text and site_settings.about_text.strip():
        nav_section_links.append({"title": "درباره مبیت", "url": "#about"})

    # Category cards act as direct gateways to mobit.ir categories (fallback to shop_url or showcase)
    for c in categories:
        if c.category_url:
            c.target_url = c.category_url
        elif site_settings and site_settings.shop_url:
            c.target_url = site_settings.shop_url
        elif featured_products:
            c.target_url = "#featured-products"
        else:
            c.target_url = ""
        c.is_external = bool(c.target_url and c.target_url.startswith(("http://", "https://")))

    # Hero Category Chips: map each slug to its mobit.ir category URL or fallback
    hero_chip_defs = [
        ("mobilephone", "گوشی موبایل"),
        ("computer-devices", "لپ‌تاپ"),
        ("smart-watch", "ساعت هوشمند"),
        ("game-console", "کنسول بازی"),
    ]
    all_cat_dict = {c.slug: c for c in Category.objects.filter(slug__in=[s for s, _ in hero_chip_defs])}
    hero_chips = []
    for slug, label in hero_chip_defs:
        cat_obj = all_cat_dict.get(slug)
        if is_preview_mode:
            target_url = "#categories"
        elif cat_obj and cat_obj.category_url:
            target_url = cat_obj.category_url
        elif site_settings and site_settings.shop_url:
            target_url = site_settings.shop_url
        elif categories:
            target_url = "#categories"
        else:
            target_url = ""
        hero_chips.append({
            "slug": slug,
            "label": label,
            "url": target_url,
            "is_external": bool(target_url and target_url.startswith(("http://", "https://"))),
        })

    now = timezone.now()
    offer_qs = SpecialOffer.objects.filter(
        is_active=True,
        product__is_active=True,
        start_at__lte=now,
        end_at__gt=now,
    )
    if not getattr(settings, "DEBUG", False):
        offer_qs = offer_qs.filter(product__is_demo=False)
    special_offer = (
        offer_qs.select_related("product")
        .first()
    )

    brands = list(Brand.objects.filter(is_active=True).order_by("order", "id"))
    testimonials = list(Testimonial.objects.filter(is_approved=True).order_by("-created_at")[:6])

    faqs = [
        f
        for f in FAQ.objects.filter(is_active=True).order_by("order", "id")
        if f.answer and f.answer.strip() and not ("[" in f.answer and "]" in f.answer)
    ]

    trust_points = []
    if site_settings:
        for p in site_settings.active_trust_points:
            if p["key"] in ("consultation", "inquiry"):
                if has_contact:
                    trust_points.append(p)
            else:
                trust_points.append(p)

    # Staff-only setup notice checklist
    missing_settings = []
    if not (site_settings and site_settings.shop_url):
        missing_settings.append("آدرس فروشگاه آنلاین (shop_url)")
    if not featured_products:
        missing_settings.append("محصولات منتخب (حداقل یک محصول با is_active=True و is_featured=True)")
    if not has_contact:
        missing_settings.append("شماره تلفن یا پیام‌رسان فروشگاه (phone / WhatsApp / Bale)")
    if not (site_settings and site_settings.about_text and site_settings.about_text.strip()):
        missing_settings.append("متن درباره عصر ارتباط (about_text)")

    context = {
        "categories": categories,
        "hero_chips": hero_chips,
        "nav_section_links": nav_section_links,
        "bestseller_product": bestseller_product,
        "featured_products": featured_products,
        "featured_view_all_url": featured_view_all_url,
        "special_offer": special_offer,
        "brands": brands,
        "testimonials": testimonials,
        "faqs": faqs,
        "trust_points": trust_points,
        "missing_settings": missing_settings,
        "is_preview_mode": is_preview_mode,
        "site_settings": site_settings,
    }
    return render(request, "landing/aurora_glass.html", context)


def privacy_policy(request):
    """
    نمایش صفحه حریم خصوصی
    """
    page = Page.objects.filter(slug="privacy", is_active=True).first()
    content = (page.content or "").strip() if page else ""
    if not page or not content or content == "[متن حریم خصوصی فروشگاه]":
        from django.http import Http404
        raise Http404("صفحه مورد نظر یافت نشد.")
    return render(request, "landing/page.html", {"page": page})


@require_POST
def consultation_request(request):
    """
    ثبت درخواست مشاوره خرید و سرنخ (Lead) در دیتابیس
    شامل:
    ۱. بررسی فیلد هانی‌پات (Honeypot) جهت مسدودسازی ربات‌ها
    ۲. محدودیت حداکثر ۵ ارسال در هر ساعت برای هر IP با کش امن
    ۳. اعتبارسنجی طول و الگوی ورودی‌ها
    ۴. ذخیره اطلاعات و بازگرداندن پاسخ مناسب
    """
    # 1. Honeypot check
    honeypot = request.POST.get("website", "").strip() or request.POST.get("b_address", "").strip()
    if honeypot:
        return JsonResponse(
            {"status": "error", "message": "درخواست نامعتبر است."},
            status=400,
        )

    # 2. Rate limiting (max 5 requests per hour per IP)
    client_ip = get_client_ip(request)
    cache_key = f"consult_rate_{client_ip}"
    current_time = time.time()
    try:
        history_val = cache.get(cache_key)
        request_history = history_val if isinstance(history_val, list) else []
        request_history = [t for t in request_history if isinstance(t, (int, float)) and current_time - t < 3600]
    except Exception:
        request_history = []

    if len(request_history) >= 5:
        return JsonResponse(
            {
                "status": "error",
                "message": "تعداد درخواست‌های شما بیش از حد مجاز است. حداکثر ۵ درخواست در هر ساعت مجاز می‌باشد.",
            },
            status=429,
        )

    full_name = request.POST.get("full_name", "").strip()
    phone_number = request.POST.get("phone_number", "").strip() or request.POST.get("mobile", "").strip()
    product_interest = request.POST.get("product_interest", "").strip() or request.POST.get("product", "").strip()
    notes = request.POST.get("notes", "").strip()

    if not full_name or len(full_name) < 2:
        return JsonResponse(
            {"status": "error", "message": "لطفاً نام و نام خانوادگی خود را به صورت کامل وارد نمایید."},
            status=400,
        )

    if len(full_name) > 120:
        return JsonResponse(
            {"status": "error", "message": "طول نام و نام خانوادگی حداکثر می‌تواند ۱۲۰ کاراکتر باشد."},
            status=400,
        )

    if len(product_interest) > 200:
        return JsonResponse(
            {"status": "error", "message": "طول عنوان کالای مورد نظر حداکثر می‌تواند ۲۰۰ کاراکتر باشد."},
            status=400,
        )

    if len(notes) > 1000:
        return JsonResponse(
            {"status": "error", "message": "طول توضیحات تکمیلی حداکثر می‌تواند ۱۰۰۰ کاراکتر باشد."},
            status=400,
        )

    # Normalize Persian/Arabic digits to English
    clean_phone = phone_number.translate(PERSIAN_ARABIC_DIGITS_MAP).strip()

    # 3. Mobile phone pattern check: 09xxxxxxxxx (11 digits starting with 09)
    if not re.match(r"^09\d{9}$", clean_phone):
        return JsonResponse(
            {
                "status": "error",
                "message": "لطفاً شماره موبایل معتبر با الگوی 09xxxxxxxxx وارد نمایید.",
            },
            status=400,
        )

    # 4. Consent checkbox check (must be checked on client and validated on server)
    consent = request.POST.get("consent")
    if not consent or str(consent).lower() not in ("on", "true", "1"):
        return JsonResponse(
            {
                "status": "error",
                "message": "جهت ثبت درخواست، لطفاً تیک رضایت‌نامه جهت برقراری تماس را فعال فرمایید.",
            },
            status=400,
        )

    lead = ConsultationRequest.objects.create(
        full_name=full_name,
        phone_number=clean_phone,
        product_interest=product_interest or "مشاوره عمومی کالای دیجیتال",
        notes=notes,
        ip_address=client_ip,
    )

    # Update rate limit history
    try:
        request_history.append(current_time)
        cache.set(cache_key, request_history, timeout=3600)
    except Exception:
        pass

    return JsonResponse({
        "status": "success",
        "message": f"درخواست مشاوره شما با موفقیت ثبت شد. کارشناسان عصر ارتباط به زودی با شماره {lead.phone_number} تماس خواهند گرفت.",
    })


@require_POST
def newsletter_subscribe(request):
    """
    عضویت در خبرنامه با Rate Limit، Honeypot، سقف طول و اعتبارسنجی ایمیل یا موبایل ایرانی.
    """
    # 1. Honeypot check
    honeypot = request.POST.get("website", "").strip() or request.POST.get("b_address", "").strip()
    if honeypot:
        return JsonResponse(
            {"status": "error", "message": "درخواست نامعتبر است."},
            status=400,
        )

    # 2. Rate limiting (max 5 requests per hour per IP)
    client_ip = get_client_ip(request)
    cache_key = f"newsletter_rate_{client_ip}"
    current_time = time.time()
    try:
        history_val = cache.get(cache_key)
        request_history = history_val if isinstance(history_val, list) else []
        request_history = [t for t in request_history if isinstance(t, (int, float)) and current_time - t < 3600]
    except Exception:
        request_history = []

    if len(request_history) >= 5:
        return JsonResponse(
            {
                "status": "error",
                "message": "تعداد درخواست‌های عضویت شما بیش از حد مجاز است. لطفاً ساعتی دیگر مجدداً تلاش فرمایید.",
            },
            status=429,
        )

    contact = request.POST.get("contact", "").strip()
    if not contact:
        return JsonResponse(
            {"status": "error", "message": "لطفاً ایمیل یا شماره موبایل خود را وارد نمایید."},
            status=400,
        )

    clean_contact = contact.translate(PERSIAN_ARABIC_DIGITS_MAP).strip()

    if len(clean_contact) > 150:
        return JsonResponse(
            {"status": "error", "message": "طول ورودی بیش از حد مجاز (حداکثر ۱۵۰ کاراکتر) است."},
            status=400,
        )

    # Validation: Iranian mobile (09xxxxxxxxx or +989xxxxxxxxx) or valid email
    is_iran_mobile = bool(re.match(r"^09\d{9}$", clean_contact) or re.match(r"^\+989\d{9}$", clean_contact))
    is_valid_email = False
    try:
        EmailValidator()(clean_contact)
        is_valid_email = True
    except ValidationError:
        is_valid_email = False

    if not (is_iran_mobile or is_valid_email):
        return JsonResponse(
            {
                "status": "error",
                "message": "لطفاً یک شماره موبایل معتبر با الگوی 09xxxxxxxxx یا یک آدرس ایمیل صحیح وارد نمایید.",
            },
            status=400,
        )

    newsletter, created = Newsletter.objects.get_or_create(contact=clean_contact)
    if created:
        message = "شماره یا ایمیل شما با موفقیت برای دریافت اطلاع‌رسانی‌ها ثبت شد."
    else:
        message = "این شماره یا ایمیل قبلاً در سیستم ثبت شده است."

    try:
        request_history.append(current_time)
        cache.set(cache_key, request_history, timeout=3600)
    except Exception:
        pass

    return JsonResponse({"status": "success", "message": message})


def search_api(request):
    """
    API جستجوی سریع محصولات با اعمال Rate Limit سبک و محدودیت طول کوئری حداکثر ۸۰ کاراکتر.
    """
    query = request.GET.get("q", "").strip()
    if not query or len(query) < 2:
        return JsonResponse({"results": []})

    if len(query) > 80:
        query = query[:80]

    # Rate limiting: max 60 searches per minute per IP
    client_ip = get_client_ip(request)
    cache_key = f"search_rate_{client_ip}"
    current_time = time.time()
    try:
        history_val = cache.get(cache_key)
        request_history = history_val if isinstance(history_val, list) else []
        request_history = [t for t in request_history if isinstance(t, (int, float)) and current_time - t < 60]
    except Exception:
        request_history = []

    if len(request_history) >= 60:
        return JsonResponse(
            {"results": [], "error": "rate_limited", "message": "تعداد جستجوها بیش از حد مجاز است."},
            status=429,
        )

    try:
        request_history.append(current_time)
        cache.set(cache_key, request_history, timeout=60)
    except Exception:
        pass

    search_qs = Product.objects.filter(
        Q(title__icontains=query)
        | Q(title_en__icontains=query)
        | Q(brand__icontains=query)
        | Q(specs__icontains=query),
        is_active=True,
    ).select_related("category")
    if not getattr(settings, "DEBUG", False):
        search_qs = search_qs.filter(is_demo=False)
    products = search_qs[:8]

    results = []
    for p in products:
        results.append({
            "id": p.id,
            "title": p.title,
            "title_en": p.title_en,
            "brand": p.brand,
            "price": f"{p.price:,}" if p.price else None,
            "price_display": f"{p.price:,} تومان" if p.price else "قیمت روز: استعلام بگیرید",
            "image_url": p.display_image_url,
            "category": p.category.name,
            "warranty": p.warranty_text,
            "badge": p.badge,
            "specs": p.specs_list,
            "fast_delivery": p.fast_delivery,
            "in_stock": p.stock > 0,
            "buy_url": p.buy_url,
        })

    return JsonResponse({"results": results})


def product_detail_api(request, product_id):
    """
    API دریافت جزئیات محصول برای مودال Quick View.
    فیلد حساس داخلی stock حذف شده و صرفاً in_stock: bool بازگردانده می‌شود.
    """
    try:
        detail_qs = Product.objects.filter(id=product_id, is_active=True)
        if not getattr(settings, "DEBUG", False):
            detail_qs = detail_qs.filter(is_demo=False)
        p = detail_qs.get()
        data = {
            "id": p.id,
            "title": p.title,
            "title_en": p.title_en,
            "brand": p.brand,
            "category": p.category.name,
            "price": f"{p.price:,}" if p.price else None,
            "price_display": f"{p.price:,} تومان" if p.price else "قیمت روز: استعلام بگیرید",
            "image_url": p.display_image_url,
            "warranty": p.warranty_text,
            "badge": p.badge,
            "specs": p.specs_list,
            "in_stock": p.stock > 0,
            "fast_delivery": p.fast_delivery,
            "buy_url": p.buy_url,
        }
        return JsonResponse({"status": "success", "product": data})
    except Product.DoesNotExist:
        return JsonResponse({"status": "error", "message": "محصول یافت نشد"}, status=404)
