import pytest

from app.book import review_chunks
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.config import get_settings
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

    assert (result.chars_per_token, result.calls, result.measured) == (2.0, 9, False)
    assert estimate.tokens("x" * 2000) == 1001
    # Models before Claude 4.7 count fewer tokens for the same text
    assert calibration.chars_per_token("claude-haiku-4-5").chars_per_token == 3.5


def test_the_standard_value_follows_the_language_of_the_book(client, project):
    data = {"title": "The Coast", "genre": "fantasy", "language": "en"}
    english = client.post("/api/projects", json=data).json()

    def standard(slug, model=None):
        return calibration.chars_per_token(model, slug).chars_per_token

    assert standard(project["slug"]) == 2.0
    assert standard(english["slug"]) == 2.5
    assert standard("a-project-that-is-gone") == 2.0  # the default language
    assert standard(english["slug"], "claude-haiku-4-5") == 3.5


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

    assert (before, estimate.word_tokens(1000)) == (3150, 3500)


def test_each_call_is_priced_by_itself():
    # 40 calls of 5,000 tokens: together above Haiku's long-prompt price, each far below
    model = "claude-haiku-5-5"

    cost = estimate.price(model, 40, 200_000, 40_000)

    each = pricing.cost_usd(model, input_tokens=5000, output_tokens=1000)
    assert cost == pytest.approx(40 * each)
    assert cost < pricing.cost_usd(model, input_tokens=200_000, output_tokens=40_000) / 4


def test_a_long_call_is_not_hidden_in_the_average():
    """Haiku 5.5 costs more above 100,000 tokens: one chapter of 150,000 and nine short ones."""
    model = "claude-haiku-5-5"
    requests = [(150_000, 1000), *[(5000, 1000)] * 9]

    found = estimate.figures(model, True, requests)

    long = pricing.cost_usd(model, batch=True, input_tokens=150_000, output_tokens=1000)
    short = pricing.cost_usd(model, batch=True, input_tokens=5000, output_tokens=1000)
    assert found == (model, True, 10, 195_000, 10_000, pytest.approx(long + 9 * short))
    assert found[-1] > estimate.price(model, 10, 195_000, 10_000, batch=True)
    assert estimate.figures(model, True, []) == (model, True, 0, 0, 0, 0)


@pytest.mark.parametrize("action", ["content_notes", "craft_batch", "review_batch"])
def test_batch_estimates_price_each_request(client, project, monkeypatch, action):
    """One very long chapter among short ones shows in every estimate over a whole book."""
    slug = project["slug"]
    haiku = "claude-haiku-5-5"
    for profile in ("content_notes", "craft", "book_review"):
        patch = {"profiles": {profile: {"model": haiku}}}
        assert client.patch("/api/costs/ai-profiles", json=patch).status_code == 200
    monkeypatch.setattr(review_chunks, "PART_WORDS", 1000)
    lengths = (60_000, *[200] * 6)
    for n, words in enumerate(lengths, start=1):
        chapters.create_chapter(slug, ChapterCreate(title=f"Kapitel {n}"))
        chapters.add_version(slug, n, "Licht " * words, "generated")

    found = estimate.estimate(slug, action)

    average = estimate.price(
        haiku, found.calls, found.input_tokens, found.output_tokens, batch=True
    )
    assert found.calls > 1 and found.cost_usd > average * 1.05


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


# profile, model, switch BOOKFORGE_PLAN_SHARES_CACHE, whether a draft can read the book block
LEFT_BEHIND = [
    ("draft", "claude-opus-5-5", False, True),
    ("autopilot_passage", "claude-opus-5-5", False, True),
    ("draft", "claude-opus-5-6", False, False),  # A cache belongs to one model
    ("clarify", "claude-opus-5-5", False, False),  # An answer schema starts the cache over
    ("scene_plan", "claude-opus-5-5", False, False),
    ("clarify", "claude-opus-5-5", True, True),
    ("scene_plan", "claude-opus-5-5", True, True),
    ("scene_plan", "claude-sonnet-5-5", True, False),
    ("autofix_propose", "claude-opus-5-5", True, False),
    ("entity_extraction", "claude-sonnet-5-5", True, False),
    (None, "claude-opus-5-5", True, False),  # From before M32: unknown, so not for sure
]


@pytest.mark.parametrize(("profile", "model", "switch", "read"), LEFT_BEHIND)
def test_only_a_call_without_a_schema_leaves_a_book_block_for_the_draft(
    client, project, monkeypatch, profile, model, switch, read
):
    monkeypatch.setattr(get_settings(), "bookforge_plan_shares_cache", switch)
    slug = project["slug"]
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Licht"})
    first = estimate.estimate(slug, "draft", 1).cost_usd

    call(slug, profile=profile, action="other", model=model)

    after = estimate.estimate(slug, "draft", 1).cost_usd
    system, *_ = pipeline.draft_parts(slug, 1, "")
    # Read at USD 0.20 instead of written for an hour at USD 8 per million
    saved = estimate.tokens(system[0]) * 7.8 / 1_000_000 if read else 0
    assert first - after == pytest.approx(saved)
