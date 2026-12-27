import pytest

from app.costs import calibration, estimate, pricing
from app.generation import pipeline
from tests.helpers.usage_rows import call


def calls(slug, chars_per_token, count=10, chars=28_000, **kwargs):
    total = round(chars / chars_per_token)
    for _ in range(count):
        call(
            slug,
            prompt_chars=chars,
            input_tokens=total // 2,
            cache_read_tokens=total // 4,
            cache_write_tokens=total - total // 2 - total // 4,
            **kwargs,
        )


def test_the_standard_value_until_there_are_enough_calls(project):
    calls(project["slug"], 2.5, count=9)

    result = calibration.chars_per_token()

    assert (result.chars_per_token, result.calls, result.measured) == (2.5, 9, False)
    assert estimate.tokens("x" * 2500) == 1001
    # Models before Claude 4.7 count fewer tokens for the same text
    assert calibration.chars_per_token("claude-haiku-4-5").chars_per_token == 3.5


def test_measured_from_input_and_cache_tokens(project):
    calls(project["slug"], 3.0)

    result = calibration.chars_per_token()

    assert result.measured
    assert result.chars_per_token == pytest.approx(3.0, abs=0.01)
    assert estimate.tokens("x" * 3000) == pytest.approx(1001, abs=2)


@pytest.mark.parametrize(("measured", "used"), [(1.2, 1.8), (6.0, 4.5)])
def test_bounds_against_nonsense(project, measured, used):
    calls(project["slug"], measured)

    assert calibration.chars_per_token().chars_per_token == used


def test_only_large_text_calls_count(project):
    slug = project["slug"]
    calls(slug, 2.0, chars=2000)  # The overhead of a request would weigh too much
    calls(slug, 2.0, profile="approval_analysis")  # Its answer schema is billed as input too

    assert not calibration.chars_per_token().measured


def test_older_tokenizers_are_measured_apart(project):
    calls(project["slug"], 3.8, model="claude-haiku-4-5")
    calls(project["slug"], 2.6, model="claude-opus-5-5")

    def measured(model):
        return calibration.chars_per_token(model).chars_per_token

    assert measured("claude-sonnet-5-5") == pytest.approx(2.6, abs=0.01)
    assert measured("claude-sonnet-4-6") == pytest.approx(3.8, abs=0.01)


def test_the_projects_own_calls_come_first(project):
    calls(project["slug"], 2.6)
    # So many newer calls elsewhere that the project's own are not among the newest ones
    calls("another-book", 3.4, count=calibration.SAMPLE)

    def measured(slug):
        return calibration.chars_per_token(project=slug).chars_per_token

    assert measured(project["slug"]) == pytest.approx(2.6, abs=0.01)
    assert measured("new-book") == pytest.approx(3.4, abs=0.01)


def test_estimates_use_the_measured_value(client, project):
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Licht"})
    url = f"/api/projects/{slug}/costs/estimate?action=clarify&chapter=1"
    before = client.get(url).json()["input_tokens"]

    calls(slug, 1.8)

    assert client.get(url).json()["input_tokens"] > before
    assert client.get(f"/api/projects/{slug}/costs/insight").json()["calibration"]["measured"]


def test_one_estimate_reads_the_value_once(project, monkeypatch):
    reads = []
    real = calibration._measure
    monkeypatch.setattr(calibration, "_measure", lambda *a: reads.append(a) or real(*a))

    with calibration.once():
        for _ in range(5):
            estimate.tokens("some text")

    assert len(reads) == 1


def test_output_follows_the_measured_value(project):
    before = estimate.word_tokens(1000)

    calls(project["slug"], 1.8)

    assert (before, estimate.word_tokens(1000)) == (2520, 3500)


def test_each_call_is_priced_by_itself():
    # 40 calls of 5,000 tokens: together above Haiku's long-prompt price, each far below
    model = "claude-haiku-5-5"

    cost = estimate.price(model, 40, 200_000, 40_000)

    each = pricing.cost_usd(model, input_tokens=5000, output_tokens=1000)
    assert cost == pytest.approx(40 * each)
    assert cost < pricing.cost_usd(model, input_tokens=200_000, output_tokens=40_000) / 4


def test_a_first_draft_pays_for_writing_the_cache(client, project):
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Licht"})
    system, base, task, _kind = pipeline.draft_parts(slug, 1, "")
    book = estimate.tokens(system[0])
    # The chapter context and the blocks that move behind it, for five minutes
    rest = estimate.tokens(base) + sum(estimate.tokens(b) for b in system[1:])
    plain = estimate.tokens(task) + estimate.PROMPT_OVERHEAD

    found = estimate.estimate(slug, "draft", 1)

    assert found.input_tokens == book + rest + plain
    assert found.cost_usd == pytest.approx(
        pricing.cost_usd(
            found.model,
            input_tokens=plain,
            output_tokens=found.output_tokens,
            cache_write_tokens=book + rest,
            cache_write_1h_tokens=book,
        )
    )
