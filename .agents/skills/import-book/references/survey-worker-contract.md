# Survey Worker Contract

A survey worker directly inspects page images for its assigned shard and classifies every visible block. The rendered PDF images are the only content and layout evidence.

## Inputs and ownership

The root supplies:

- source SHA-256 and the shard manifest record;
- shard PDF, `core_pages`, `included_pages`, and every `pages` mapping entry;
- a dedicated `work/survey/<job-id>/attempt-<n>/` path;
- the PDF render command and this contract.

Render every shard-local page listed in `pages.local_page`, then label its image with the paired `source_page`. Never pass source page numbers to `pdf_tool.py render` when rendering a shard PDF. Inspect every included page. Own only blocks on core pages; use context pages only to resolve page-boundary continuity. Record the visible portion of a cross-page element as a block on each core page and connect its segments with `continues_from` and `continues_to`. When a target segment is on a context page, derive its deterministic page-local ID without adding that context block to the owned result.

Completion criterion: every included-page image has been inspected and the result contains only core-page-owned blocks.

## Image survey

1. Render included pages to PNG at 2x or higher. Rerender small text, code, tables, formulas, and ambiguous regions at 4x.
2. Scan each core page in visual reading order. Define a block as the largest contiguous region with one semantic type and reading position; split it when the type changes, such as between prose, lists, code, figures, and captions.
3. Classify every block as exactly one of `heading`, `prose`, `list`, `quote`, `code`, `table`, `figure`, `formula`, `caption`, `footnote`, `header_footer`, `page_number`, or `decorative`.
4. For code-like blocks, preserve the visible region instead of correcting inferred syntax. Mark the block as `code` and record its crop location, visible language clues, and line count so a transcription worker can inspect the source image again.
5. Record any unresolved region as an issue with its page, region, candidate types, and reason. Do not force an uncertain classification.

Completion criterion: every visible region made of text, lines, shapes, or images on each core page appears exactly once, and classification uncertainty is zero for PASS.

## `survey.json`

Derive each block ID from its physical page and page-local reading order as `p####-b###`. Start `reading_order` at 1 on every page with no gaps. Identical input must produce identical IDs.

```json
{
  "job_id": "survey-shard-0001",
  "shard_id": "shard-0001",
  "source_sha256": "...",
  "core_pages": [1, 12],
  "included_pages": [1, 13],
  "pages": [
    {
      "local_page": 1,
      "page": 1,
      "image": "renders/page-0001.png",
      "width": 2075,
      "height": 2665,
      "blocks": [
        {
          "id": "p0001-b001",
          "reading_order": 1,
          "type": "heading",
          "bbox": [120, 180, 1930, 360],
          "visual_anchor": "visible opening and closing text or a concise visual description",
          "line_count": 1,
          "continues_from": null,
          "continues_to": null,
          "needs_transcription": false
        }
      ]
    }
  ],
  "issues": []
}
```

- `local_page` is the page number inside the shard PDF, while `page` is the physical source PDF page. Their pair must match the immutable shard manifest entry.
- Store `bbox` as `[left, top, right, bottom]` pixel coordinates in the declared image. Include the full region so another worker can locate and crop it.
- Use `visual_anchor` for a short opening and closing phrase or a figure's unique visual description, not for a prose transcription.
- Set `needs_transcription` to `true` for every `code` block. Set it for another type only when later precision reading is required.
- Store the adjacent segment's `p####-b###` ID in `continues_from` and `continues_to`. A context segment ID is a reference, not an owned block.
- After collecting all survey packets, the root accepts a continuation only when both adjacent segments point to each other. A missing, ambiguous, or one-way link blocks the affected survey jobs until the images are checked again.

Completion criterion: pages and blocks are sorted by physical page and reading order; every ID, order, bounding box, type, and anchor is valid; and every code block is marked for downstream transcription.

## Finalization and PASS

1. Write `survey.json` before the checkpoint.
2. Verify that every core page appears exactly once, block IDs are unique, every bounding box lies within its image, and reading orders are contiguous.
3. Record `fail` or `blocked` with exact issues for any missing or duplicate visible block, unresolved classification, context-owned block, or clipped bounding box.
4. On success, record counts for core pages, total blocks, and each block type, then set the result status to `pass`.
5. Write `result.json` last in the assigned attempt directory. Leave the shared manifest, other worker directories, and final MDX unchanged.
6. After all adjacent packets exist, the root verifies reciprocal continuation links before accepting their PASS checkpoints into the downstream queue.

Completion criterion: a PASS `result.json` points to `survey.json` with the same job ID, source SHA-256, and core range, and its counts exactly reproduce the survey contents.

```json
{
  "job_id": "survey-shard-0001",
  "attempt": 1,
  "input_fingerprint": "sha256:...",
  "status": "pass",
  "source_sha256": "...",
  "owned_range": { "core_pages": [1, 12] },
  "counts": { "pages": 12, "blocks": 84 },
  "elapsed_seconds": 192,
  "artifacts": ["survey.json"],
  "error": null,
  "unresolved_items": []
}
```
