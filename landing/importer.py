import csv
import io
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Set, Tuple, Union

from PIL import Image, ImageChops, ImageFilter, ImageOps, ImageStat
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.validators import URLValidator
from django.db import transaction
from django.utils.text import slugify

from landing.models import Category, Product

# Persian & Arabic-Indic digit translation mapping
PERSIAN_ARABIC_DIGIT_MAP = {
    '۰': '0', '۱': '1', '۲': '2', '۳': '3', '۴': '4',
    '۵': '5', '۶': '6', '۷': '7', '۸': '8', '۹': '9',
    '٠': '0', '١': '1', '٢': '2', '٣': '3', '٤': '4',
    '٥': '5', '٦': '6', '٧': '7', '٨': '8', '٩': '9',
}

ALLOWED_IMAGE_EXTENSIONS = {'.webp', '.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tiff', '.tif'}


class PathTraversalError(Exception):
    """Raised when an image path points outside the designated folder."""
    pass


@dataclass
class ImportRowResult:
    row_number: int
    name: str
    brand: str
    category_slug: str
    action: str  # "CREATED", "UPDATED", "ERROR"
    price: Optional[int] = None
    image_status: str = "NONE"  # "ATTACHED", "MISSING", "NONE", "ERROR"
    image_filename: str = ""
    image_url: str = ""
    is_active: bool = False
    is_featured: bool = False
    sort_order: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    product_slug: Optional[str] = None


@dataclass
class ImportResult:
    total_rows: int = 0
    created_count: int = 0
    updated_count: int = 0
    error_count: int = 0
    warning_count: int = 0
    is_dry_run: bool = False
    activate: bool = False
    row_results: List[ImportRowResult] = field(default_factory=list)
    global_errors: List[str] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return self.error_count > 0 or len(self.global_errors) > 0


def normalize_digits(value: str) -> str:
    """Replaces Persian and Arabic-Indic numerals with standard Latin ASCII digits."""
    for k, v in PERSIAN_ARABIC_DIGIT_MAP.items():
        value = value.replace(k, v)
    return value


def parse_price(val: any) -> Optional[int]:
    """
    Parses product price.
    Accepts Persian, Arabic-Indic, and Latin digits.
    Strips thousands separators (, ، ٬ _ spaces).
    Returns None if empty or blank (representing 'قیمت روز: استعلام بگیرید').
    Raises ValueError on non-digit input or negative numbers.
    """
    if val is None:
        return None
    val_str = str(val).strip()
    if not val_str:
        return None
    
    val_str = normalize_digits(val_str)
    
    # Strip thousands separators and spaces
    for sep in [',', '،', '٬', '_', ' ', '\xa0', '\u200c']:
        val_str = val_str.replace(sep, '')
        
    if not val_str:
        return None
        
    if not val_str.isdigit():
        raise ValueError(f"قیمت وارد شده نامعتبر است: '{val}'")
        
    price = int(val_str)
    if price < 0:
        raise ValueError(f"قیمت نمی‌تواند منفی باشد: '{price}'")
    return price


def parse_boolean(val: any, default: bool = False) -> bool:
    """Parses boolean flags such as is_featured."""
    if val is None:
        return default
    val_str = str(val).strip().lower()
    if not val_str:
        return default
    val_str = normalize_digits(val_str)
    if val_str in {'1', 'true', 't', 'yes', 'y', 'بله', 'درست', 'on'}:
        return True
    if val_str in {'0', 'false', 'f', 'no', 'n', 'خیر', 'غلط', 'off'}:
        return False
    raise ValueError(f"مقدار فیلد نامعتبر است: '{val}'")


def parse_sort_order(val: any, default: int = 0) -> int:
    """Parses sort order integer."""
    if val is None:
        return default
    val_str = str(val).strip()
    if not val_str:
        return default
    val_str = normalize_digits(val_str)
    try:
        return int(val_str)
    except ValueError:
        raise ValueError(f"ترتیب نمایش باید عدد صحیح باشد: '{val}'")


def parse_buy_url(val: any) -> str:
    """Validates buy_url as http(s) only. Returns empty string if blank."""
    if val is None:
        return ""
    val_str = str(val).strip()
    if not val_str:
        return ""
    if not re.match(r"^https?://", val_str, re.IGNORECASE):
        raise ValueError(f"لینک خرید باید با پروتکل http:// یا https:// آغاز شود: '{val_str}'")
    validator = URLValidator(schemes=['http', 'https'])
    try:
        validator(val_str)
    except ValidationError:
        raise ValueError(f"فرمت لینک خرید نامعتبر است: '{val_str}'")
    return val_str


