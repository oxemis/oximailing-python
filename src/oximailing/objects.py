"""Objects built from the answers of the API.

Every object is an immutable dataclass. Mapping is tolerant: keys are matched without case, unknown
keys are ignored, missing or ``null`` fields keep their default value. The data received from the API
stays available in ``raw_data`` (useful for fields added to the API after this version of the library).

Dates: instants are timezone-aware ``datetime`` objects (an API date without offset is Paris time);
calendar days (``credits_valid_before``...) are ``datetime.date`` objects, the day of validity included.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, ClassVar, Generic, TypeVar

from ._data import Data, parse_day_or_instant
from ._paris import PARIS

_T = TypeVar("_T", bound="ApiObject")
_Day = date  # alias: some classes have a field named "date"


@dataclass(frozen=True, kw_only=True)
class ApiObject:
    """Base class of the objects built from the answers of the API."""

    raw_data: dict[str, Any] = field(default_factory=dict, repr=False, compare=False)
    """Data received from the API, with its original keys."""

    @classmethod
    def from_dict(cls: type[_T], data: Mapping[str, Any]) -> _T:
        """Builds the object from a decoded JSON object (keys matched without case)."""
        return cls._from_data(Data.of(data))

    @classmethod
    def _from_data(cls: type[_T], d: Data) -> _T:
        return cls(raw_data=d.to_dict(), **cls._fields(d))

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:  # pragma: no cover - overridden
        return {}


# ---------------------------------------------------------------------------------------------
# Account
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class TrackingAccount(ApiObject):
    """A tracking account. Each tracking account has its own unsubscribe list and records its own
    events; several tracking accounts let you keep separate unsubscribe lists (one per brand, per
    customer...). Most accounts have only one.

    See https://api.oximailing.com/doc/#/tracking/get_trackingaccounts
    """

    id: str = ""
    """ID of the tracking account, to pass as ``tracking_account_id`` to the other methods."""
    caption: str = ""
    """Internal caption (never shown to your recipients)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {"id": d.string("ID"), "caption": d.string("Caption")}


@dataclass(frozen=True, kw_only=True)
class User(ApiObject):
    """Information about your OxiMailing account (answer of ``GET /user``).

    Calendar days (``credits_valid_before``, ``subscription_valid_from``, ``subscription_valid_before``)
    are the last (or first) day of validity, included, Paris time.

    See https://api.oximailing.com/doc/#/user/get_user
    """

    FEATURE_RECIPIENT_ATTACHMENTS: ClassVar[str] = "RecipientAttachments"
    """Feature flag: recipients may carry their own attachments (``Recipient.add_attachment()``)."""

    company_name: str = ""
    """Name of the company or the organization."""
    credits: int = 0
    """Remaining pay-as-you-go credits (1 credit = 1 email)."""
    ai_credits: int = 0
    """Remaining AI credits (AI features of the OxiMailing applications)."""
    credits_valid_before: date | None = None
    """Last day of validity of the pay-as-you-go credits, included (``None`` if none)."""
    daily_limit: int | None = None
    """Maximum number of emails that can be sent per day (``None`` if not given by the API)."""
    features: tuple[str, ...] = ()
    """Optional features of the API, to check before relying on them (see ``FEATURE_*``)."""
    subscription: int = 0
    """Monthly volume of the current or upcoming subscription (0 if none).
    Check ``subscription_valid_from`` to know whether it has started."""
    subscription_valid_from: date | None = None
    """First day of the subscription; ``None`` when it has already started (or when there is none)."""
    subscription_valid_before: date | None = None
    """Last day of the subscription, included (``None`` if none)."""
    subscription_used_this_month: int = 0
    """Subscription credits used during the current monthly period."""
    subscription_renew_day: int | None = None
    """Day of the month on which the subscription credits are reset (``None`` if no subscription)."""
    dedicated_ip: str | None = None
    """Dedicated IP address (premium offer), ``None`` if none."""
    dedicated_domain: str | None = None
    """Dedicated domain (premium offer with a dedicated server), ``None`` if none."""
    premium_valid_before: date | None = None
    """Last day of the premium option (``None`` if none)."""
    smtp_access_active: bool = False
    """``True`` if the SMTP access (premium) is activated."""
    smtp_access_server: str | None = None
    """SMTP server to use when the SMTP access is active (``None`` otherwise)."""
    scheduled_maintenance_start: datetime | None = None
    """Start of the next scheduled maintenance of our services (``None`` if none is planned)."""
    scheduled_maintenance_end: datetime | None = None
    """End of the next scheduled maintenance of our services (``None`` if none is planned)."""
    tracking_accounts: tuple[TrackingAccount, ...] = ()
    """Tracking accounts of your account."""

    def has_feature(self, feature: str) -> bool:
        """``True`` if the API announces this feature (e.g. ``User.FEATURE_RECIPIENT_ATTACHMENTS``)."""
        return any(f.lower() == feature.lower() for f in self.features)

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        smtp = d.data("SMTPAccess")
        smtp_active = smtp.boolean("Active")
        maintenance = d.data("ScheduledMaintenance")
        return {
            "company_name": d.string("CompanyName"),
            "credits": d.integer("Credits"),
            "ai_credits": d.integer("AICredits"),
            "credits_valid_before": d.day("CreditsValidBefore"),
            "daily_limit": d.nullable_int("DailyLimit"),
            "features": tuple(d.string_list("Features")),
            "subscription": d.integer("Subscription"),
            "subscription_valid_from": d.day("SubscriptionValidFrom"),
            "subscription_valid_before": d.day("SubscriptionValidBefore"),
            "subscription_used_this_month": d.integer("SubscriptionUsedThisMonth"),
            "subscription_renew_day": d.nullable_int("SubscriptionRenewDay"),
            "dedicated_ip": _empty_to_none(d.nullable_string("DedicatedIp")),
            "dedicated_domain": _empty_to_none(d.nullable_string("DedicatedDomain")),
            "premium_valid_before": parse_day_or_instant(d.nullable_string("PremiumValidBefore")),
            "smtp_access_active": smtp_active,
            "smtp_access_server": _empty_to_none(smtp.nullable_string("Server")) if smtp_active else None,
            "scheduled_maintenance_start": maintenance.instant("Start"),
            "scheduled_maintenance_end": maintenance.instant("End"),
            "tracking_accounts": tuple(TrackingAccount._from_data(a) for a in d.data_list("TrackingAccounts")),
        }


