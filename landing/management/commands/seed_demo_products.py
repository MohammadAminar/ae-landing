import io
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from landing.models import Category, Product


def to_persian_digits(num: int) -> str:
    """Converts standard ASCII numerals to Persian numerals."""
    persian_digits_map = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    return str(num).translate(persian_digits_map)


# ==============================================================================
# 1. PILLOW IMAGE GENERATOR (Pure local rendering, 4:3 WebP, no downloads)
# ==============================================================================

def create_base_canvas(width=1200, height=900):
    """Creates a pure white tile canvas (#FFFFFF) for the product image area."""
    return Image.new("RGBA", (width, height), (255, 255, 255, 255))


def draw_soft_shadow(base, bbox, radius=24, opacity=28):
    """Draws a soft contact shadow underneath the device silhouette."""
    width, height = base.size
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    s_draw = ImageDraw.Draw(shadow)
    s_draw.ellipse(bbox, fill=(16, 24, 40, opacity))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius))
    return Image.alpha_composite(base, shadow)


def draw_corner_badge(img, font_path=None):
    """Draws a very small 'نمونه' pill in the top-left corner using a neutral palette."""
    draw = ImageDraw.Draw(img)
    pill_box = [40, 36, 120, 72]
    draw.rounded_rectangle(pill_box, radius=6, fill=(248, 250, 252, 230), outline=(203, 213, 225, 255), width=1)

    font = None
    system_vazir = Path("/usr/share/fonts/vazirmatn/Vazirmatn-Medium.ttf")
    if font_path and Path(font_path).is_file():
        try:
            font = ImageFont.truetype(str(font_path), 18)
        except Exception:
            font = None
    elif system_vazir.is_file():
        try:
            font = ImageFont.truetype(str(system_vazir), 18)
        except Exception:
            font = None

    if font is None:
        font = ImageFont.load_default()

    text = "نمونه"
    muted_fill = (100, 116, 139, 255)
    try:
        bbox = draw.textbbox((0, 0), text, font=font, direction="rtl")
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        tx = pill_box[0] + (80 - tw) / 2
        ty = pill_box[1] + (36 - th) / 2 - 1
        draw.text((tx, ty), text, font=font, fill=muted_fill, direction="rtl")
    except Exception:
        draw.text((pill_box[0] + 20, pill_box[1] + 8), text, font=font, fill=muted_fill)


SILHOUETTE_FILL = (230, 233, 238, 255)       # #E6E9EE
SILHOUETTE_OUTLINE = (148, 163, 184, 255)    # #94A3B8
SILHOUETTE_INNER_FILL = (241, 245, 249, 255) # light inner fill
SILHOUETTE_DETAIL = (148, 163, 184, 255)
SILHOUETTE_DETAIL_LIGHT = (203, 213, 225, 255) # #CBD5E1