def parse_image_url(val: any) -> str:
    """Validates image_url as http(s) only. Returns empty string if blank."""
    if val is None:
        return ""
    val_str = str(val).strip()
    if not val_str:
        return ""
    if not re.match(r"^https?://", val_str, re.IGNORECASE):
        raise ValueError(f"لینک تصویر باید با پروتکل http:// یا https:// آغاز شود: '{val_str}'")
    validator = URLValidator(schemes=['http', 'https'])
    try:
        validator(val_str)
    except ValidationError:
        raise ValueError(f"فرمت لینک تصویر نامعتبر است: '{val_str}'")
    return val_str


def resolve_safe_image_path(images_folder: Path, filename: str) -> Path:
    """
    Safely resolves image path strictly within images_folder.
    Rejects any path traversal attempts (leading slashes, '..', absolute paths).
    """
    filename = filename.strip()
    if not filename:
        raise ValueError("نام فایل تصویر خالی است.")

    if filename.startswith('/') or filename.startswith('\\'):
        raise PathTraversalError(f"تلاش برای عبور از مسیر مجاز (مسیر مطلق مجاز نیست): {filename}")
    if ':' in filename:
        raise PathTraversalError(f"تلاش برای عبور از مسیر مجاز (مشخصه درایو مجاز نیست): {filename}")

    p = Path(filename)
    if '..' in p.parts:
        raise PathTraversalError(f"تلاش برای عبور از مسیر مجاز (مسیر نسبی نامعتبر ..): {filename}")

    base_resolved = images_folder.resolve()
    target_resolved = (base_resolved / p).resolve()

    try:
        target_resolved.relative_to(base_resolved)
    except ValueError:
        raise PathTraversalError(f"مسیر خارج از پوشه تصاویر است: {filename}")

    return target_resolved


