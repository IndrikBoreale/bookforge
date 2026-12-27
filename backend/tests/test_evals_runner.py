"""Money and interruptions: the dollar limit, batches, and going on after a stop."""

from contextlib import contextmanager
from types import SimpleNamespace

import anthropic
import httpx
import pytest

from evals import prices, runner
from evals.arms import HAIKU_55, OPUS_55, OPUS_56, SONNET_56
from evals.rundir import RunDir
from evals.runner import Item, LimitReached, RunStopped
from evals.wire import ERROR, OK, TRUNCATED, usage_of
from tests.helpers.claude_server import START, claude_server, end, text
from tests.helpers.evals import FakeClient, message


def params(text: str = "Hallo", model: str = OPUS_55, max_tokens: int = 1000) -> dict:
    return {
        "model": model,
        "max_tokens": max_tokens,
        "system": [{"type": "text", "text": "Du."}],
        "messages": [{"role": "user", "content": text}],
        "output_config": {"effort": "low"},
        "betas": ["x"],
    }


def items(count: int, batch: bool) -> list[Item]:
    return [Item(f"arm/case{n}/1", params(f"Nummer {n}"), 500, batch) for n in range(count)]


@pytest.fixture
def run(tmp_path) -> RunDir:
    return RunDir.create(tmp_path, "entities", {})


def quiet(_text: str) -> None:
    pass


def batches(run: RunDir, todo: list[Item], limit: float, client: FakeClient) -> None:
    runner.run_batches(run, todo, limit, client, quiet, sleep=lambda _s: None)


def api_error(kind: type, status: int, text: str = "x") -> Exception:
    request = httpx.Request("POST", "https://api.anthropic.com")
    return kind(text, response=httpx.Response(status, request=request), body=None)


def test_the_upper_bound_is_above_the_expected_and_the_real_cost():
    item = Item("a", params("Wort " * 4000), 500, batch=False)
    assert item.expected < item.at_most
    usage = {**dict.fromkeys(("cache_read", "cache_write_5m", "cache_write_1h"), 0)}
    real = prices.used(OPUS_55, {"input": 7000, "output": 1000, **usage}, batch=False)
    assert real < item.at_most
    assert Item("a", params("Wort " * 4000), 500, batch=True).at_most == item.at_most / 2


def test_cache_markers_count_at_their_write_price():
    marked = params()
    marked["system"] = [
        {"text": "a" * 3500, "cache_control": {"type": "ephemeral", "ttl": "1h"}},
        {"text": "b" * 3500, "cache_control": {"type": "ephemeral"}},
        {"text": "c" * 3500},
    ]
    size = prices.prompt_size(marked)
    assert (size.write_1h, size.write_5m, size.plain) == (3500, 3500, 3505)


def test_the_models_of_all_arms_have_their_own_price():
    models = prices.table().models
    assert models[OPUS_56] == models[OPUS_55]
    assert models[SONNET_56].output == 10.0
    assert models[HAIKU_55].output == 0.5


def test_usage_splits_cache_writes_by_lifetime():
    found = usage_of(
        message(
            "x",
            OPUS_55,
            cache_creation_input_tokens=300,
            cache_read_input_tokens=40,
        ).usage
    )
    assert found["cache_write_5m"] == 300
    assert found["cache_read"] == 40


def test_a_call_through_the_real_sdk(run, monkeypatch):
    """Against a local server: request fields, stream and usage values as the SDK has them."""
    with claude_server(monkeypatch, [START, *text("Gu", "t."), *end("end_turn")]) as server:
        client = anthropic.Anthropic(api_key="offline", base_url=server.url)
        runner.run_direct(run, items(1, batch=False), 5, client, quiet)
    (answer,) = run.answers.values()
    assert (answer.text, answer.stop_reason, answer.status) == ("Gut.", "end_turn", OK)
    assert (answer.usage["input"], answer.usage["output"]) == (1000, 50)
    assert answer.seconds is not None
    assert run.spent() == answer.cost == pytest.approx((1000 * 4 + 50 * 20) / 1_000_000)


def test_direct_calls_stop_before_the_limit(run):
    client = FakeClient(lambda p: "gut")
    todo = items(20, batch=False)
    limit = todo[0].at_most * 2.5
    with pytest.raises(LimitReached):
        runner.run_direct(run, todo, limit, client, quiet)
    assert 0 < len(client.sent) < 20
    assert run.spent() + todo[0].at_most > limit
    assert run.spent() <= limit


def test_a_batch_over_the_limit_is_never_sent(run):
    client = FakeClient(lambda p: "gut")
    todo = items(5, batch=True)
    with pytest.raises(LimitReached):
        batches(run, todo, todo[0].at_most * 0.9, client)
    assert client.batches_sent == []


def test_batches_are_split_so_that_each_fits_at_its_most(run):
    client = FakeClient(lambda p: "gut")
    todo = items(12, batch=True)
    limit = todo[0].at_most * 7.5
    batches(run, todo, limit, client)
    assert len(client.batches_sent) > 1
    assert len(client.batches_sent[0]) == 7
    assert len(client.sent) == 12  # nothing twice
    assert run.missing([i.key for i in todo]) == []
    assert run.spent() < limit
    assert runner.parts_needed(todo, limit) is not None
    assert runner.parts_needed(todo, todo[0].at_most / 2) is None


