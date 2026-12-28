"""
Generate a demo ZIP of medicine images matching the sample Excel template:
  dolo_650.jpg, azithral_500.jpg, shelcal_500.jpg

Usage:
  python manage.py make_demo_images_zip
  python manage.py make_demo_images_zip --out /path/to/medifind_demo_images.zip
"""
import io
import os
import zipfile

from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw, ImageFont


DEMO_IMAGES = [
    ("dolo_650.jpg", "Dolo 650", (220, 38, 38)),        # red
    ("azithral_500.jpg", "Azithral 500", (37, 99, 235)), # blue
    ("shelcal_500.jpg", "Shelcal 500", (22, 163, 74)),   # green
]


def _make_image(label: str, bg_color, size=(500, 500)) -> bytes:
    img = Image.new("RGB", size, color=bg_color)
    draw = ImageDraw.Draw(img)

    # Try a larger font if available; fall back to default
    try:
        font = ImageFont.truetype("arial.ttf", 42)
    except Exception:
        font = ImageFont.load_default()

    # Center the label text
    text = label
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((size[0] - tw) / 2, (size[1] - th) / 2), text, fill=(255, 255, 255), font=font)

    # White border
    draw.rectangle([2, 2, size[0] - 3, size[1] - 3], outline=(255, 255, 255), width=6)

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


class Command(BaseCommand):
    help = "Create a demo ZIP of medicine images for testing bulk import."

    def add_arguments(self, parser):
        parser.add_argument(
            "--out",
            default=os.path.join(os.getcwd(), "medifind_demo_images.zip"),
            help="Output ZIP path (default: ./medifind_demo_images.zip)",
        )

    def handle(self, *args, **options):
        out_path = options["out"]
        with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for filename, label, color in DEMO_IMAGES:
                data = _make_image(label, color)
                zf.writestr(filename, data)

        self.stdout.write(self.style.SUCCESS(
            f"Created {out_path} with: {', '.join(f for f, _, _ in DEMO_IMAGES)}"
        ))