@dataclass(frozen=True, kw_only=True)
class SenderList(ApiObject):
    """Senders of the account (``senders_api.get_senders()``).

    See https://api.oximailing.com/doc/#/senders/get_senders
    """

    validated: tuple[str, ...] = ()
    """Addresses that can be used as sender."""
    pending: tuple[str, ...] = ()
    """Addresses waiting for the click on the validation link."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {"validated": tuple(d.string_list("OK")), "pending": tuple(d.string_list("PENDING"))}


@dataclass(frozen=True, kw_only=True)
class Callback(ApiObject):
    """The callback URL of a tracking account: OxiMailing posts the recorded events to it.

    See https://api.oximailing.com/doc/#/callbacks/get_callbacks
    """

    url: str = ""
    """Callback URL."""
    min_interval: int = 0
    """Minimum time between two calls, in seconds."""
    last_ok: datetime | None = None
    """Date and time of the last successful call (``None`` if none yet)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {"url": d.string("URL"), "min_interval": d.integer("MinInterval"), "last_ok": d.instant("LastOK")}


@dataclass(frozen=True, kw_only=True)
class TrackingAccountSyncInfo(ApiObject):
    """Synchronisation counters of the unsubscribe list of one tracking account
    (``blacklists_api.get_sync_info()``).

    Compare them with the values you stored after your last synchronisation:

    - same sync version and same last ID: nothing changed, nothing to download;
    - same sync version, higher last ID: addresses were only added, download from your last ID;
    - different sync version: addresses were removed, download the whole list again.
    """

    id: str = ""
    """ID of the tracking account."""
    caption: str = ""
    """Internal caption of the tracking account."""
    sync_version: str | None = None
    """Sync version of the list (``Cs``): it changes each time an address is removed. ``None`` if unknown yet."""
    last_id: int = 0
    """Highest ID of the list."""
    error: str | None = None
    """Error message when the list of this account could not be refreshed (retry later), ``None`` otherwise."""

    @property
    def has_error(self) -> bool:
        return self.error is not None

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "id": d.string("Id"),
            "caption": d.string("Caption"),
            "sync_version": d.nullable_string("Cs"),
            "last_id": d.integer("LastId"),
            "error": d.nullable_string("Error"),
        }


# ---------------------------------------------------------------------------------------------
# Domains and tools
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class Domain(ApiObject):
    """A domain registered on your account (fully authenticated or not).

    See https://api.oximailing.com/doc/#/domains/get_domains
    """

    domain: str = ""
    """Domain name."""
    documentation: str = ""
    """URL of the authentication guide of the domain (in the language asked with ``lng``)."""
    spf_valid: bool = False
    """``True`` if the SPF record is valid."""
    dkim_valid: bool = False
    """``True`` if the DKIM key is valid."""
    trck_valid: bool = False
    """``True`` if the customization of the tracking links is valid."""
    dmarc_valid: bool = False
    """``True`` if the DMARC record is valid."""
    auth_detail: dict[str, Any] | None = None
    """Technical details of the authentication, to automate it (``Auth_detail`` of the API).

    Main keys: ``"SPF"``, ``"DKIM"``, ``"TRCK"``, ``"DMARC"``. For example:

    - ``["SPF"]["SPF_expectedvalue"]``: value the SPF record must contain;
    - ``["DKIM"]["DKIM_selector"]``, ``["DKIM"]["DKIM_expectedkey"]``: DKIM record to create;
    - ``["TRCK"]["TRCK_dns_redirectto"]``: target of the CNAME of the tracking links (dns method),
      ``["TRCK"]["TRCK_https"]``, ``["TRCK"]["TRCK_url_click"|"TRCK_url_open"|"TRCK_url_unsub"]``,
      ``["TRCK"]["TRCK_files_archives"]``: scripts to upload (files method);
    - ``"*_lastcheck"`` / ``"*_lastcheck_ok"``: dates of the last checks.

    ``None`` if the API did not send it.
    """

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "domain": d.string("Domain"),
            "documentation": d.string("Documentation"),
            "spf_valid": d.boolean("SPF_valid"),
            "dkim_valid": d.boolean("DKIM_valid"),
            "trck_valid": d.boolean("TRCK_valid"),
            "dmarc_valid": d.boolean("DMARC_valid"),
            "auth_detail": d.nullable_dict("Auth_detail"),
        }


