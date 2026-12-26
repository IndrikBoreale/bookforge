"""The order of the volumes that `first_volume` and the overrides stand for, so that they can follow
the list in series.yaml (app/series/order.py). Empty until the series is opened: what there is by
then stands for the list of that moment."""

SQL = """
CREATE TABLE IF NOT EXISTS volume_order (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    volumes TEXT NOT NULL,
    joining TEXT
);
"""
