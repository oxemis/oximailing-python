# Changelog

All notable changes to this library are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-12-28

### Added

- `lists_api.set_tracking_consent()`: sets the consent to open tracking of contacts of a list. The choice made by the
  recipients themselves is kept, unless you ask to overwrite it.
- `ContactImportResult.consent_kept`: number of contacts whose consent was not applied for this reason.

## [1.0.0] - 2026-11-29

First release of the official Python client, with the same coverage as the PHP library
(`oxemis/oximailing` 1.2.0).

### Added

- `OxiMailingClient` with one component per domain of the API, sharing one `httpx` client:
  `user_api`, `senders_api`, `domains_api`, `send_api`, `lists_api`, `blacklists_api` (unsubscribe lists),
  `bounces_api`, `complaints_api`, `tracking_api`, `tracking_accounts_api`, `history_api`, `callbacks_api`,
  `cloud_api`, `tools_api`. Every documented route of the API is covered.
- Options of the client: `base_url`, `timeout`, `connect_timeout`, `max_retries` (HTTP 429, honouring
  `Retry-After`), `user_agent`, `transport` (e.g. `httpx.MockTransport` for tests), `http_client`.
  Context manager and `close()`.
- `Message`, `Recipient`, `Attachment`, `InlineAttachment` and `Header` to build sendings: named recipients
  or a contact list, merge fields, attachments for every recipient or for one recipient only, inline images,
  tracking consent, scheduling, campaign options, CC / BCC / Reply-To, custom headers.
- `send_api`: `send()`, `send_multiple()`, `send_json()`, `send_json_multiple()`, `check_capacity()` and
  `check_capacities()` (POST /send/check), scheduled sendings.
- `lists_api`: contact lists and their contacts, paginated reading with the `x-contacts-*` counters,
  `iterate_contacts()`, import modes ignore / insert / update.
- `blacklists_api` and `bounces_api`: pages with the synchronisation counters, details, `iterate_entries()`,
  `get_sync_info()`, several addresses per call (sent in the body of the request).
- `tracking_api`: events (several types at once), summed statistics or statistics per sending, report URLs.
- `cloud_api`: space, files and folders, campaigns of the OxiMailing software and their folders (binary
  downloads, multipart uploads).
- Immutable, typed objects (`@dataclass(frozen=True)`) for every answer, built without case sensitivity,
  ignoring unknown fields and keeping the raw data in `raw_data`. Instants are timezone-aware `datetime`
  objects; calendar days are `datetime.date` objects (day included).
- `OxiMailingError` for every failure of the API, of the network or detected by the library, with `code`,
  `http_status`, `reason`, `details`, `response_body`, `is_network_error` and the original error as
  `__cause__`. `reason` is the reason of the API, or `None`; errors detected by the library have the code 666
  and the reason `INVALID_ARGUMENT`, `INVALID_RESPONSE`, `FILE_NOT_FOUND` or `INVALID_FILE`. Only an invalid
  option of the client raises `TypeError`.
- Methods that perform an action (add, delete, rename, set...) return `None` and raise on failure; they
  return the object given by the API when there is one (created list, uploaded file, import counters...).
- Collections are always returned as lists, tuples or dicts, empty when there is nothing; a missing single
  object is `None`.
- Type hints checked with `mypy --strict` (`py.typed`), Python 3.10 or higher, `httpx` as only dependency.