@dataclass(frozen=True, kw_only=True)
class DomainSpfCheck(ApiObject):
    """SPF check of one of your domains for OxiMailing (``domains_api.check_spf()``): the record must be
    valid and include OxiMailing.

    See https://api.oximailing.com/doc/#/domains/get_domains_checkspf
    """

    domain: str = ""
    """Domain checked."""
    spf_value: str = ""
    """SPF record found."""
    result: str = ""
    """``"OK"``, ``"OK (with notices)"`` or ``"KO"``."""
    detail: str = ""
    """Explanation of the result (e.g. ``"SPF is valid but not prepared for OxiMailing"``)."""
    errors: tuple[str, ...] = ()
    """Errors found."""
    notices: tuple[str, ...] = ()
    """Warnings that don't make the record invalid."""

    @property
    def is_valid(self) -> bool:
        """``True`` when the SPF record is valid and prepared for OxiMailing."""
        return self.result.upper().startswith("OK")

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "domain": d.string("Domain"),
            "spf_value": d.string("SPF_Value"),
            "result": d.string("Result"),
            "detail": d.string("Detail"),
            "errors": tuple(d.string_list("Errors")),
            "notices": tuple(d.string_list("Notices")),
        }


@dataclass(frozen=True, kw_only=True)
class ReservedDomain(ApiObject):
    """A domain name bought through OxiMailing, fully managed (and authenticated) by our team.

    See https://api.oximailing.com/doc/#/domains/get_domains_reserved
    """

    domain: str = ""
    """Domain name."""
    email_redirection: str = ""
    """Address where the messages sent to ``contact@[domain]`` are redirected."""
    web_redirection: str = ""
    """URL where the visitors of ``https://[domain]`` are redirected."""
    created_at: datetime | None = None
    """Creation date of the domain (``None`` if unknown)."""
    expiration_date: datetime | None = None
    """Expiration date of the domain (``None`` if unknown)."""
    ready: bool = False
    """``True`` when the domain can be used (``False`` while it is being created, or once it has expired)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "domain": d.string("Domain"),
            "email_redirection": d.string("EmailRedirection"),
            "web_redirection": d.string("WebRedirection"),
            "created_at": d.instant("CreatedAt"),
            "expiration_date": d.instant("ExpirationDate"),
            "ready": d.boolean("Ready"),
        }


@dataclass(frozen=True, kw_only=True)
class SpfCheck(ApiObject):
    """Result of the SPF checker (``tools_api.check_spf()``): syntax and validity of the SPF record of any
    domain (RFC 7208).

    See https://api.oximailing.com/doc/#/tools/get_tools_checkspf
    """

    spf: str = ""
    """SPF record found (``""`` if none)."""
    result: str = ""
    """``"OK"`` or ``"KO"``."""
    errors: tuple[str, ...] = ()
    """Errors found."""
    notices: tuple[str, ...] = ()
    """Warnings that don't make the record invalid."""

    @property
    def is_valid(self) -> bool:
        return self.result.upper().startswith("OK")

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "spf": d.string("SPF"),
            "result": d.string("Result"),
            "errors": tuple(d.string_list("Errors")),
            "notices": tuple(d.string_list("Notices")),
        }


@dataclass(frozen=True, kw_only=True)
class LinkCheck(ApiObject):
    """Check of one link of an HTML content (``tools_api.check_links()``).

    See https://api.oximailing.com/doc/#/tools/get_tools_checklinks
    """

    link: str = ""
    """The link."""
    format_valid: bool = False
    """``True`` if the link has a valid format."""
    link_accessible: bool = False
    """``True`` if the link works (only checked for HTTP and HTTPS links, always ``True`` for the others)."""
    scheme: str = ""
    """Scheme of the URL (``"https"``, ``"mailto"``...)."""
    status: int | None = None
    """HTTP status returned by the link (``None`` if not checked)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "link": d.string("Link"),
            "format_valid": d.boolean("IsFormatValid"),
            "link_accessible": d.boolean("IsLinkAccessible"),
            "scheme": d.string("Scheme"),
            "status": d.nullable_int("Status"),
        }


# ---------------------------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class SendingRecipient(ApiObject):
    """A recipient in the result of a sending (accepted, filtered or invalid)."""

    email: str = ""
    """Address of the recipient."""
    token: str = ""
    """Your identifier of the recipient (or the one generated by the API)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {"email": d.string("Email"), "token": d.string("Token")}


@dataclass(frozen=True, kw_only=True)
class Sending(ApiObject):
    """Result of a sending (answer of ``POST /send``).

    Each recipient is either accepted (``ok``), blocked because its address is invalid (``invalid``),
    or blocked because it is in your bounce list, your unsubscribe list or our red lists (``filtered``).

    See https://api.oximailing.com/doc/#/send/post_send
    """

    sending_id: int = 0
    """ID of the sending, to follow it (events, statistics, report, history). Sendings of the same
    campaign made less than one hour apart share the same ID (see ``Message.new_sending``).
    0 when no recipient was accepted (see ``has_sending_id``)."""
    ok: tuple[SendingRecipient, ...] = ()
    """Accepted recipients."""
    filtered: tuple[SendingRecipient, ...] = ()
    """Recipients blocked by the bounce list, the unsubscribe list or the red lists."""
    invalid: tuple[SendingRecipient, ...] = ()
    """Recipients blocked because their address is invalid."""

    @property
    def has_sending_id(self) -> bool:
        """``False`` when every recipient was blocked: nothing is sent and there is no sending ID."""
        return self.sending_id > 0

    @property
    def ok_emails(self) -> list[str]:
        """Addresses of the accepted recipients."""
        return [r.email for r in self.ok if r.email != ""]

    @property
    def filtered_emails(self) -> list[str]:
        """Addresses blocked by the bounce list, the unsubscribe list or the red lists."""
        return [r.email for r in self.filtered if r.email != ""]

    @property
    def invalid_emails(self) -> list[str]:
        """Invalid addresses."""
        return [r.email for r in self.invalid if r.email != ""]

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        blocked = d.data("Blocked")
        return {
            "sending_id": d.integer("SendingId"),
            "ok": _recipients(d.raw("OK")),
            "filtered": _recipients(blocked.raw("Filtered")),
            "invalid": _recipients(blocked.raw("Invalid")),
        }


