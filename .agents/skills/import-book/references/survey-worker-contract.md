# Survey Worker Contract

A survey worker directly inspects page images for its assigned shard and classifies every visible block. The rendered PDF images are the only content and layout evidence.

## Inputs and ownership

The root supplies:

- source SHA-256 and the shard manifest record;
- the immutable `source-pages/manifest.json`, `core_pages`, `included_pages`, and every `pages` mapping entry;
- the current survey revision and a dedicated `work/survey/revision-<n>/<job-id>/attempt-<n>/` path;
- the PDF crop command and this contract.

Read the root-owned 4x physical source image for every manifest `source_page` in the shard's `pages` mapping. Do not render the shard PDF or rescale an image. Inspect every included page. Own only blocks on core pages; use context pages only to resolve page-boundary continuity. Record the visible portion of a cross-page element as a block on each core page and connect its segments with `continues_from` and `continues_to`. When a target segment is on a context page, derive its deterministic page-local ID without adding that context block to the owned result.

Completion criterion: every included-page image has been inspected and the result contains only core-page-owned blocks.

## Image survey

1. Inspect the included physical source pages from the immutable `physical-page-4x` render set.
2. Scan each core page in visual reading order. Define a block as the largest contiguous region with one semantic type and reading position; split it when the type changes, such as between prose, lists, code, figures, and captions.
3. Classify every block as exactly one of `heading`, `prose`, `list`, `quote`, `code`, `table`, `figure`, `formula`, `caption`, `footnote`, `header_footer`, `page_number`, or `decorative`.
4. For code-like blocks, preserve the visible region instead of correcting inferred syntax. Mark the block as `code` and record its crop location, visible language clues, and line count so a transcription worker can inspect the source image again.
5. Record any unresolved region as an issue with its page, region, candidate types, and reason. Do not force an uncertain classification.
6. Crop every owned block directly from its physical 4x source image with `pdf_tool.py crop`. Inspect the crop beside the full page and reject clipped content or included neighboring blocks.

Completion criterion: every visible region made of text, lines, shapes, or images on each core page appears exactly once, and classification uncertainty is zero for local validation.

## `survey.json`

Derive each block ID from its physical page and page-local reading order as `p####-b###`. Start `reading_order` at 1 on every page with no gaps. Identical input must produce identical IDs.

```json
{
  "job_id": "survey-shard-0001",
  "shard_id": "shard-0001",
  "survey_revision": 1,
  "source_sha256": "...",
  "coordinate_space": "physical-page-4x",
  "source_render_manifest_sha256": "sha256:...",
  "core_pages": [1, 12],
  "included_pages": [1, 13],
  "pages": [
    {
      "page": 1,
      "image": "source-pages/page-0001.png",
      "image_sha256": "sha256:...",
      "width": 2075,
      "height": 2665,
      "blocks": [
        {
          "id": "p0001-b001",
          "reading_order": 1,
          "type": "heading",
          "bbox": [120, 180, 1930, 360],
          "evidence_crop": "evidence/p0001-b001.png",
          "evidence_crop_sha256": "sha256:...",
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

- `page` is the physical source PDF page and must match the immutable shard mapping. Shard-local page numbers are not stored in the packet and never define coordinates.
- `coordinate_space` must be the literal `physical-page-4x`. Store `bbox` as `[left, top, right, bottom]` pixel coordinates in that page image. Include the full region so another worker can use the evidence crop without remapping.
- `evidence_crop` is attempt-relative. Its SHA-256 must match `evidence_crop_sha256`, and the crop must have positive dimensions.
- Use `visual_anchor` for a short opening and closing phrase or a figure's unique visual description, not for a prose transcription.
- Set `needs_transcription` to `true` for every `code` block. Set it for another type only when later precision reading is required.
- Store the adjacent segment's `p####-b###` ID in `continues_from` and `continues_to`. A context segment ID is a reference, not an owned block.
- After collecting all survey packets, the root accepts a continuation only when both adjacent segments point to each other. A missing, ambiguous, or one-way link blocks the affected survey jobs until the images are checked again.

Completion criterion: pages and blocks are sorted by physical page and reading order; every ID, order, bounding box, type, and anchor is valid; and every code block is marked for downstream transcription.

## Local validation

1. Write `survey.json` before the checkpoint.
2. Verify that every core page appears exactly once, block IDs are unique, every bounding box lies within its matching source image, every declared evidence crop exists with the recorded hash, and reading orders are contiguous.
3. Inspect every crop beside its full page. Record `failed` or `blocked` with exact issues for any missing or duplicate visible block, unresolved classification, context-owned block, clipped crop, or crop that includes a neighboring block.
4. On success, record counts for core pages, total blocks, and each block type, then set the result status to `locally_validated`.
5. Write `result.json` last in the assigned attempt directory. Leave the shared manifest, other worker directories, and final MDX unchanged.
6. The root validates the checkpoint before marking the survey job `locally_validated`. This state is not permission for downstream work; only a globally validated and locked survey revision is.

Completion criterion: a `locally_validated` `result.json` points to `survey.json` with the same job ID, survey revision, source SHA-256, coordinate space, source-render manifest, and core range, and its counts exactly reproduce the survey contents.

```json
{
  "job_id": "survey-shard-0001",
  "attempt": 1,
  "survey_revision": 1,
  "input_fingerprint": "sha256:...",
  "status": "locally_validated",
  "source_sha256": "...",
  "coordinate_space": "physical-page-4x",
  "source_render_manifest_sha256": "sha256:...",
  "owned_range": { "core_pages": [1, 12] },
  "counts": {
    "pages": 12,
    "blocks": 84,
    "block_types": { "heading": 4, "prose": 80 }
  },
  "elapsed_seconds": 192,
  "artifacts": ["survey.json", "evidence/p0001-b001.png"],
  "error": null,
  "unresolved_items": []
}
```

List `survey.json` and every evidence crop in `artifacts`.
