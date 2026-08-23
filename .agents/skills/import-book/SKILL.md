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

## 2. Create the restartable work queue

1. Read [orchestration-contract.md](references/orchestration-contract.md).
2. Create page shards with 12 core pages and one context page on each available side:

   ```bash
   mise exec -- uv run .agents/skills/import-book/scripts/pdf_tool.py shard /absolute/path/to/book.pdf --output-dir /absolute/path/to/run/shards --pages-per-shard 12 --context-pages 1
   ```

3. The root agent creates the run manifest, queues, checkpoint directories, and a worker pool sized to the available subagent slots.

Completion gate: every physical page belongs to exactly one shard core range, shard local-to-source page mappings are recorded, and pending jobs can be resumed from disk.

## 3. Survey shards in parallel

1. Read [survey-worker-contract.md](references/survey-worker-contract.md).
2. Assign one shard job at a time to each survey worker. Each worker writes only inside its assigned attempt directory.
3. Workers render and inspect the shard images, classify every visible block, record stable page-local IDs, and link blocks that continue across pages.
4. The root agent validates completed packets, updates checkpoints, and reports progress after each state change and at least once every 60 seconds while work is active.

Completion gate: every physical page and visible content block is owned exactly once by a passing survey packet.

## 4. Lock global representation and section rules

1. Read [representation-catalog-contract.md](references/representation-catalog-contract.md).
2. Build the representation catalog from passing survey packets, then verify each candidate's first, last, variant, and boundary examples against full-resolution PDF images.
3. Build the section map and assign every surveyed block to exactly one section or to an explicit exclusion with a fidelity-contract reason. Give each figure block a stable PNG destination under `content-assets/books/<book-slug>/`.
4. Create code jobs from code segments and section jobs from the locked section map.

Completion gate: the catalog revision and section map cover every surveyed block without overlap or gaps.

## 5. Process code and sections in parallel

1. Read [code-worker-contract.md](references/code-worker-contract.md). For each logical code block, use one agent to transcribe the 4x PDF image and a different agent to review it independently. Retry the same job until it passes or is explicitly blocked.
2. Read [section-worker-contract.md](references/section-worker-contract.md). Start a section only after its code jobs pass and its catalog revision is locked.
3. Workers write only to dedicated work directories. They never edit tracked content files or shared state.

Completion gate: every code job passes independent review, and every section has a passing fragment and trace against the same catalog revision.

## 6. Assemble and compare at the root

1. Read [root-assembly-contract.md](references/root-assembly-contract.md).
2. The root agent alone writes shared state, the representation catalog, the section map, assets, metadata, and final tracked MDX.
3. Assemble passing fragments in source order and compare the complete result with the original PDF images and traces.
4. Reopen only the failing code block, section, or survey shard, preserve earlier attempts, and repeat its gate.

Completion gate: every source block is accounted for exactly once, every output element traces to a source block, and all code review and final comparison gates pass.

## 7. Verify, report, and clean up

1. Run the verification commands required by the repository.
2. Preserve the validated shard manifest, checkpoints, and published files. Delete disposable renders only after the complete run passes; preserve them when the run is stopped or partial.
3. Report the fidelity contract, completed and total survey pages, section-owned pages, fully excluded pages, shards, code blocks, sections, active workers, elapsed time, measured ETA range, retries, blockers, and verification results.

Completion gate: required checks pass and the final report distinguishes completed work, resumable state, and any remaining blocker.
