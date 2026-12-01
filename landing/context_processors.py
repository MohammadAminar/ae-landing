from .models import SiteSettings, Page


def site_settings(request):
    """
    Context processor to make SiteSettings and active pages available across all templates.
    """
    try:
        settings = SiteSettings.get_solo()
    except Exception:
        settings = None

    try:
        page = Page.objects.filter(slug="privacy", is_active=True).first()
        if page:
            content = (page.content or "").strip()
            # Link should only be shown if content is non-empty and not the placeholder
            if not content or content == "[متن حریم خصوصی فروشگاه]":
                privacy_page = None
            else:
                privacy_page = page
        else:
            privacy_page = None
    except Exception:
        privacy_page = None

    return {
        "site_settings": settings,
        "privacy_page": privacy_page,
    }
