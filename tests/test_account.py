from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from conftest import MockApi, form, query, route
from oximailing import OxiMailingClient, TrackingAccount, User


def test_get_user_reads_every_field(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "CompanyName": "Example Inc.",
            "Credits": "1500",
            "AICredits": 20,
            "CreditsValidBefore": "2026-12-31",
            "DailyLimit": 20000,
            "Subscription": 100000,
            "SubscriptionValidFrom": "2026-12-01",
            "SubscriptionValidBefore": "2027-11-30",
            "SubscriptionUsedThisMonth": 1234,
            "SubscriptionRenewDay": 15,
            "Features": ["RecipientAttachments"],
            "DedicatedIp": "192.0.2.10",
            "DedicatedDomain": None,
            "PremiumValidBefore": "2027-01-31",
            "TrackingAccounts": [{"ID": "trk1", "Caption": "Newsletter"}, {"ID": "trk2", "Caption": ""}],
            "SMTPAccess": {"Active": True, "Server": "smtp.example.com"},
            "ScheduledMaintenance": {"Start": "2026-12-05T22:00:00+01:00", "End": "2026-12-05T23:00:00+01:00"},
            "SomethingNew": "ignored",
        }
    )
    user = client.user_api.get_user()
    assert route(api.last) == ("GET", "/user")

    assert user.company_name == "Example Inc."
    assert user.credits == 1500
    assert user.ai_credits == 20
    assert user.daily_limit == 20000
    assert user.subscription == 100000
    assert user.subscription_used_this_month == 1234
    assert user.subscription_renew_day == 15
    assert user.dedicated_ip == "192.0.2.10"
    assert user.dedicated_domain is None
    assert user.has_feature(User.FEATURE_RECIPIENT_ATTACHMENTS)
    assert user.has_feature("recipientattachments"), "Features are compared without case."
    assert user.features == ("RecipientAttachments",)
    assert user.smtp_access_active is True
    assert user.smtp_access_server == "smtp.example.com"
    assert user.tracking_accounts == (
        TrackingAccount(id="trk1", caption="Newsletter"),
        TrackingAccount(id="trk2", caption=""),
    )
    assert user.raw_data["SomethingNew"] == "ignored"

    # Calendar days: datetime.date, the day included
    assert user.credits_valid_before == date(2026, 12, 31)
    assert type(user.credits_valid_before) is date
    assert user.subscription_valid_from == date(2026, 12, 1)
    assert user.subscription_valid_before == date(2027, 11, 30)
    assert user.premium_valid_before == date(2027, 1, 31)
    assert user.scheduled_maintenance_start == datetime(2026, 12, 5, 22, 0, tzinfo=timezone(timedelta(hours=1)))
    assert user.scheduled_maintenance_end is not None


def test_premium_valid_before_as_an_instant(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"PremiumValidBefore": "2027-01-31T23:30:00+00:00"})  # 2027-02-01 00:30 in Paris
    assert client.user_api.get_user().premium_valid_before == date(2027, 2, 1)


def test_null_and_missing_fields_do_not_fail(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "companyname": "lower case keys",
            "Credits": None,
            "CreditsValidBefore": None,
            "DedicatedIp": "",
            "SubscriptionRenewDay": None,
            "TrackingAccounts": [],
            "SMTPAccess": {"Active": False, "Server": "smtp.example.com"},
            "PremiumValidBefore": "0000-00-00",
        }
    )
    user = client.user_api.get_user()
    assert user.company_name == "lower case keys"
    assert user.credits == 0
    assert user.credits_valid_before is None
    assert user.dedicated_ip is None
    assert user.subscription_renew_day is None
    assert user.subscription == 0
    assert user.daily_limit is None
    assert user.features == ()
    assert not user.has_feature(User.FEATURE_RECIPIENT_ATTACHMENTS)
    assert user.smtp_access_active is False
    assert user.smtp_access_server is None, "The server is only read when the SMTP access is active."
    assert user.scheduled_maintenance_start is None
    assert user.premium_valid_before is None


def test_objects_can_be_built_from_a_dict() -> None:
    user = User.from_dict({"COMPANYNAME": "Example", "credits": 3})
    assert user.company_name == "Example" and user.credits == 3
    assert User() == User(company_name="")


def test_senders_in_one_call(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"OK": ["sender@example.com"], "PENDING": ["new@example.com"]})
    senders = client.senders_api.get_senders()
    assert route(api.last) == ("GET", "/senders")
    assert senders.validated == ("sender@example.com",)
    assert senders.pending == ("new@example.com",)

    api.json({"OK": ["sender@example.com"], "PENDING": []})
    assert client.senders_api.get_validated_senders() == ["sender@example.com"]
    api.json({"OK": [], "PENDING": ["new@example.com"]})
    assert client.senders_api.get_pending_senders() == ["new@example.com"]


def test_senders_on_no_content(api: MockApi, client: OxiMailingClient) -> None:
    api.no_content()
    assert client.senders_api.get_validated_senders() == []
    api.no_content()
    assert client.senders_api.get_pending_senders() == []


def test_add_and_delete_sender(api: MockApi, client: OxiMailingClient) -> None:
    api.ok()
    client.senders_api.add_sender("new@example.com", "fr")
    assert route(api.last) == ("POST", "/senders")
    assert form(api.last) == {"email": "new@example.com", "lng": "fr"}
    assert api.last.url.query == b"", "The address must not be in the URL."

    api.ok()
    client.senders_api.delete_sender("new@example.com")
    assert route(api.last) == ("DELETE", "/senders")
    assert query(api.last) == {"email": "new@example.com"}


def test_tracking_accounts(api: MockApi, client: OxiMailingClient) -> None:
    api.json([{"ID": "trk1", "Caption": "Newsletter"}])
    accounts = client.tracking_accounts_api.get_tracking_accounts()
    assert route(api.last) == ("GET", "/trackingaccounts")
    assert accounts[0].id == "trk1"
    assert accounts[0].caption == "Newsletter"

    api.ok()
    client.tracking_accounts_api.rename_tracking_account("trk1", "Brand A")
    assert route(api.last) == ("POST", "/trackingaccounts")
    assert form(api.last) == {"trackingaccountid": "trk1", "caption": "Brand A"}


def test_callbacks(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"URL": "https://www.example.com/callback", "MinInterval": 600, "LastOK": "2026-11-28T10:00:00+01:00"})
    callback = client.callbacks_api.get_callback("trk2")
    assert route(api.last) == ("GET", "/callbacks")
    assert query(api.last) == {"trackingaccountid": "trk2"}
    assert callback is not None
    assert callback.url == "https://www.example.com/callback"
    assert callback.min_interval == 600
    assert callback.last_ok is not None

    api.no_content()
    assert client.callbacks_api.get_callback() is None
    assert query(api.last) == {}

    api.ok()
    client.callbacks_api.set_callback("https://www.example.com/callback", 300)
    assert route(api.last) == ("POST", "/callbacks")
    assert form(api.last) == {"url": "https://www.example.com/callback", "mininterval": "300"}

    api.ok()
    client.callbacks_api.delete_callback("trk2")
    assert route(api.last) == ("DELETE", "/callbacks")
    assert query(api.last) == {"trackingaccountid": "trk2"}
