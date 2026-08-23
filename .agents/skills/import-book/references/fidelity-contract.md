# Fidelity Contract

Use this file as the single source of truth for content transformation. Ask about an axis only when the caller has not specified it, then apply the selected values to the complete run.

## Body mode

### Source preservation

- Preserve the original language and every sentence, claim, example, quotation, number, code block, image, caption, and footnote.
- Preserve sentence order. Join only paragraphs split by PDF page boundaries.
- Repair OCR errors and incorrect line breaks from the PDF image.
- Map every source block one-to-one to an output block in the source trace.

### Full translation

- Translate all prose, headings, and captions into the repository's published-content language while preserving source block order and count. Use a different caller-supplied target language only when the repository permits it.
- Preserve code, identifiers, commands, URLs, formulas, proper nouns, and protected direct quotations.
- When the target language is Korean, read [humanizer-korean-tech](../../humanizer-korean-tech/SKILL.md) in full and apply its default mode after translation.
- Map every translated block one-to-one to its source block.

### Condensed notes

- Write the result in the repository's published-content language.
- Preserve every distinct claim, conclusion, example, code block, figure, table, and warning.
- Repeated explanations and asides that do not change a conclusion may be merged or removed.
- When the output language is Korean, read [humanizer-korean-tech](../../humanizer-korean-tech/SKILL.md) in full and apply its strong mode after condensing.
- Record every kept, merged, or removed source block and its reason in the trace.

### Core summary

- Write the result in the repository's published-content language.
- Preserve each chapter's central claim, section conclusions, warnings, and the examples, code, and figures required to understand them.
- Secondary cases and detailed explanations may be omitted.
- When the output language is Korean, read [humanizer-korean-tech](../../humanizer-korean-tech/SKILL.md) in full and apply its strong mode after summarizing.
- Record every kept, merged, or removed source block and its reason in the trace.

Every output sentence and MDX element must trace to at least one source PDF block. That traceability is the boundary of allowed content.

## MDX mode

### Source-mapped

- Restore headings, emphasis, lists, tables, code, images, and semantic boxes with the same kind of Markdown or MDX structure.
- Trace every emphasis, callout, and table to its matching source structure.

### Semantic MDX

- Apply all source-mapped rules.
- A sentence explicitly presented as a key definition, warning, or conclusion may use the bold or `Callout` representation locked in the catalog.
- Additional representation is limited to cataloged bold and `Callout` forms, using only source wording in the emphasized range.

### Learning MDX

- Combine only with `Condensed notes` or `Core summary`.
- Explicit source comparisons and relationships may be reorganized into a table.
- Trace every table cell to its source block.
- Use only classifications, evaluations, and priorities explicitly stated by the source.

## Common representation rules

- Frontmatter `title` uses the complete printed heading, including `Chapter` or `Part` labels and numbers, translated when required by the repository's metadata language.
- Frontmatter `description` uses the first complete sentence after the heading for source preservation and full translation, translated when required by the repository's metadata language. For condensed notes and core summary, use wording traceable to source blocks and the repository's published-content language.
- Preserve prose sentence order. Floating figures, tables, and semantic boxes may move only behind the first relevant paragraph in the section that explains them.
- Inline code may mark code, identifiers, commands, and code literals in chapter prose. Preserve printed forms in tables of contents and indexes.
- Transcribe code images into copyable fenced code from rendered PDF images and place the source caption immediately after the fence.
- Use the project's fenced `math` and inline formula syntax.
- Apply the book representation catalog to special concepts and structured explanation patterns.
- Preserve the source wording whenever interpretation could change meaning.