@dataclass(frozen=True, kw_only=True)
class CapacityCheckDetail(ApiObject):
    """Detail of the capacity check of one sending (``CapacityCheck.details``).

    -1 (``UNLIMITED``) means "no limit" for ``available``, ``credit_volume``, ``max_per_sending``,
    ``daily_limit`` and ``daily_remaining``.
    """

    UNLIMITED: ClassVar[int] = -1

    nb_mails: int = 0
    """Number of emails checked."""
    date: datetime | None = None
    """Date used for the check (a past date counts as an immediate sending)."""
    available: int = 0
    """Volume still available at that date (-1: unlimited)."""
    unlimited: bool = False
    """``True`` when the pay-as-you-go credit is unlimited."""
    subscription_active: bool = False
    """Whether the subscription is valid at that date."""
    subscription_volume: int = 0
    """Monthly volume of the subscription (0 if none at that date)."""
    subscription_period_start: _Day | None = None
    """First day of the monthly period containing the date."""
    subscription_period_end: _Day | None = None
    """Last day of the monthly period containing the date (included)."""
    credit_active: bool = False
    """Whether the pay-as-you-go credit is valid at that date."""
    credit_volume: int = 0
    """Remaining pay-as-you-go credit (-1: unlimited)."""
    already_sent: int = 0
    """Emails already sent on the subscription over the period."""
    already_scheduled: int = 0
    """Emails already scheduled over the period and not sent yet."""
    max_per_sending: int = -1
    """Maximum number of emails per sending (-1: no limit)."""
    daily_limit: int = -1
    """Daily quota (-1: no limit)."""
    daily_used: int = 0
    """Emails already sent or scheduled on that day."""
    daily_remaining: int = -1
    """Emails still allowed on that day (-1: no limit)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        period = d.data("SubscriptionPeriod")
        return {
            "nb_mails": d.integer("NbMails"),
            "date": d.instant("Date"),
            "available": d.integer("Available"),
            "unlimited": d.boolean("Unlimited"),
            "subscription_active": d.boolean("SubscriptionActive"),
            "subscription_volume": d.integer("SubscriptionVolume"),
            "subscription_period_start": period.day("Start"),
            "subscription_period_end": period.day("End"),
            "credit_active": d.boolean("CreditActive"),
            "credit_volume": d.integer("CreditVolume"),
            "already_sent": d.integer("AlreadySent"),
            "already_scheduled": d.integer("AlreadyScheduled"),
            "max_per_sending": d.integer("MaxPerSending", cls.UNLIMITED),
            "daily_limit": d.integer("DailyLimit", cls.UNLIMITED),
            "daily_used": d.integer("DailyUsed"),
            "daily_remaining": d.integer("DailyRemaining", cls.UNLIMITED),
        }


@dataclass(frozen=True, kw_only=True)
class CapacityCheck(ApiObject):
    """Answer of ``send_api.check_capacity()``: can these emails be sent at that date?
    Nothing is sent, reserved or consumed by the check.

    See https://api.oximailing.com/doc/#/send/post_send_check
    """

    REASON_NOT_ENOUGH_CREDIT: ClassVar[str] = "NOT_ENOUGH_CREDIT"
    """Not enough volume (subscription + credits) at that date."""
    REASON_NOT_ENOUGH_CREDIT_SEND: ClassVar[str] = "NOT_ENOUGH_CREDIT_SEND"
    """Above the maximum number of emails per sending."""
    REASON_NOT_ENOUGH_CREDIT_DAY: ClassVar[str] = "NOT_ENOUGH_CREDIT_DAY"
    """Above the daily quota of that day."""
    REASON_TOO_FAR_IN_FUTURE: ClassVar[str] = "TOO_FAR_IN_FUTURE"
    """More than 90 days in the future."""
    REASON_SENDING_SERVICE_INACTIVE: ClassVar[str] = "SENDING_SERVICE_INACTIVE"
    """The sending service is disabled on the account."""

    can_send: bool = False
    """``True`` if every checked sending can be made."""
    reason: str | None = None
    """Why a sending was refused: one of the ``REASON_*`` constants (``None`` when ``can_send`` is ``True``)."""
    failed_index: int | None = None
    """Index of the refused sending in the list you checked (``None`` when ``can_send`` is ``True``)."""
    details: tuple[CapacityCheckDetail, ...] = ()
    """One entry per checked sending, up to and including the refused one."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "can_send": d.boolean("CanSend"),
            "reason": d.nullable_string("Reason"),
            "failed_index": d.nullable_int("FailedIndex"),
            "details": tuple(CapacityCheckDetail._from_data(x) for x in d.data_list("Details")),
        }


