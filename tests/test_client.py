from __future__ import annotations

import base64
import platform
import re
from pathlib import Path

import httpx
import pytest

import oximailing
from conftest import MockApi, route
from oximailing import OxiMailingClient, OxiMailingError, __version__


def test_standard_basic_authentication_and_user_agent(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"CompanyName": "Example"})
    client.user_api.get_user()

    request = api.last
    assert request.headers["Authorization"] == "Basic " + base64.b64encode(b"login:password").decode()
    assert request.headers["User-Agent"] == f"oximailing-python/{__version__} (Python {platform.python_version()})"
    assert request.headers["Accept"] == "application/json"
    assert str(request.url) == "https://api.oximailing.com/user"
    assert client.base_url == "https://api.oximailing.com"
    assert client.user_agent == request.headers["User-Agent"]


def test_version_is_in_the_changelog_and_the_package() -> None:
    root = Path(__file__).parent.parent
    assert f"## [{__version__}]" in (root / "CHANGELOG.md").read_text(encoding="utf-8")
    assert oximailing.__version__ == "1.0.0"


def test_options(api: MockApi) -> None:
    client = api.client(base_url="https://api.example.com/", user_agent="MyApp/2.0")
    api.json({"CompanyName": "Example"})
    client.user_api.get_user()
    assert str(api.last.url) == "https://api.example.com/user"
    assert api.last.headers["User-Agent"].endswith(" MyApp/2.0")


@pytest.mark.parametrize(
    "options",
    [
        {"timeout": 0},
        {"timeout": "3"},
        {"connect_timeout": -1},
        {"max_retries": -1},
        {"max_retries": True},
        {"base_url": ""},
    ],
)
def test_invalid_options_raise_type_error(options: dict[str, object]) -> None:
    with pytest.raises(TypeError):
        OxiMailingClient("login", "password", **options)  # type: ignore[arg-type]


def test_transport_and_http_client_are_exclusive() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(200))
    with pytest.raises(TypeError):
        OxiMailingClient("l", "p", transport=transport, http_client=httpx.Client())


def test_own_http_client_gets_the_headers_and_is_not_closed() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"CompanyName": "Example"})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    with OxiMailingClient("login", "password", http_client=http) as client:
        assert client.user_api.get_user().company_name == "Example"
    assert seen[0].headers["Authorization"].startswith("Basic ")
    assert not http.is_closed
    http.close()


def test_components_share_one_transport(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"CompanyName": "Example"})
    api.json({"OK": [], "PENDING": []})
    client.user_api.get_user()
    client.senders_api.get_senders()
    assert len(api.requests) == 2
    assert client.user_api._transport is client.cloud_api._transport


def test_retries_on_too_many_requests(api: MockApi) -> None:
    client = api.client(max_retries=2)
    api.json({"Code": 429, "Message": "Too many requests"}, 429, {"Retry-After": "0"})
    api.json({"Code": 429, "Message": "Too many requests"}, 429, {"Retry-After": "0"})
    api.json({"CompanyName": "Example"})
    assert client.user_api.get_user().company_name == "Example"
    assert len(api.requests) == 3


