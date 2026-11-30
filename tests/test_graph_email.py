"""send_error_email through Graph, with msal, requests and Credential Manager all replaced, so no test touches the network."""

# Standard Library Imports
from collections.abc import Iterator

# Third-party Imports
import pytest
import requests

# Local Imports
import ftp_outlook_error
from exceptions import SystemProblem

FAKE_SECRET = "fake-secret-value"
FAKE_TOKEN = "fake-token-value"
FAKE_CREDENTIALS = {
    "graph_tenant_id": "fake-tenant",
    "graph_client_id": "fake-client",
    "graph_client_secret": FAKE_SECRET,
}
EXPECTED_URL = "https://graph.microsoft.com/v1.0/users/sender@example.invalid/sendMail"


class FakeApp:
    """Stands in for msal.ConfidentialClientApplication and records how it is built and used."""

    instances: list["FakeApp"] = []
    token_result: dict = {"access_token": FAKE_TOKEN}

    def __init__(self, **kwargs: object) -> None:
        """
        Records the constructor arguments.

        Args:
            **kwargs (object): What ftp_outlook_error passed to msal.

        Returns:
            None
        """
        self.kwargs = kwargs
        self.token_calls = 0
        FakeApp.instances.append(self)

    def acquire_token_for_client(self, scopes: list[str]) -> dict:
        """
        Returns the configured token result and counts the call.

        Args:
            scopes (list[str]): Requested scopes.

        Returns:
            dict: FakeApp.token_result.
        """
        self.scopes = scopes
        self.token_calls += 1
        return FakeApp.token_result


class FakeResponse:
    """Stands in for a requests.Response."""

    def __init__(self, status_code: int, body: object = None, text: str = "") -> None:
        """
        Holds a status code and a JSON body, or raw text when body is None.

        Args:
            status_code (int): HTTP status to report.
            body (object): Value json() returns; None makes json() fail.
            text (str): Raw body text.

        Returns:
            None
        """
        self.status_code = status_code
        self.body = body
        self.text = text

    def json(self) -> object:
        """
        Returns the JSON body.

        Returns:
            object: The body given to the constructor.

        Raises:
            ValueError: If there was no JSON body, as requests does.
        """
        if self.body is None:
            raise ValueError("not JSON")
        return self.body


@pytest.fixture(autouse=True)
def fake_graph(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[dict]]:
    """
    Replaces msal, requests.post and Credential Manager for every test.

    requests.post answers 202 and records each call. The msal client cache is
    cleared before and after so no test sees another's client.

    Args:
        monkeypatch (MonkeyPatch): pytest's monkeypatch fixture.

    Yields:
        list[dict]: One entry per requests.post call, with its arguments.
    """
    posts: list[dict] = []

    def fake_post(url: str, **kwargs: object) -> FakeResponse:
        """Records the call and accepts it."""
        posts.append({"url": url, **kwargs})
        return FakeResponse(202)

    FakeApp.instances = []
    FakeApp.token_result = {"access_token": FAKE_TOKEN}
    monkeypatch.setattr(ftp_outlook_error.msal, "ConfidentialClientApplication", FakeApp)
    monkeypatch.setattr(ftp_outlook_error.requests, "post", fake_post)
    monkeypatch.setattr(ftp_outlook_error, "load_credentials", lambda keys: dict(FAKE_CREDENTIALS))
    ftp_outlook_error.get_graph_app.cache_clear()
    yield posts
    ftp_outlook_error.get_graph_app.cache_clear()


def test_sends_to_and_cc_as_sender(fake_graph: list[dict]) -> None:
    """One send posts the right URL, token, timeout and recipients."""
    ftp_outlook_error.send_error_email("something broke")

    assert len(fake_graph) == 1
    post = fake_graph[0]
    assert post["url"] == EXPECTED_URL
    assert post["headers"] == {"Authorization": f"Bearer {FAKE_TOKEN}"}
    assert post["timeout"] == ftp_outlook_error.GRAPH_TIMEOUT_SECONDS
    message = post["json"]["message"]
    assert message["subject"] == "PCSO911 ERROR!"
    assert message["body"] == {"contentType": "Text", "content": "something broke"}
    assert message["toRecipients"] == [{"emailAddress": {"address": "nobody@example.invalid"}}]
    assert message["ccRecipients"] == [{"emailAddress": {"address": "nobody@example.invalid"}}]


