#!/usr/bin/env python3
# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = [
#   "docling==2.121.0",
#   "mlx==0.32.1",
#   "mlx-vlm==0.6.4",
#   "Pillow==12.3.0",
#   "pypdfium2==5.12.1",
# ]
# ///

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

DOCLING_VERSION = "2.121.0"
MODEL_ID = "ibm-granite/granite-docling-258M-mlx"
MODEL_REVISION = "e9939db25d2f296c8678d0491c4609a8c596c50a"
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def patch_mlx_bpe_utf8() -> None:
    from mlx_vlm.tokenizer_utils import BPEStreamingDetokenizer

    original = BPEStreamingDetokenizer.add_token
    if getattr(original, "_book_studio_utf8_patch", False):
        return

    def add_token(self, token, skip_special_token_ids=()):
        try:
            return original(self, token, skip_special_token_ids)
        except UnicodeDecodeError:
            value = self.tokenmap[token]
            current_text = bytearray(
                self._byte_decoder[character] for character in self._unflushed
            ).decode("utf-8", errors="replace")
            self.text += (
                current_text
                if self.text or not self.trim_space
                else current_text[1:] if current_text.startswith(" ") else current_text
            )
            self._unflushed = value

    add_token._book_studio_utf8_patch = True
    BPEStreamingDetokenizer.add_token = add_token


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import a PDF into Book Studio with cached Granite Docling MLX."
    )
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--book-slug", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--description", required=True)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--pages-per-chunk", type=int, default=12)
    parser.add_argument(
        "--benchmark-pages",
        help="Comma-separated list of 20 physical PDF pages; skips publishing.",
    )
    return parser.parse_args()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def remove_path(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def parse_benchmark_pages(value: str | None, page_count: int) -> list[int]:
    if value is None:
        return []
    try:
        pages = [int(part.strip()) for part in value.split(",") if part.strip()]
    except ValueError as error:
        raise ValueError("--benchmark-pages must contain comma-separated integers") from error
    if len(pages) != 20 or len(pages) != len(set(pages)):
        raise ValueError("--benchmark-pages must contain exactly 20 unique pages")
    if any(page < 1 or page > page_count for page in pages):
        raise ValueError(f"benchmark pages must be within 1-{page_count}")
    return pages


def create_converter(batch_size: int):
    if importlib.metadata.version("docling") != DOCLING_VERSION:
        raise RuntimeError(f"Docling {DOCLING_VERSION} is required")
    if importlib.metadata.version("mlx-vlm") != "0.6.4":
        raise RuntimeError("mlx-vlm 0.6.4 is required")
    patch_mlx_bpe_utf8()
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import VlmConvertOptions, VlmPipelineOptions
    from docling.datamodel.vlm_engine_options import MlxVlmEngineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.pipeline.vlm_pipeline import VlmPipeline

    vlm_options = VlmConvertOptions.from_preset(
        "granite_docling",
        engine_options=MlxVlmEngineOptions(),
        batch_size=batch_size,
    )
    converter = DocumentConverter(
        allowed_formats=[InputFormat.PDF],
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=VlmPipeline,
                pipeline_options=VlmPipelineOptions(
                    vlm_options=vlm_options,
                    document_timeout=900,
                    generate_picture_images=True,
                    images_scale=2.0,
                ),
            )
        },
    )
    converter.initialize_pipeline(InputFormat.PDF)
    pipeline = next(iter(converter._get_initialized_pipelines().values()))
    engine = pipeline.build_pipe[0].engine
    if type(engine).__name__ != "MlxVlmEngine" or engine.model_config.repo_id != MODEL_ID:
        raise RuntimeError(f"cached MLX model {MODEL_ID} is required")
    cache_root = Path(
        os.environ.get(
            "HF_HUB_CACHE",
            Path(os.environ.get("HF_HOME", Path.home() / ".cache/huggingface")) / "hub",
        )
    )
    snapshot = (
        cache_root
        / f"models--{MODEL_ID.replace('/', '--')}"
        / "snapshots"
        / MODEL_REVISION
    )
    if not snapshot.is_dir() or not (snapshot / "model.safetensors").is_file():
        raise RuntimeError(f"cached model revision {MODEL_REVISION} is required")
    return converter