def test_a_batch_request_has_no_beta_fields_and_answers_find_their_item(run):
    client = FakeClient(lambda p: p["messages"][0]["content"])
    todo = items(4, batch=True)
    batches(run, todo, 5, client)
    assert all("betas" not in r["params"] for r in client.batches_sent[0])
    assert {k: a.text for k, a in run.answers.items()} == {
        f"arm/case{n}/1": f"Nummer {n}" for n in range(4)
    }


def test_an_interrupted_batch_is_read_not_sent_again(run):
    client = FakeClient(lambda p: "gut")
    todo = items(4, batch=True)

    def interrupt(_seconds: float) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        runner.run_batches(run, todo, 5, client, quiet, sleep=interrupt)
    assert run.spent() == pytest.approx(sum(i.at_most for i in todo))  # reserved in full
    again = RunDir(run.path)
    batches(again, todo, 5, client)
    assert len(client.batches_sent) == 1
    assert again.missing([i.key for i in todo]) == []


def test_a_batch_whose_id_got_lost_waits_for_the_owner(run):
    client = FakeClient(lambda p: "gut")
    client.fail_create = anthropic.APIConnectionError(
        request=httpx.Request("POST", "https://api.anthropic.com")
    )
    todo = items(3, batch=True)
    with pytest.raises(RunStopped, match="--batch-id"):
        batches(run, todo, 5, client)
    client.fail_create = None
    again = RunDir(run.path)
    with pytest.raises(RunStopped, match="--batch-id"):
        batches(again, todo, 5, client)
    assert client.batches_sent == []
    runner.adopt(again, "none")
    batches(again, todo, 5, client)
    assert len(client.batches_sent) == 1
    with pytest.raises(RunStopped):
        runner.adopt(again, "msgbatch_1")


def test_a_refused_batch_costs_nothing(run):
    client = FakeClient(lambda p: "gut")
    client.fail_create = api_error(anthropic.BadRequestError, 400)
    with pytest.raises(RunStopped, match="not accepted"):
        batches(run, items(3, batch=True), 5, client)
    assert run.spent() == 0


def test_errors_are_asked_once_more_and_never_count_as_answers(run):
    client = FakeClient(lambda p: api_error(anthropic.InternalServerError, 500))
    todo = items(2, batch=True)
    batches(run, todo, 5, client)
    assert len(client.batches_sent) == 2
    assert {a.status for a in run.answers.values()} == {ERROR}
    assert run.missing([i.key for i in todo]) == [i.key for i in todo]


def test_a_direct_call_that_breaks_off_is_booked_at_its_most(run):
    client = FakeClient(lambda p: "gut")
    item = items(1, batch=False)[0]
    run.note("start", ref="x", keys=[item.key], at_most=item.at_most)
    assert RunDir(run.path).spent() == item.at_most
    runner.run_direct(run, [item], 1, client, quiet)
    assert run.spent() > item.at_most


def test_a_connection_that_breaks_in_the_middle_is_an_error_not_a_crash(run, monkeypatch):
    client = FakeClient(lambda p: "gut")
    stream = client.beta.messages.stream

    @contextmanager
    def broken(**kwargs):
        with stream(**kwargs):
            yield SimpleNamespace(get_final_message=lambda: (_ for _ in ()).throw(OSError("cut")))

    client.beta.messages.stream = broken
    item = items(1, batch=False)[0]
    runner.run_direct(run, [item], 1, client, quiet)
    assert run.answers[item.key].status == ERROR
    assert len(client.sent) == 2
    assert run.spent() == pytest.approx(2 * item.at_most)


def test_a_batch_that_cannot_be_read_is_kept_for_resume(run):
    client = FakeClient(lambda p: "gut")
    client.messages.batches.retrieve = lambda _id: (_ for _ in ()).throw(
        api_error(anthropic.InternalServerError, 500)
    )
    with pytest.raises(RunStopped, match="resume"):
        batches(run, items(2, batch=True), 5, client)
    assert RunDir(run.path).open_batch()["id"] == "msgbatch_1"


def test_a_wrong_key_stops_the_run_at_once(run):
    client = FakeClient(lambda p: api_error(anthropic.AuthenticationError, 401))
    with pytest.raises(RunStopped) as stopped:
        runner.run_direct(run, items(5, batch=False), 5, client, quiet)
    assert len(client.sent) == 1
    assert "AuthenticationError 401" in str(stopped.value)


def test_a_cut_answer_is_kept_as_one(run):
    client = FakeClient(lambda p: message("halb", p["model"], stop="max_tokens"))
    runner.run_direct(run, items(1, batch=False), 5, client, quiet)
    answer = next(iter(RunDir(run.path).answers.values()))
    assert (answer.status, answer.stop_reason) == (TRUNCATED, "max_tokens")
    assert answer.cost > 0
    assert answer.status != OK


def test_a_line_cut_off_while_writing_is_skipped(run):
    run.note("start", ref="x", keys=[], at_most=1.0)
    with (run.path / "events.jsonl").open("a", encoding="utf-8") as file:
        file.write('{"event": "en')
    assert RunDir(run.path).spent() == 1.0
