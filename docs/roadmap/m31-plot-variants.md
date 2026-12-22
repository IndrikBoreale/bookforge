# M31: Plot variants

- Status: done
- Spec: [variants](../features/variants.md)

Plot variants: branch a book from chapter N, write another turn of the story with the normal tools, compare both versions and take one over or discard it.

## Decisions
- A variant is a project of its own that knows its original and reads the series through it. Rejected: importing a backup as a copy (leaves the series, duplicates running batch jobs) and keeping both versions in one project (almost every query would have to know variants).
- From chapter N on the outline is kept and the texts start empty.
- Variant costs count towards the original's budget, also after discarding.
- Updating the shared chapters is all or nothing, and only from approved chapters of the original.
- Adopting backs up both versions first and never runs partly. What the original added for the chapters before the branch stays, also in plot threads and setups; every one of these chapters has to be approved.
- Claude does not judge which version is better.
