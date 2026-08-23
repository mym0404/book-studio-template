---
name: import-book
description: "Import PDF books through parallel visual analysis and source comparison into Fumadocs MDX."
---

# Import Book

Split a PDF into restartable shards, let subagents inspect the page images in parallel, and let the root agent assemble the verified results into Fumadocs MDX. The rendered PDF images are the source of truth for text, code, tables, figures, and reading order.

## 1. Lock the input and fidelity contract

1. Read the repository `AGENTS.md`, `.agents/knowledge/markdown-syntax.md`, and `.agents/knowledge/book-mdx-structure.md` in full.
2. Confirm the absolute PDF path, compute its SHA-256, count its pages with `scripts/pdf_tool.py page-count`, and choose a stable kebab-case book slug.
3. Reuse an existing target only when it belongs to the same source PDF. Ask before overwriting content from a different source.
4. Read [fidelity-contract.md](references/fidelity-contract.md) and lock one body mode and one MDX mode for the run.

Completion gate: the PDF path, SHA-256, page count, book slug, fidelity modes, translation language when applicable, target paths, and target conflict state are known.

## 2. Create the source render and restartable work queue

1. Read [orchestration-contract.md](references/orchestration-contract.md).
2. Create page shards with 12 core pages and one context page on each available side:

   ```bash
   mise exec -- uv run .agents/skills/import-book/scripts/pdf_tool.py shard /absolute/path/to/book.pdf --output-dir /absolute/path/to/run/shards --pages-per-shard 12 --context-pages 1
   ```

3. Render every physical source page once at 4x into `<run-dir>/source-pages/`:

   ```bash
   mise exec -- uv run .agents/skills/import-book/scripts/pdf_tool.py render /absolute/path/to/book.pdf --pages 1-<page-count> --scale 4 --output-dir <run-dir>/source-pages
   ```

   Record each image's dimensions and SHA-256 in `<run-dir>/source-pages/manifest.json`. This immutable render set is the only coordinate space for survey, code, section, and figure work.
4. The root agent creates survey revision 1, the queues, checkpoint directories, and a worker pool sized to the available subagent slots.

Completion gate: every physical page belongs to exactly one shard core range, every `physical-page-4x` source image is present and hashed, and pending jobs can be resumed from disk.

## 3. Validate a canary, then survey shards in parallel

1. Read [survey-worker-contract.md](references/survey-worker-contract.md).
2. Run the deduplicated first, middle, and last shards as the canary. Add a shard with a known code, table, or figure page when those forms exist but are absent from the initial canary.
3. Workers inspect the root-owned 4x physical-page images, classify every visible block, crop evidence for every block, record stable page-local IDs, and link blocks that continue across pages.
4. The root independently inspects the canary evidence and releases the remaining survey jobs only after the canary is locally validated.
5. Assign one shard job at a time to each survey worker. Each worker writes only inside its assigned survey revision and attempt directory.
6. After every shard is locally validated, the root validates whole-book page ownership, IDs, crop evidence, and reciprocal continuation links, then locks the survey revision. Report progress after each state change and at least once every 60 seconds while work is active.

Completion gate: every physical page and visible content block is owned exactly once by a locked survey revision. No downstream job exists from an unlocked revision.

## 4. Lock global representation and section rules

1. Read [representation-catalog-contract.md](references/representation-catalog-contract.md).
2. Build the representation catalog only from the locked survey revision, then verify each candidate's first, last, variant, and boundary examples against the root-owned 4x source images and evidence crops.
3. Build the section map and assign every surveyed block to exactly one section or to an explicit exclusion with a fidelity-contract reason. Give each figure block a stable PNG destination under `content-assets/books/<book-slug>/`.
4. Create code jobs from code segments and section jobs from the locked section map. Record the locked survey revision and exact packet hashes in each job input.

Completion gate: the catalog revision and section map cover every surveyed block without overlap or gaps.

## 5. Process code and sections in parallel

1. Read [code-worker-contract.md](references/code-worker-contract.md). For each logical code block, use one agent to transcribe the locked 4x evidence and a different agent to review it independently. Retry the same job until it passes or is explicitly blocked.
2. Read [section-worker-contract.md](references/section-worker-contract.md). Start a section only after its code jobs pass and its catalog revision is locked.
3. Workers write only to dedicated work directories. They never edit tracked content files or shared state.

Completion gate: every code job passes independent review, and every section has a passing fragment and trace against the same catalog revision.

## 6. Assemble and compare at the root

1. Read [root-assembly-contract.md](references/root-assembly-contract.md).
2. The root agent alone writes shared state, the representation catalog, the section map, assets, metadata, and final tracked MDX.
3. Assemble passing fragments in source order and compare the complete result with the original PDF images and traces.
4. Reopen only the failing code block or section. A correction to a locked survey creates a new survey revision; preserve earlier revisions and rerun only downstream jobs whose exact packet, catalog, or section-map inputs changed.

Completion gate: every source block is accounted for exactly once, every output element traces to a source block, and all code review and final comparison gates pass.

## 7. Verify, report, and clean up

1. Run the verification commands required by the repository.
2. Preserve the validated shard manifest, source-render manifest, locked survey revision, checkpoints, and published files. Delete disposable attempt files only after the complete run passes; preserve them when the run is stopped or partial.
3. Report the fidelity contract, locked survey revision, completed and total survey pages, section-owned pages, fully excluded pages, shards, code blocks, sections, active workers, elapsed time, measured ETA range, same-input retries, blockers, and verification results.

Completion gate: required checks pass and the final report distinguishes completed work, resumable state, and any remaining blocker.
