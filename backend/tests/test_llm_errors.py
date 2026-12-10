import anthropic
import httpx
import pytest

from app.errors import AppError
from app.llm.client import _translate_errors

CREDITS = (
    "Your credit balance is too low to access the Anthropic API. "
    "Please go to Plans & Billing to upgrade or purchase credits."
)


def _api_error(status: int, message: str):
    response = httpx.Response(status, request=httpx.Request("POST", "https://api.anthropic.com"))
    return anthropic.APIStatusError(
        message, response=response, body={"error": {"message": message}}
    )


@pytest.mark.parametrize(
    "status, message, http_status, detail",
    [
        # Exhausted prepaid credits come as a plain 400 invalid_request_error
        (400, CREDITS, 402, {"code": "llm.credits_exhausted", "params": {}}),
        (529, "Overloaded", 503, {"code": "llm.overloaded", "params": {}}),
        # Other status errors keep the generic code
        (
            400,
            "messages: field required",
            502,
            {"code": "llm.api_error", "params": {"status": 400}},
        ),
    ],
)
def test_status_errors_map_to_codes(status, message, http_status, detail):
    with pytest.raises(AppError) as raised, _translate_errors("claude-opus-5-5"):
        raise _api_error(status, message)

    assert raised.value.status_code == http_status
    assert raised.value.detail == detail