@dataclass(frozen=True, kw_only=True)
class ScheduledSending(ApiObject):
    """A sending scheduled for later, not sent yet.

    See https://api.oximailing.com/doc/#/send/get_scheduled
    """

    sending_id: int = 0
    """ID of the sending; pass it to ``send_api.delete_scheduled()`` to cancel the sending."""
    scheduled_datetime: datetime | None = None
    """Date and time at which the sending will start (``None`` if unknown)."""
    nb_mails: int = 0
    """Number of emails of the sending."""
    campaign: str = ""
    """Name of the campaign given when sending (``""`` if none)."""
    subject: str = ""
    """Subject of the message."""
    sender: str = ""
    """Sender address of the message (``From`` of the API)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "sending_id": d.integer("SendingId"),
            "scheduled_datetime": d.instant("ScheduledDateTime"),
            "nb_mails": d.integer("NbMails"),
            "campaign": d.string("Campaign"),
            "subject": d.string("Subject"),
            "sender": d.string("From"),
        }


# ---------------------------------------------------------------------------------------------
# Contact lists
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class ContactField:
    """A field of a contact list: its key (usable as ``{{Key}}``), its label and its type.

    Label and type are only known when the list was requested with ``with_types=True``
    (otherwise label = key and type = ``""``).
    """

    key: str = ""
    label: str = ""
    type: str = ""


@dataclass(frozen=True, kw_only=True)
class ContactList(ApiObject):
    """A contact list managed in OxiMailing.

    See https://api.oximailing.com/doc/#/contacts/get_lists
    """

    id: int = 0
    """ID of the list."""
    name: str = ""
    """Name of the list."""
    nb_contacts: int | None = None
    """Number of contacts; ``None`` when the list was requested without counting (``with_counts=False``)."""
    extra_field_definitions: tuple[ContactField, ...] = ()
    """Custom fields of the list with their label and type (known with ``with_types=True``)."""
    base_fields: tuple[ContactField, ...] = ()
    """Fields always available on a contact (email, firstName, lastName, phone, guidContact,
    trackingConsent). Only returned when the list was requested with ``with_types=True``."""
    created_at: datetime | None = None
    """Creation date of the list."""
    updated_at: datetime | None = None
    """Last update of the list."""

    @property
    def extra_fields(self) -> list[str]:
        """Names (keys) of the custom fields of the list, usable as ``{{Key}}`` in the messages."""
        return [f.key for f in self.extra_field_definitions]

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "id": d.integer("ListId"),
            "name": d.string("ListName"),
            "nb_contacts": d.nullable_int("NbContacts"),
            "extra_field_definitions": _contact_fields(d.raw("ExtraFields")),
            "base_fields": _contact_fields(d.raw("BaseFields")),
            "created_at": d.instant("CreateAt"),
            "updated_at": d.instant("UpdateAt"),
        }


@dataclass(frozen=True, kw_only=True)
class ContactPage:
    """A page of contacts of a list (``lists_api.get_contacts()``), with the pagination counters sent by
    the API in the ``x-contacts-*`` headers."""

    contacts: tuple[dict[str, Any], ...] = ()
    """Contacts of the page: dicts with ``"id"`` (ID of the contact in the list), ``"email"`` and one key
    per field of the list."""
    from_index: int | None = None
    """Index of the first contact of the page (``x-contacts-from``, equals the offset)."""
    to_index: int | None = None
    """Index of the last contact of the page (``x-contacts-to``)."""
    total: int | None = None
    """Total number of contacts of the list (``x-contacts-nbcontacts``)."""

    def __len__(self) -> int:
        return len(self.contacts)

    def __iter__(self) -> Iterator[dict[str, Any]]:
        return iter(self.contacts)


@dataclass(frozen=True, kw_only=True)
class ContactImportResult(ApiObject):
    """Result of ``lists_api.add_contacts()`` and ``lists_api.set_tracking_consent()``."""

    added: int = 0
    """Contacts added."""
    invalid: int = 0
    """Invalid contacts (not imported)."""
    ignored: int = 0
    """Contacts already in the list and ignored (mode ``"ignore"``)."""
    updated: int = 0
    """Contacts already in the list and updated (mode ``"update"``)."""
    consent_kept: int = 0
    """Contacts whose consent to open tracking was not applied, because the recipients made a different choice
    themselves (also counted in ``updated`` or ``added``)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "added": d.integer("added"),
            "invalid": d.integer("invalid"),
            "ignored": d.integer("ignored"),
            "updated": d.integer("updated"),
            "consent_kept": d.integer("consentKept"),
        }


@dataclass(frozen=True, kw_only=True)
class ContactDeleteResult(ApiObject):
    """Result of ``lists_api.delete_contacts()``."""

    deleted: int = 0
    """Contacts deleted."""
    not_found: int = 0
    """Addresses not found in the list."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {"deleted": d.integer("deleted"), "not_found": d.integer("not_found")}


# ---------------------------------------------------------------------------------------------
# Exclusion lists and complaints
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class ExclusionEntry(ApiObject):
    """An address of an exclusion list (unsubscribe list or bounce list)."""

    id: int = 0
    """Internal ID of the entry (IDs grow: use the highest one as ``last_id`` of your next call)."""
    email: str = ""
    """The address."""
    date_added: datetime | None = None
    """When the address was added (details only; ``None`` if not requested or unknown)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {"id": d.integer("Id"), "email": d.string("Email"), "date_added": d.instant("DateAdded")}


