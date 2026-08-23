# Representation Catalog Contract

Before section authoring begins, the root agent locks one catalog for the book's special concepts and explanation patterns. The catalog is the single source of truth for expressing the same source meaning with the same Markdown or MDX syntax throughout the book.

## Location

Use `<run-dir>/work/representation-catalog.md`. Preserve it for partial or resumable work. It may be removed only after the complete book is published and the final comparison passes.

## Survey and verification

1. Build the candidate list only from packets listed by the locked survey revision. Include labeled boxes, caption patterns, typography changes, figures, code listings, formulas, sidebars, exercises, quotations, chapter summaries, and footnotes that workers actually observed.
2. For each candidate, the root agent verifies its first occurrence, last occurrence, visual variants, and boundary cases from the immutable `physical-page-4x` source images and locked evidence crops.
3. Record every occurrence page. Register only structures with direct PDF evidence.
4. Hash the locked file contents and use that hash as the catalog revision for section jobs.
5. Never infer a representation from extracted text or the base MDX alone. The PDF page and evidence crop are required.

## Format

| ID | Source label or mark | PDF pages | Meaning and visual traits | Standard MDX | Content and placement rules | Exceptions |
| --- | --- | --- | --- | --- | --- | --- |

- `Standard MDX` contains a complete syntax example supported by `.agents/knowledge/markdown-syntax.md`.
- State how the source label, title, body, caption, and emphasis range map to MDX parts.
- Items with the same meaning and visual role share one representation.
- Items with different meanings or roles remain separate entries.
- Every imported component and code-fence `title` must match `^[A-Za-z0-9 -]+$`. If the printed title does not match, omit an optional `title` and keep the original label in the body. Keep the source in Markdown when a component requires a non-ASCII title.

## Required mappings

| Source form | Standard MDX | Rule |
| --- | --- | --- |
| One bordered information box | `Card` | Keep the complete box in one Card and omit `title` when the PDF prints none. |
| Two or more peer cards in one group | `Cards` containing one `Card` per source card | Preserve source order and printed labels; never split one box into multiple cards. |
| Warning, caution, error, or tip | `Callout` | Use a semantic type only when the PDF conveys it. |
| Tabbed alternatives | `Tabs` and `Tab` | Use only when the PDF visibly presents labeled parallel alternatives. |
| Code, table, formula, figure, or screenshot | Repository-supported fence, table, math, or image syntax | Preserve every character, cell, caption, and source position. |

Do not invent headings, links, semantic variants, or one-off JSX. Every mapping must be supported by `.agents/knowledge/markdown-syntax.md`.

## Change rule

If a section reveals a new representation or variant, block that section. The root agent adds the PDF evidence and standard representation, locks a new revision, searches earlier pages for the same form, and reopens affected passing sections before work resumes.

Completion gate: every special representation has occurrence pages, meaning, standard MDX, placement rules, and a stable catalog ID assignable to each output occurrence.
