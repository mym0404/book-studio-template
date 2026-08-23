# Code Worker Contract

Treat one logical code block as one checkpoint. This document is the single source of truth for code transcription and review.

## Input and identity

The root agent supplies:

- the source PDF path and SHA-256;
- the survey segments' physical pages, bboxes, reading order, and continuation fields;
- 4x page images and 4x crops containing the complete code area; and
- the attempt directory `<run-dir>/work/code/<job-id>/attempt-<n>/`.

The root renders each physical source page at 4x to `images/page-####.png`, maps the survey bbox with the source-image width and height ratios, and rounds outward to integer pixel bounds. It then runs `scripts/pdf_tool.py crop` to create `images/<segment-id>-4x.png` and keeps the full page beside it for boundary review. It does not enhance or reconstruct the crop.

Each survey segment keeps its page-local `p####-b###` ID. A single-segment code block uses that segment ID as its canonical `block_id`. For a continued block, the root follows the maximal ordered chain of reciprocal `continues_to` and `continues_from` links, uses its first segment ID as the canonical `block_id`, and passes every ordered `segment_id`. An ambiguous or broken chain is `blocked` until survey is corrected.

One worker owns one `block_id` at a time. Context pages establish boundaries but add no owned segment.

Completion criterion: the canonical `block_id`, ordered segment IDs, source pages, and bboxes identify exactly one complete visual code block.

## Transcription

1. The transcriber reads the 4x code images directly. It consults the 4x full page only when a crop boundary is unclear.
2. It writes only the copyable fenced code, with identifiers, case, spaces, tabs, indentation, blank lines, punctuation, operators, URLs, and comments exactly as shown, in `code.md`. Printed line numbers, captions, page furniture, and trace metadata do not enter this file.
3. It assigns a fence language only when the image provides sufficient evidence; otherwise it uses an untyped fence.
4. The 4x PDF image is the transcription authority for every character.
5. It writes `trace.json` with the source page and bbox for every visible code line. It then writes `transcription.json` atomically after `code.md` and `trace.json`, with `status: ready_for_review`, the job and attempt IDs, input fingerprint, source SHA-256, canonical block and segment IDs, transcriber identity, counts, elapsed seconds, artifact paths, and empty error and unresolved-item fields. The root validates this checkpoint before assigning the reviewer.

Completion criterion: `code.md` contains only the exact publishable fence, `trace.json` maps every visible code line to a source page and bbox, and a valid `transcription.json` checkpoint makes the job resumable before review.

## Blind review

1. A reviewer different from the transcriber creates `reviewer-code.md` from the same 4x images without reading `code.md`.
2. The reviewer then compares both code files line by line and character by character. `review.md` records `match` for each line or a mismatch.
3. Every mismatch records the `block_id`, segment ID, physical page, code line, column, image value, transcriber value, and reviewer value.
4. The reviewer writes the attempt's `result.json` atomically after every other review artifact. A mismatch produces `status: fail` and the exact mismatch list; zero mismatches produces `status: pass`.
5. A failed block returns as the same `block_id` in the next attempt. The reviewer must differ from that attempt's transcriber, and prior attempts remain unchanged.

```json
{
  "job_id": "code-p0309-b004",
  "attempt": 2,
  "input_fingerprint": "sha256:...",
  "source_sha256": "...",
  "block_id": "p0309-b004",
  "segment_ids": ["p0309-b004", "p0310-b001"],
  "owned_range": { "pages": [309, 310] },
  "status": "pass",
  "transcriber": "agent-id",
  "reviewer": "different-agent-id",
  "line_count": 24,
  "mismatch_count": 0,
  "elapsed_seconds": 148,
  "artifacts": ["code.md", "trace.json", "reviewer-code.md", "review.md"],
  "error": null,
  "unresolved_items": []
}
```

Completion criterion: the transcriber and reviewer differ, every code line is `match`, and the attempt has a final `result.json` with `status: pass` and `mismatch_count: 0`. A section worker may merge only that `code.md`.
