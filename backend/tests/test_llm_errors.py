import anthropic
import httpx
import pytest

from app.errors import AppError
from app.llm.client import _translate_errors, status_error


def _api_error(cls, status: int, message: str):
    response = httpx.Response(status, request=httpx.Request("POST", "https://api.anthropic.com"))
    return cls(message, response=response, body={"error": {"message": message}})


def test_low_credit_balance_maps_to_credits_exhausted():
    exc = _api_error(
        anthropic.BadRequestError,
        400,
        "Your credit balance is too low to access the Anthropic API. "
        "Please go to Plans & Billing to upgrade or purchase credits.",
    )
    with pytest.raises(AppError) as raised, _translate_errors("claude-opus-5-5"):
        raise exc

    assert raised.value.status_code == 402
    assert raised.value.detail == {"code": "llm.credits_exhausted", "params": {}}


def test_overloaded_maps_to_overloaded():
    assert status_error(529, "Overloaded").detail["code"] == "llm.overloaded"


def test_other_status_errors_keep_generic_code():
    error = status_error(400, "messages: field required")
    assert error.detail == {"code": "llm.api_error", "params": {"status": 400}}
