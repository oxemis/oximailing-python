from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from conftest import MockApi, json_body, query, raises_reason, route
from oximailing import (
    Attachment,
    CapacityCheck,
    InlineAttachment,
    Message,
    OxiMailingClient,
    OxiMailingError,
    Recipient,
)
from oximailing._paris import PARIS


def message() -> Message:
    return Message(sender="news@example.com", subject="Hello {{Name}}", html_message="<p>Hi {{Name}}</p>")


def ok_answer() -> dict[str, Any]:
    return {
        "SendingId": 123456,
        "Blocked": {"Filtered": [{"Email": "blocked@example.com", "Token": "t2"}], "Invalid": []},
        "OK": [{"Email": "jane@example.com", "Token": "t1"}],
    }


def test_send_serializes_the_message(api: MockApi, client: OxiMailingClient) -> None:
    api.json(ok_answer())
    msg = (
        message()
        .add_recipient_email("jane@example.com", "Jane")
        .add_cc("cc@example.com")
        .add_bcc("bcc1@example.com")
        .add_bcc("bcc2@example.com")
        .add_reply_to("reply@example.com")
        .add_custom_header("X-Ref", "42")
    )
    msg.sender_name = "Example"
    msg.campaign_name = "Welcome"
    msg.track_emails = True
    msg.tracking_account_id = "trk2"
    msg.scheduled_datetime = datetime(2026, 12, 1, 10, 0, tzinfo=PARIS)

    sending = client.send_api.send(msg)

    request = api.last
    assert route(request) == ("POST", "/send")
    body = json_body(request)
    assert body["Options"] == {
        "TrackingAccountId": "trk2",
        "CampaignName": "Welcome",
        "TrackEmails": True,
        "AllowDuplicates": False,
        "ScheduledDateTime": "2026-12-01T10:00:00+01:00",
        "CC": "cc@example.com",
        "BCC": "bcc1@example.com;bcc2@example.com",
    }
    assert body["Message"] == {
        "From": "news@example.com",
        "Format": "html",
        "HTML": "<p>Hi {{Name}}</p>",
        "Text": "",
        "Subject": "Hello {{Name}}",
        "FromName": "Example",
        "ReplyTo": "reply@example.com",
        "Headers": [{"Name": "X-Ref", "Value": "42"}],
    }
    assert body["Recipients"] == [{"Email": "jane@example.com", "Name": "Jane"}]

    assert sending.sending_id == 123456
    assert sending.has_sending_id
    assert sending.ok_emails == ["jane@example.com"]
    assert sending.ok[0].token == "t1"
    assert sending.filtered_emails == ["blocked@example.com"]
    assert sending.invalid == ()


def test_naive_scheduled_date_is_local_time(api: MockApi, client: OxiMailingClient) -> None:
    api.json(ok_answer())
    naive = datetime(2026, 12, 1, 10, 0, 0, 123456)
    msg = message().add_recipient_email("jane@example.com")
    msg.scheduled_datetime = naive
    client.send_api.send(msg)
    sent = json_body(api.last)["Options"]["ScheduledDateTime"]
    assert sent == naive.astimezone().replace(microsecond=0).isoformat()
    assert datetime.fromisoformat(sent).utcoffset() is not None


def test_recipient_fields_do_not_leak_to_the_next_recipient(api: MockApi, client: OxiMailingClient) -> None:
    first = Recipient(email="jane@example.com", name="Jane", meta_data={"Name": "Jane"}, token="ID1")
    second = Recipient(email="joe@example.com")
    api.json(ok_answer())
    client.send_api.send(message().add_recipient(first).add_recipient(second))
    recipients = json_body(api.last)["Recipients"]
    assert recipients[0] == {"Email": "jane@example.com", "Name": "Jane", "MetaData": {"Name": "Jane"}, "Token": "ID1"}
    assert recipients[1] == {"Email": "joe@example.com"}


def test_sender_name_is_optional(api: MockApi, client: OxiMailingClient) -> None:
    api.json(ok_answer())
    client.send_api.send(message().add_recipient_email("jane@example.com"))
    assert "FromName" not in json_body(api.last)["Message"]


def test_new_options(api: MockApi, client: OxiMailingClient) -> None:
    api.json(ok_answer())
    msg = message().add_recipient_email("jane@example.com")
    msg.use_blacklist = False
    msg.new_sending = True
    msg.allow_duplicates = True
    msg.tracking_consent_custom_link = "https://www.example.com/consent?email={{email}}"
    client.send_api.send(msg)
    options = json_body(api.last)["Options"]
    assert options["UseBlacklist"] is False
    assert options["NewSending"] is True
    assert options["AllowDuplicates"] is True
    assert options["TrackingConsentCustomLink"] == "https://www.example.com/consent?email={{email}}"