@dataclass(frozen=True, kw_only=True)
class UnsubscribedEmail(ExclusionEntry):
    """An address of an unsubscribe list (``blacklists_api.get_entries()``).
    ``date_added`` and ``source`` are only filled when the details are requested."""

    SOURCE_LINK: ClassVar[str] = "link"
    """Unsubscribe link of a message (``#UNSUB#``)."""
    SOURCE_GLOBAL_LINK: ClassVar[str] = "global_link"
    """Global unsubscribe link (``#UNSUBALL#``)."""
    SOURCE_SPAM_COMPLAINT: ClassVar[str] = "spam_complaint"
    """Spam complaint."""
    SOURCE_MANUAL: ClassVar[str] = "manual"
    """Added manually (application or API)."""
    SOURCE_LIST_UNSUBSCRIBE: ClassVar[str] = "list_unsubscribe"
    """List-Unsubscribe header (unsubscribe button of the mailbox)."""

    source: str | None = None
    """How the recipient unsubscribed: one of the ``SOURCE_*`` constants (details only)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {**super()._fields(d), "source": d.nullable_string("Source")}


@dataclass(frozen=True, kw_only=True)
class BouncedEmail(ExclusionEntry):
    """An address of the bounce list (``bounces_api.get_entries()``).
    ``date_added``, ``type`` and ``reason`` are only filled when the details are requested."""

    TYPE_MANUAL: ClassVar[str] = "manual"
    """Added manually (application or API)."""
    TYPE_HARD: ClassVar[str] = "hard"
    """Permanent error (hard bounce)."""
    TYPE_SOFT_TO_HARD: ClassVar[str] = "soft_to_hard"
    """Repeated temporary errors (soft bounces) turned permanent."""

    type: str | None = None
    """Kind of bounce: one of the ``TYPE_*`` constants (details only)."""
    reason: str | None = None
    """Reason of the bounce, as detected in the error message (details only)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {**super()._fields(d), "type": d.nullable_string("Type"), "reason": d.nullable_string("Reason")}


_E = TypeVar("_E", bound=ExclusionEntry)


@dataclass(frozen=True, kw_only=True)
class ExclusionListPage(Generic[_E]):
    """One page of an exclusion list (unsubscribe list or bounce list) with its synchronisation counters.

    Incremental synchronisation: store ``sync_version`` and the highest ID you received. Next time, if
    the sync version is unchanged, ask only for the entries after your highest ID; if it changed
    (addresses were removed), download the whole list again.
    """

    entries: tuple[_E, ...] = ()
    """Entries of the page."""
    sync_version: str | None = None
    """Sync version of the list (``x-oximailing-cs``): it changes each time an address is removed."""
    last_id: int | None = None
    """Highest ID of the whole list on the server (``x-oximailing-lastid``)."""
    details_complete: bool | None = None
    """Only when details were requested: ``True`` when every entry carries its details, ``False`` when
    some could not be retrieved yet (their detail fields are ``None``). ``None`` otherwise."""

    @property
    def emails(self) -> list[str]:
        """Addresses of the page."""
        return [e.email for e in self.entries]

    @property
    def max_id(self) -> int | None:
        """Highest ID of this page, to pass as ``last_id`` to get the next page (``None`` if empty)."""
        return max((e.id for e in self.entries), default=None)

    def __len__(self) -> int:
        return len(self.entries)

    def __iter__(self) -> Iterator[_E]:
        return iter(self.entries)


@dataclass(frozen=True, kw_only=True)
class Complaint(ApiObject):
    """A spam complaint: a recipient clicked "report spam" on one of your emails. The address is then
    blocked for any new sending (only the support can remove it).

    See https://api.oximailing.com/doc/#/complaints/get_complaints
    """

    sending_id: int = 0
    """Internal ID of the sending."""
    email: str = ""
    """Email of the recipient."""
    from_name: str = ""
    """Sender name."""
    from_mail: str = ""
    """Sender email."""
    subject: str = ""
    """Subject of the message reported as spam."""
    message_date: datetime | None = None
    """Date and time of the original message (``None`` if unknown)."""
    complaint_date: datetime | None = None
    """Date and time of the complaint (``None`` if unknown)."""
    complaint_operator: str = ""
    """Email operator who transmitted the spam complaint (e.g. ``"Orange"``)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "sending_id": d.integer("SendingId"),
            "email": d.string("Email"),
            "from_name": d.string("FromName"),
            "from_mail": d.string("FromMail"),
            "subject": d.string("Subject"),
            "message_date": d.instant("MessageDate"),
            "complaint_date": d.instant("ComplaintDate"),
            "complaint_operator": d.string("ComplaintOperator"),
        }


# ---------------------------------------------------------------------------------------------
# Tracking
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class Event(ApiObject):
    """An event recorded on a tracked email (open, click, unsubscription, bounce, complaint...).

    See https://api.oximailing.com/doc/#/tracking/get_events
    """

    EVENT_TYPE_ALL: ClassVar[str] = "all"
    """Every type of event (filter value only, never the type of an event)."""
    EVENT_TYPE_CLICK: ClassVar[str] = "click"
    EVENT_TYPE_OPEN: ClassVar[str] = "open"
    EVENT_TYPE_UNSUB: ClassVar[str] = "unsub"
    EVENT_TYPE_SOFT_BOUNCE: ClassVar[str] = "softbounce"
    EVENT_TYPE_HARD_BOUNCE: ClassVar[str] = "hardbounce"
    EVENT_TYPE_SENT: ClassVar[str] = "sent"
    """Only available on selected accounts, please contact the support."""
    EVENT_TYPE_COMPLAINT: ClassVar[str] = "complaint"

    sending_id: int = 0
    """Internal ID of the sending."""
    event_date: datetime | None = None
    """Date and time of the event (``None`` if unknown)."""
    event_email: str = ""
    """Email address at the origin of the event."""
    event_type: str = ""
    """Type of the event: one of the ``EVENT_TYPE_*`` constants (except ``EVENT_TYPE_ALL``)."""
    event_info: dict[str, Any] = field(default_factory=dict)
    """Additional information about the event, for example the clicked ``"URL"`` of a click event or
    the ``"EmailingName"`` of the campaign."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "sending_id": d.integer("SendingId"),
            "event_date": d.instant("EventDate"),
            "event_email": d.string("EventEmail"),
            "event_type": d.string("EventType"),
            "event_info": d.json_dict("EventInfos"),
        }