def normalize_product_image(
    source: Union[str, Path, bytes, io.IOBase, Image.Image]
) -> Tuple[bytes, List[str]]:
    """
    Normalizes a product image according to product photography rules:
    - Loads image from path, bytes, file-like object, or PIL Image.
    - Applies EXIF orientation.
    - Converts to RGBA.
    - Auto-crops opaque near-uniform light border (or transparent border), preserving
      product details and never removing anything inside the product.
    - Fits product inside a 1200x900 canvas with ~10% padding (usable 960x720),
      preserving aspect ratio, never cropping, and capping upscale at 2x.
    - Flattens onto pure white (#FFFFFF) background.
    - Strips metadata and exports as WebP (quality 85).
    - Returns (webp_bytes, warnings) where warnings contains:
      * 'تصویر کم‌کیفیت است' if longest source side < 800px.
      * 'تصویر ممکن است محو باشد' if edge variance is low (blur hint).
    """
    # 1. Load source into PIL Image
    try:
        if isinstance(source, Image.Image):
            img = source.copy()
        elif isinstance(source, (str, Path)):
            with Image.open(source) as loaded:
                img = loaded.copy()
        elif isinstance(source, bytes):
            with Image.open(io.BytesIO(source)) as loaded:
                img = loaded.copy()
        elif hasattr(source, "read"):
            if hasattr(source, "seek"):
                source.seek(0)
            data = source.read()
            if hasattr(source, "seek"):
                source.seek(0)
            with Image.open(io.BytesIO(data)) as loaded:
                img = loaded.copy()
        else:
            raise ValueError(f"نوع منبع تصویر نامعتبر است: {type(source)}")
    except Image.DecompressionBombError as dbe:
        raise ValueError(f"تصویر ارسالی به دلیل ابعاد غیرمجاز و خطر بالقوه امنیتی (Image Bomb) رد شد: {dbe}")

    # 2. EXIF orientation
    transposed = ImageOps.exif_transpose(img)
    if transposed is not None:
        img = transposed

    orig_w, orig_h = img.size
    warnings: List[str] = []

    # Quality check 1: Longest source side under 800px
    if max(orig_w, orig_h) < 800:
        warnings.append("تصویر کم‌کیفیت است")

    # 3. Convert to RGBA
    img = img.convert("RGBA")
    w, h = img.size

    # 4. Light border / transparent border trimming
    corners = [
        img.getpixel((0, 0)),
        img.getpixel((w - 1, 0)),
        img.getpixel((0, h - 1)),
        img.getpixel((w - 1, h - 1)),
    ]

    trimmed = img
    # If any corner has substantial transparency, use alpha mask
    if any(c[3] < 200 for c in corners):
        alpha_mask = img.split()[3].point(lambda a: 255 if a > 15 else 0)
        bbox = alpha_mask.getbbox()
        if bbox:
            trimmed = img.crop(bbox)
    else:
        # Check if corners are opaque and near-uniform light (white or light gray)
        is_opaque = all(c[3] >= 245 for c in corners)
        is_light = all(c[0] >= 210 and c[1] >= 210 and c[2] >= 210 for c in corners)
        if is_opaque and is_light:
            max_corner_spread = max(
                max(c[i] for c in corners) - min(c[i] for c in corners)
                for i in range(3)
            )
            if max_corner_spread <= 25:
                avg_bg = tuple(round(sum(c[i] for c in corners) / 4) for i in range(3))
                bg_canvas = Image.new("RGBA", (w, h), (avg_bg[0], avg_bg[1], avg_bg[2], 255))
                diff = ImageChops.difference(img, bg_canvas)
                diff_r, diff_g, diff_b, diff_a = diff.split()
                max_diff = ImageChops.lighter(ImageChops.lighter(diff_r, diff_g), diff_b)
                max_diff = ImageChops.lighter(max_diff, diff_a)
                mask = max_diff.point(lambda p: 255 if p > 20 else 0)
                bbox = mask.getbbox()
                if bbox:
                    trimmed = img.crop(bbox)

    # Quality check 2: Edge variance as a blur hint on trimmed product
    gray = trimmed.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    if edges.width > 6 and edges.height > 6:
        # Exclude convolution boundary pixels to avoid artificial border gradients
        edges = edges.crop((2, 2, edges.width - 2, edges.height - 2))
    edge_var = ImageStat.Stat(edges).var[0]
    if edge_var < 35:
        warnings.append("تصویر ممکن است محو باشد")

    # 5. Fit inside 1200x900 canvas with ~10% padding on each side (usable area 960x720)
    pw, ph = trimmed.size
    scale = min(960.0 / pw, 720.0 / ph)
    scale = min(scale, 2.0)  # Never upscale by more than 2x
    new_w = max(1, int(round(pw * scale)))
    new_h = max(1, int(round(ph * scale)))
    resized = trimmed.resize((new_w, new_h), resample=Image.Resampling.LANCZOS)

    # 6. Center on 1200x900 pure white canvas
    canvas = Image.new("RGBA", (1200, 900), (255, 255, 255, 255))
    paste_x = (1200 - new_w) // 2
    paste_y = (900 - new_h) // 2
    canvas.paste(resized, (paste_x, paste_y), mask=resized)

    # 7. Flatten onto pure white and export as WebP
    final_rgb = canvas.convert("RGB")
    out_io = io.BytesIO()
    final_rgb.save(out_io, format="WEBP", quality=85, method=6)
    return out_io.getvalue(), warnings


def process_product_image(image_path: Path) -> bytes:
    """
    Backward-compatibility wrapper around normalize_product_image.
    Returns WebP bytes.
    """
    webp_bytes, _ = normalize_product_image(image_path)
    return webp_bytes


def generate_unique_slug(brand: str, name: str, existing_slugs: Set[str]) -> str:
    """Generates a unique slug for a new product."""
    base = slugify(f"{brand}-{name}", allow_unicode=True).strip()
    if not base:
        base = slugify(name, allow_unicode=True).strip()
    if not base:
        base = "product"
    base = base[:200]

    slug = base
    counter = 1
    while slug in existing_slugs or Product.objects.filter(slug=slug).exists():
        counter += 1
        slug = f"{base}-{counter}"
    existing_slugs.add(slug)
    return slug


