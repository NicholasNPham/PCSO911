"""
Sends PCSO911's error and manual-review alert emails through Microsoft Graph.

Replaces Outlook COM automation, which was unreliable on Windows Server 2022
(hidden OUTLOOK.EXE instances, "You are not connected", sign-in popups). An
Entra app with the Mail.Send application permission sends as SENDER_MAILBOX;
an Exchange application access policy limits it to that one mailbox.

The file keeps its old name so main.py, ftp_conn.py and ftp_operations.py
import send_error_email unchanged.

No attachments are sent. If that changes, Graph's inline fileAttachment caps
the whole request at about 3 MB; anything bigger needs an upload session.
"""

# Standard Library Imports
import functools
import re

# Third-party Imports
import msal
import requests

# Local Imports
from credential import load_credentials
from key import EMAIL_TO, EMAIL_CC, SENDER_MAILBOX

# CONSTANTS
MAIL_ITEM_SUBJECT = "PCSO911 ERROR!"
GRAPH_KEYS = ("graph_tenant_id", "graph_client_id", "graph_client_secret")
AUTHORITY_URL = "https://login.microsoftonline.com/{tenant_id}"
GRAPH_SCOPES = ["https://graph.microsoft.com/.default"]
SEND_MAIL_URL = "https://graph.microsoft.com/v1.0/users/{sender}/sendMail"
SEND_MAIL_ACCEPTED = 202
# (connect, read) seconds. Short enough that a dead network delays the run
# by under a minute per alert, not indefinitely.
GRAPH_TIMEOUT_SECONDS = (10, 30)
# Outlook accepted "a@x.com; b@x.com" in one field, so key.py values may hold
# several addresses in that form.
ADDRESS_SEPARATORS = re.compile(r"[;,]")

# FUNCTIONS
@functools.cache
def get_graph_app() -> msal.ConfidentialClientApplication:
    """
    Builds the msal client once per process and reuses it for every email.

    msal keeps the access token in this object's in-memory cache, so reusing
    it means one sign-in per run instead of one per email. If building it
    raises, nothing is cached and the next email tries again.

    Returns:
        msal.ConfidentialClientApplication: Client for the PCSO911 alert app.

    Raises:
        SystemProblem: If the Graph secrets are missing from Credential Manager.
        Exception: Whatever msal raises if the tenant cannot be reached.
    """
    graph = load_credentials(GRAPH_KEYS)
    return msal.ConfidentialClientApplication(
        client_id=graph["graph_client_id"],
        client_credential=graph["graph_client_secret"],
        authority=AUTHORITY_URL.format(tenant_id=graph["graph_tenant_id"]),
        timeout=GRAPH_TIMEOUT_SECONDS,
    )

def get_access_token(app: msal.ConfidentialClientApplication) -> str:
    """
    Gets a Graph token, from msal's cache while it is still valid.

    Args:
        app (msal.ConfidentialClientApplication): Client from get_graph_app.

    Returns:
        str: Bearer token for Graph.

    Raises:
        RuntimeError: If Entra refuses. The message carries msal's error code
                      and description only, never a token or the secret. An
                      expired client secret shows up here as an AADSTS error.
    """
    result = app.acquire_token_for_client(scopes=GRAPH_SCOPES)
    if "access_token" not in result:
        raise RuntimeError(
            f"Graph sign-in failed: {result.get('error')}: {result.get('error_description')}"
        )
    return result["access_token"]

def split_addresses(addresses: str) -> list[str]:
    """
    Splits a key.py address field into single addresses.

    Args:
        addresses (str): One address, or several separated by ; or ,.

    Returns:
        list[str]: Addresses with whitespace trimmed and blanks dropped.
    """
    return [part.strip() for part in ADDRESS_SEPARATORS.split(addresses) if part.strip()]

def build_message(subject: str, body: str, to: str, cc: str) -> dict:
    """
    Builds the JSON body for Graph's sendMail.

    Args:
        subject (str): Email subject.
        body (str): Plain-text email body.
        to (str): Recipient address field, as in key.py.
        cc (str): CC address field, as in key.py. May be empty.

    Returns:
        dict: {"message": ...} ready to post to sendMail.
    """
    return {
        "message": {
            "subject": subject,
            "body": {"contentType": "Text", "content": body},
            "toRecipients": [{"emailAddress": {"address": a}} for a in split_addresses(to)],
            "ccRecipients": [{"emailAddress": {"address": a}} for a in split_addresses(cc)],
        }
    }

def post_send_mail(token: str, message: dict) -> None:
    """
    Posts one message to Graph as SENDER_MAILBOX.

    Args:
        token (str): Bearer token from get_access_token.
        message (dict): Body from build_message.

    Returns:
        None

    Raises:
        requests.RequestException: On a network failure or timeout.
        RuntimeError: If Graph answers with anything but 202 Accepted. The
                      message carries Graph's error code and text, which do
                      not include the token.
    """
    response = requests.post(
        SEND_MAIL_URL.format(sender=SENDER_MAILBOX),
        headers={"Authorization": f"Bearer {token}"},
        json=message,
        timeout=GRAPH_TIMEOUT_SECONDS,
    )
    if response.status_code != SEND_MAIL_ACCEPTED:
        try:
            error = response.json().get("error", {})
            detail = f"{error.get('code')}: {error.get('message')}"
        except ValueError:
            detail = response.text[:200]
        raise RuntimeError(f"Graph sendMail returned {response.status_code}: {detail}")

def send_error_email(error_in_body: str) -> None:
    """
    Creates and sends an error notification email via Microsoft Graph.

    Never raises. An alert that cannot be sent is printed, which lands in
    the run log, and the run carries on.

    Args:
        error_in_body (str): Error message to include in the email body.

    Returns:
        None
    """
    try:
        token = get_access_token(get_graph_app())
        message = build_message(MAIL_ITEM_SUBJECT, error_in_body, EMAIL_TO, EMAIL_CC)
        post_send_mail(token, message)
    except Exception as send_error_email_error:
        print(f"Failed to send error email: {send_error_email_error}")
        print(f"Original error: {error_in_body}")

if __name__ == "__main__":
    send_error_email("TEST: ftp_outlook_error.py is working correctly.")
