"""The OxiMailing client."""

from __future__ import annotations

from types import TracebackType

import httpx

from ._transport import DEFAULT_CONNECT_TIMEOUT, DEFAULT_MAX_RETRIES, DEFAULT_TIMEOUT, Transport
from .components import (
    BlacklistsAPI,
    BouncesAPI,
    CallbacksAPI,
    CloudAPI,
    ComplaintsAPI,
    DomainsAPI,
    HistoryAPI,
    ListsAPI,
    SendAPI,
    SendersAPI,
    ToolsAPI,
    TrackingAccountsAPI,
    TrackingAPI,
    UserAPI,
)


class OxiMailingClient:
    """API client for OxiMailing (https://api.oximailing.com/doc/).

    Every feature of the API is exposed by a component, available as an attribute:

    - ``user_api``: your account (credits, subscription, tracking accounts...)
    - ``senders_api``: authorized senders
    - ``domains_api``: authenticated domains, tracking links, SPF checks, reserved domains
    - ``send_api``: send now or schedule a message, check the sending capacity, scheduled sendings
    - ``lists_api``: contact lists and their contacts
    - ``blacklists_api``: unsubscribe lists (unsubscribed recipients, one per tracking account)
    - ``bounces_api``: bounce list (invalid addresses)
    - ``complaints_api``: spam complaints
    - ``tracking_api``: events, statistics and report URLs of tracked sendings
    - ``tracking_accounts_api``: tracking accounts
    - ``history_api``: sendings history and delivery logs
    - ``callbacks_api``: URL called when events are recorded
    - ``cloud_api``: files and campaigns stored on the OxiMailing cloud
    - ``tools_api``: SPF and links checkers

    All the components share one HTTP client. The client can be used as a context manager, which closes
    the HTTP client at the end (or call :meth:`close`).
    """

    def __init__(
        self,
        login: str,
        password: str,
        *,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        user_agent: str | None = None,
        transport: httpx.BaseTransport | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        """
        :param login: API login (create your API keys in your account: https://account.oxemis.com).
        :param password: API password.
        :param base_url: API URL (default ``https://api.oximailing.com``).
        :param timeout: maximum duration of a request, in seconds (default 30).
        :param connect_timeout: maximum duration of the connection, in seconds (default 10).
        :param max_retries: retries when the API answers HTTP 429 "too many requests" (default 3), waiting
            for the delay given by the ``Retry-After`` header. The API accepts 10 requests per second and
            per IP address.
        :param user_agent: text appended to the User-Agent header (your application name and version).
        :param transport: ``httpx`` transport, for tests (e.g. ``httpx.MockTransport``).
        :param http_client: your own ``httpx.Client`` (proxies, certificates...). Its timeouts are used;
            it is not closed by :meth:`close`. Not with ``transport``.
        :raises ValueError: when an option is invalid.
        """
        self._transport = Transport(
            login,
            password,
            base_url=base_url,
            timeout=timeout,
            connect_timeout=connect_timeout,
            max_retries=max_retries,
            user_agent=user_agent,
            transport=transport,
            http_client=http_client,
        )
        t = self._transport
        self.user_api = UserAPI(t)
        self.senders_api = SendersAPI(t)
        self.domains_api = DomainsAPI(t)
        self.send_api = SendAPI(t)
        self.lists_api = ListsAPI(t)
        self.blacklists_api = BlacklistsAPI(t)
        self.bounces_api = BouncesAPI(t)
        self.complaints_api = ComplaintsAPI(t)
        self.tracking_api = TrackingAPI(t)
        self.tracking_accounts_api = TrackingAccountsAPI(t)
        self.history_api = HistoryAPI(t)
        self.callbacks_api = CallbacksAPI(t)
        self.cloud_api = CloudAPI(t)
        self.tools_api = ToolsAPI(t)

    @property
    def base_url(self) -> str:
        """Base URL of the API."""
        return self._transport.base_url

    @property
    def user_agent(self) -> str:
        """User-Agent header sent with every request."""
        return self._transport.user_agent

    def close(self) -> None:
        """Closes the HTTP client (unless it was given with ``http_client``)."""
        self._transport.close()

    def __enter__(self) -> OxiMailingClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
