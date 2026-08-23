# Direct Conversion Fidelity Contract

This importer has one fixed mode: preserve the source language and order while converting Docling Granite MLX output directly to Fumadocs MDX.

## Content

- Keep every Docling heading, paragraph, list, quotation, code block, table, formula, picture, caption, and footnote in Docling reading order.
- Do not summarize, translate, explain, correct, or add book content.
- Use the complete PDF outline title for each page frontmatter title. Use only factual English metadata supplied by the caller or derived from the source page range.
- Use Docling's fenced code, table, formula, and Markdown output without agent transcription or blind review.
- Export each Docling picture crop as a PNG. Do not redraw or generate source figures.

## Source map

Write one internal `books/<book-slug>.source-map.json`. Each mapped item records:

- a stable page-local block ID;
- the Docling item reference, label, and reading depth;
- the physical PDF page and native page bounding box;
- a short text anchor when the item has text;
- the target MDX file; and
- the public asset path and SHA-256 when the item is a picture.

Do not render this map in the website and do not keep revision or warning history.

## Structural gates

Fail the import when:

- Docling does not return `SUCCESS` for every page batch;
- physical PDF pages are missing, duplicated, reordered, or empty of document items;
- an item provenance page or positive-area bounding box falls outside its physical page;
- a picture has no exportable PNG or an MDX image target is missing;
- chapter slugs, metadata entries, source-map block IDs, or published pages are duplicated;
- generated MDX contains unresolved image placeholders, unbalanced code fences, or fails the repository MDX/type check; or
- an existing target has no matching source SHA-256.

These gates prove structural completeness of the Granite result. They do not prove character-exact agreement with the PDF text layer or page pixels. The Granite result remains the transcription authority, and later corrections use the PDF page and bbox in the source map.
