# Root Assembly Contract

The root agent is the only writer for shared run state, the representation catalog, the section map, assets, metadata, and tracked content files. Workers write only inside their assigned attempt directories.

## Inputs

- the source PDF path, SHA-256, and page count;
- the immutable `physical-page-4x` source-render manifest and locked survey revision;
- the locked fidelity contract and catalog revision;
- locally validated survey packets listed by the locked revision and covering every physical page;
- `section-map.json`, with every survey block assigned exactly once;
- passing code results from distinct transcriber and reviewer agents; and
- passing section fragments and traces against the locked catalog revision.

## Assembly

The root writes `section-map.json` before section jobs begin. Each entry contains `section_id`, source order, target tracked MDX path, printed title block, optional description block, ordered owned segment IDs, figure asset destinations, and any explicit exclusions with fidelity-contract reasons. Each figure asset entry records its segment ID, physical source page, survey image dimensions and bbox, target PNG path `content-assets/books/<book-slug>/<chapter-slug>/<segment-id>.png`, and matching public `/books/<book-slug>/<chapter-slug>/<segment-id>.png` URL. Use `index` as the chapter slug for landing-page figures. Section IDs, target paths, asset paths, and segment ownership are unique.

## Figure assets

Materialize each published figure from its locked survey evidence crop, not from an extracted embedded object or a generated reconstruction.

1. Verify that its physical source page, image SHA-256, `physical-page-4x` bbox, crop SHA-256, and survey revision match the locked packet. The survey bbox must include the complete visible figure border.
2. Copy the locked evidence crop to its asset destination without changing its pixels.
3. Keep captions as separate traced text. For a figure continued across pages, create one PNG per page-local figure segment and place them in source order.
4. Verify nonzero output dimensions and matching source and destination crop hashes, then compare the output with the immutable full 4x page.
5. Record the PNG SHA-256 in the assembly checkpoint before marking its section complete.

1. Reject stale, incomplete, overlapping, or revision-mismatched results.
2. Copy passing section fragments in source order without rewriting accepted code transcriptions.
3. Add only source-traceable frontmatter, required MDX imports, locked figure URLs, book metadata, page ordering, and table-of-contents links.
4. Write tracked files atomically where replacement failure could corrupt a completed artifact.
5. After each assembled section, atomically update `run.json.assembly.completed_section_ids`, `next_section_id`, and that section's measured value in `section_elapsed_seconds`. Follow `section-map.json` order so interruption never loses the last passing boundary. A completed entry means its tracked target contents and required assets are present and match the accepted fragment hashes.

## Final comparison

Compare the completed tracked output with the original PDF images and traces from beginning to end.

- Every physical page and surveyed source block is accounted for exactly once.
- Every output sentence, code line, table cell, image, caption, formula, footnote, emphasis, and callout traces to a source block.
- Every accepted code block has a passing result with distinct transcriber and reviewer identities and zero mismatches.
- Every special representation matches the locked catalog revision.
- Source-preservation mode has zero missing, added, or reordered normalized prose and heading tokens.
- Asset counts, placement reasons, metadata, and page-tree ordering match the section map and repository contracts.

If a comparison fails in code or section output, reopen only that exact job. If the locked survey is wrong, create a new survey revision, preserve every earlier revision, and requeue only downstream jobs whose exact packet, catalog, or section-map input changes. Reassemble and repeat the affected gates.

Completion gate: coverage, reverse traceability, code review, catalog consistency, and repository checks all pass.
