# Root Assembly and Final Comparison Contract

The root agent is the only writer for shared run state, the representation catalog, the section map, assets, metadata, the internal source map, and tracked content files. Workers write only inside assigned attempt directories.

## Locked inputs

- the source PDF path, SHA-256, and page count;
- the immutable `physical-page-4x` source-render manifest and locked survey revision;
- the locked fidelity contract and representation catalog revision;
- locally validated survey packets covering every physical page;
- `section-map.json`, with every survey block assigned exactly once;
- passing code results from distinct transcriber and reviewer agents; and
- passing base section fragments and traces.

Reject stale, incomplete, overlapping, or revision-mismatched results.

## Section map and assets

Write `section-map.json` before section jobs begin. Each entry contains the section ID, source order, target MDX path, ASCII chapter slug, printed title block, optional description block, ordered owned segment IDs, figure destinations, and explicit exclusions with fidelity-contract reasons. Section IDs, target paths, asset paths, and segment ownership are unique.

Materialize each published figure from its locked survey evidence crop, not from an extracted embedded object or generated reconstruction.

1. Verify its physical page, source-image SHA-256, `physical-page-4x` bbox, crop SHA-256, and survey revision.
2. Copy the immutable crop without changing pixels to `content-assets/books/<book-slug>/<chapter-slug>/<segment-id>.png`.
3. Keep captions as separate traced text. A figure continued across pages uses one image per page-local segment in source order.
4. Verify positive dimensions and matching crop hashes, compare the result with the full 4x page, and checkpoint the destination SHA-256.

## Base assembly and source map

1. Copy passing base fragments in source order without rewriting accepted code.
2. Add only source-traceable frontmatter, required MDX imports, locked figure URLs, metadata, page ordering, and table-of-contents links.
3. Require every book and chapter slug to match `^[a-z0-9]+(?:-[a-z0-9]+)*$` and every imported metadata or frontmatter `title` to match `^[A-Za-z0-9 -]+$`.
4. Write tracked files atomically where replacement failure could corrupt an accepted artifact.
5. After each section, atomically update `run.json.assembly.completed_section_ids`, `next_section_id`, and its measured elapsed time.
6. Generate `books/<book-slug>.source-map.json` from the locked survey and accepted traces. Each entry records its stable block ID, physical page, reading order, `physical-page-4x` bbox, source-image and evidence-crop SHA-256 values, block type, target MDX file or asset path, and output anchor. Record no Docling, OCR, MLX, or extracted-text reference.

Base completion gate: every source block is accounted for exactly once, every output element traces back to a source block, every figure hash matches, and all code results pass with distinct agents and zero mismatches.

## Component refinement assembly

After base assembly, queue one component-refinement job for every generated MDX file.

1. Give each worker a copy of exactly one MDX file plus its source-map entries, PDF pages, evidence crops, and locked catalog.
2. Accept only a passing `component-review.json` and `component-fragment.mdx` from the same input fingerprint and catalog revision.
3. Compare the candidate with the base trace. Reject missing, added, rewritten, or reordered source text, code, URLs, table cells, captions, formulas, footnotes, and source-page markers.
4. Verify every applied component against its catalog ID and PDF evidence, then atomically replace only the matching tracked MDX.
5. Update the source map's output anchors when presentation wrapping changes; never change its source IDs, pages, bboxes, evidence hashes, or reading order.

Completion gate: every generated MDX file has one passing component review, every component is PDF-supported, and accepted source content is unchanged.

## Static final comparison

Compare the complete refined book with the original PDF images, source map, and traces from beginning to end.

- Every physical page and surveyed block is accounted for exactly once.
- Every output sentence, code line, table cell, image, caption, formula, footnote, emphasis, card, and callout traces to a source block.
- Every special representation matches the locked catalog revision.
- Source-preservation mode has zero missing, added, or reordered normalized prose and heading tokens.
- Every internal page marker uses `{/* source-page: N */}`; HTML comments are rejected.
- Asset counts, metadata, page-tree ordering, slugs, titles, and file existence match the section map and repository contracts.
- Repository lint, tests, MDX/type checking, and production build pass.

If comparison fails, reopen only the exact code, base section, or component-refinement job. A correction to a locked survey creates a new revision and requeues only downstream jobs whose packet, catalog, section-map, or source-map input changed.

## Rendered spot-check

1. Start `pnpm dev` and keep it running for the complete round.
2. Assign multiple workers disjoint routes and matching PDF page ranges.
3. Cover representative beginning, middle, and ending routes plus every present complex class: attachments, bordered cards, figures, code, tables, formulas, screenshots, images, captions, multi-column layouts, and page-spanning structures.
4. Each worker opens the actual route and checks page identity, nonblank content, DOM structure, relevant screenshots, image loading, clipping, overflow, table and code readability, component grouping, framework overlays, hydration, and relevant console errors.
5. Each worker compares the rendered result qualitatively with the matching PDF pages and bboxes and records concrete mismatches.
6. A fix returns through the owning component-refinement job and root assembly. Reload and repeat the same route after every fix.

A build without live rendered checks does not pass this round.

Completion gate: static comparison passes, required route and complex-class coverage is recorded, no unresolved major PDF/render mismatch remains, and all repository checks pass after the final edit.
