# M35: Queue for Claude tasks

- Status: in progress
- Spec: [job-queue](../features/job-queue.md)

Start Claude tasks in several books, go on working, and BookForge works through them in an order the author can change.

## Decisions
- One queue for all books; a batch waiting at Anthropic does not hold up the next task.
- After a restart the queue waits for the author, so no costs arise unasked.
- Chapters are still written at once and live. A draft over the Batch API at half the price becomes a choice per draft: the queue alone saves nothing, and only one chapter per book can be written at a time.