@dataclass(frozen=True, kw_only=True)
class Report(ApiObject):
    """URL of a tracking report (``tracking_api.get_reports()``). Sendings of the same tracking campaign
    share one report.

    See https://api.oximailing.com/doc/#/tracking/get_report
    """

    sending_ids: tuple[int, ...] = ()
    """Sendings covered by the report."""
    url: str = ""
    """URL of the report."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {"sending_ids": tuple(d.int_list("SendingId")), "url": d.string("ReportUrl")}


@dataclass(frozen=True, kw_only=True)
class Statistics(ApiObject):
    """Statistics of tracked sendings (``tracking_api.get_statistics()``): counters summed over every
    requested sending.

    See https://api.oximailing.com/doc/#/tracking/get_statistics
    """

    nb_sent: int = 0
    """Emails sent."""
    nb_bounces_hard: int = 0
    """Hard bounces."""
    nb_bounces_soft: int = 0
    """Soft bounces."""
    nb_openers: int = 0
    """Distinct recipients who opened."""
    nb_opens: int = 0
    """Opens (actions)."""
    nb_clickers: int = 0
    """Distinct recipients who clicked."""
    nb_clicks: int = 0
    """Clicks (actions)."""
    nb_unsubs: int = 0
    """Unsubscribed recipients."""
    sending_ids: tuple[int, ...] = ()
    """Sendings with tracking found (summed statistics only)."""
    sending_ids_not_found: tuple[int, ...] = ()
    """Requested sendings without tracking."""
    start_date: datetime | None = None
    """Start of the period, when the statistics were asked between two dates."""
    end_date: datetime | None = None
    """End of the period, when the statistics were asked between two dates."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "nb_sent": d.integer("NbSent"),
            "nb_bounces_hard": d.integer("NbBouncesHard"),
            "nb_bounces_soft": d.integer("NbBouncesSoft"),
            "nb_openers": d.integer("NbOpeners"),
            "nb_opens": d.integer("NbOpens"),
            "nb_clickers": d.integer("NbClickers"),
            "nb_clicks": d.integer("NbClicks"),
            "nb_unsubs": d.integer("NbUnsubs"),
            "sending_ids": tuple(d.int_list("SendingIds")),
            "sending_ids_not_found": tuple(d.int_list("SendingIdsNotFound")),
            "start_date": d.instant("x-startdate"),
            "end_date": d.instant("x-enddate"),
        }


@dataclass(frozen=True, kw_only=True)
class SendingStatistics(Statistics):
    """Statistics of one sending (``tracking_api.get_statistics_by_sending()``).

    Rates: divide clicks and unsubscriptions by ``nb_recipients``, and opens by ``nb_consenting``
    (recipients who accepted open tracking), falling back to ``nb_recipients`` when ``nb_consenting``
    is ``None``.
    """

    sending_id: int = 0
    campaign_id: str = ""
    """Tracking campaign of the sending (shared by the sendings of the same campaign)."""
    campaign_name: str = ""
    campaign_created_on: datetime | None = None
    nb_recipients: int | None = None
    """Recipients selected for the sending (``None`` if not reported by the tracking server)."""
    nb_consenting: int | None = None
    """Recipients who consented to open tracking (``None`` if unknown)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            **super()._fields(d),
            "sending_id": d.integer("SendingId"),
            "campaign_id": d.string("CampaignId"),
            "campaign_name": d.string("CampaignName"),
            "campaign_created_on": d.instant("CampaignCreatedOn"),
            "nb_recipients": d.nullable_int("NbRecipients"),
            "nb_consenting": d.nullable_int("NbConsenting"),
        }


@dataclass(frozen=True, kw_only=True)
class StatisticsBySending:
    """Statistics with one entry per sending (``tracking_api.get_statistics_by_sending()``)."""

    sendings: tuple[SendingStatistics, ...] = ()
    sending_ids_not_found: tuple[int, ...] = ()
    """Requested sendings without tracking."""
    start_date: datetime | None = None
    """Start of the period (``None`` when asked by sending IDs)."""
    end_date: datetime | None = None
    """End of the period (``None`` when asked by sending IDs)."""


# ---------------------------------------------------------------------------------------------
# History
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class HistorySending(ApiObject):
    """A sending of the history: a campaign, an API sending, or one hour of SMTP emails.
    Subject, sender and source are not returned for SMTP sendings (privacy).

    See https://api.oximailing.com/doc/#/history/get_history
    """

    TYPE_SMTP: ClassVar[str] = "SMTP"
    TYPE_CAMPAIGN: ClassVar[str] = "Campaign"
    TYPE_API: ClassVar[str] = "API"
    SOURCE_SOFTWARE: ClassVar[str] = "SOFTWARE"
    """Sent with the OxiMailing software installed on a computer."""
    SOURCE_APP: ClassVar[str] = "APP"
    """Sent with the OxiMailing web application."""
    SOURCE_API: ClassVar[str] = "API"
    """Sent by your own program through the API."""

    sending_id: int = 0
    start_date: datetime | None = None
    """Beginning of the sending."""
    end_date: datetime | None = None
    """End of the sending (for SMTP: start + 1 hour; ``None`` while a sending is in progress)."""
    server: str = ""
    """Server used to send the messages."""
    total_emails: int = 0
    """Number of recipients (for SMTP: number of emails sent during the hour)."""
    type: str = ""
    """One of the ``TYPE_*`` constants."""
    subject: str | None = None
    """Subject of the message (``None`` for SMTP sendings)."""
    sender: str | None = None
    """Sender address (``None`` for SMTP sendings)."""
    campaign: str | None = None
    """Campaign name given when sending (``None`` if none)."""
    source: str | None = None
    """Tool used to send: one of the ``SOURCE_*`` constants (``None`` for SMTP sendings)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        infos = Data.of(d.json_dict("SendingInfos"))
        return {
            "sending_id": d.integer("SendingId"),
            "start_date": d.instant("StartDate"),
            "end_date": d.instant("EndDate"),
            "server": d.string("Server"),
            "total_emails": d.integer("TotalEmails"),
            "type": infos.string("type"),
            "subject": infos.nullable_string("subject"),
            "sender": infos.nullable_string("sender"),
            "campaign": infos.nullable_string("campaign"),
            "source": infos.nullable_string("source"),
        }


