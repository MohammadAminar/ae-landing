import sys
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from landing.importer import import_products_from_csv, ImportResult


class Command(BaseCommand):
    help = (
        "Bulk import products from a local CSV file and local images folder. "
        "Supports --dry-run and --activate."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--csv",
            type=str,
            required=True,
            help="Path to local products CSV file (UTF-8 with BOM supported).",
        )
        parser.add_argument(
            "--images",
            type=str,
            required=False,
            default=None,
            help="Path to local folder containing product image files.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate import and print result table without writing to DB or saving images.",
        )
        parser.add_argument(
            "--activate",
            action="store_true",
            help="Activate products upon creation or update (sets is_active=True).",
        )

    def handle(self, *args, **options):
        csv_path = options["csv"]
        images_path = options.get("images")
        dry_run = options["dry_run"]
        activate = options["activate"]

        if not Path(csv_path).is_file():
            raise CommandError(f"فایل CSV در مسیر '{csv_path}' یافت نشد.")

        if images_path and not Path(images_path).is_dir():
            raise CommandError(f"پوشه تصاویر در مسیر '{images_path}' یافت نشد.")

        mode_label = "حالت آزمایشی (Dry Run)" if dry_run else "حالت واقعی (Live Import)"
        self.stdout.write("=" * 105)
        self.stdout.write(f"درون‌ریزی دسته‌ای محصولات عصر ارتباط - {mode_label}")
        self.stdout.write(f"مسیر فایل CSV: {csv_path}")
        self.stdout.write(f"مسیر پوشه تصاویر: {images_path or 'مشخص نشده'}")
        self.stdout.write(f"وضعیت فعال‌سازی محصولات: {'فعال (is_active=True)' if activate else 'غیرفعال (is_active=False)'}")
        self.stdout.write("=" * 105)

        result: ImportResult = import_products_from_csv(
            csv_source=csv_path,
            images_folder=images_path,
            dry_run=dry_run,
            activate=activate,
        )

        if result.global_errors:
            self.stdout.write(self.style.ERROR("\nخطاهای سراسری فایل:"))
            for err in result.global_errors:
                self.stdout.write(self.style.ERROR(f"  • {err}"))
            raise CommandError("درون‌ریزی فایل به دلیل خطاهای فوق متوقف شد.")

        # Print Table of Rows
        self.print_table(result)

        # Print Summary
        self.stdout.write("\n" + "=" * 105)
        self.stdout.write("خلاصه عملیات:")
        self.stdout.write(f"  • مجموع سطرهای بررسی‌شده: {result.total_rows}")
        self.stdout.write(f"  • محصولات جدید (ایجاد شده): {result.created_count}")
        self.stdout.write(f"  • محصولات موجود (بروزرسانی شده): {result.updated_count}")
        self.stdout.write(f"  • سطرهای دارای خطا (رد شده): {result.error_count}")
        self.stdout.write(f"  • سطرهای دارای هشدار: {result.warning_count}")
        self.stdout.write("=" * 105)

        if dry_run:
            self.stdout.write(
                self.style.WARNING("[اطلاعیه حالت آزمایشی] هیچ تغییری در پایگاه داده یا دیسک اعمال نشد.")
            )
        else:
            if result.error_count == 0:
                self.stdout.write(self.style.SUCCESS("درون‌ریزی محصولات با موفقیت انجام شد."))
            else:
                self.stdout.write(
                    self.style.WARNING(
                        f"درون‌ریزی با موفقیت جزیی انجام شد. {result.error_count} سطر به دلیل خطا نادیده گرفته شد."
                    )
                )

    def print_table(self, result: ImportResult):
        headers = ["ردیف", "عملیات", "نام محصول", "برند", "دسته‌بندی", "قیمت", "وضعیت تصویر", "توضیحات و خطاها"]
        # Format column widths
        col_widths = [6, 10, 24, 12, 16, 14, 12, 30]

        header_line = " | ".join(h.center(w) for h, w in zip(headers, col_widths))
        sep_line = "-+-".join("-" * w for w in col_widths)

        self.stdout.write("\n" + header_line)
        self.stdout.write(sep_line)

        for row in result.row_results:
            price_str = f"{row.price:,}" if row.price is not None else "استعلام"
            
            # Action styling and text
            action_map = {
                "CREATED": "ایجاد",
                "UPDATED": "بروزرسانی",
                "ERROR": "خطا",
            }
            action_display = action_map.get(row.action, row.action)

            # Image status
            img_map = {
                "ATTACHED": "پیوست شد",
                "MISSING": "یافت نشد",
                "NONE": "ندارد",
                "ERROR": "خطای تصویر",
            }
            img_display = img_map.get(row.image_status, row.image_status)

            notes = []
            if row.errors:
                notes.extend(row.errors)
            if row.warnings:
                notes.extend(row.warnings)
            notes_str = " | ".join(notes) if notes else "-"

            # Truncate text if exceeds width
            def trunc(s, max_len):
                s = str(s).strip()
                if len(s) > max_len:
                    return s[:max_len - 3] + "..."
                return s

            row_cells = [
                str(row.row_number).center(col_widths[0]),
                action_display.center(col_widths[1]),
                trunc(row.name, col_widths[2]).ljust(col_widths[2]),
                trunc(row.brand, col_widths[3]).ljust(col_widths[3]),
                trunc(row.category_slug, col_widths[4]).ljust(col_widths[4]),
                price_str.center(col_widths[5]),
                img_display.center(col_widths[6]),
                trunc(notes_str, col_widths[7]).ljust(col_widths[7]),
            ]

            formatted_row = " | ".join(row_cells)

            if row.action == "ERROR":
                self.stdout.write(self.style.ERROR(formatted_row))
            elif row.warnings:
                self.stdout.write(self.style.WARNING(formatted_row))
            else:
                self.stdout.write(formatted_row)
