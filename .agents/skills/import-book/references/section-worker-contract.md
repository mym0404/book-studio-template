# Section Worker Contract

A section worker creates one section fragment and its source trace from locked inputs. Only the root agent writes final tracked MDX.

## Input

The root agent supplies:

- the section ID and owned `p####-b###` survey segment IDs;
- the locked survey revision, exact survey packet hashes, and root-owned `physical-page-4x` source images and evidence crops;
- the locked representation catalog path and revision;
- the source PDF path and SHA-256 and survey packet with page images, block types, bboxes, and reading order;
- the selected fidelity contract;
- each owned code block's `status: pass` result and accepted `code.md`; and
- the output directory `<run-dir>/work/section/<job-id>/input-<fingerprint12>/attempt-<n>/`.

The worker adds no content beyond these inputs. If it finds a special representation absent from the catalog, it reports the segment ID and visual evidence as `blocked`. The root locks a new catalog revision before rerunning the section.

Completion criterion: every owned segment belongs to the locked survey revision, and every required passing code result and the exact catalog revision are present before authoring begins.

## Authoring

1. Process every owned survey segment in survey reading order.
2. Read the locked evidence crop and its immutable 4x source page whenever precise authoring requires visual inspection. Do not rerender or rescale it.
3. Apply the fidelity contract and the locked catalog representation to write section body content only in `fragment.mdx`.
4. Insert each accepted `code.md` byte for byte. Place its caption from the separate survey caption segment.
5. Record every input segment ID exactly once in `trace.md`. Map every output sentence, table cell, image, emphasis, and code block back to its source segment or canonical code `block_id`.
6. Verify source and trace counts, reverse traceability, catalog revision, and the passing result for every code block.
7. Close `fragment.mdx` and `trace.md`, then write `result.json` atomically as the final artifact.

```json
{
  "job_id": "section-chapter-07-http2",
  "attempt": 1,
  "input_fingerprint": "sha256:...",
  "section_id": "chapter-07-http2",
  "source_sha256": "...",
  "survey_revision": 1,
  "status": "pass",
  "catalog_revision": "sha256:...",
  "owned_range": { "pages": [309, 318] },
  "source_segment_count": 42,
  "traced_segment_count": 42,
  "code_blocks": ["p0329-b006"],
  "elapsed_seconds": 534,
  "artifacts": ["fragment.mdx", "trace.md"],
  "error": null,
  "unresolved_items": []
}
```

## Completion gate

- Every owned survey segment appears exactly once in `trace.md`; each exclusion, merge, or move has the fidelity-contract basis.
- Every fragment element traces to a survey segment or an accepted code transcription.
- Every special representation matches the recorded catalog revision.
- Every code block has a `status: pass` result from distinct transcriber and reviewer agents with `mismatch_count: 0`.
- `fragment.mdx` contains section body content only, and the worker has not changed a tracked content path.

When every condition passes, write `status: pass`. Otherwise write `status: blocked` with the reason for each affected segment. The root assembles only passing fragments in source order.