def test_text_format(api: MockApi, client: OxiMailingClient) -> None:
    api.json(ok_answer())
    msg = Message(sender="a@example.com", subject="s", txt_message="Hello", format=Message.MESSAGE_FORMAT_TXT)
    client.send_api.send(msg.add_recipient_email("jane@example.com"))
    assert json_body(api.last)["Message"]["Format"] == "txt"
    with raises_reason(OxiMailingError.REASON_INVALID_ARGUMENT):
        Message(format="pdf").to_api_dict()
    with raises_reason(OxiMailingError.REASON_INVALID_ARGUMENT):
        client.send_api.send_json({"Message": {1, 2}})  # not encodable as JSON


def test_send_to_a_list(api: MockApi, client: OxiMailingClient) -> None:
    api.json(ok_answer())
    client.send_api.send(message().set_list(45, "{{FirstName}} {{LastName}}"))
    body = json_body(api.last)
    assert body["List"] == {"ListId": 45, "Name": "{{FirstName}} {{LastName}}"}
    assert "Recipients" not in body


def test_list_and_recipients_are_exclusive(client: OxiMailingClient) -> None:
    with raises_reason(OxiMailingError.REASON_INVALID_ARGUMENT):
        client.send_api.send(message().set_list(45).add_recipient_email("jane@example.com"))


def test_tracking_consent_and_recipient_attachments(api: MockApi, client: OxiMailingClient) -> None:
    recipient = Recipient(email="jane@example.com", meta_data={"Name": "Jane"}, tracking_consent=False)
    recipient.attachments.append(Attachment.from_content(b"%PDF-1.4", "invoice.pdf", "application/pdf"))
    api.json(ok_answer())
    msg = message().add_recipient(recipient)
    msg.attachments.append(Attachment.from_content("hello", "readme.txt", "text/plain"))
    msg.inline_attachments.append(InlineAttachment.from_content(b"PNG", "logo.png", "image/png", "logo"))
    client.send_api.send(msg)

    body = json_body(api.last)
    assert body["Recipients"][0] == {
        "Email": "jane@example.com",
        "MetaData": {"Name": "Jane", "trackingConsent": False},
        "Attachments": [
            {
                "ContentType": "application/pdf",
                "FileName": "invoice.pdf",
                "B64Content": base64.b64encode(b"%PDF-1.4").decode(),
            }
        ],
    }
    assert body["Message"]["Attachments"] == [
        {"ContentType": "text/plain", "FileName": "readme.txt", "B64Content": base64.b64encode(b"hello").decode()}
    ]
    assert body["Message"]["InlineAttachments"] == [
        {
            "ContentType": "image/png",
            "FileName": "logo.png",
            "B64Content": base64.b64encode(b"PNG").decode(),
            "CID": "logo",
        }
    ]
    # The consent is added to the request, not to the metadata of the recipient
    assert recipient.meta_data == {"Name": "Jane"}


def test_attachments_from_files(api: MockApi, client: OxiMailingClient, tmp_path: Path) -> None:
    file = tmp_path / "doc.pdf"
    file.write_bytes(b"file content")
    msg = message().add_recipient_email("jane@example.com")
    msg.add_attachment(file)
    msg.add_attachment(str(file), "other.bin", "application/x-custom")
    msg.add_inline_attachment(file, "img1", "img.txt", "text/plain")
    msg.add_inline_attachment(file)
    recipient = Recipient(email="joe@example.com").add_attachment(file)
    msg.add_recipient(recipient)
    api.json(ok_answer())
    client.send_api.send(msg)

    body = json_body(api.last)
    first, second = body["Message"]["Attachments"]
    assert first == {
        "ContentType": "application/pdf",
        "FileName": "doc.pdf",
        "B64Content": base64.b64encode(b"file content").decode(),
    }
    assert second["FileName"] == "other.bin" and second["ContentType"] == "application/x-custom"
    inline = body["Message"]["InlineAttachments"]
    assert inline[0]["CID"] == "img1"
    assert inline[1]["CID"] != "" and inline[1]["CID"] == msg.inline_attachments[1].cid
    assert body["Recipients"][1]["Attachments"][0]["FileName"] == "doc.pdf"


def test_unknown_extension_and_missing_files(tmp_path: Path) -> None:
    file = tmp_path / "data.zzzunknown"
    file.write_bytes(b"x")
    assert Attachment.from_file(file).content_type == "application/octet-stream"
    with raises_reason(OxiMailingError.REASON_FILE_NOT_FOUND):
        Message().add_attachment(tmp_path / "missing.pdf")
    with raises_reason(OxiMailingError.REASON_FILE_NOT_FOUND):
        InlineAttachment.from_file(tmp_path / "missing.png")
    # A file deleted before the sending: OxiMailingError when it is read
    attachment = Attachment.from_file(file)
    file.unlink()
    with raises_reason(OxiMailingError.REASON_FILE_NOT_FOUND):
        attachment.read()


def test_unreadable_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    file = tmp_path / "locked.pdf"
    file.write_bytes(b"x")
    attachment = Attachment.from_file(file)

    def denied(*args: object, **kwargs: object) -> None:
        raise PermissionError("denied")

    monkeypatch.setattr("oximailing.message.open", denied, raising=False)
    with raises_reason(OxiMailingError.REASON_INVALID_FILE):
        attachment.read()


