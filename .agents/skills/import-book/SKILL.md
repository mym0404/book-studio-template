---
name: import-book
description: "Import PDF books through direct parallel page inspection, independent code review, and rendered comparison."
---

# Import Book

Use `pdf_tool.py` only to count, split, render, and crop PDF pages. Subagents directly inspect those page images, author the base MDX, independently transcribe and review code, apply cataloged Fumadocs components in a later round, and compare the live site with the PDF. Do not use Docling, OCR, MLX, or another extraction model for book content. The rendered PDF images are the source of truth for text, code, tables, figures, and reading order.

## 1. Lock the input and fidelity contract

1. Read the repository `AGENTS.md`, `.agents/knowledge/markdown-syntax.md`, and `.agents/knowledge/book-mdx-structure.md` in full.
2. Warn that generated MDX and images are tracked files that can expose source material if the repository is public. The copied PDF remains ignored under `books/`.
3. Confirm the absolute PDF path, compute its SHA-256, count its pages with `.agents/skills/import-book/scripts/pdf_tool.py page-count`, and choose book and chapter slugs matching `^[a-z0-9]+(?:-[a-z0-9]+)*$`.
4. Choose an English book title and short English description. Every imported-book metadata, frontmatter, JSX, and code-fence `title` value must match `^[A-Za-z0-9 -]+$`; preserve non-ASCII printed headings and labels in the body instead of using them as route or `title` values.
5. Reuse an existing target only when it belongs to the same source PDF. Ask before overwriting content from a different source.
6. Read [fidelity-contract.md](references/fidelity-contract.md) and lock one body mode and one MDX mode for the run.

Completion gate: the PDF path, SHA-256, page count, ASCII book and chapter slugs, English title and description, fidelity modes, translation language when applicable, target paths, and target conflict state are known.

## 2. Create the source render and restartable work queue

1. Read [orchestration-contract.md](references/orchestration-contract.md).
2. Create page shards with 12 core pages and one context page on each available side:

   ```bash
   mise exec -- uv run .agents/skills/import-book/scripts/pdf_tool.py shard /absolute/path/to/book.pdf --output-dir /absolute/path/to/run/shards --pages-per-shard 12 --context-pages 1
   ```

3. Render every physical source page once at 4x into `<run-dir>/source-pages/`:

   ```bash
   mise exec -- uv run .agents/skills/import-book/scripts/pdf_tool.py render /absolute/path/to/book.pdf --pages 1-<page-count> --scale 4 --output-dir <run-dir>/source-pages
   ```

   Record each image's dimensions and SHA-256 in `<run-dir>/source-pages/manifest.json`. This immutable render set is the only coordinate space for survey, code, section, and figure work.
4. The root agent creates survey revision 1, the queues, checkpoint directories, and a worker pool sized to the available subagent slots.

Completion gate: every physical page belongs to exactly one shard core range, every `physical-page-4x` source image is present and hashed, and pending jobs can be resumed from disk.

## 3. Validate a canary, then survey shards in parallel

1. Read [survey-worker-contract.md](references/survey-worker-contract.md).
2. Run the deduplicated first, middle, and last shards as the canary. Add a shard with a known code, table, or figure page when those forms exist but are absent from the initial canary.
3. Workers inspect the root-owned 4x physical-page images, classify every visible block, crop evidence for every block, record stable page-local IDs, and link blocks that continue across pages.
4. The root independently inspects the canary evidence and releases the remaining survey jobs only after the canary is locally validated.
5. Assign one shard job at a time to each survey worker. Each worker writes only inside its assigned survey revision and attempt directory.
6. After every shard is locally validated, the root validates whole-book page ownership, IDs, crop evidence, and reciprocal continuation links, then locks the survey revision. Report progress after each state change and at least once every 60 seconds while work is active.

Completion gate: every physical page and visible content block is owned exactly once by a locked survey revision. No downstream job exists from an unlocked revision.

## 4. Lock global representation, source map, and section rules

1. Read [representation-catalog-contract.md](references/representation-catalog-contract.md).
2. Build the representation catalog only from the locked survey revision, then verify each candidate's first, last, variant, and boundary examples against the root-owned 4x source images and evidence crops.
3. Build the section map and assign every surveyed block to exactly one section or to an explicit exclusion with a fidelity-contract reason. Give each chapter an ASCII slug, each figure block a stable PNG destination under `content-assets/books/<book-slug>/`, and each block a final source-map target.
4. Create code jobs from code segments and section jobs from the locked section map. Record the locked survey revision and exact packet hashes in each job input.

