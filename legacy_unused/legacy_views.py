"""
Legacy Unused Views Archive.
These views previously served the old landing page (landing/index.html with landing/base.html).
They are archived here outside Django routing so they cannot be served.
"""

from django.shortcuts import render
from django.utils import timezone
from landing.models import (
    Category,
    Product,
    SpecialOffer,
    Banner,
    Testimonial,
    FAQ,
    Brand,
    Article,
)


def legacy_landing_page(request):
    # Categories: prioritize the 5 primary categories requested
    primary_slugs = ["mobilephone", "computer-devices", "smart-watch", "game-console", "mobile-accessories"]
    categories = list(Category.objects.filter(slug__in=primary_slugs))
    if len(categories) < 5:
        categories = list(Category.objects.all()[:5])

    # Maximum 8 active featured product cards for the landing showcase
    featured_products = list(Product.objects.filter(is_active=True)[:8])

    # Special offer for the countdown section (only active offer for an active product)
    now = timezone.now()
    special_offer = (
        SpecialOffer.objects.filter(is_active=True, product__is_active=True, start_at__lte=now, end_at__gt=now)
        .select_related("product")
        .first()
    )

    # Hero banner
    hero_banner = Banner.objects.filter(banner_type="slider", is_active=True).first()

    # Customer Testimonials (only approved ones)
    testimonials = list(Testimonial.objects.filter(is_approved=True))

    # Frequently Asked Questions: only active and non-bracketed/non-placeholder answers
    faqs = [
        f
        for f in FAQ.objects.filter(is_active=True).order_by("order", "id")
        if f.answer and "[متن سیاست فروشگاه]" not in f.answer and not ("[" in f.answer and "]" in f.answer)
    ]

    # Active brands from database model Brand
    brands = list(Brand.objects.filter(is_active=True).order_by("order", "id"))

    # Category map for reliable template lookup of active brands per category
    category_map = {
        "mobilephone": Category.objects.filter(slug="mobilephone").first(),
        "laptop": Category.objects.filter(slug="computer-devices").first(),
        "smartwatch": Category.objects.filter(slug="smart-watch").first(),
        "console": Category.objects.filter(slug="game-console").first(),
        "accessories": Category.objects.filter(slug="mobile-accessories").first(),
    }

    context = {
        "categories": categories,
        "category_map": category_map,
        "featured_products": featured_products,
        "special_offer": special_offer,
        "hero_banner": hero_banner,
        "testimonials": testimonials,
        "faqs": faqs,
        "brands": brands,
        "all_categories": Category.objects.all(),
        "articles": Article.objects.all()[:3],
    }
    return render(request, "landing/index.html", context)
