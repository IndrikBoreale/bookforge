"""M10: triggers maintain sync IDs, change timestamps and tombstones so the rest of
the code doesn't need to know about them."""

NOW_SQL = "strftime('%Y-%m-%dT%H:%M:%f+00:00', 'now')"
NEW_ID_SQL = "lower(hex(randomblob(16)))"

SQL = f"""
CREATE TRIGGER IF NOT EXISTS rules_sync_id AFTER INSERT ON learned_rules
WHEN NEW.sync_id IS NULL
BEGIN
    UPDATE learned_rules SET sync_id = {NEW_ID_SQL} WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS rules_tombstone AFTER DELETE ON learned_rules
WHEN OLD.sync_id IS NOT NULL
BEGIN
    INSERT OR REPLACE INTO sync_tombstones (kind, sync_id, deleted_at)
    VALUES ('rule', OLD.sync_id, {NOW_SQL});
END;
CREATE TRIGGER IF NOT EXISTS library_sync_id AFTER INSERT ON library_items
WHEN NEW.sync_id IS NULL OR NEW.updated_at IS NULL
BEGIN
    UPDATE library_items SET sync_id = coalesce(NEW.sync_id, {NEW_ID_SQL}),
        updated_at = coalesce(NEW.updated_at, NEW.created_at) WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS library_touch
AFTER UPDATE OF title, author, kind, language, weight, word_count ON library_items
WHEN NEW.updated_at IS OLD.updated_at
BEGIN
    UPDATE library_items SET updated_at = {NOW_SQL} WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS library_tombstone AFTER DELETE ON library_items
WHEN OLD.kind = 'own' AND OLD.sync_id IS NOT NULL
BEGIN
    INSERT OR REPLACE INTO sync_tombstones (kind, sync_id, deleted_at)
    VALUES ('text', OLD.sync_id, {NOW_SQL});
END;
CREATE TRIGGER IF NOT EXISTS library_unshare AFTER UPDATE OF kind ON library_items
WHEN OLD.kind = 'own' AND NEW.kind != 'own'
BEGIN
    INSERT OR REPLACE INTO sync_tombstones (kind, sync_id, deleted_at)
    VALUES ('text', NEW.sync_id, {NOW_SQL});
END;
CREATE TRIGGER IF NOT EXISTS library_reshare AFTER UPDATE OF kind ON library_items
WHEN NEW.kind = 'own' AND OLD.kind != 'own'
BEGIN
    DELETE FROM sync_tombstones WHERE kind = 'text' AND sync_id = NEW.sync_id;
END;
CREATE TRIGGER IF NOT EXISTS templates_tombstone AFTER DELETE ON style_templates
BEGIN
    INSERT OR REPLACE INTO sync_tombstones (kind, sync_id, deleted_at)
    VALUES ('template', OLD.sync_id, {NOW_SQL});
END;
"""
