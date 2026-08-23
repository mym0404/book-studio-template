# Parallel Orchestration Contract

The root agent is the single source of truth for run state and the job queue. Workers own only their assigned job directories and do not mutate shared state.

## Run directory and IDs

Use this layout for one run:

```text
run.json
shards/manifest.json
source-pages/manifest.json
source-pages/page-####.png
work/survey/revision-<n>/survey-revision.json
work/survey/revision-<n>/<job-id>/attempt-<n>/
work/<phase>/<job-id>/input-<fingerprint12>/attempt-<n>/
```

Use `output/pdf/import-book/<book-slug>/<source-sha12>-<UTC-start>/` as the default run directory, with UTC start formatted as `YYYYMMDDTHHMMSSZ`. If that exact timestamped path exists, append `-1`, `-2`, and so on until unused. On resume without an explicit run directory, scan that book-slug directory for `run.json` files with the same source SHA-256 and select the unfinished version 2 run with the latest `updated_at`; break a tie by lexicographically greatest path. Reuse it only when its fidelity contract and target paths match the requested import. Otherwise create a new run.

1. Split the physical PDF with this command:

   ```bash
   mise exec -- uv run .agents/skills/import-book/scripts/pdf_tool.py shard /absolute/path/to/book.pdf --pages-per-shard 12 --context-pages 1 --output-dir <run-dir>/shards
   ```

2. Treat `shards/manifest.json` as immutable after creation. Each shard owns at most 12 `core_pages`; adjacent `included_pages` are read-only context. Use its `pages` entries as the only shard-local to source-page mapping. The first and last shards include only context pages that exist.
3. Before survey work, render physical source pages `1-<page-count>` once at scale 4 into an empty `source-pages/`. The root writes an immutable `source-pages/manifest.json` that records `coordinate_space: physical-page-4x`, source SHA-256, scale, and each page image's run-relative path, width, height, and SHA-256. Hash that manifest into `run.json.source_render.manifest_sha256`. Workers never render shard PDFs or create a second coordinate system.
4. Use the shard manifest's `shard-0001` format unchanged. Derive job IDs as `<phase>-<shard-id>`, `<phase>-<block-id>`, or `<phase>-<section-id>`. Use `section` for base authoring, `component` for the post-assembly component round, and `render` for final route checks. The same input must produce the same ID.
5. Survey workers write only under the assigned `work/survey/revision-<n>/<job-id>/attempt-<n>/`; other workers use `work/<phase>/<job-id>/input-<fingerprint12>/attempt-<n>/`. Attempts start at 1 within a survey revision or downstream input fingerprint. A code transcriber's artifacts become immutable after `transcription.json`; the reviewer may then add review artifacts. The entire attempt becomes immutable after terminal `result.json`. Only the root writes `run.json`, survey revision manifests, and final deliverables.

Completion criterion: the union of core ranges equals every physical PDF page, core ranges do not overlap, and every job ID and output path is unique.

## Worker pool and queue

- The root uses `available agent slots - 1` as the worker pool and reserves itself for orchestration and integration. Whenever a slot opens, assign the first runnable `pending` job immediately.
- Assign one job per worker at a time. A worker must not spawn another agent.
- The root enforces phase dependencies. Initially only canary survey jobs are runnable. No catalog, code, or base section job is runnable until the complete survey revision is `locked`. Only validated transcription checkpoints enter review, and only base sections with all required PASS inputs enter base assembly. Component jobs become runnable only after base assembly and source-map generation; render jobs become runnable only after every component job passes and the root starts the development server.
- Sort the queue by phase, physical page, then block ID. Run independent jobs in the same phase across the entire pool.
- Every assignment includes input paths, owned range, allowed output directory, prohibited mutations, result schema, and terminal validation criteria.

Completion criterion: the worker count never exceeds the pool size, every active worker owns exactly one job, and no worker has spawned a child agent.

## `run.json` and checkpoints

Record at least these fields in `run.json`:

