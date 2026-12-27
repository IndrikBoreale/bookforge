"""Stage 1: clarifying questions and scene plans without a schema enforced by the API.

A schema (`output_config.format`) starts the cache over, so M32 wants these two calls without
one. This suite turns the app's switch for that on and reads the answers like the app.
"""

from collections import Counter

from app.clarify import service as clarify
from app.generation import scenes
from app.llm.schema import strict_schema
from app.projects import store as projects
from evals import arms as arm_tools
from evals import cases as case_tools
from evals import wire
from evals.arms import OPUS_55, Arm
from evals.cases import Case
from evals.graders import answers as grader
from evals.graders.matching import Grade
from evals.rundir import RunDir
from evals.runner import Item
from evals.scoring import ArmStats, Graded, Mark, judge, percent
from evals.suites.base import Result, Suite, key_of

MIN_VALID = 0.95  # 19 of 20
# Step -> call profile, answer model of the app, the schema in the prompt, and the list that must
# not be empty (having no question is fine, a scene plan without a scene is an error)
STEPS = {
    "questions": ("clarify", clarify._Questions, clarify.SCHEMA, None),
    "scenes": ("scene_plan", scenes.ScenePlan, strict_schema(scenes.ScenePlan), "scenes"),
}


class JsonSuite(Suite):
    name = "json"
    stage = 1
    title = "Valid JSON without an API schema"
    section = "plan"
    arms = [Arm(OPUS_55, "medium", output=2500, name="opus-5.5-medium-no-schema")]
    limit_usd = 2.0
    pass_marks = ["at least 95 % of the answers valid (19 of 20)"]

    def items(self, cases: list[Case], run_id: str) -> list[Item]:
        found, arm = [], self.arms[0]
        for case in cases:
            slug, number = case_tools.create_project(case), case.number
            tasks = {
                "questions": lambda s=slug, n=number: clarify.ask(s, n),
                "scenes": lambda s=slug, n=number: scenes.generate(projects.get_project(s), n),
            }
            for step, task in tasks.items():
                with arm_tools.use(STEPS[step][0], arm), arm_tools.plan_shares_cache(True):
                    params = arm_tools.check(wire.capture(task), arm)
                key = f"{key_of(arm.name, case.id, 1)}/{step}"
                found.append(self.item(key, params, arm.output))
        return found

    def evaluate(self, run: RunDir, cases: list[Case]) -> Result:
        arm, result = self.arms[0].name, Result()
        stats, valid, fenced = ArmStats(arm), Counter[str](), 0
        for case in cases:
            for step, (_profile, *expected) in STEPS.items():
                answer = run.answers.get(f"{key_of(arm, case.id, 1)}/{step}")
                if answer is None or answer.status == wire.ERROR:
                    stats.missing += 1
                    continue
                stats.rows.append(Graded(case.id, 1, Grade(), answer.status))
                why = answer.status
                if answer.status == wire.OK:
                    why = grader.problem(answer.text, *expected)
                    fenced += grader.is_fenced(answer.text)
                valid[case.id] += not why
                if why:
                    result.details.append(f"- {case.id}, {step}: {why}")
        result.details.append(f"- {fenced} answers came in a code block (read as valid here)")
        mark = Mark(
            self.pass_marks[0],
            lambda _c: f"{valid.total()} of {len(stats.rows)}",
            lambda _k, c: sum(valid[case] for case in c) / (len(STEPS) * len(c)),
            MIN_VALID,
            True,
            percent,
            plain=True,
        )
        result.criteria.append(judge(mark, stats, stats, [c.id for c in cases]))
        return result