def render_silhouette_smartphone(img):
    """Tall rounded rectangle with a thin notch/camera dots at the top (~55% canvas height)."""
    d = ImageDraw.Draw(img)
    # Body: 250 x 495, center 600 -> x: 475 to 725, y: 200 to 695
    d.rounded_rectangle([475, 200, 725, 695], radius=36, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    # Inner screen border
    d.rounded_rectangle([490, 218, 710, 678], radius=26, fill=SILHOUETTE_INNER_FILL, outline=SILHOUETTE_DETAIL_LIGHT, width=1)
    # Speaker slit
    d.rounded_rectangle([570, 232, 630, 237], radius=3, fill=SILHOUETTE_DETAIL)
    # Camera dot
    d.ellipse([595, 248, 605, 258], fill=SILHOUETTE_DETAIL)
    # Home indicator bar
    d.rounded_rectangle([550, 662, 650, 666], radius=2, fill=SILHOUETTE_DETAIL_LIGHT)


def render_silhouette_controller(img):
    """Classic two-handle gamepad shape with a d-pad and two buttons (~52% canvas height)."""
    d = ImageDraw.Draw(img)
    # Left and right grip handles
    d.rounded_rectangle([320, 310, 480, 695], radius=65, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    d.rounded_rectangle([720, 310, 880, 695], radius=65, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    # Main arched body
    d.rounded_rectangle([370, 225, 830, 580], radius=55, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    # Seamless interior fill
    d.rectangle([400, 310, 800, 575], fill=SILHOUETTE_FILL)
    d.line([(420, 225), (780, 225)], fill=SILHOUETTE_OUTLINE, width=3)
    # Center touch panel
    d.rounded_rectangle([505, 250, 695, 370], radius=16, fill=SILHOUETTE_INNER_FILL, outline=SILHOUETTE_DETAIL_LIGHT, width=2)
    # D-pad cross on left
    d.rounded_rectangle([425, 360, 455, 450], radius=4, fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=1)
    d.rounded_rectangle([395, 390, 485, 420], radius=4, fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=1)
    # Two buttons on right
    d.ellipse([735, 375, 765, 405], fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=2)
    d.ellipse([765, 420, 795, 450], fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=2)
    # Dual analog thumbsticks
    d.ellipse([490, 455, 560, 525], fill=SILHOUETTE_INNER_FILL, outline=SILHOUETTE_OUTLINE, width=2)
    d.ellipse([510, 475, 540, 505], fill=SILHOUETTE_DETAIL_LIGHT)
    d.ellipse([640, 455, 710, 525], fill=SILHOUETTE_INNER_FILL, outline=SILHOUETTE_OUTLINE, width=2)
    d.ellipse([660, 475, 690, 505], fill=SILHOUETTE_DETAIL_LIGHT)


def render_silhouette_tower(img):
    """Vertical tower console with gentle curve and thin inner line (PlayStation-like slab, no logos)."""
    d = ImageDraw.Draw(img)
    # Left flared wing / slab: polygon with gentle outward curve at top/bottom
    left_points = [
        (475, 200), (590, 215), (590, 680), (475, 695),
        (465, 670), (480, 450), (465, 225)
    ]
    # Right flared wing / slab
    right_points = [
        (610, 215), (725, 200), (735, 225), (720, 450),
        (735, 670), (725, 695), (610, 680)
    ]
    # Inner dark/contrast core slab: [585, 225, 615, 670]
    d.rounded_rectangle([585, 225, 615, 670], radius=6, fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=1)
    # Draw wings
    d.polygon(left_points, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE)
    d.polygon(right_points, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE)
    # Thin inner slab line in the middle
    d.line([(600, 235), (600, 660)], fill=SILHOUETTE_OUTLINE, width=2)
    # Subtle base stand
    d.rounded_rectangle([510, 685, 690, 700], radius=6, fill=SILHOUETTE_INNER_FILL, outline=SILHOUETTE_OUTLINE, width=2)


def render_silhouette_cube(img):
    """Square-ish box console with a circular fan grille on the front (Series S-like, no logos)."""
    d = ImageDraw.Draw(img)
    # Box: 420 x 495, center 600 -> x: 390 to 810, y: 200 to 695
    d.rounded_rectangle([390, 200, 810, 695], radius=24, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    # Circular fan grille on front: center (600, 400), radius 120 (bbox: 480, 280 to 720, 520)
    d.ellipse([480, 280, 720, 520], fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=2)
    # Concentric grille lines
    for r in [95, 70, 45, 20]:
        d.ellipse([600 - r, 400 - r, 600 + r, 400 + r], outline=SILHOUETTE_OUTLINE, width=1)
    # Power button circle at top left
    d.ellipse([430, 235, 456, 261], fill=SILHOUETTE_INNER_FILL, outline=SILHOUETTE_OUTLINE, width=2)
    # Front USB port notch near bottom right
    d.rounded_rectangle([740, 640, 765, 655], radius=2, fill=SILHOUETTE_DETAIL)


def render_silhouette_handheld(img):
    """Wide rounded rectangle console with a screen and a thin joystick on each side (Switch-like, no logos)."""
    d = ImageDraw.Draw(img)
    # Main body: 740 x 470 -> x: 230 to 970, y: 215 to 685
    d.rounded_rectangle([230, 215, 970, 685], radius=32, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    # Left controller seam: x = 365
    d.line([(365, 215), (365, 685)], fill=SILHOUETTE_OUTLINE, width=2)
    # Right controller seam: x = 835
    d.line([(835, 215), (835, 685)], fill=SILHOUETTE_OUTLINE, width=2)
    # Screen in center: [385, 255, 815, 645]
    d.rounded_rectangle([385, 255, 815, 645], radius=14, fill=SILHOUETTE_INNER_FILL, outline=SILHOUETTE_DETAIL_LIGHT, width=2)
    # Left side: joystick + d-pad buttons
    d.ellipse([270, 310, 330, 370], fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=2)
    d.ellipse([290, 330, 310, 350], fill=SILHOUETTE_OUTLINE)
    for dx, dy in [(300, 480), (300, 540), (270, 510), (330, 510)]:
        d.ellipse([dx - 8, dy - 8, dx + 8, dy + 8], fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=1)
    # Right side: 4 action dots + joystick
    for dx, dy in [(900, 310), (900, 370), (870, 340), (930, 340)]:
        d.ellipse([dx - 8, dy - 8, dx + 8, dy + 8], fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=1)
    d.ellipse([870, 480, 930, 540], fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=2)
    d.ellipse([890, 500, 910, 520], fill=SILHOUETTE_OUTLINE)


def render_silhouette_headphones(img):
    """Clear over-ear arch with two oval cups."""
    d = ImageDraw.Draw(img)
    # Headband arch: top y=195, curves down to y=430
    d.arc([390, 195, 810, 560], start=180, end=0, fill=SILHOUETTE_OUTLINE, width=20)
    # Left yoke stem: [425, 360, 445, 445]
    d.rounded_rectangle([425, 360, 445, 445], radius=4, fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=1)
    # Right yoke stem: [755, 360, 775, 445]
    d.rounded_rectangle([755, 360, 775, 445], radius=4, fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=1)
    # Left oval cup: [370, 420, 465, 695]
    d.rounded_rectangle([370, 420, 465, 695], radius=42, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    d.rounded_rectangle([390, 445, 445, 670], radius=25, fill=SILHOUETTE_INNER_FILL, outline=SILHOUETTE_DETAIL_LIGHT, width=1)
    # Right oval cup: [735, 420, 830, 695]
    d.rounded_rectangle([735, 420, 830, 695], radius=42, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    d.rounded_rectangle([755, 445, 810, 670], radius=25, fill=SILHOUETTE_INNER_FILL, outline=SILHOUETTE_DETAIL_LIGHT, width=1)


def render_silhouette_wall_charger(img):
    """Rounded rectangle body with two prongs on top."""
    d = ImageDraw.Draw(img)
    # Two wall prongs on top: y: 200 to 305
    d.rounded_rectangle([520, 200, 545, 305], radius=6, fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=2)
    d.rounded_rectangle([655, 200, 680, 305], radius=6, fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=2)
    # Main body: 320 x 390 -> x: 440 to 760, y: 300 to 695
    d.rounded_rectangle([440, 300, 760, 695], radius=32, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    # Output port cutout near bottom
    d.rounded_rectangle([555, 600, 645, 630], radius=8, fill=SILHOUETTE_INNER_FILL, outline=SILHOUETTE_OUTLINE, width=2)


def render_silhouette_powerbank(img):
    """Rounded rectangle with 3 small LED dots and a small port notch."""
    d = ImageDraw.Draw(img)
    # Body: 280 x 495 -> x: 460 to 740, y: 200 to 695
    d.rounded_rectangle([460, 200, 740, 695], radius=28, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    # Small port notch at top edge
    d.rounded_rectangle([565, 200, 635, 218], radius=4, fill=SILHOUETTE_DETAIL_LIGHT, outline=SILHOUETTE_OUTLINE, width=2)
    # 3 small LED dots in a row
    for dot_x in [570, 600, 630]:
        d.ellipse([dot_x - 5, 270, dot_x + 5, 280], fill=SILHOUETTE_DETAIL)
    # Minimal bevel/capacity accent line across the face
    d.line([(490, 460), (710, 460)], fill=SILHOUETTE_DETAIL_LIGHT, width=2)


def render_silhouette_earbuds(img):
    """Two small stems and a rounded case."""
    d = ImageDraw.Draw(img)
    # Left stemmed earbud: head + stem (y: 215 to 415)
    d.ellipse([345, 215, 415, 285], fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=2)
    d.rounded_rectangle([370, 280, 395, 415], radius=8, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=2)
    d.ellipse([360, 240, 375, 255], fill=SILHOUETTE_DETAIL)  # speaker mesh
    # Right stemmed earbud: head + stem
    d.ellipse([785, 215, 855, 285], fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=2)
    d.rounded_rectangle([805, 280, 830, 415], radius=8, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=2)
    d.ellipse([825, 240, 840, 255], fill=SILHOUETTE_DETAIL)  # speaker mesh
    # Rounded charging case: [445, 400, 755, 695]
    d.rounded_rectangle([445, 400, 755, 695], radius=55, fill=SILHOUETTE_FILL, outline=SILHOUETTE_OUTLINE, width=3)
    # Case lid seam line
    d.line([(448, 485), (752, 485)], fill=SILHOUETTE_DETAIL_LIGHT, width=2)
    # Small LED indicator
    d.ellipse([595, 545, 605, 555], fill=SILHOUETTE_DETAIL)


# Backward compatibility aliases
render_silhouette_phone = render_silhouette_smartphone
render_silhouette_console = render_silhouette_tower
render_silhouette_charger = render_silhouette_wall_charger


def generate_demo_product_image(ill_type: str = "smartphone", font_path: str = None) -> bytes:
    """
    Generates a 4:3 WebP image (1200x900) locally using Pillow:
    - Pure white background (#FFFFFF)
    - Very simple neutral silhouette of device TYPE
    - Soft contact shadow
    - Product height about 55% of canvas height
    - No baked-in badge (template handles demo badge)
    - Returns WebP encoded bytes
    """
    img = create_base_canvas(width=1200, height=900)
    ill_clean = ill_type.lower()

    if "controller" in ill_clean or "gamepad" in ill_clean or "dualsense" in ill_clean:
        img = draw_soft_shadow(img, [300, 675, 900, 735], radius=24, opacity=28)
        render_silhouette_controller(img)
    elif "tower" in ill_clean or "playstation" in ill_clean or "ps5" in ill_clean:
        img = draw_soft_shadow(img, [450, 680, 750, 730], radius=24, opacity=28)
        render_silhouette_tower(img)
    elif "cube" in ill_clean or "xbox" in ill_clean or "series" in ill_clean:
        img = draw_soft_shadow(img, [360, 680, 840, 730], radius=24, opacity=28)
        render_silhouette_cube(img)
    elif "handheld" in ill_clean or "switch" in ill_clean:
        img = draw_soft_shadow(img, [210, 670, 990, 725], radius=24, opacity=28)
        render_silhouette_handheld(img)
    elif "headphone" in ill_clean or "headset" in ill_clean:
        img = draw_soft_shadow(img, [350, 680, 850, 730], radius=24, opacity=28)
        render_silhouette_headphones(img)
    elif "wall_charger" in ill_clean or "wall charger" in ill_clean or "adapter" in ill_clean or "25w" in ill_clean:
        img = draw_soft_shadow(img, [410, 680, 790, 730], radius=24, opacity=28)
        render_silhouette_wall_charger(img)
    elif "powerbank" in ill_clean or "power bank" in ill_clean or "10000mah" in ill_clean:
        img = draw_soft_shadow(img, [430, 680, 770, 730], radius=24, opacity=28)
        render_silhouette_powerbank(img)
    elif "earbud" in ill_clean or "airpod" in ill_clean or "handsfree" in ill_clean:
        img = draw_soft_shadow(img, [420, 680, 780, 730], radius=24, opacity=28)
        render_silhouette_earbuds(img)
    elif "charger" in ill_clean:
        img = draw_soft_shadow(img, [410, 680, 790, 730], radius=24, opacity=28)
        render_silhouette_wall_charger(img)
    elif "console" in ill_clean:
        img = draw_soft_shadow(img, [450, 680, 750, 730], radius=24, opacity=28)
        render_silhouette_tower(img)
    else:  # smartphone / phone / default
        img = draw_soft_shadow(img, [440, 680, 760, 725], radius=24, opacity=28)
        render_silhouette_smartphone(img)

    # NOTE: Baked-in 'نمونه' badge is intentionally removed!
    # Only the template renders the badge for is_demo cards.

    final_rgb = img.convert("RGB")
    out_io = io.BytesIO()
    final_rgb.save(out_io, format="WEBP", quality=85, method=6)
    return out_io.getvalue()


# ==============================================================================
# 2. FIXED DEMO PRODUCTS DEFINITION (Exact model names, Persian brands, round prices)
# ==============================================================================

DEMO_PRODUCTS = [
    # 1. Phones (category mobilephone)
    {
        "category_slug": "mobilephone",
        "brand": "سامسونگ",
        "title": "سامسونگ Galaxy A55",
        "slug": "demo-samsung-galaxy-a55",
        "price": 20_000_000,
        "illustration_type": "smartphone",
        "image_url": "https://cdn2.mobit.ir/mobit/product/43663/d6e99f26d1a1c93d7062f552eb1b51d8.jpg?w=800&h=800",
    },
    {
        "category_slug": "mobilephone",
        "brand": "شیائومی",
        "title": "شیائومی Redmi Note 13",
        "slug": "demo-xiaomi-redmi-note-13",
        "price": 10_000_000,
        "illustration_type": "smartphone",
        "image_url": "https://cdn2.mobit.ir/mobit/product/43546/28cbcc5ea66e9da19759081c42859f27.jpeg?w=800&h=800",
    },
    {
        "category_slug": "mobilephone",
        "brand": "شیائومی",
        "title": "شیائومی Poco X6",
        "slug": "demo-xiaomi-poco-x6",
        "price": 30_000_000,
        "illustration_type": "smartphone",
        "image_url": "https://cdn2.mobit.ir/mobit/product/41915/206a149c58533ee1a832ddcb6d52330c.png?w=800&h=800",
    },
    {
        "category_slug": "mobilephone",
        "brand": "اپل",
        "title": "اپل iPhone 15",
        "slug": "demo-apple-iphone-15",
        "price": None,  # One per section without price: استعلام بگیرید
        "illustration_type": "smartphone",
        "image_url": "https://cdn2.mobit.ir/mobit/product/41914/8efd5790bef3432319a5174e888b034c.png?w=800&h=800",
    },

    # 2. Game consoles (category game-console)
    {
        "category_slug": "game-console",
        "brand": "سونی",
        "title": "سونی PlayStation 5 Slim",
        "slug": "demo-sony-playstation-5-slim",
        "price": 40_000_000,
        "illustration_type": "tower",
        "image_url": "https://cdn2.mobit.ir/mobit/product/41862/42375fdb530a16efe8784ce9826563be.png?w=800&h=800",
    },
    {
        "category_slug": "game-console",
        "brand": "مایکروسافت",
        "title": "ایکسباکس Series S",
        "slug": "demo-microsoft-xbox-series-s",
        "price": 20_000_000,
        "illustration_type": "cube",
        "image_url": "https://cdn2.mobit.ir/mobit/product/41862/42375fdb530a16efe8784ce9826563be.png?w=800&h=800",
    },
    {
        "category_slug": "game-console",
        "brand": "نینتندو",
        "title": "نینتندو Switch OLED",
        "slug": "demo-nintendo-switch-oled",
        "price": 30_000_000,
        "illustration_type": "handheld",
        "image_url": "https://cdn2.mobit.ir/mobit/product/41862/42375fdb530a16efe8784ce9826563be.png?w=800&h=800",
    },
    {
        "category_slug": "game-console",
        "brand": "سونی",
        "title": "دسته بازی سونی DualSense",
        "slug": "demo-sony-dualsense",
        "price": None,  # One per section without price: استعلام بگیرید
        "illustration_type": "controller",
        "image_url": "https://cdn2.mobit.ir/mobit/product/41862/42375fdb530a16efe8784ce9826563be.png?w=800&h=800",
    },

    # 3. Accessories (category mobile-accessories)
    {
        "category_slug": "mobile-accessories",
        "brand": "سونی",
        "title": "هدفون بیسیم سونی WH-1000XM5",
        "slug": "demo-sony-wh-1000xm5",
        "price": 4_000_000,
        "illustration_type": "headphones",
        "image_url": "https://cdn2.mobit.ir/mobit/product/41915/206a149c58533ee1a832ddcb6d52330c.png?w=800&h=800",
    },
    {
        "category_slug": "mobile-accessories",
        "brand": "انکر",
        "title": "پاوربانک انکر 10000mAh",
        "slug": "demo-anker-powerbank-10000mah",
        "price": 1_000_000,
        "illustration_type": "powerbank",
        "image_url": "https://cdn2.mobit.ir/mobit/product/43546/28cbcc5ea66e9da19759081c42859f27.jpeg?w=800&h=800",
    },
    {
        "category_slug": "mobile-accessories",
        "brand": "سامسونگ",
        "title": "شارژر دیواری سامسونگ 25W",
        "slug": "demo-samsung-wall-charger-25w",
        "price": 2_000_000,
        "illustration_type": "wall_charger",
        "image_url": "https://cdn2.mobit.ir/mobit/product/43663/d6e99f26d1a1c93d7062f552eb1b51d8.jpg?w=800&h=800",
    },
    {
        "category_slug": "mobile-accessories",
        "brand": "اپل",
        "title": "هندزفری بیسیم اپل AirPods Pro 2",
        "slug": "demo-apple-airpods-pro-2",
        "price": None,  # One per section without price: استعلام بگیرید
        "illustration_type": "earbuds",
        "image_url": "https://cdn2.mobit.ir/mobit/product/41914/8efd5790bef3432319a5174e888b034c.png?w=800&h=800",
    },
]

CATEGORY_DEFAULTS = {
    "mobilephone": ("گوشی موبایل", "MobilePhone", "📱", 1, True, "گوشی موبایل", 1),
    "game-console": ("کنسول بازی", "Game console", "🎮", 4, True, "کنسول بازی", 2),
    "mobile-accessories": ("لوازم جانبی دیجیتال", "digital accessories", "🎧", 5, True, "لوازم جانبی موبایل و کامپیوتر", 3),
}


class Command(BaseCommand):
    help = (
        "Seeds realistic demo products for local visual testing ONLY (DEBUG=True required). "
        "Supports --count [N] and --clear."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--count",
            type=int,
            default=None,
            help="Number of demo products to create (default: 12).",
        )
        parser.add_argument(
            "--clear",
            action="store_true",
            help="Remove only existing demo products and never touch real products.",
        )
        parser.add_argument(
            "--cdn-images",
            action="store_true",
            help="Set CDN studio image URLs directly and skip local placeholder silhouettes.",
        )

    def handle(self, *args, **options):
        # 1. Enforce local visual testing only: refuse if DEBUG is False
        if not settings.DEBUG:
            raise CommandError(
                "این دستور فقط برای تست‌های بصری در محیط محلی (DEBUG=True) است و اجرای آن در محیط پروداکشن مجاز نیست."
            )

        # Clear warning notice
        self.stdout.write(
            self.style.WARNING(
                "⚠️ هشدار: این دستور صرفاً برای تست بصری محلی در حالت DEBUG=True است و نباید روی داده‌های واقعی استفاده شود."
            )
        )

        clear_requested = options.get("clear", False)
        count_arg = options.get("count")

        # 2. Handle --clear: remove ONLY is_demo rows and their media files
        if clear_requested:
            demo_qs = Product.objects.filter(is_demo=True)
            deleted_count = demo_qs.count()
            for prod in demo_qs:
                if prod.image:
                    prod.image.delete(save=False)
            demo_qs.delete()

            # Also clean up any legacy items with brand="برند نمونه" if any exist
            legacy_demo = Product.objects.filter(brand="برند نمونه")
            if legacy_demo.exists():
                for prod in legacy_demo:
                    if prod.image:
                        prod.image.delete(save=False)
                deleted_count += legacy_demo.count()
                legacy_demo.delete()

            self.stdout.write(
                self.style.SUCCESS(f"تعداد {to_persian_digits(deleted_count)} محصول نمونه آزمایشی با موفقیت پاکسازی شدند.")
            )

            # If user ran --clear without specifying --count, stop here
            if count_arg is None:
                return

        # Determine count to create
        max_available = len(DEMO_PRODUCTS)
        count = count_arg if count_arg is not None else max_available
        if count <= 0:
            self.stdout.write(self.style.NOTICE("تعداد درخواستی صفر یا کمتر است؛ محصول جدیدی ایجاد نشد."))
            return

        items_to_create = DEMO_PRODUCTS[:count]

        # Resolve font path
        font_path = Path(__file__).resolve().parent.parent.parent / "static" / "landing" / "fonts" / "Vazirmatn-Bold.woff2"

        self.stdout.write(f"در حال ایجاد {to_persian_digits(len(items_to_create))} محصول آزمایشی...")

        created_count = 0
        for idx, item in enumerate(items_to_create, start=1):
            cat_slug = item["category_slug"]
            category = Category.objects.filter(slug=cat_slug).first()
            if not category:
                # If specific category not found, check category defaults or use first available
                if cat_slug in CATEGORY_DEFAULTS:
                    name_fa, name_en, icon, order, show_sec, sec_title, sec_order = CATEGORY_DEFAULTS[cat_slug]
                    category, _ = Category.objects.get_or_create(
                        slug=cat_slug,
                        defaults={
                            "name": name_fa,
                            "name_en": name_en,
                            "icon": icon,
                            "order": order,
                            "show_section": show_sec,
                            "section_title": sec_title,
                            "section_order": sec_order,
                        },
                    )
                else:
                    category = Category.objects.first()
            elif cat_slug in CATEGORY_DEFAULTS:
                name_fa, name_en, icon, order, show_sec, sec_title, sec_order = CATEGORY_DEFAULTS[cat_slug]
                if not category.show_section:
                    category.show_section = show_sec
                    if sec_title:
                        category.section_title = sec_title
                    category.section_order = sec_order
                    category.save(update_fields=["show_section", "section_title", "section_order"])

            # Generate local 4:3 WebP image with Pillow
            img_bytes = generate_demo_product_image(item["illustration_type"], font_path=font_path)

            product, created = Product.objects.update_or_create(
                slug=item["slug"],
                defaults={
                    "title": item["title"],
                    "brand": item["brand"],
                    "category": category,
                    "price": item["price"],
                    "buy_url": "",
                    "image_url": item.get("image_url", ""),
                    "is_active": True,
                    "is_featured": True,
                    "is_demo": True,
                    "sort_order": idx,
                    "alt_text": f"تصویر پیش‌نمایش {item['title']}",
                    "specs": "",
                    "warranty_text": "",
                    "badge": "",
                },
            )

            use_cdn = options.get("cdn_images", False)
            if use_cdn:
                product.image = None
                product.save()
            else:
                # Save generated WebP placeholder image
                product.image.save(f"{item['slug']}.webp", ContentFile(img_bytes), save=False)
                product.save()
            created_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"تعداد {to_persian_digits(created_count)} محصول نمونه آزمایشی با موفقیت در دیتابیس ثبت و فعال شدند."
            )
        )