```json
{
  "version": 2,
  "run_id": "<source-sha12>-<UTC-start>",
  "status": "active",
  "book_slug": "book-slug",
  "source_sha256": "...",
  "shard_manifest_sha256": "...",
  "source_render": {
    "coordinate_space": "physical-page-4x",
    "scale": 4,
    "directory": "source-pages",
    "manifest_sha256": "sha256:..."
  },
  "survey_revision": {
    "id": 1,
    "status": "pending",
    "sha256": null,
    "canary_shard_ids": ["shard-0001", "shard-0018", "shard-0036"],
    "canary_passed_at": null,
    "globally_validated_at": null,
    "locked_at": null
  },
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
    "section_elapsed_seconds": {},
    "component_reviewed_section_ids": [],
    "rendered_route_ids": []
  },
  "jobs": {
    "survey-shard-0001": {
      "phase": "survey",
      "survey_revision": 1,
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

- A survey revision moves through `pending -> running -> locally_validated -> globally_validated -> locked`; it may become `failed` or `blocked` before lock. Survey jobs use `pending`, `running`, `locally_validated`, `failed`, and `blocked`. A survey job becomes `locally_validated` only after the root validates its checkpoint and artifacts. The revision becomes `locally_validated` only after every survey job reaches that state.
- Other jobs keep `pending`, `running`, `pass`, `fail`, and `blocked`. A running code attempt may also become `ready_for_review`; that state requires a validated `transcription.json`, has no active worker, and transitions back to `running` when review starts. A retry moves the logical job from `fail` to `pending`. A blocked job moves to `pending` only after the root records that its blocker changed.
- Increment a survey `attempt` only when rerunning the same job with the same input fingerprint inside the same unlocked survey revision. A correction after survey lock, or a change to the survey contract, coordinate source, or packet set, creates the next survey revision with attempts starting at 1. Preserve prior revisions. The new `survey-revision.json` may reference unchanged immutable packet hashes from an earlier revision instead of rerunning them.
- Increment a downstream `attempt` only when its input fingerprint is unchanged. When an input changes, use the new `input-<fingerprint12>/attempt-1/` directory and preserve the earlier input directory. This keeps attempt counts limited to retries of identical inputs.
- Keep `catalog_revision` as `null` until the catalog is locked, then store it as `sha256:...`.
- Compute `input_fingerprint` by sorting and hashing the SHA-256 values of inputs that the job actually reads. A survey includes the source-render manifest, shard record, survey contract, and survey revision ID; a code job includes the locked survey packet hashes, linked block segments, and code contract; a base section includes its section-map entry, locked survey packet hashes, code results, the fidelity contract, catalog revision, and section contract; a component job includes the assembled MDX hash, matching source-map entries, catalog revision, and section contract; a render job includes the final MDX and asset hashes, route, PDF range, source-map entries, and root-assembly contract.
- Immediately before assignment, set the attempt checkpoint path, mark the job `running`, set its stage to `survey`, `transcription`, `review`, `section`, `component`, or `render`, and record its worker. A code review assignment must name an agent different from the current attempt's transcriber. Set a terminal queue status only after validating the worker's checkpoint.
- A worker writes every artifact first and its checkpoint file last. Survey and base-section workers finish with `result.json`; component workers finish with `component-review.json`; render workers finish with `render-review.json`. A code transcriber finishes with `transcription.json`, and its independent reviewer finishes the attempt with `result.json`. Every checkpoint records `job_id`, `attempt`, `input_fingerprint`, `status`, `source_sha256`, owned range, artifact-relative paths, counts, `elapsed_seconds`, and any error or unresolved item.
- Survey `result.json.status` is `locally_validated`, `failed`, or `blocked`. Other result statuses are `pass`, `fail`, or `blocked`. Treat a missing file, invalid JSON, mismatched ID, revision, hash, or range, or missing declared artifact as incomplete.
- Update `run.json` by writing the complete next value to a temporary sibling and replacing the old file. Never overwrite valid state with partial JSON.

Completion criterion: every `locally_validated` survey job and `pass` downstream job has its validated phase checkpoint and declared artifacts, every `ready_for_review` job has a validated `transcription.json`, and every `running` job maps to exactly one active worker.

## Canary and survey revision lock

1. For revision 1, queue the first, `ceil(shard count / 2)`, and last shards as the canary, deduplicating repeated IDs. If their packets contain no code, table, or figure but the source contains one of those forms, inspect the root-owned page images and add one shard containing a known complex form.
2. Keep every non-canary survey job `pending` and unrunnable until all canary jobs are `locally_validated`. The root inspects every canary evidence crop against its full source page, including crop boundaries, type, reading order, and continuation references, before recording `canary_passed_at`.
3. After the canary passes, release all remaining survey jobs across the full worker pool.
4. When all survey jobs are locally validated, the root globally verifies exact core-page coverage, unique block IDs, contiguous reading order, valid source-image hashes and dimensions, nonempty evidence crops with matching hashes, no duplicate block ownership, and reciprocal cross-packet continuation links.
5. Independently inspect every cross-page boundary crop and every code, table, and figure crop against its full source page.
6. Write `survey-revision.json` with this shape, sorting packets by physical core-page start:

   ```json
   {
     "id": 1,
     "source_render_manifest_sha256": "sha256:...",
     "packets": [
       {
         "job_id": "survey-shard-0001",
         "result_path": "work/survey/revision-1/survey-shard-0001/attempt-1/result.json",
         "result_sha256": "sha256:...",
         "survey_sha256": "sha256:..."
       }
     ]
   }
   ```

   Hash that canonical manifest into `survey_revision.sha256`, set the revision to `globally_validated`, then set it to `locked` without changing the manifest. Catalog and downstream jobs must record this locked revision and the exact packet hashes they use.

If a locked survey packet changes, create the next revision. Reuse a downstream checkpoint only when every exact packet hash, catalog revision, and section-map input in its fingerprint remains present and unchanged in the new locked revision; otherwise requeue that job.

Completion criterion: a locked revision covers the whole source exactly once, its manifest and packet hashes reproduce its SHA-256, and no downstream input comes from an unlocked revision or a packet absent from the current locked revision.

## Stop and resume

On a stop request:

1. Record `stop_requested_at`, set the run status to `stopped`, and stop assigning jobs.
2. Interrupt active workers.
3. Accept survey jobs with valid `locally_validated` checkpoints and downstream jobs with valid PASS phase checkpoints. Preserve a code job as `ready_for_review` when its valid `transcription.json` exists; reset every other `running` job to `pending`.
4. Report the last locally validated survey page or passing downstream block ID, remaining job count, and resume point in the conversation.

On resume, verify the source SHA-256, shard manifest, source-render manifest, and current survey revision, clear `stop_requested_at`, set the run status to `active`, then recompute every current `input_fingerprint`. Reuse locally validated survey jobs and PASS downstream jobs only when their fingerprints match. Reuse a matching code transcription checkpoint only for its pending independent review. Move retryable failures to `pending` and increment attempts only for the same survey revision and input fingerprint; requeue changed inputs in their new revision or fingerprint directory. If partial artifacts exist without the checkpoint required for their state, rerun that job from the start. Set the run status to `completed` only after component assembly, rendered spot-checks, and repository verification pass.

Completion criterion: no job remains `running` after a stop, and resume does not rerun any valid matching checkpoint.

## Conversation progress and ETA

Report progress immediately at run start, stop, resume, job completion, failure, and retry. While work is active, report again before 60 seconds have elapsed since the previous update, even when no event occurred.

```text
[Import | survey pages 162/426 local | shards 12/36 local | survey revision 1 running | base section pages 0/? | code 0/? | component sections 0/? | rendered routes 0/? | active 16 | checkpoint p0162 | elapsed 24m | survey ETA 34~48m | total ETA calibrating]
```

- Do not display one blended percentage. Count only locally validated survey units and PASS downstream units. Survey progress uses all physical source pages and names whether its revision is running, globally validated, or locked. Base-section progress uses the unique physical pages owned by at least one section job; its denominator excludes pages whose blocks are all explicitly excluded. Report those fully excluded pages separately after the section map locks. Code progress uses blocks that passed independent review. Component progress uses reviewed sections, and render progress uses checked routes. A page may appear in more than one phase without being double-counted inside a phase.
- Do not invent an ETA. Show `<phase> ETA calibrating` until that phase has at least two comparable locally validated survey jobs or PASS downstream jobs and a known remaining unit count.
- Comparable jobs share the same phase and unit kind: survey and base-section jobs use pages, code jobs use logical code blocks, component jobs use sections, render jobs use routes, and assembly uses sections. For a calibrated phase, calculate `rate = elapsed_seconds / owned unit count` for each comparable locally validated survey job or PASS downstream job. Assembly is root-only, so its `workers` value is always `1`; other phases use `max(1, min(pool size, runnable remaining job count))`. The phase bounds are `remaining units * observed minimum rate / workers` and `remaining units * observed maximum rate / workers`.
- Show `total ETA calibrating` while a downstream phase lacks a known total or calibrated range. Once every remaining phase is calibrated, sum their lower bounds and upper bounds. This conservative total does not subtract possible phase overlap.
- Recalculate the range when the pool size, remaining unit count, or observed measurements change. Include active workers, the last validated checkpoint, elapsed time, and the ETA range in every update.

Completion criterion: no progress-report interval exceeds 60 seconds, every displayed count can be recomputed from validated jobs and locked totals in `run.json`, and every ETA is explainable from recorded job durations.
