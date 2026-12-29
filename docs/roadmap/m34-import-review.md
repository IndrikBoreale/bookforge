# M34: Review an imported book in one step

- Status: in progress
- Spec: [import-review](../features/import-review.md)

One page and one click bring a finished, imported book into the Story Bible and the series, so that the next volume knows its characters, places and the state at its end.

## Decisions
- One review page for the whole book. Rejected: accepting everything during the import (wrong and duplicate entries would reach later volumes unseen) and a choice in the import form (two ways to maintain).
- One more Claude call per imported book merges duplicates and writes the descriptions as of the end of the book.
- The import also fills relationships, the timeline with character states, and plot threads.