def pdf_info(pdf_path: Path) -> tuple[int, list[dict[str, Any]]]:
    import pypdfium2

    pdf = pypdfium2.PdfDocument(pdf_path)
    try:
        page_count = len(pdf)
        outline = []
        try:
            bookmarks = list(pdf.get_toc())
        except Exception:
            bookmarks = []
        for bookmark in bookmarks:
            try:
                destination = bookmark.get_dest()
                if destination is None:
                    continue
                page = destination.get_index() + 1
                title = bookmark.get_title().strip()
            except Exception:
                continue
            if title and 1 <= page <= page_count:
                outline.append({"title": title, "level": int(bookmark.level), "page": page})
        return page_count, outline
    finally:
        pdf.close()


def benchmark(pdf_path: Path, pages: list[int], batch_size: int) -> None:
    from docling.datamodel.base_models import ConversionStatus
    import pypdfium2

    total_started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="book-studio-import-benchmark.") as temp_dir:
        benchmark_pdf = Path(temp_dir) / "benchmark.pdf"
        with pypdfium2.PdfDocument(pdf_path) as source_pdf:
            with pypdfium2.PdfDocument.new() as selected_pdf:
                selected_pdf.import_pages(source_pdf, pages=[page - 1 for page in pages])
                selected_pdf.save(benchmark_pdf)
        setup_started = time.perf_counter()
        converter = create_converter(batch_size)
        setup_seconds = time.perf_counter() - setup_started
        conversion_started = time.perf_counter()
        result = converter.convert(benchmark_pdf)
        conversion_seconds = time.perf_counter() - conversion_started
        if (
            result.status != ConversionStatus.SUCCESS
            or [converted_page.page_no for converted_page in result.pages]
            != list(range(1, len(pages) + 1))
        ):
            raise RuntimeError("Docling did not return every benchmark page")
    total_seconds = time.perf_counter() - total_started
    print(
        json.dumps(
            {
                "status": "benchmark",
                "model": MODEL_ID,
                "model_revision": MODEL_REVISION,
                "batch_size": batch_size,
                "setup_seconds": round(setup_seconds, 3),
                "pages": pages,
                "conversion_seconds": round(conversion_seconds, 3),
                "total_seconds": round(total_seconds, 3),
                "seconds_per_page": round(conversion_seconds / len(pages), 3),
            },
            ensure_ascii=False,
        )
    )


def chunk_paths(cache_dir: Path, start: int, end: int) -> tuple[Path, Path, Path]:
    chunk_dir = cache_dir / "chunks" / f"pages-{start:04d}-{end:04d}"
    return chunk_dir, chunk_dir / "document.json", chunk_dir / "chunk.json"


def validate_chunk(document, start: int, end: int) -> None:
    expected = list(range(1, end - start + 2))
    if sorted(document.pages) != expected:
        raise RuntimeError(f"chunk {start}-{end} has incomplete Docling pages")
    for page in document.pages.values():
        if page.image is None or page.image.pil_image is None:
            raise RuntimeError(f"chunk {start}-{end} has an unreadable page image")


def checkpoint_hashes(chunk_dir: Path) -> dict[str, str]:
    return {
        str(path.relative_to(chunk_dir)): sha256_file(path)
        for path in sorted(chunk_dir.rglob("*"))
        if path.is_file() and path.name != "chunk.json"
    }


