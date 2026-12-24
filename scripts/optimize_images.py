#!/usr/bin/env python3
"""Create losslessly compressed, responsive WebP copies without moving page elements.

The full-resolution original files are intentionally left unchanged as fallbacks.
All resized images use Lanczos and LOSSLESS WebP encoding (not lossy quality settings).
"""
from __future__ import annotations

import re
from pathlib import Path
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "optimized"
INDEX = ROOT / "index.html"

# Existing image placement, CSS, crop and alt text are preserved.
# Source widths are pixels; the browser selects based on viewport and DPR.
TARGETS = {
    "Screenshot 2026-05-21 131617(2).png": (
        (108, 216, 324), "54px"
    ),
    "IMG_0727.JPG": (
        (640, 960, 1440, 1920), "(max-width: 760px) 90vw, (max-width: 1200px) 50vw, 680px"
    ),
    "IMG_0857.JPG": (
        (640, 960, 1440, 1920), "(max-width: 760px) 90vw, (max-width: 1200px) 50vw, 680px"
    ),
    "IMG_0896.JPG": (
        (640, 960, 1440, 1920), "(max-width: 760px) 90vw, (max-width: 1200px) 50vw, 680px"
    ),
    "file_00000000defc71faae62d8ea2efacb36.png": (
        (640, 960, 1440, 1920), "(max-width: 760px) 90vw, (max-width: 1200px) 50vw, 680px"
    ),
    "IMG_0866.JPG": (
        (640, 960, 1440, 1920), "(max-width: 760px) 95vw, 560px"
    ),
    "Relationship.jpg.jpeg": (
        (480, 800, 1200), "(max-width: 760px) 90vw, 420px"
    ),
    "Anger management.jpg.jpeg": (
        (480, 800, 1200), "(max-width: 760px) 90vw, 420px"
    ),
    "Communication.jpg.jpeg": (
        (480, 800, 1200), "(max-width: 760px) 90vw, 420px"
    ),
}


def slug_for(filename: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", Path(filename).stem.lower()).strip("-")


def make_variants(filename: str, widths: tuple[int, ...]) -> list[tuple[int, str]]:
    original = ROOT / filename
    if not original.is_file():
        raise FileNotFoundError(f"Referenced site image not found: {original}")
    slug = slug_for(filename)
    results: list[tuple[int, str]] = []

    with Image.open(original) as input_image:
        icc = input_image.info.get("icc_profile")
        # Honor camera EXIF orientation before making responsive variants.
        oriented = ImageOps.exif_transpose(input_image)
        if oriented.mode == "P":
            oriented = oriented.convert("RGBA" if "transparency" in oriented.info else "RGB")
        elif oriented.mode not in ("RGB", "RGBA"):
            oriented = oriented.convert("RGBA" if "A" in oriented.getbands() else "RGB")

        original_width, original_height = oriented.size
        for width in sorted(set(widths)):
            actual_width = min(width, original_width)
            height = max(1, round(original_height * actual_width / original_width))
            output_file = OUTPUT / f"{slug}-{actual_width}w.webp"
            if any(w == actual_width for w, _ in results):
                continue
            # Browser would downscale the same photo to these display resolutions.
            resized = oriented.resize((actual_width, height), Image.Resampling.LANCZOS)
            options = dict(format="WEBP", lossless=True, method=6)
            if icc:
                options["icc_profile"] = icc
            resized.save(output_file, **options)
            # Ensure each file is actually decodable, with correct dimensions.
            with Image.open(output_file) as check:
                check.load()
                if check.size != (actual_width, height):
                    raise RuntimeError(f"Invalid image dimensions: {output_file}")
            results.append((actual_width, f"optimized/{output_file.name}"))
            print(f"{filename}: {original_width}x{original_height} -> "
                  f"{actual_width}x{height}: {output_file.stat().st_size // 1024} KiB")

    return results


def insert_responsive_sources(html: str, filename: str, sizes: str,
                              variants: list[tuple[int, str]]) -> str:
    # Idempotent for a manually rerun workflow.
    if f'srcset="optimized/{slug_for(filename)}-' in html:
        return html

    srcset = ", ".join(f"{url} {width}w" for width, url in variants)
    pattern = re.compile(
        r'(?P<indent>^[ \\t]*)(?P<img><img\\b[^\\n>]*\\bsrc="'
        + re.escape(filename) + r'"[^\\n>]*>)',
        flags=re.MULTILINE | re.IGNORECASE,
    )

    def wrap(match: re.Match[str]) -> str:
        indent, tag = match.group("indent"), match.group("img")
        # display:contents keeps the image itself in the same layout position.
        # CSS selectors for .gallery-card img, .about-photo img, etc. remain intact.
        return (
            f'{indent}<picture style="display: contents;">\\n'
            f'{indent}  <source type="image/webp" srcset="{srcset}" '
            f'sizes="{sizes}" />\\n'
            f'{indent}  {tag}\\n'
            f'{indent}</picture>'
        )

    updated, count = pattern.subn(wrap, html)
    if count != 1:
        raise RuntimeError(f"Expected exactly one tag for {filename}; found {count}")
    return updated


def main() -> None:
    OUTPUT.mkdir(exist_ok=True)
    html = INDEX.read_text(encoding="utf-8")
    for filename, (widths, sizes) in TARGETS.items():
        variants = make_variants(filename, widths)
        html = insert_responsive_sources(html, filename, sizes, variants)

    # The first certificate is below the fold: avoid downloading it at startup.
    html = html.replace(
        'src="counselling-skills-psychotherapies.jpg" alt="Diploma in '
        'Counselling Skills and Psychotherapies certificate" loading="eager"',
        'src="counselling-skills-psychotherapies.jpg" alt="Diploma in '
        'Counselling Skills and Psychotherapies certificate" loading="lazy"',
    )
    INDEX.write_text(html, encoding="utf-8")


if __name__ == "__main__":
    main()
