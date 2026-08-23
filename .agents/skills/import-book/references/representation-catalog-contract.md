# Representation Catalog Contract

Before section authoring begins, the root agent locks one catalog for the book's special concepts and explanation patterns. The catalog is the single source of truth for expressing the same source meaning with the same Markdown or MDX syntax throughout the book.

## Location

Use `<run-dir>/work/representation-catalog.md`. Preserve it for partial or resumable work. It may be removed only after the complete book is published and the final comparison passes.

## Survey and verification

1. Build the candidate list only from packets listed by the locked survey revision. Include labeled boxes, caption patterns, typography changes, figures, code listings, formulas, sidebars, exercises, quotations, chapter summaries, and footnotes that workers actually observed.
2. For each candidate, the root agent verifies its first occurrence, last occurrence, visual variants, and boundary cases from the immutable `physical-page-4x` source images and locked evidence crops.
3. Record every occurrence page. Register only structures with direct PDF evidence.
4. Hash the locked file contents and use that hash as the catalog revision for section jobs.

## Format

| ID | Source label or mark | PDF pages | Meaning and visual traits | Standard MDX | Content and placement rules | Exceptions |
| --- | --- | --- | --- | --- | --- | --- |

- `Standard MDX` contains a complete syntax example supported by `.agents/knowledge/markdown-syntax.md`.
- State how the source label, title, body, caption, and emphasis range map to MDX parts.
- Items with the same meaning and visual role share one representation.
- Items with different meanings or roles remain separate entries.

## Change rule

If a section reveals a new representation or variant, block that section. The root agent adds the PDF evidence and standard representation, locks a new revision, searches earlier pages for the same form, and reopens affected passing sections before work resumes.

Completion gate: every special representation has occurrence pages, meaning, standard MDX, placement rules, and a stable catalog ID assignable to each output occurrence.
