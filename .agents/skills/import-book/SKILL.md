---
name: import-book
description: "Import a PDF directly into Fumadocs MDX with Docling and Granite Docling MLX."
---

# Import Book

Convert every PDF page with Docling's Granite Docling MLX pipeline, then publish source-preserving Markdown, figures, metadata, and one internal source map. The conversion command is the workflow; do not create survey, transcription, review, catalog, or section-agent queues.

## 1. Lock the input

1. Read the repository `AGENTS.md`, `.agents/knowledge/markdown-syntax.md`, `.agents/knowledge/book-mdx-structure.md`, and [fidelity-contract.md](references/fidelity-contract.md) in full.
2. Warn that generated MDX and images are tracked files that can expose source material if the repository is public. The copied PDF remains ignored under `books/`.
3. Confirm the absolute PDF path, stable lowercase kebab-case book slug, English book title, and short English description.
4. The importer hashes the PDF and refuses to replace an existing book unless its source map records the same source SHA-256.

Completion gate: source path, book slug, title, description, target paths, and source conflict state are known.

## 2. Benchmark representative pages

Choose 20 unique pages spanning the beginning, middle, end, chapter boundaries, prose, code, tables, and figures. Run the same cached Granite MLX pipeline with batch sizes 1 and 2:

```bash
BENCHMARK_PAGES="1,4,19,35,41,68,109,121,134,142,169,181,223,264,300,338,350,409,417,426"
for batch_size in 1 2; do
  mise exec -- uv run .agents/skills/import-book/scripts/import_book.py \
    /absolute/path/to/book.pdf \
    --book-slug book-slug \
    --title "Book Title" \
    --description "Short English description" \
    --batch-size "$batch_size" \
    --benchmark-pages "$BENCHMARK_PAGES"
done
```

Use the faster successful batch size. Do not extrapolate a hard completion deadline from the benchmark; report measured seconds per page.

Completion gate: both settings were measured against the same page set, and the selected setting returned a complete Docling page for every benchmark page.

## 3. Import and publish

Run the importer without `--benchmark-pages`:

```bash
mise exec -- uv run .agents/skills/import-book/scripts/import_book.py \
  /absolute/path/to/book.pdf \
  --book-slug book-slug \
  --title "Book Title" \
  --description "Short English description" \
  --batch-size 1
```

The command:

- processes the PDF in restartable page batches with Docling 2.121.0 and `ibm-granite/granite-docling-258M-mlx`;
- uses the PDF outline for flat chapter boundaries, falling back to Docling level-one headings;
- writes original-language MDX without generated summaries or explanations;
- exports Docling picture crops as PNG files under `content-assets/books/<book-slug>/`;
- writes `books/<book-slug>.pdf` and `books/<book-slug>.source-map.json`;
- checks page coverage, provenance bounds, image references, metadata, and MDX compilation;
- replaces the same-source target through staging and restores the previous target if verification fails; and
- deletes the successful run cache instead of preserving run history.

Completion gate: the command prints `status: imported`, every physical page appears in the source map, and its repository type check passes.

## 4. Verify

Run the repository checks required by `AGENTS.md`. Confirm that:

- `content/docs/<book-slug>/meta.json` starts with `index` and lists every generated chapter exactly once;
- every listed MDX file exists and has title and description frontmatter;
- every `/books/<book-slug>/...png` reference resolves below `content-assets/books/<book-slug>/`;
- the root `content/docs/meta.json` contains the book slug exactly once; and
- the final source map records the source SHA-256, every source page, Docling block references, page bounding boxes, and MDX targets.

The Granite result is the published transcription. Structural checks do not prove character-exact OCR accuracy; use the source-map page and bbox to correct reported blocks later.