def convert_chunks(
    pdf_path: Path,
    source_sha256: str,
    page_count: int,
    pages_per_chunk: int,
    batch_size: int,
    cache_dir: Path,
) -> list[tuple[int, int, Path]]:
    from docling.datamodel.base_models import ConversionStatus
    from docling_core.types.doc import DoclingDocument, ImageRefMode

    chunks = []
    converter = None
    for start in range(1, page_count + 1, pages_per_chunk):
        end = min(page_count, start + pages_per_chunk - 1)
        chunk_dir, json_path, metadata_path = chunk_paths(cache_dir, start, end)
        if json_path.is_file() and metadata_path.is_file():
            try:
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
                expected_metadata = {
                    "source_sha256": source_sha256,
                    "start": start,
                    "end": end,
                    "docling_version": DOCLING_VERSION,
                    "model": MODEL_ID,
                    "model_revision": MODEL_REVISION,
                    "batch_size": batch_size,
                }
                valid_metadata = all(
                    metadata.get(key) == value
                    for key, value in expected_metadata.items()
                ) and metadata.get("artifact_sha256") == checkpoint_hashes(chunk_dir)
                if valid_metadata:
                    validate_chunk(
                        DoclingDocument.load_from_json(json_path),
                        start,
                        end,
                    )
            except (OSError, RuntimeError, ValueError, json.JSONDecodeError):
                valid_metadata = False
            if valid_metadata:
                chunks.append((start, end, json_path))
                print(f"chunk: reused {start}-{end}")
                continue
        remove_path(chunk_dir)
        chunk_dir.mkdir(parents=True)
        if converter is None:
            converter = create_converter(batch_size)
        result = converter.convert(pdf_path, page_range=(start, end))
        expected_pages = list(range(start, end + 1))
        if (
            result.status != ConversionStatus.SUCCESS
            or [page.page_no for page in result.pages] != expected_pages
        ):
            raise RuntimeError(f"Docling failed page coverage for chunk {start}-{end}")
        result.document.save_as_json(
            json_path,
            artifacts_dir=chunk_dir / "artifacts",
            image_mode=ImageRefMode.REFERENCED,
        )
        validate_chunk(DoclingDocument.load_from_json(json_path), start, end)
        artifact_sha256 = checkpoint_hashes(chunk_dir)
        write_json(
            metadata_path,
            {
                "source_sha256": source_sha256,
                "start": start,
                "end": end,
                "docling_version": DOCLING_VERSION,
                "model": MODEL_ID,
                "model_revision": MODEL_REVISION,
                "batch_size": batch_size,
                "artifact_sha256": artifact_sha256,
            },
        )
        chunks.append((start, end, json_path))
        print(f"chunk: converted {start}-{end}")
    return chunks


def heading_boundaries(
    outline: list[dict[str, Any]],
    chunks: list[tuple[int, int, Path]],
    title: str,
) -> list[dict[str, Any]]:
    boundaries = []
    if outline:
        top_level = min(item["level"] for item in outline)
        seen_pages = set()
        for item in outline:
            if item["level"] == top_level and item["page"] not in seen_pages:
                seen_pages.add(item["page"])
                boundaries.append({"title": item["title"], "start": item["page"]})
    if not boundaries:
        from docling_core.types.doc import DoclingDocument, SectionHeaderItem

        seen_pages = set()
        for chunk_start, _, json_path in chunks:
            document = DoclingDocument.load_from_json(json_path)
            for item in document.texts:
                if (
                    not isinstance(item, SectionHeaderItem)
                    or item.level != 1
                    or not item.prov
                    or not item.text.strip()
                ):
                    continue
                page = chunk_start + item.prov[0].page_no - 1
                if page not in seen_pages:
                    seen_pages.add(page)
                    boundaries.append({"title": item.text.strip(), "start": page})
    boundaries.sort(key=lambda item: item["start"])
    if not boundaries or boundaries[0]["start"] > 1:
        boundaries.insert(0, {"title": title, "start": 1})
    return boundaries


def slugify(title: str, start: int, used: set[str]) -> str:
    normalized = unicodedata.normalize("NFKC", title).lower().replace("_", "-")
    slug = re.sub(r"[^\w-]+", "-", normalized, flags=re.UNICODE)
    slug = re.sub(r"-+", "-", slug).strip("-")
    if not slug or slug == "index":
        slug = f"source-pages-{start:04d}"
    if slug in used:
        slug = f"{slug}-page-{start:04d}"
    suffix = 2
    candidate = slug
    while candidate in used:
        candidate = f"{slug}-{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def build_chapters(
    boundaries: list[dict[str, Any]], page_count: int
) -> list[dict[str, Any]]:
    used = set()
    chapters = []
    for index, boundary in enumerate(boundaries):
        end = boundaries[index + 1]["start"] - 1 if index + 1 < len(boundaries) else page_count
        if end < boundary["start"]:
            continue
        chapters.append(
            {
                "title": boundary["title"],
                "slug": (
                    "index"
                    if not chapters
                    else slugify(boundary["title"], boundary["start"], used)
                ),
                "start": boundary["start"],
                "end": end,
                "pages": [],
            }
        )
        used.add(chapters[-1]["slug"])
    return chapters