def test_msal_built_with_tenant_and_timeout(fake_graph: list[dict]) -> None:
    """The client uses the tenant's authority, the Graph default scope and a timeout."""
    ftp_outlook_error.send_error_email("x")

    app = FakeApp.instances[0]
    assert app.kwargs["client_id"] == "fake-client"
    assert app.kwargs["client_credential"] == FAKE_SECRET
    assert app.kwargs["authority"] == "https://login.microsoftonline.com/fake-tenant"
    assert app.kwargs["timeout"] == ftp_outlook_error.GRAPH_TIMEOUT_SECONDS
    assert app.scopes == ["https://graph.microsoft.com/.default"]


def test_client_reused_across_emails(fake_graph: list[dict]) -> None:
    """Two emails build one msal client, so msal's token cache is reused."""
    ftp_outlook_error.send_error_email("first")
    ftp_outlook_error.send_error_email("second")

    assert len(FakeApp.instances) == 1
    assert FakeApp.instances[0].token_calls == 2
    assert len(fake_graph) == 2


def test_sign_in_refused_is_printed_not_raised(fake_graph: list[dict], capsys: pytest.CaptureFixture) -> None:
    """An Entra refusal, such as an expired secret, is printed and nothing is posted."""
    FakeApp.token_result = {"error": "invalid_client", "error_description": "AADSTS7000222: secret expired"}

    ftp_outlook_error.send_error_email("original problem")

    out = capsys.readouterr().out
    assert "invalid_client" in out
    assert "AADSTS7000222" in out
    assert "Original error: original problem" in out
    assert fake_graph == []


def test_graph_error_status_is_printed_not_raised(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    """A non-202 answer is printed with Graph's code, and nothing raises."""
    body = {"error": {"code": "ErrorAccessDenied", "message": "Access is denied."}}
    monkeypatch.setattr(ftp_outlook_error.requests, "post", lambda url, **kwargs: FakeResponse(403, body))

    ftp_outlook_error.send_error_email("original problem")

    out = capsys.readouterr().out
    assert "403" in out
    assert "ErrorAccessDenied" in out
    assert "Original error: original problem" in out


def test_non_json_error_body_is_printed(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    """A gateway error page instead of JSON still produces a readable message."""
    monkeypatch.setattr(
        ftp_outlook_error.requests, "post", lambda url, **kwargs: FakeResponse(502, None, "Bad Gateway")
    )

    ftp_outlook_error.send_error_email("x")

    out = capsys.readouterr().out
    assert "502" in out
    assert "Bad Gateway" in out


def test_timeout_is_printed_not_raised(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    """A network timeout is printed and the caller carries on."""
    def timing_out(url: str, **kwargs: object) -> FakeResponse:
        """Fails the way a dead network does."""
        raise requests.Timeout("read timed out")

    monkeypatch.setattr(ftp_outlook_error.requests, "post", timing_out)

    ftp_outlook_error.send_error_email("original problem")

    out = capsys.readouterr().out
    assert "read timed out" in out
    assert "Original error: original problem" in out


def test_missing_credentials_printed_and_retried(monkeypatch: pytest.MonkeyPatch, fake_graph: list[dict], capsys: pytest.CaptureFixture) -> None:
    """Missing secrets are printed, and a failed build is not cached, so the next email tries again."""
    def missing(keys: object) -> dict:
        """Fails the way load_credentials does on an empty Credential Manager."""
        raise SystemProblem("Credential Manager has no PCSO911/graph_client_secret")

    monkeypatch.setattr(ftp_outlook_error, "load_credentials", missing)
    ftp_outlook_error.send_error_email("first")
    assert "graph_client_secret" in capsys.readouterr().out
    assert fake_graph == []

    monkeypatch.setattr(ftp_outlook_error, "load_credentials", lambda keys: dict(FAKE_CREDENTIALS))
    ftp_outlook_error.send_error_email("second")
    assert len(fake_graph) == 1


def test_secret_and_token_never_printed(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    """A failed send after a good sign-in prints neither the client secret nor the token."""
    body = {"error": {"code": "ErrorAccessDenied", "message": "Access is denied."}}
    monkeypatch.setattr(ftp_outlook_error.requests, "post", lambda url, **kwargs: FakeResponse(403, body))

    ftp_outlook_error.send_error_email("x")

    out = capsys.readouterr().out
    assert FAKE_SECRET not in out
    assert FAKE_TOKEN not in out


@pytest.mark.parametrize(
    ("field", "expected"),
    [
        ("a@example.invalid", ["a@example.invalid"]),
        ("a@example.invalid; b@example.invalid", ["a@example.invalid", "b@example.invalid"]),
        ("a@example.invalid,b@example.invalid;", ["a@example.invalid", "b@example.invalid"]),
        ("", []),
    ],
)
def test_split_addresses(field: str, expected: list[str]) -> None:
    """Outlook-style address fields split into single addresses, blanks dropped."""
    assert ftp_outlook_error.split_addresses(field) == expected
