"""Whether a thread was read from a chapter's text (tracking after approval) or planned from the
script, as for setups. So far its first event told that, but tracking a chapter again can take
the opening and leave what later chapters did (#457)."""

from app.migrations import add_column


def up(conn) -> None:
    add_column(conn, "plot_threads", "tracked", "INTEGER NOT NULL DEFAULT 0")
    conn.execute(
        "UPDATE plot_threads SET tracked = 1 WHERE proposed = 1"
        " AND json_extract(events, '$[0].kind') = 'opened'"
        " AND json_extract(events, '$[0].auto') = 1"
    )
