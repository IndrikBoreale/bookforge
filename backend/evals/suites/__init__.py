"""The suites by name. The table with cases, arms and pass marks: docs/features/costs.md."""

from evals.suites.approval import ApprovalSuite
from evals.suites.base import Suite
from evals.suites.cache import CacheSuite
from evals.suites.craft import CraftSuite
from evals.suites.drafts import DraftSuite
from evals.suites.entities import EntitySuite
from evals.suites.json_format import JsonSuite
from evals.suites.passages import PassageSuite
from evals.suites.timeline import TimelineSuite

SUITES: dict[str, Suite] = {
    suite.name: suite
    for suite in (
        CacheSuite(),
        JsonSuite(),
        EntitySuite(),
        CraftSuite(),
        TimelineSuite(),
        ApprovalSuite(),
        PassageSuite(),
        DraftSuite(),
    )
}
