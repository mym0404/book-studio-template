# Parallel Orchestration Contract

The root agent is the single source of truth for run state and the job queue. Workers own only their assigned job directories and do not mutate shared state.

## Run directory and IDs

Use this layout for one run:

```text
run.json
shards/manifest.json
work/<phase>/<job-id>/attempt-<n>/
```

Use `output/pdf/import-book/<book-slug>/<source-sha12>-<UTC-start>/` as the default run directory, with UTC start formatted as `YYYYMMDDTHHMMSSZ`. If that exact timestamped path exists, append `-1`, `-2`, and so on until unused. On resume without an explicit run directory, scan that book-slug directory for `run.json` files with the same source SHA-256 and select the unfinished run with the latest `updated_at`; break a tie by lexicographically greatest path. Reuse it only when its fidelity contract and target paths match the requested import. Otherwise create a new run.

1. Split the physical PDF with this command:

   ```bash
   mise exec -- uv run .agents/skills/import-book/scripts/pdf_tool.py shard /absolute/path/to/book.pdf --pages-per-shard 12 --context-pages 1 --output-dir <run-dir>/shards
   ```

2. Treat `shards/manifest.json` as immutable after creation. Each shard owns at most 12 `core_pages`; adjacent `included_pages` are read-only context. Use its `pages` entries as the only shard-local to source-page mapping. The first and last shards include only context pages that exist.
3. Use the manifest's `shard-0001` format unchanged. Derive job IDs as `<phase>-<shard-id>` or, for block jobs, `<phase>-<block-id>`. The same input must produce the same ID.
4. Workers write only under the assigned `work/<phase>/<job-id>/attempt-<n>/`. Attempts start at 1. A code transcriber's artifacts become immutable after `transcription.json`; the reviewer may then add review artifacts. The entire attempt becomes immutable after terminal `result.json`. Only the root writes `run.json` and final deliverables.

Completion criterion: the union of core ranges equals every physical PDF page, core ranges do not overlap, and every job ID and output path is unique.

## Worker pool and queue

- The root uses `available agent slots - 1` as the worker pool and reserves itself for orchestration and integration. Whenever a slot opens, assign the first runnable `pending` job immediately.
- Assign one job per worker at a time. A worker must not spawn another agent.
- The root enforces phase dependencies. Only blocks from PASS surveys enter transcription, only validated transcription checkpoints enter review, and only sections with all required PASS inputs enter assembly.
- Sort the queue by phase, physical page, then block ID. Run independent jobs in the same phase across the entire pool.
- Every assignment includes input paths, owned range, allowed output directory, prohibited mutations, result schema, and PASS criteria.

Completion criterion: the worker count never exceeds the pool size, every active worker owns exactly one job, and no worker has spawned a child agent.

## `run.json` and checkpoints

Record at least these fields in `run.json`:

```json
{
  "version": 1,
  "run_id": "<source-sha12>-<UTC-start>",
  "status": "active",
  "book_slug": "book-slug",
  "source_sha256": "...",
  "shard_manifest_sha256": "...",
  "page_count": 426,
  "fidelity_contract": {
    "body": "...",
    "mdx": "...",
    "target_language": "English"
  },
  "target_paths": {
    "content": "content/docs/book-slug",
    "assets": "content-assets/books/book-slug"
  },
  "catalog_revision": null,
  "totals": {
    "survey_pages": 426,
    "shards": 36,
    "section_pages": null,
    "excluded_pages": null,
    "code_blocks": null,
    "sections": null
  },
  "started_at": "UTC timestamp",
  "updated_at": "UTC timestamp",
  "stop_requested_at": null,
  "assembly": {
    "section_order": [],
    "completed_section_ids": [],
    "next_section_id": null,
    "section_elapsed_seconds": {}
  },
  "jobs": {
    "survey-shard-0001": {
      "phase": "survey",
      "target_id": "shard-0001",
      "status": "pending",
      "stage": null,
      "attempt": 0,
      "input_fingerprint": "sha256:...",
      "worker": null,
      "started_at": null,
      "finished_at": null,
      "elapsed_seconds": null,
      "result_path": null,
      "error": null
    }
  }
}
```