def test_retry_after_is_honoured(api: MockApi, monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []
    monkeypatch.setattr("oximailing._transport.time.sleep", waits.append)
    client = api.client(max_retries=3)
    api.json({"Code": 429}, 429, {"Retry-After": "2"})
    api.json({"Code": 429}, 429, {"Retry-After": "120"})  # capped at 30 s
    api.json({"Code": 429}, 429)  # no header: 1 s, 2 s, 3 s...
    api.json({"CompanyName": "Example"})
    client.user_api.get_user()
    assert waits == [2.0, 30.0, 3.0]


def test_too_many_requests_after_retries(api: MockApi) -> None:
    client = api.client(max_retries=1)
    api.json({"Code": 429, "Message": "Too many requests"}, 429, {"Retry-After": "0"})
    api.json({"Code": 429, "Message": "Too many requests"}, 429, {"Retry-After": "0"})
    with pytest.raises(OxiMailingError) as info:
        client.user_api.get_user()
    assert info.value.code == 429
    assert info.value.http_status == 429
    assert info.value.message == "Too many requests"
    assert info.value.reason is None, "No reason of the API: no reason invented by the library."
    assert len(api.requests) == 2


def test_network_error_becomes_oximailing_error(api: MockApi, client: OxiMailingClient) -> None:
    api.error(httpx.ConnectError("Could not resolve host"))
    with pytest.raises(OxiMailingError) as info:
        client.user_api.get_user()
    error = info.value
    assert error.code == 0
    assert error.http_status is None
    assert error.is_network_error
    assert error.reason is None
    assert isinstance(error.__cause__, httpx.ConnectError)
    assert "Could not resolve host" in str(error)


def test_timeout_is_a_network_error(api: MockApi, client: OxiMailingClient) -> None:
    api.error(httpx.ReadTimeout("timed out"))
    with pytest.raises(OxiMailingError) as info:
        client.user_api.get_user()
    assert info.value.is_network_error
    assert isinstance(info.value.__cause__, httpx.TimeoutException)


def test_api_error_keeps_reason_and_details(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "Code": 400,
            "Message": "Unknown merge fields: {{Name}}.",
            "Reason": "UNKNOWN_MERGE_FIELDS",
            "Details": [{"Field": "Name", "MissingFor": 2}],
        },
        400,
    )
    with pytest.raises(OxiMailingError) as info:
        client.user_api.get_user()
    error = info.value
    assert error.code == 400
    assert error.message == "Unknown merge fields: {{Name}}."
    assert str(error) == error.message
    assert error.reason == OxiMailingError.REASON_UNKNOWN_MERGE_FIELDS
    assert error.details == [{"Field": "Name", "MissingFor": 2}]
    assert error.response_body is not None and "UNKNOWN_MERGE_FIELDS" in error.response_body
    assert not error.is_network_error


def test_error_keys_are_read_without_case(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"code": 401, "message": "Invalid token", "reason": "TOKEN_INVALID"}, 401)
    with pytest.raises(OxiMailingError) as info:
        client.user_api.get_user()
    assert info.value.message == "Invalid token"
    assert info.value.reason == "TOKEN_INVALID"


def test_error_without_json_body(api: MockApi, client: OxiMailingClient) -> None:
    api.raw("<html>Bad gateway</html>", 502)
    with pytest.raises(OxiMailingError) as info:
        client.user_api.get_user()
    assert info.value.code == 502
    assert info.value.message == "Bad Gateway"
    assert info.value.reason is None


def test_invalid_json_answer(api: MockApi, client: OxiMailingClient) -> None:
    api.raw("not json")
    with pytest.raises(OxiMailingError) as info:
        client.user_api.get_user()
    assert info.value.code == OxiMailingError.CODE_INVALID_JSON == 666
    assert info.value.reason == OxiMailingError.REASON_INVALID_RESPONSE
    assert info.value.http_status == 200
    assert info.value.response_body == "not json"


def test_empty_json_array_is_an_answer_not_an_error(api: MockApi, client: OxiMailingClient) -> None:
    api.json([])
    assert client.lists_api.get_lists() == []


def test_no_content_gives_empty_results(api: MockApi, client: OxiMailingClient) -> None:
    api.no_content()
    assert client.complaints_api.get_complaints() == []
    api.no_content()
    assert client.callbacks_api.get_callback() is None
    api.raw("")  # 200 with an empty body
    assert client.send_api.get_scheduled() == []


def test_repr_of_the_error_and_the_routes(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"Message": "Not found"}, 404)
    with pytest.raises(OxiMailingError) as info:
        client.domains_api.get_domains()
    assert re.match(r"OxiMailingError\('Not found', code=404", repr(info.value))
    assert route(api.last) == ("GET", "/domains")
