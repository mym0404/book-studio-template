#!/usr/bin/env python
# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "Pillow==12.3.0",
#   "pypdfium2==5.12.1",
# ]
# ///
"""Inspect and render PDF pages without system PDF packages."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image

PAGE_RANGE_PATTERN = re.compile(r"^[1-9]\d*(?:-[1-9]\d*)?$")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Inspect or render a PDF.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    page_count = subparsers.add_parser("page-count", help="Print the page count")
    page_count.add_argument("pdf", type=Path, help="Source PDF path")

    render = subparsers.add_parser("render", help="Render selected pages as PNG")
    render.add_argument("pdf", type=Path, help="Source PDF path")
    render.add_argument(
        "--pages",
        required=True,
        help="1-based pages and ranges, for example 1,3-5",
    )
    render.add_argument("--output-dir", type=Path, required=True)
    render.add_argument("--scale", type=positive_float, default=2.0)

    shard = subparsers.add_parser(
        "shard",
        help="Split a PDF into stable core ranges with read-only context pages",
    )
    shard.add_argument("pdf", type=Path, help="Source PDF path")
    shard.add_argument("--output-dir", type=Path, required=True)
    shard.add_argument("--pages-per-shard", type=positive_int, default=12)
    shard.add_argument("--context-pages", type=non_negative_int, default=1)

    crop = subparsers.add_parser("crop", help="Crop a rendered page image")
    crop.add_argument("image", type=Path, help="Rendered PNG path")
    crop.add_argument(
        "--bbox",
        required=True,
        help="Pixel bounds as left,top,right,bottom",
    )
    crop.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def positive_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError(
            "value must be a finite number greater than zero",
        )
    return parsed


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("value must be at least one")
    return parsed


def non_negative_int(value: str) -> int:
    parsed = int(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("value must be zero or greater")
    return parsed


def parse_bbox(value: str) -> tuple[int, int, int, int]:
    try:
        left, top, right, bottom = (int(part) for part in value.split(","))
    except ValueError as error:
        raise ValueError("bbox must contain four comma-separated integers") from error
    if left < 0 or top < 0 or right <= left or bottom <= top:
        raise ValueError("bbox must have non-negative origin and positive area")
    return left, top, right, bottom


def source_pdf(path: Path) -> Path:
    pdf = path.expanduser().resolve()
    if not pdf.is_file() or pdf.suffix.lower() != ".pdf":
        raise ValueError(f"source is not a PDF file: {pdf}")
    return pdf


def parse_page_ranges(value: str, page_count: int) -> list[int]:
    pages: list[int] = []
    for raw_token in value.split(","):
        token = raw_token.strip()
        if not PAGE_RANGE_PATTERN.fullmatch(token):
            raise ValueError(f"invalid page range: {raw_token!r}")
        start_text, separator, end_text = token.partition("-")
        start = int(start_text)
        end = int(end_text) if separator else start
        if start > end:
            raise ValueError(f"page range starts after it ends: {token}")
        if end > page_count:
            raise ValueError(f"page {end} exceeds the {page_count}-page PDF")
        pages.extend(range(start, end + 1))
    return list(dict.fromkeys(pages))


def render_pages(
    pdf: Path,
    page_numbers: list[int],
    output_dir: Path,
    scale: float,
) -> None:
    output = output_dir.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    document = pdfium.PdfDocument(pdf)
    try:
        for page_number in page_numbers:
            page = document[page_number - 1]
            try:
                bitmap = page.render(scale=scale)
                try:
                    image = bitmap.to_pil()
                    try:
                        target = output / f"page-{page_number:04d}.png"
                        image.save(target)
                    finally:
                        image.close()
                finally:
                    bitmap.close()
            finally:
                page.close()
            print(target)
    finally:
        document.close()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def crop_image(image_path: Path, bbox: str, output_path: Path) -> None:
    source = image_path.expanduser().resolve()
    target = output_path.expanduser().resolve()
    if not source.is_file():
        raise ValueError(f"source image does not exist: {source}")
    if target.suffix.lower() != ".png":
        raise ValueError("crop output must use a .png extension")
    if source == target:
        raise ValueError("crop output must differ from the source image")

    bounds = parse_bbox(bbox)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary_target = target.with_suffix(".png.tmp")
    try:
        with Image.open(source) as image:
            if bounds[2] > image.width or bounds[3] > image.height:
                raise ValueError(
                    f"bbox {bounds} exceeds image dimensions {image.size}",
                )
            cropped = image.crop(bounds)
            try:
                cropped.save(temporary_target, format="PNG")
            finally:
                cropped.close()
        temporary_target.replace(target)
    finally:
        temporary_target.unlink(missing_ok=True)
    print(target)


def shard_document(
    pdf: Path,
    page_count: int,
    output_dir: Path,
    pages_per_shard: int,
    context_pages: int,
) -> None:
    output = output_dir.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = output / "manifest.json"
    if any(output.iterdir()):
        raise ValueError(f"shard output directory must be empty: {output}")

    document = pdfium.PdfDocument(pdf)
    shards: list[dict[str, object]] = []
    try:
        for index, core_start in enumerate(
            range(1, page_count + 1, pages_per_shard),
            start=1,
        ):
            core_end = min(core_start + pages_per_shard - 1, page_count)
            included_start = max(1, core_start - context_pages)
            included_end = min(page_count, core_end + context_pages)
            shard_id = f"shard-{index:04d}"
            target = output / (
                f"{shard_id}-pages-{core_start:04d}-{core_end:04d}.pdf"
            )
            temporary_target = target.with_suffix(".pdf.tmp")
            shard = pdfium.PdfDocument.new()
            try:
                shard.import_pages(
                    document,
                    pages=range(included_start - 1, included_end),
                )
                with temporary_target.open("wb") as destination:
                    shard.save(destination)
                temporary_target.replace(target)
            finally:
                shard.close()
                temporary_target.unlink(missing_ok=True)
            shards.append(
                {
                    "id": shard_id,
                    "pdf": target.name,
                    "core_pages": [core_start, core_end],
                    "included_pages": [included_start, included_end],
                    "pages": [
                        {
                            "local_page": local_page,
                            "source_page": source_page,
                            "role": "core"
                            if core_start <= source_page <= core_end
                            else "context",
                        }
                        for local_page, source_page in enumerate(
                            range(included_start, included_end + 1),
                            start=1,
                        )
                    ],
                }
            )
            print(target)
    finally:
        document.close()

    temporary_manifest = output / ".manifest.json.tmp"
    temporary_manifest.write_text(
        json.dumps(
            {
                "source_pdf": pdf.name,
                "source_sha256": sha256_file(pdf),
                "page_count": page_count,
                "pages_per_shard": pages_per_shard,
                "context_page_count": context_pages,
                "shards": shards,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    temporary_manifest.replace(manifest_path)
    print(manifest_path)


def main() -> int:
    args = parse_args()
    if args.command == "crop":
        crop_image(args.image, args.bbox, args.output)
        return 0

    pdf = source_pdf(args.pdf)
    document = pdfium.PdfDocument(pdf)
    try:
        page_count = len(document)
    finally:
        document.close()

    if args.command == "page-count":
        print(page_count)
        return 0

    if args.command == "shard":
        shard_document(
            pdf,
            page_count,
            args.output_dir,
            args.pages_per_shard,
            args.context_pages,
        )
        return 0

    render_pages(
        pdf,
        parse_page_ranges(args.pages, page_count),
        args.output_dir,
        args.scale,
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"error: {error}", file=sys.stderr)
        raise SystemExit(1) from error
