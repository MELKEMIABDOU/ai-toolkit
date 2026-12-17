import httpx
import pytest

from ai_toolkit.core.llm.http import ProviderError, post_json


def client(*responses: httpx.Response | Exception) -> tuple[httpx.Client, list[int]]:
    """Client factice qui renvoie les réponses dans l'ordre et compte les appels."""
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        answer = responses[len(calls) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    return httpx.Client(base_url="http://test", transport=httpx.MockTransport(handler)), calls


def test_retries_temporary_errors_then_succeeds() -> None:
    c, calls = client(
        httpx.Response(503),
        httpx.ReadTimeout("lent"),
        httpx.Response(200, json={"ok": True}),
    )

    assert post_json(c, "/x", {}, retry_delay=0) == {"ok": True}
    assert len(calls) == 3


def test_definitive_error_is_not_retried_and_keeps_the_message() -> None:
    c, calls = client(httpx.Response(404, text="model is no longer available"))

    with pytest.raises(ProviderError, match=r"404.*no longer available"):
        post_json(c, "/x", {}, retry_delay=0)
    assert len(calls) == 1


def test_gives_up_after_all_attempts() -> None:
    c, calls = client(httpx.Response(503), httpx.Response(503), httpx.Response(503))

    with pytest.raises(ProviderError, match=r"503.*essai 3/3"):
        post_json(c, "/x", {}, retry_delay=0)
    assert len(calls) == 3
