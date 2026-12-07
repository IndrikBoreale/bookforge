# M21: Simulated beta readers

- Status: done
- Spec: [beta-readers](../features/beta-readers.md)

Simulated beta readers: reader personas from the target audience read the book spoiler-free (Batch API), engagement curve per persona, overall report (twists, characters, ending), findings handed to the M20 auto-fix.

## Decisions

- Parallel reading only (reader recaps as memory, no per-persona memory chain), only approved chapters, reader findings go to the M20 auto-fix as issues with `source` `beta_reader` only when the author adds them.
