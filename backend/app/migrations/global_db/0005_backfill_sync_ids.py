"""M10: existing rows get sync IDs once; afterwards the triggers assign them."""

NEW_ID_SQL = "lower(hex(randomblob(16)))"

SQL = f"""
UPDATE learned_rules SET sync_id = {NEW_ID_SQL} WHERE sync_id IS NULL;
UPDATE library_items SET sync_id = coalesce(sync_id, {NEW_ID_SQL}),
    updated_at = coalesce(updated_at, created_at)
    WHERE sync_id IS NULL OR updated_at IS NULL;
"""