def image_path(uri: Any) -> Path:
    if isinstance(uri, Path):
        return uri
    parsed = urlparse(str(uri))
    if parsed.scheme == "file":
        return Path(unquote(parsed.path))
    raise RuntimeError(f"picture URI is not a local file: {uri}")


def yaml_value(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def chapter_for_page(chapters: list[dict[str, Any]], page: int) -> dict[str, Any]:
    return next(chapter for chapter in chapters if chapter["start"] <= page <= chapter["end"])


def author_staging(
    repo: Path,
    stage: Path,
    pdf_path: Path,
    source_sha256: str,
    page_count: int,
    chunks: list[tuple[int, int, Path]],
    chapters: list[dict[str, Any]],
    book_slug: str,
    title: str,
    description: str,
) -> dict[str, Any]:
    from docling_core.types.doc import DocItem, DoclingDocument, ImageRefMode, PictureItem

    book_dir = stage / "content/docs" / book_slug
    asset_dir = stage / "content-assets/books" / book_slug / "figures"
    book_dir.mkdir(parents=True)
    asset_dir.mkdir(parents=True)
    source_pages = []
    block_ids = set()
    public_assets = set()

    for chunk_start, _, json_path in chunks:
        document = DoclingDocument.load_from_json(json_path)
        picture_assets = {}
        for picture_index, picture in enumerate(document.pictures, start=1):
            if not picture.prov or picture.image is None:
                raise RuntimeError(f"picture {picture.self_ref} has no provenance or image")
            global_page = chunk_start + picture.prov[0].page_no - 1
            source_image = image_path(picture.image.uri)
            if not source_image.is_file():
                raise RuntimeError(f"picture source is missing: {source_image}")
            digest = sha256_file(source_image)
            filename = f"page-{global_page:04d}-{picture_index:03d}-{digest[:12]}.png"
            staged_image = asset_dir / filename
            shutil.copy2(source_image, staged_image)
            public_path = f"/books/{book_slug}/figures/{filename}"
            picture.image.uri = Path(public_path)
            picture_assets[picture.self_ref] = {"path": public_path, "sha256": digest}
            public_assets.add(public_path)

        for local_page in sorted(document.pages):
            global_page = chunk_start + local_page - 1
            if global_page > page_count:
                raise RuntimeError(f"chunk produced out-of-range page {global_page}")
            chapter = chapter_for_page(chapters, global_page)
            page_blocks = []
            block_number = 0
            for item, depth in document.iterate_items(
                page_no=local_page,
                with_groups=False,
                traverse_pictures=True,
            ):
                if not isinstance(item, DocItem):
                    continue
                provenance = next((prov for prov in item.prov if prov.page_no == local_page), None)
                if provenance is None:
                    continue
                page_size = document.pages[local_page].size
                bbox = provenance.bbox
                if (
                    bbox.width <= 0
                    or bbox.height <= 0
                    or min(bbox.l, bbox.r, bbox.t, bbox.b) < 0
                    or max(bbox.l, bbox.r) > page_size.width
                    or max(bbox.t, bbox.b) > page_size.height
                ):
                    raise RuntimeError(f"invalid bbox on physical page {global_page}: {bbox}")
                block_number += 1
                block_id = f"p{global_page:04d}-b{block_number:04d}"
                if block_id in block_ids:
                    raise RuntimeError(f"duplicate source-map block ID: {block_id}")
                block_ids.add(block_id)
                text = re.sub(r"\s+", " ", getattr(item, "text", "")).strip()
                block = {
                    "id": block_id,
                    "docling_ref": item.self_ref,
                    "label": item.label.value,
                    "reading_depth": depth,
                    "page": global_page,
                    "bbox": [bbox.l, bbox.t, bbox.r, bbox.b],
                    "coord_origin": bbox.coord_origin.value,
                    "text_anchor": text[:160],
                    "target_mdx": f"content/docs/{book_slug}/{chapter['slug']}.mdx",
                }
                if isinstance(item, PictureItem):
                    block["asset"] = picture_assets.get(item.self_ref)
                    if block["asset"] is None:
                        raise RuntimeError(f"picture {item.self_ref} has no published asset")
                page_blocks.append(block)
            if not page_blocks:
                raise RuntimeError(f"physical page {global_page} has no Docling items")
            markdown = document.export_to_markdown(
                page_no=local_page,
                image_mode=ImageRefMode.REFERENCED,
                traverse_pictures=True,
            ).strip()
            if global_page == chapter["start"]:
                markdown = re.sub(r"(?m)^# [^\n]+\n*", "", markdown, count=1).strip()
            if not markdown:
                raise RuntimeError(f"physical page {global_page} produced empty Markdown")
            if "<!-- image -->" in markdown or str(json_path.parent) in markdown:
                raise RuntimeError(f"physical page {global_page} has an unresolved image")
            chapter["pages"].append((global_page, markdown))
            source_pages.append(
                {
                    "page": global_page,
                    "size": [
                        document.pages[local_page].size.width,
                        document.pages[local_page].size.height,
                    ],
                    "target_mdx": f"content/docs/{book_slug}/{chapter['slug']}.mdx",
                    "blocks": page_blocks,
                }
            )

    if [page["page"] for page in source_pages] != list(range(1, page_count + 1)):
        raise RuntimeError("physical PDF page coverage is missing, duplicated, or reordered")

    for chapter in chapters:
        if not chapter["pages"]:
            raise RuntimeError(f"chapter {chapter['slug']} has no pages")
        body = "\n\n".join(
            f"<!-- source-page: {page} -->\n\n{markdown}"
            for page, markdown in chapter["pages"]
        )
        chapter_description = (
            description
            if chapter["slug"] == "index"
            else f"Source pages {chapter['start']}-{chapter['end']} from {title}."
        )
        mdx = (
            f"---\ntitle: {yaml_value(chapter['title'])}\n"
            f"description: {yaml_value(chapter_description)}\n---\n\n{body}\n"
        )
        if sum(line.strip().startswith("```") for line in mdx.splitlines()) % 2:
            raise RuntimeError(f"chapter {chapter['slug']} has unbalanced code fences")
        (book_dir / f"{chapter['slug']}.mdx").write_text(mdx)

    pages = [chapter["slug"] for chapter in chapters]
    if len(pages) != len(set(pages)):
        raise RuntimeError("book metadata contains duplicate pages")
    write_json(
        book_dir / "meta.json",
        {
            "title": title,
            "description": description,
            "icon": "BookOpen",
            "root": True,
            "pages": pages,
        },
    )

    root_meta = json.loads((repo / "content/docs/meta.json").read_text())
    root_pages = root_meta.get("pages")
    if not isinstance(root_pages, list) or root_pages.count(book_slug) > 1:
        raise RuntimeError("content/docs/meta.json has an invalid pages list")
    if book_slug not in root_pages:
        insert_at = next(
            (
                index
                for index, page in enumerate(root_pages)
                if isinstance(page, str)
                and (repo / "content/docs" / f"{page}.mdx").is_file()
            ),
            len(root_pages),
        )
        root_pages.insert(insert_at, book_slug)
    write_json(stage / "content/docs/meta.json", root_meta)

    for public_path in public_assets:
        relative = public_path.removeprefix(f"/books/{book_slug}/")
        if not (stage / "content-assets/books" / book_slug / relative).is_file():
            raise RuntimeError(f"published picture is missing: {public_path}")
    for mdx_path in book_dir.glob("*.mdx"):
        text = mdx_path.read_text()
        for public_path in re.findall(rf"/books/{re.escape(book_slug)}/[^\s)\"'>]+\.png", text):
            relative = public_path.removeprefix(f"/books/{book_slug}/")
            if not (stage / "content-assets/books" / book_slug / relative).is_file():
                raise RuntimeError(f"MDX image target is missing: {public_path}")
    mdx_text = "\n".join(path.read_text() for path in book_dir.glob("*.mdx"))
    missing_asset_refs = public_assets - {
        path for path in public_assets if path in mdx_text
    }
    if missing_asset_refs:
        raise RuntimeError(f"pictures are absent from MDX: {sorted(missing_asset_refs)}")

    staged_pdf = stage / "books" / f"{book_slug}.pdf"
    staged_pdf.parent.mkdir(parents=True)
    shutil.copy2(pdf_path, staged_pdf)
    source_map = {
        "version": 1,
        "source_pdf": pdf_path.name,
        "source_sha256": source_sha256,
        "page_count": page_count,
        "docling_version": DOCLING_VERSION,
        "model": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "chapters": [
            {key: chapter[key] for key in ("title", "slug", "start", "end")}
            for chapter in chapters
        ],
        "pages": source_pages,
    }
    write_json(stage / "books" / f"{book_slug}.source-map.json", source_map)
    return source_map


def check_same_source(repo: Path, book_slug: str, source_sha256: str) -> None:
    source_map_path = repo / "books" / f"{book_slug}.source-map.json"
    targets = [
        repo / "content/docs" / book_slug,
        repo / "content-assets/books" / book_slug,
        repo / "books" / f"{book_slug}.pdf",
    ]
    root_meta = json.loads((repo / "content/docs/meta.json").read_text())
    listed_in_root = book_slug in root_meta.get("pages", [])
    if source_map_path.is_file():
        existing = json.loads(source_map_path.read_text())
        if existing.get("source_sha256") != source_sha256:
            raise RuntimeError(f"existing book {book_slug} was imported from a different PDF")
    elif listed_in_root or any(target.exists() for target in targets):
        raise RuntimeError(f"existing book {book_slug} has no source SHA-256 gate")


def replace_with_rollback(repo: Path, stage: Path, backup: Path, book_slug: str) -> None:
    targets = [
        Path("content/docs") / book_slug,
        Path("content-assets/books") / book_slug,
        Path("books") / f"{book_slug}.pdf",
        Path("books") / f"{book_slug}.source-map.json",
        Path("content/docs/meta.json"),
    ]
    remove_path(backup)
    installed = []
    backed_up = []
    try:
        for relative in targets:
            target = repo / relative
            staged = stage / relative
            saved = backup / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                saved.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, saved)
                backed_up.append(relative)
            os.replace(staged, target)
            installed.append(relative)
        subprocess.run(["pnpm", "types:check"], cwd=repo, check=True)
    except BaseException:
        for relative in reversed(installed):
            remove_path(repo / relative)
        for relative in reversed(backed_up):
            target = repo / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(backup / relative, target)
        raise
    remove_path(backup)