def test_sending_without_accepted_recipient(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"Blocked": {"Filtered": [], "Invalid": [{"Email": "bad@@example.com", "Token": ""}]}})
    sending = client.send_api.send(message().add_recipient_email("bad@@example.com"))
    assert not sending.has_sending_id
    assert sending.sending_id == 0
    assert sending.ok == ()
    assert sending.invalid_emails == ["bad@@example.com"]


def test_blocked_addresses_as_strings(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"SendingId": 1, "OK": ["jane@example.com"], "blocked": {"filtered": ["x@example.com"]}})
    sending = client.send_api.send(message().add_recipient_email("jane@example.com"))
    assert sending.ok_emails == ["jane@example.com"]
    assert sending.filtered_emails == ["x@example.com"]


def test_send_multiple(api: MockApi, client: OxiMailingClient) -> None:
    api.json([ok_answer(), {"SendingId": 2, "Blocked": {"Filtered": [], "Invalid": []}, "OK": []}])
    results = client.send_api.send_multiple(
        [message().add_recipient_email("jane@example.com"), message().add_recipient_email("joe@example.com")]
    )
    assert [r.sending_id for r in results] == [123456, 2]
    body = json_body(api.last)
    assert isinstance(body, list) and len(body) == 2
    assert client.send_api.send_multiple([]) == []


def test_send_json(api: MockApi, client: OxiMailingClient) -> None:
    api.json(ok_answer())
    raw = '{"Message": {"From": "news@example.com"}, "Recipients": [{"Email": "jane@example.com"}]}'
    assert client.send_api.send_json(raw).sending_id == 123456
    assert api.last.content == raw.encode()

    api.json([ok_answer(), ok_answer()])
    assert len(client.send_api.send_json_multiple([{"Message": {}}, {"Message": {}}])) == 2

    api.json([])
    with raises_reason(OxiMailingError.REASON_INVALID_RESPONSE):
        client.send_api.send_json({"Message": {}})


def test_data_quality_error(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"Code": 406, "Message": "Data quality is too bad.", "Reason": "DATA_QUALITY", "Details": ["x"]}, 406)
    with pytest.raises(OxiMailingError) as info:
        client.send_api.send(message().add_recipient_email("jane@example.com"))
    assert info.value.code == 406
    assert info.value.reason == OxiMailingError.REASON_DATA_QUALITY
    assert info.value.details == ["x"]


def test_check_capacity(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "CanSend": False,
            "Reason": "NOT_ENOUGH_CREDIT_DAY",
            "FailedIndex": 0,
            "Details": [
                {
                    "NbMails": 5000,
                    "Date": "2026-09-01T10:00:00+02:00",
                    "Available": -1,
                    "SubscriptionPeriod": {"Start": "2026-08-15", "End": "2026-09-14"},
                    "DailyLimit": 20000,
                    "DailyUsed": 18000,
                    "DailyRemaining": 2000,
                }
            ],
        }
    )
    when = datetime(2026, 9, 1, 10, 0, tzinfo=timezone(timedelta(hours=2)))
    check = client.send_api.check_capacity(5000, when)
    assert route(api.last) == ("POST", "/send/check")
    assert json_body(api.last) == {"NbMails": 5000, "ScheduledDateTime": "2026-09-01T10:00:00+02:00"}
    assert not check.can_send
    assert check.reason == CapacityCheck.REASON_NOT_ENOUGH_CREDIT_DAY
    assert check.failed_index == 0
    detail = check.details[0]
    assert detail.available == -1
    assert detail.daily_remaining == 2000
    assert detail.max_per_sending == -1, "Missing limits mean no limit."
    assert detail.subscription_period_end is not None and detail.subscription_period_end.isoformat() == "2026-09-14"
    assert detail.date == when

    api.json({"CanSend": True, "Reason": None, "FailedIndex": None, "Details": []})
    assert client.send_api.check_capacities([600, (600, None)]).can_send
    assert json_body(api.last) == [{"NbMails": 600}, {"NbMails": 600}]

    with raises_reason(OxiMailingError.REASON_INVALID_ARGUMENT):
        client.send_api.check_capacities([])


def test_scheduled_sendings(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        [
            {
                "SendingId": "77",
                "ScheduledDateTime": "2026-12-01T10:00:00+01:00",
                "NbMails": 10,
                "Subject": "Hello",
                "From": "news@example.com",
                "Campaign": None,
            }
        ]
    )
    scheduled = client.send_api.get_scheduled()
    assert route(api.last) == ("GET", "/scheduled")
    assert scheduled[0].sending_id == 77
    assert scheduled[0].campaign == ""
    assert scheduled[0].nb_mails == 10
    assert scheduled[0].sender == "news@example.com"

    api.ok()
    client.send_api.delete_scheduled(77)
    assert route(api.last) == ("DELETE", "/scheduled")
    assert query(api.last) == {"sendingid": "77"}

    api.no_content()
    assert client.send_api.get_scheduled() == []