@dataclass(frozen=True, kw_only=True)
class HistoryLog(ApiObject):
    """A delivery log: the technical answer of the server of a recipient.

    See https://api.oximailing.com/doc/#/history/get_history_logs
    """

    sending_id: int | None = None
    """ID of the sending, when known."""
    email: str = ""
    """Address of the recipient."""
    date: datetime | None = None
    """Date and time of the log line."""
    log: str = ""
    """Log line (e.g. ``"to=<jane@example.com>, ... status=sent (250 OK)"``)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "sending_id": d.nullable_int("SendingId"),
            "email": d.string("Email"),
            "date": d.instant("Date"),
            "log": d.string("Log"),
        }


# ---------------------------------------------------------------------------------------------
# Cloud
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, kw_only=True)
class CloudSpace(ApiObject):
    """Usage of your OxiMailing cloud storage, in MB.

    See https://api.oximailing.com/doc/#/cloud/get_cloud_space
    """

    max: float = 0.0
    """Storage allowed for the account (MB)."""
    used_for_files: float = 0.0
    """Space used by files (images, attachments...), in MB."""
    used_for_campaigns: float = 0.0
    """Space used by campaigns of the OxiMailing software, in MB."""
    available: float = 0.0
    """Remaining space (MB)."""

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "max": d.decimal("max"),
            "used_for_files": d.decimal("used_for_files"),
            "used_for_campaigns": d.decimal("used_for_campaigns"),
            "available": d.decimal("available"),
        }


@dataclass(frozen=True, kw_only=True)
class CloudFile(ApiObject):
    """A file, a folder or a campaign stored on the OxiMailing cloud.

    See https://api.oximailing.com/doc/#/cloud/get_cloud_files
    """

    TYPE_FILE: ClassVar[str] = "file"
    TYPE_DIR: ClassVar[str] = "dir"
    TYPE_CAMPAIGN: ClassVar[str] = "campaign"

    name: str = ""
    """Name of the file or folder."""
    path: str = ""
    """Folder containing the file."""
    size: int = 0
    """Size in bytes."""
    type: str = ""
    """One of the ``TYPE_*`` constants: ``"file"``, ``"dir"`` or ``"campaign"``."""
    http: str | None = None
    """Public URL of the file, to use in your messages (``None`` if not available)."""
    modify: str = ""
    """Last modification as sent by the API (``"YYYYMMDDhhmmss"``, Paris time)."""

    @property
    def is_folder(self) -> bool:
        return self.type == self.TYPE_DIR

    @property
    def modified_at(self) -> datetime | None:
        """Last modification (``None`` if unknown)."""
        if len(self.modify) < 14 or not self.modify[:14].isdigit():
            return None
        try:
            return datetime.strptime(self.modify[:14], "%Y%m%d%H%M%S").replace(tzinfo=PARIS)
        except ValueError:
            return None

    @classmethod
    def _fields(cls, d: Data) -> dict[str, Any]:
        return {
            "name": d.string("name"),
            "path": d.string("path"),
            "size": d.integer("size"),
            "type": d.string("type"),
            "http": d.nullable_string("http"),
            "modify": d.string("modify"),
        }


# ---------------------------------------------------------------------------------------------


def _empty_to_none(value: str | None) -> str | None:
    return None if value is None or value.strip() == "" else value


def _recipients(items: Any) -> tuple[SendingRecipient, ...]:
    if not isinstance(items, list):
        return ()
    result: list[SendingRecipient] = []
    for item in items:
        if isinstance(item, Mapping):
            result.append(SendingRecipient._from_data(Data.of(item)))
        elif isinstance(item, str):
            result.append(SendingRecipient(email=item, raw_data={"Email": item}))
    return tuple(result)


def _contact_fields(fields: Any) -> tuple[ContactField, ...]:
    if not isinstance(fields, list):
        return ()
    result: list[ContactField] = []
    for item in fields:
        if isinstance(item, Mapping):
            d = Data.of(item)
            key = d.string("key")
            result.append(ContactField(key=key, label=d.string("label", key), type=d.string("type")))
        elif isinstance(item, (str, int, float)) and not isinstance(item, bool):
            result.append(ContactField(key=str(item), label=str(item), type=""))
    return tuple(result)
