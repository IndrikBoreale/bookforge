"""Stage 1: clarifying questions and scene plans without a schema enforced by the API.

A schema (`output_config.format`) starts the cache over, so M32 wants these two calls without
one. This suite takes it out, puts it into the prompt and reads the answers like the app.
"""

import json
from pathlib import Path
from typing import Any

import yaml

from app.clarify import service as clarify
from app.generation import scenes
from app.projects import store as projects
from evals import arms as arm_tools
from evals import cases as case_tools
from evals import wire
from evals.arms import OPUS_55, Arm
from evals.cases import Case
from evals.graders import answers as grader
from evals.rundir import RunDir
from evals.runner import Item
from evals.scoring import FAIL, INCOMPLETE, PASS, Criterion
from evals.suites.base import Result, Suite, key_of

TEXTS = yaml.safe_load((Path(__file__).parents[1] / "texts.yaml").read_text("utf-8"))
MIN_VALID = 0.95  # 19 of 20
# Step -> call profile, answer model of the app and the list that must not be empty
STEPS = {
    "questions": ("clarify", clarify._Questions, "questions"),
    "scenes": ("scene_plan", scenes.ScenePlan, "scenes"),
}


def without_schema(params: dict[str, Any], language: str) -> dict[str, Any]:
    """The request with its schema moved into the prompt. One that has no schema any more is
    sent as the app built it."""
    schema = params["output_config"].pop("format", None)
    if schema is None:
        return params
    text = TEXTS["json_only"][language].format(schema=json.dumps(schema["schema"]))
    message = params["messages"][-1]
    if isinstance(message["content"], str):
        message["content"] += f"\n\n{text}"
    else:
        message["content"].append({"type": "text", "text": text})
    return params


class JsonSuite(Suite):
    name = "json"
    stage = 1
    title = "Valid JSON without an API schema"
    section = "plan"
    arms = [Arm(OPUS_55, "medium", output=2500, name="opus-5.5-medium-no-schema")]
    limit_usd = 1.5
    ceiling = 8000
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
                with arm_tools.use(STEPS[step][0], arm):
                    params = arm_tools.check(wire.capture(task), arm)
                params = without_schema(params, case.book.language)
                key = f"{key_of(arm.name, case.id, 1)}/{step}"
                found.append(self.item(key, params, arm.output))
        return found

    def evaluate(self, run: RunDir, cases: list[Case]) -> Result:
        arm, result = self.arms[0].name, Result()
        valid = total = missing = fenced = 0
        for case in cases:
            for step, (_profile, model, field) in STEPS.items():
                answer = run.answers.get(f"{key_of(arm, case.id, 1)}/{step}")
                if answer is None or answer.status == wire.ERROR:
                    missing += 1
                    continue
                total += 1
                why = answer.status
                if answer.status == wire.OK:
                    why = grader.problem(answer.text, model, field)
                    fenced += grader.is_fenced(answer.text)
                valid += not why
                if why:
                    result.details.append(f"- {case.id}, {step}: {why}")
        state = PASS if total and valid / total >= MIN_VALID else FAIL
        result.details.append(f"- {fenced} answers came in a code block (read as valid here)")
        result.criteria.append(
            Criterion(
                arm, self.pass_marks[0], f"{valid} of {total}", INCOMPLETE if missing else state
            )
        )
        return result
