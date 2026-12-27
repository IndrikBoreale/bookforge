import pytest

from app.costs import calibration, estimate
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

    assert (result.value, result.calls, result.measured) == (3.5, 9, False)
    assert estimate.tokens("x" * 3500) == 1001


def test_measured_from_input_and_cache_tokens(project):
    calls(project["slug"], 2.5)

    result = calibration.chars_per_token()

    assert result.measured
    assert result.value == pytest.approx(2.5, abs=0.01)
    assert estimate.tokens("x" * 2500) == 1001


@pytest.mark.parametrize(("measured", "used"), [(1.2, 1.8), (6.0, 4.5)])
def test_bounds_against_nonsense(project, measured, used):
    calls(project["slug"], measured)

    assert calibration.chars_per_token().value == used


def test_only_large_text_calls_count(project):
    slug = project["slug"]
    calls(slug, 2.0, chars=2000)  # The overhead of a request would weigh too much
    calls(slug, 2.0, profile="approval_analysis")  # Its answer schema is billed as input too

    assert not calibration.chars_per_token().measured


def test_older_tokenizers_are_measured_apart(project):
    calls(project["slug"], 3.8, model="claude-haiku-4-5")
    calls(project["slug"], 2.6, model="claude-opus-5-5")

    assert calibration.chars_per_token("claude-sonnet-5-5").value == pytest.approx(2.6, abs=0.01)
    assert calibration.chars_per_token("claude-sonnet-4-6").value == pytest.approx(3.8, abs=0.01)


def test_the_projects_own_calls_come_first(project):
    calls(project["slug"], 2.6)
    calls("another-book", 3.4, count=30)

    assert calibration.chars_per_token(project=project["slug"]).value == pytest.approx(
        2.6, abs=0.01
    )
    assert calibration.chars_per_token(project="new-book").value == pytest.approx(3.4, abs=0.01)


def test_estimates_use_the_measured_value(client, project):
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Licht"})
    url = f"/api/projects/{slug}/costs/estimate?action=clarify&chapter=1"
    before = client.get(url).json()["input_tokens"]

    calls(slug, 1.8)

    assert client.get(url).json()["input_tokens"] > before * 1.2
    assert client.get(f"/api/projects/{slug}/costs/insight").json()["calibration"]["measured"]
