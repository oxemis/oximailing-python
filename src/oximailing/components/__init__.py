"""Components of the client, one per domain of the API."""

from .account import CallbacksAPI, SendersAPI, TrackingAccountsAPI, UserAPI
from .cloud import CloudAPI
from .domains import DomainsAPI, ToolsAPI
from .exclusions import BlacklistsAPI, BouncesAPI, ComplaintsAPI
from .lists import ListsAPI
from .send import SendAPI
from .tracking import HistoryAPI, TrackingAPI

__all__ = [
    "BlacklistsAPI",
    "BouncesAPI",
    "CallbacksAPI",
    "CloudAPI",
    "ComplaintsAPI",
    "DomainsAPI",
    "HistoryAPI",
    "ListsAPI",
    "SendAPI",
    "SendersAPI",
    "ToolsAPI",
    "TrackingAPI",
    "TrackingAccountsAPI",
    "UserAPI",
]