- Every attempt starts with `pending -> running`. A running survey or section may become `pass`, `fail`, `blocked`, or `pending` after interruption. A running code attempt may also become `ready_for_review`; that state requires a validated `transcription.json`, has no active worker, and transitions back to `running` when review starts. A retry moves the logical job from `fail` to `pending`. A blocked job moves to `pending` only after the root records that its blocker changed. Each retry creates the next immutable attempt directory and increments `attempt` on assignment.
- Keep `catalog_revision` as `null` until the catalog is locked, then store it as `sha256:...`.
- Compute `input_fingerprint` by sorting and hashing the SHA-256 values of inputs that the job actually reads. A survey includes the source, shard record, and survey contract; a code job includes the source, linked block segments, and code contract; a section includes its section-map entry, survey and code results, the fidelity contract, catalog revision, and section contract.
- Immediately before assignment, set the attempt checkpoint path, mark the job `running`, set its stage to `survey`, `transcription`, `review`, or `section`, and record its worker. A code review assignment must name an agent different from the current attempt's transcriber. Set a terminal queue status only after validating the worker's `result.json`.
- A worker writes every artifact first and its checkpoint file last. Survey and section workers finish with `result.json`. A code transcriber finishes with `transcription.json`; its independent reviewer finishes the attempt with `result.json`. Every checkpoint records `job_id`, `attempt`, `input_fingerprint`, `status`, `source_sha256`, owned range, artifact-relative paths, counts, `elapsed_seconds`, and any error or unresolved item.
- `result.json.status` is `pass`, `fail`, or `blocked`. Treat a missing file, invalid JSON, mismatched ID, hash, or range, or missing declared artifact as incomplete.
- Update `run.json` by writing the complete next value to a temporary sibling and replacing the old file. Never overwrite valid state with partial JSON.

Completion criterion: every `pass` job has a validated `result.json` and every declared artifact, every `ready_for_review` job has a validated `transcription.json`, and every `running` job maps to exactly one active worker.

## Stop and resume

On a stop request:

1. Record `stop_requested_at`, set the run status to `stopped`, and stop assigning jobs.
2. Interrupt active workers.
3. Accept jobs with valid PASS `result.json` files. Preserve a code job as `ready_for_review` when its valid `transcription.json` exists; reset every other `running` job to `pending`.
4. Report the last PASS physical page or block ID, remaining job count, and resume point in the conversation.

On resume, verify the source SHA-256 and shard manifest, clear `stop_requested_at`, set the run status to `active`, then recompute every current `input_fingerprint`. Reuse only PASS jobs whose fingerprints match. Reuse a matching code transcription checkpoint only for its pending independent review. Move retryable failed jobs to `pending` with a new attempt; requeue only jobs that depend on changed inputs. If partial artifacts exist without the checkpoint required for their state, rerun that job from the start. Set the run status to `completed` only after root assembly and repository verification pass.

Completion criterion: no job remains `running` after a stop, and resume does not rerun any valid matching PASS job.

## Conversation progress and ETA

Report progress immediately at run start, stop, resume, job completion, failure, and retry. While work is active, report again before 60 seconds have elapsed since the previous update, even when no event occurred.

```text
[Import | survey pages 162/426 | shards 12/36 pass | section pages 72/401 | excluded pages 25/25 | code 18/31 pass | active 3 | checkpoint p0162 | elapsed 24m | survey ETA 34~48m | total ETA calibrating]
```

- Do not display one blended percentage. Count only PASS-owned units. Survey progress uses all physical source pages. Section progress uses the unique physical pages owned by at least one section job; its denominator excludes pages whose blocks are all explicitly excluded. Report those fully excluded pages separately after the section map locks. Code progress uses blocks that passed independent review. A page may therefore appear once in survey progress and once in section progress without being double-counted inside either phase.
- Do not invent an ETA. Show `<phase> ETA calibrating` until that phase has at least two comparable PASS jobs and a known remaining unit count.
- Comparable jobs share the same phase and unit kind: survey and section jobs use pages, code jobs use logical code blocks, and assembly uses sections. For a calibrated phase, calculate `rate = elapsed_seconds / owned unit count` for each comparable PASS job. Assembly is root-only, so its `workers` value is always `1`; other phases use `max(1, min(pool size, runnable remaining job count))`. The phase bounds are `remaining units * observed minimum rate / workers` and `remaining units * observed maximum rate / workers`.
- Show `total ETA calibrating` while a downstream phase lacks a known total or calibrated range. Once every remaining phase is calibrated, sum their lower bounds and upper bounds. This conservative total does not subtract possible phase overlap.
- Recalculate the range when the pool size, remaining unit count, or observed measurements change. Include active workers, the last PASS checkpoint, elapsed time, and the ETA range in every update.

Completion criterion: no progress-report interval exceeds 60 seconds, every displayed count can be recomputed from PASS jobs and locked totals in `run.json`, and every ETA is explainable from recorded job durations.