def run(args: argparse.Namespace) -> None:
    if not SLUG_PATTERN.fullmatch(args.book_slug):
        raise ValueError("--book-slug must be lowercase kebab-case")
    if args.batch_size < 1 or args.pages_per_chunk < 1:
        raise ValueError("--batch-size and --pages-per-chunk must be positive")
    pdf_path = args.pdf.expanduser().resolve()
    if not pdf_path.is_file() or pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"PDF does not exist: {pdf_path}")

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    page_count, outline = pdf_info(pdf_path)
    benchmark_pages = parse_benchmark_pages(args.benchmark_pages, page_count)
    if benchmark_pages:
        benchmark(pdf_path, benchmark_pages, args.batch_size)
        return

    repo = Path(__file__).resolve().parents[4]
    source_sha256 = sha256_file(pdf_path)
    check_same_source(repo, args.book_slug, source_sha256)
    cache_dir = (
        repo / "output/pdf/import-book" / args.book_slug / source_sha256[:12]
    )
    cache_dir.mkdir(parents=True, exist_ok=True)
    chunks = convert_chunks(
        pdf_path,
        source_sha256,
        page_count,
        args.pages_per_chunk,
        args.batch_size,
        cache_dir,
    )
    chapters = build_chapters(
        heading_boundaries(outline, chunks, args.title), page_count
    )
    stage = cache_dir / "staging"
    backup = cache_dir / "backup"
    remove_path(stage)
    source_map = author_staging(
        repo,
        stage,
        pdf_path,
        source_sha256,
        page_count,
        chunks,
        chapters,
        args.book_slug,
        args.title,
        args.description,
    )
    replace_with_rollback(repo, stage, backup, args.book_slug)
    remove_path(cache_dir)
    print(
        json.dumps(
            {
                "status": "imported",
                "book_slug": args.book_slug,
                "source_sha256": source_sha256,
                "pages": len(source_map["pages"]),
                "chapters": len(source_map["chapters"]),
            }
        )
    )


def main() -> int:
    try:
        run(parse_args())
        return 0
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
