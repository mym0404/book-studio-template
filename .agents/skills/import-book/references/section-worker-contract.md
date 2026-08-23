# Section Worker Contract

A section worker runs in exactly one mode: base authoring or component refinement. In both modes, the worker directly inspects the immutable rendered PDF pages and evidence crops. Only the root agent writes final tracked MDX.

## Common input and ownership

The root supplies:

- the source PDF path and SHA-256;
- the section ID, physical page range, and owned `p####-b###` survey segment IDs;
- the locked survey revision, exact survey packet hashes, root-owned `physical-page-4x` source images, and evidence crops;
- the selected fidelity contract;
- the locked representation catalog path and revision;
- the target MDX path and ASCII slug matching `^[a-z0-9]+(?:-[a-z0-9]+)*$`; and
- a dedicated `<run-dir>/work/<phase>/<job-id>/input-<fingerprint12>/attempt-<n>/` directory.

A worker owns one section and writes only inside that attempt directory. It never edits tracked content, shared run state, the catalog, or another worker's files.

## Base authoring mode

The root also supplies each owned code block's `status: pass` result and accepted `code.md`.

1. Process every owned survey segment in source reading order.
2. Read each evidence crop and its immutable full 4x page. Do not use extracted PDF text, OCR, Docling, MLX, or another model output as content evidence.
3. Write complete section body content to `fragment.mdx` with ordinary headings, paragraphs, lists, quotations, tables, math, images, captions, and accepted code. Do not add the later `Card`, `Cards`, `Callout`, or `Tabs` refinement in this mode.
4. Insert each accepted `code.md` byte for byte and place its separately traced caption after the fence.
5. Insert physical page markers only as `{/* source-page: N */}`, outside code fences, tables, and components.
6. Record every input segment ID exactly once in `trace.md`. Map every output sentence, table cell, image, caption, formula, emphasis, and code block to its source segment or canonical code `block_id`.
7. Write `result.json` last with the job ID, attempt, input fingerprint, section ID, source SHA-256, survey and catalog revisions, page range, segment counts, code block IDs, artifact paths, elapsed seconds, status, errors, and unresolved items.

Base completion gate:

- every owned segment appears exactly once in `trace.md`;
- every fragment element traces to a segment or independently reviewed code block;
- every code block has distinct transcriber and reviewer identities and `mismatch_count: 0`;
- imported `title` values match `^[A-Za-z0-9 -]+$`; and
- `fragment.mdx` contains section body content only and no tracked file changed.

## Component refinement mode

Run this mode only after the root has assembled the complete base MDX and source map. The root supplies a copy of one complete MDX file, its matching source-map entries, and all PDF pages and evidence crops in its range.

1. Compare the complete MDX candidate with the full PDF pages and source-map bboxes.
2. Apply only cataloged, repository-supported representations. Prioritize bordered boxes, attachments, figures, code, tables, formulas, screenshots, images, captions, multi-column layouts, and page-spanning structures.
3. Use one titleless `Card` for one bordered information box without a printed title. Use `Cards` only for a visible group of peer cards. Apply `Callout`, `Tabs`, table, math, code-title, image, and caption syntax only with direct PDF evidence.
4. Preserve every accepted string, code character, URL, caption, list item, table cell, formula, source marker, and block order. Do not summarize, translate, correct, or re-transcribe content.
5. Keep every imported component and code-fence `title` within `^[A-Za-z0-9 -]+$`. If a printed label is non-ASCII, omit an optional title and keep the label in the body; do not invent an ASCII substitute.
6. Write the edited candidate to `component-fragment.mdx` and write `component-review.json` last. Record the inspected pages, source segment IDs, applied catalog IDs, content-preservation result, unresolved mismatches, elapsed seconds, and terminal status.

Component completion gate:

- every component has a locked catalog rule and direct PDF evidence;
- the candidate covers the complete assigned page range;
- source text, code, URLs, captions, cells, formulas, markers, and order are unchanged;
- JSX and asset references are valid; and
- only `component-fragment.mdx` and `component-review.json` were written.

When every gate for the assigned mode passes, write `status: pass`. Otherwise write `status: blocked` with the exact segment and reason. The root accepts only passing artifacts.
