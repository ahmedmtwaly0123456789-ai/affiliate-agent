"""Draw a 1200x630 share image with the article title. Skipped if Pillow or an Arabic font is missing."""

from __future__ import annotations

from pathlib import Path

FONTS = (
    "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


def make_image(title: str, target: Path, lang: str = "ar") -> bool:
    try:
        from PIL import Image, ImageDraw, ImageFont, features
    except ImportError:
        return False
    arabic = lang != "en"
    if arabic and not features.check("raqm"):  # without it Arabic letters come out disconnected
        return False
    font_path = next((f for f in FONTS if Path(f).exists()), None)
    if not font_path:
        return False
    font = ImageFont.truetype(font_path, 64)
    options = {"direction": "rtl", "language": "ar"} if arabic else {}
    image = Image.new("RGB", (1200, 630), "#14213d")
    draw = ImageDraw.Draw(image)
    lines: list[str] = []
    for word in title.split():
        trial = f"{lines[-1]} {word}" if lines else word
        if lines and draw.textlength(trial, font=font, **options) <= 1040:
            lines[-1] = trial
        else:
            lines.append(word)
    lines = lines[:4]
    y = 315 - len(lines) * 50
    for line in lines:
        draw.text((600, y), line, font=font, fill="white", anchor="ma", **options)
        y += 100
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target)
    return True
