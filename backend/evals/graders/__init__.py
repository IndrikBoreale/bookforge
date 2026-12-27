"""Deterministic graders: no model judges another one here.

Every grader sorts what Claude returned into found, missed and false alarms. What it cannot
decide is `doubtful`: such a match counts as missed, is listed in the report, and a verdict
that hangs on it says "look by hand" instead of pass or fail.
"""