Completion gate: the catalog revision and section map cover every surveyed block without overlap or gaps.

## 5. Process code and base sections in parallel

1. Read [code-worker-contract.md](references/code-worker-contract.md). For each logical code block, use one agent to transcribe the locked 4x evidence and a different agent to review it independently. Retry the same job until it passes or is explicitly blocked.
2. Read [section-worker-contract.md](references/section-worker-contract.md). Run its base-authoring mode only after the section's code jobs pass. Base workers reproduce the PDF content and ordinary Markdown structure without the later Fumadocs component refinement.
3. Workers write only to dedicated work directories. They never edit tracked content files or shared state.

Completion gate: every code job passes independent review, and every section has a passing fragment and trace against the same catalog revision.

## 6. Assemble the base book at the root

1. Read [root-assembly-contract.md](references/root-assembly-contract.md).
2. The root agent alone writes shared state, the representation catalog, the section map, assets, metadata, final tracked MDX, and `books/<book-slug>.source-map.json`.
3. Assemble passing fragments in source order and compare the complete result with the original PDF images and traces.
4. Write the source map from locked survey evidence. Every entry records its stable block ID, physical page, `physical-page-4x` bbox, evidence hash, reading order, and final MDX or asset target.
5. Reopen only the failing code block or section. A correction to a locked survey creates a new survey revision; preserve earlier revisions and rerun only downstream jobs whose exact packet, catalog, or section-map inputs changed.

Completion gate: every source block is accounted for exactly once, every base output element traces to a source block, and every code review passes.

## 7. Run the section component round

1. Use the component-refinement mode in [section-worker-contract.md](references/section-worker-contract.md).
2. Give each worker one non-overlapping MDX candidate, its PDF page range, matching source-map entries, and the locked representation catalog. The worker directly compares the complete MDX with the full PDF pages and evidence crops.
3. Workers apply only PDF-supported `Card`, `Cards`, `Callout`, `Tabs`, table, math, code-title, image, and caption representations. A single untitled bordered information box uses a titleless `Card`; never invent a title.
4. Workers write only candidate fragments and review results. The root validates that text, code, URLs, captions, table cells, formulas, and source order did not change, then applies passing candidates to tracked MDX.

Completion gate: every generated MDX file has one passing component review, every applied component has direct PDF evidence and a catalog rule, and the accepted source content is unchanged.

## 8. Compare the rendered book

1. Use the final comparison and rendered spot-check rounds in [root-assembly-contract.md](references/root-assembly-contract.md).
2. Start `pnpm dev`, then assign multiple workers disjoint routes and matching PDF page ranges. Prioritize attachments, bordered cards, figures, code, tables, formulas, screenshots, images, captions, multi-column layouts, and page-spanning structures.
3. Each worker checks the actual DOM, relevant screenshots, image loading, clipping, overflow, framework overlays, hydration, and console errors, then compares the rendered result qualitatively with the matching PDF pages and bboxes.
4. Fix only concrete mismatches in the owning MDX candidate, apply it through the root, and reload the same route.

Completion gate: representative beginning, middle, and ending routes and every complex representation class have no unresolved major PDF/render mismatch, missing asset, clipping, framework overlay, hydration failure, or relevant console error.

## 9. Verify, report, and clean up

1. Run the verification commands required by the repository. Confirm every imported book and chapter slug matches `^[a-z0-9]+(?:-[a-z0-9]+)*$`, every imported `title` matches `^[A-Za-z0-9 -]+$`, and every internal page marker uses `{/* source-page: N */}` rather than an HTML comment.
2. Preserve the validated shard manifest, source-render manifest, locked survey revision, checkpoints, and published files. Delete disposable attempt files only after the complete run passes; preserve them when the run is stopped or partial.
3. Report the fidelity contract, locked survey revision, completed and total survey pages, section-owned pages, fully excluded pages, shards, code blocks, base sections, component-reviewed sections, rendered routes, active workers, elapsed time, measured ETA range, same-input retries, blockers, and verification results.

Completion gate: required checks pass and the final report distinguishes completed work, resumable state, and any remaining blocker.