def import_products_from_csv(
    csv_source: Union[str, Path, io.TextIOBase, bytes],
    images_folder: Optional[Union[str, Path]] = None,
    dry_run: bool = False,
    activate: bool = False,
) -> ImportResult:
    """
    Core bulk product import engine.
    Used identically by management command and Django admin view.
    """
    result = ImportResult(is_dry_run=dry_run, activate=activate)

    # 1. Prepare CSV reader
    if isinstance(csv_source, bytes):
        csv_text = csv_source.decode('utf-8-sig', errors='replace')
        f = io.StringIO(csv_text)
    elif isinstance(csv_source, (str, Path)):
        csv_path = Path(csv_source)
        if not csv_path.is_file():
            result.global_errors.append(f"فایل CSV در مسیر '{csv_source}' یافت نشد.")
            return result
        try:
            f = open(csv_path, 'r', encoding='utf-8-sig', errors='replace')
        except Exception as e:
            result.global_errors.append(f"امکان خواندن فایل CSV وجود ندارد: {e}")
            return result
    elif isinstance(csv_source, io.TextIOBase):
        f = csv_source
    else:
        result.global_errors.append("نوع منبع فایل CSV نامعتبر است.")
        return result

    # 2. Prepare images folder
    images_dir: Optional[Path] = None
    if images_folder is not None:
        images_dir = Path(images_folder).resolve()
        if not images_dir.is_dir():
            result.global_errors.append(f"پوشه تصاویر در مسیر '{images_folder}' وجود ندارد.")
            return result

    # 3. Read CSV and validate headers
    reader = csv.DictReader(f)
    if not reader.fieldnames:
        result.global_errors.append("فایل CSV خالی است یا فاقد سطر عنوان (Header) می‌باشد.")
        return result

    # Normalize header column names (case-insensitive, trimmed)
    normalized_cols = {col.strip().lower(): col for col in reader.fieldnames if col}
    required_cols = ["name", "brand", "category_slug"]
    missing_required = [col for col in required_cols if col not in normalized_cols]
    if missing_required:
        result.global_errors.append(
            f"ستون‌های الزامی در فایل CSV یافت نشدند: {', '.join(missing_required)}. "
            f"ستون‌های الزامی هدر: name, brand, category_slug"
        )
        return result

    # Cache categories for quick lookup
    categories_by_slug = {c.slug: c for c in Category.objects.all()}

    # In-memory tracking for duplicate handling within the same batch
    # Key: (brand_trimmed, title_trimmed)
    batch_tracker = {}
    generated_slugs: Set[str] = set()

    # 4. Iterate rows inside an atomic transaction block if dry_run or execution
    # For dry_run, we do not perform DB writes or disk writes.
    with transaction.atomic():
        for row_idx, raw_row in enumerate(reader, start=2):
            # Extract fields with normalized header keys
            row = {norm_k: (raw_row.get(orig_k) or "").strip() for norm_k, orig_k in normalized_cols.items()}

            # Skip completely empty rows
            if not any(row.values()):
                continue

            result.total_rows += 1
            row_errors: List[str] = []
            row_warnings: List[str] = []

            name = row.get("name", "")
            brand = row.get("brand", "")
            cat_slug = row.get("category_slug", "")
            buy_url_raw = row.get("buy_url", "")
            price_raw = row.get("price", "")
            featured_raw = row.get("is_featured", "")
            order_raw = row.get("sort_order", "")
            img_filename = row.get("image_filename", "")
            image_url_raw = row.get("image_url", "")
            alt_text = row.get("alt_text", "")

            # Required field validations
            if not name:
                row_errors.append("نام محصول (name) نمی‌تواند خالی باشد.")
            if not brand:
                row_errors.append("برند کالا (brand) نمی‌تواند خالی باشد.")
            if not cat_slug:
                row_errors.append("نامک دسته‌بندی (category_slug) نمی‌تواند خالی باشد.")

            # Category lookup
            category = None
            if cat_slug:
                category = categories_by_slug.get(cat_slug)
                if not category:
                    row_errors.append(f"دسته‌بندی با نامک '{cat_slug}' در سیستم یافت نشد.")

            # Price parsing
            price = None
            if price_raw:
                try:
                    price = parse_price(price_raw)
                except ValueError as e:
                    row_errors.append(str(e))

            # URL validation
            buy_url = ""
            if buy_url_raw:
                try:
                    buy_url = parse_buy_url(buy_url_raw)
                except ValueError as e:
                    row_errors.append(str(e))

            # Image URL validation
            image_url = ""
            if image_url_raw:
                try:
                    image_url = parse_image_url(image_url_raw)
                except ValueError as e:
                    row_errors.append(str(e))

            # Boolean parsing
            is_featured = False
            if featured_raw:
                try:
                    is_featured = parse_boolean(featured_raw, default=False)
                except ValueError as e:
                    row_errors.append(str(e))

            # Sort order parsing
            sort_order = 0
            if order_raw:
                try:
                    sort_order = parse_sort_order(order_raw, default=0)
                except ValueError as e:
                    row_errors.append(str(e))

            # Image processing & path traversal check
            image_status = "NONE"
            image_bytes: Optional[bytes] = None

            if img_filename:
                if images_dir is None:
                    row_warnings.append(f"پوشه تصاویر ارائه نشده است؛ محصول بدون تصویر ثبت گردید (فایل: '{img_filename}').")
                    image_status = "MISSING"
                else:
                    try:
                        safe_img_path = resolve_safe_image_path(images_dir, img_filename)
                        if not safe_img_path.is_file():
                            row_warnings.append(f"فایل تصویر '{img_filename}' در پوشه تصاویر یافت نشد؛ محصول بدون تصویر ثبت گردید.")
                            image_status = "MISSING"
                        else:
                            try:
                                image_bytes, img_warnings = normalize_product_image(safe_img_path)
                                row_warnings.extend(img_warnings)
                                image_status = "ATTACHED"
                            except Exception as img_err:
                                image_bytes = None
                                image_status = "ERROR"
                                row_warnings.append(f"خطا در پردازش تصویر '{img_filename}': {img_err}. محصول بدون تصویر ثبت گردید.")
                    except PathTraversalError as pt_err:
                        row_errors.append(str(pt_err))
                        image_status = "ERROR"
            elif image_url:
                image_status = "ATTACHED"

            # Check if this row encountered errors
            if row_errors:
                result.error_count += 1
                result.warning_count += len(row_warnings)
                result.row_results.append(
                    ImportRowResult(
                        row_number=row_idx,
                        name=name,
                        brand=brand,
                        category_slug=cat_slug,
                        action="ERROR",
                        price=price,
                        image_status=image_status,
                        image_filename=img_filename,
                        image_url=image_url,
                        is_active=activate,
                        is_featured=is_featured,
                        sort_order=sort_order,
                        errors=row_errors,
                        warnings=row_warnings,
                    )
                )
                continue

            # Row is valid. Determine CREATE vs UPDATE
            match_key = (brand, name)
            existing_product = batch_tracker.get(match_key)
            if existing_product is None:
                existing_product = Product.objects.filter(brand=brand, title=name).first()

            if existing_product is not None:
                # UPDATE existing product
                action = "UPDATED"
                result.updated_count += 1
                prod_slug = existing_product.slug if isinstance(existing_product, Product) else "updated"

                if not dry_run:
                    prod = existing_product if isinstance(existing_product, Product) else Product.objects.get(brand=brand, title=name)
                    prod.category = category
                    prod.price = price
                    prod.buy_url = buy_url
                    prod.is_featured = is_featured
                    prod.sort_order = sort_order
                    prod.alt_text = alt_text
                    if image_url:
                        prod.image_url = image_url
                    if activate:
                        prod.is_active = True
                    if image_bytes:
                        prod.image.save(f"{prod.slug}.webp", ContentFile(image_bytes), save=False)
                    prod.save()
                    batch_tracker[match_key] = prod
                    prod_slug = prod.slug
                else:
                    batch_tracker[match_key] = "DRY_RUN_UPDATED"
            else:
                # CREATE new product
                action = "CREATED"
                result.created_count += 1
                prod_slug = generate_unique_slug(brand, name, generated_slugs)

                if not dry_run:
                    prod = Product(
                        title=name,
                        brand=brand,
                        category=category,
                        slug=prod_slug,
                        price=price,
                        buy_url=buy_url,
                        image_url=image_url,
                        is_featured=is_featured,
                        sort_order=sort_order,
                        alt_text=alt_text,
                        is_active=activate,
                    )
                    if image_bytes:
                        prod.image.save(f"{prod_slug}.webp", ContentFile(image_bytes), save=False)
                    prod.save()
                    batch_tracker[match_key] = prod
                else:
                    batch_tracker[match_key] = "DRY_RUN_CREATED"

            result.warning_count += len(row_warnings)
            result.row_results.append(
                ImportRowResult(
                    row_number=row_idx,
                    name=name,
                    brand=brand,
                    category_slug=cat_slug,
                    action=action,
                    price=price,
                    image_status=image_status,
                    image_filename=img_filename,
                    image_url=image_url,
                    is_active=activate if action == "CREATED" else (True if activate else getattr(existing_product, 'is_active', False)),
                    is_featured=is_featured,
                    sort_order=sort_order,
                    errors=[],
                    warnings=row_warnings,
                    product_slug=prod_slug,
                )
            )

        # If dry run, rollback any accidental DB transaction
        if dry_run:
            transaction.set_rollback(True)

    return result
