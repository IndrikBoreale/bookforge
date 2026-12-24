"""Whether a setup was read from the text of its chapter (tracking after approval) or planned
from the script: only the first kind goes with a deleted chapter while it is a proposal (#423).

The tracking replaces the planned proposals of its chapter, so those of an approved chapter were
read from its text (unless the tracking failed, which only a log told). The others count as
planned: they stay, and the next approval replaces them."""

from app.migrations import add_column


def up(conn) -> None:
    add_column(conn, "setups", "tracked", "INTEGER NOT NULL DEFAULT 0")
    conn.execute(
        "UPDATE setups SET tracked = 1 WHERE proposed = 1 AND planted_chapter IN"
        " (SELECT number FROM chapters WHERE status = 'approved')"
    )
