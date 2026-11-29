"""Domains and tools components."""

from __future__ import annotations

from typing import Any, ClassVar

from .._data import Data
from ..objects import Domain, DomainSpfCheck, LinkCheck, ReservedDomain, SpfCheck
from ._base import Component


class DomainsAPI(Component):
    """Domains of your account: authentication (SPF, DKIM, DMARC), customization of the tracking links,
    SPF checks, and domains reserved through OxiMailing.

    See https://api.oximailing.com/doc/#/domains
    """

    LANGUAGE_EN: ClassVar[str] = "en"
    LANGUAGE_FR: ClassVar[str] = "fr"

    TRACKING_METHOD_DNS: ClassVar[str] = "dns"
    """Tracking links on a subdomain of yours, with a CNAME record (HTTPS managed by OxiMailing)."""
    TRACKING_METHOD_FILES: ClassVar[str] = "files"
    """Tracking links served by redirection scripts uploaded on your website."""

    def get_domains(self, lng: str | None = None) -> list[Domain]:
        """Gets the domains of your account (fully authenticated or not).

        :param lng: language of the authentication guides (``Domain.documentation``): ``LANGUAGE_EN``
            (default of the API) or ``LANGUAGE_FR``.
        :return: the domains (empty list if none).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/domains/get_domains
        """
        json = self._transport.request("GET", "/domains", query={"lng": lng}).json()
        return [Domain._from_data(d) for d in Data.list_of(json)]

    def get_domain(self, domain: str, lng: str | None = None) -> Domain | None:
        """Gets one domain of your account.

        :param domain: the domain (e.g. ``"example.com"``).
        :param lng: language of the authentication guide: ``LANGUAGE_EN`` (default) or ``LANGUAGE_FR``.
        :return: the domain, or ``None`` if it is not on your account.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/domains/get_domains
        """
        json = self._transport.request("GET", "/domains", query={"domain": domain, "lng": lng}).json()
        if isinstance(json, list):  # tolerates an array of one domain
            items = Data.list_of(json)
            return Domain._from_data(items[0]) if items else None
        return Domain._from_data(Data.of(json)) if isinstance(json, dict) else None

    def add_domain(self, domain: str, lng: str | None = None) -> None:
        """Adds a domain to your account and starts its authentication. Call :meth:`get_domain` then to
        get the authentication guide. Generic domains (gmail.com...) can't be added: you must own the
        domain or be its technical contact.
        :raises OxiMailingError: 400 with the reason when the domain can't be added.
        See https://api.oximailing.com/doc/#/domains/post_domains
        """
        self._transport.request("POST", "/domains", query={"domain": domain, "lng": lng})

    def delete_domain(self, domain: str) -> None:
        """Removes a domain from your account.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/domains/delete_domains
        """
        self._transport.request("DELETE", "/domains", query={"domain": domain})

    def refresh_domain(self, domain: str) -> None:
        """Runs the authentication tests of a domain again (after a change of your DNS records; DNS caches
        may delay the result).

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/domains/get_domains_refresh
        """
        self._transport.request("GET", "/domains/refresh", query={"domain": domain})

    def set_tracking_by_dns(self, domain: str, subdomain: str, lng: str | None = None) -> None:
        """Customizes the tracking links of a domain with the dns method: create a CNAME record
        ``[subdomain].[domain]`` pointing to the server given by
        ``Domain.auth_detail["TRCK"]["TRCK_dns_redirectto"]``. HTTPS is enabled by OxiMailing within
        minutes once the CNAME is in place. The CNAME must point directly to our server (no proxy such as
        Cloudflare when your website sends HSTS with includeSubDomains).

        Until the customization is valid, your emails use the default tracking links.

        :param domain: the domain (e.g. ``"example.com"``).
        :param subdomain: subdomain of the tracking links (e.g. ``"stats"`` for stats.example.com).
        :param lng: language of the error messages: ``LANGUAGE_EN`` (default) or ``LANGUAGE_FR``.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/domains/put_domains_tracking
        """
        self._transport.request(
            "PUT",
            "/domains/tracking",
            query={"domain": domain, "lng": lng},
            json_body={"method": self.TRACKING_METHOD_DNS, "subdomain": subdomain},
        )

    def set_tracking_by_files(
        self,
        domain: str,
        open_path: str,
        click_path: str,
        unsub_path: str,
        https: bool = False,
        subdomain: str = "",
        lng: str | None = None,
    ) -> None:
        """Customizes the tracking links of a domain with the files method: upload the redirection scripts
        (``Domain.auth_detail["TRCK"]["TRCK_files_archives"]``) on your website, at the paths of your choice.

        :param open_path: path of the opens script, starting with ``/`` (e.g. ``"/o.php"``).
        :param click_path: path of the clicks script (e.g. ``"/c.php"``).
        :param unsub_path: path of the unsubscriptions script (e.g. ``"/d.php"``).
        :param https: ``True`` if your website is served over HTTPS.
        :param subdomain: optional subdomain of your website (e.g. ``"www"``).
        :param lng: language of the error messages: ``LANGUAGE_EN`` (default) or ``LANGUAGE_FR``.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/domains/put_domains_tracking
        """
        body: dict[str, Any] = {
            "method": self.TRACKING_METHOD_FILES,
            "https": https,
            "path_open": open_path,
            "path_click": click_path,
            "path_unsub": unsub_path,
        }
        if subdomain != "":
            body["subdomain"] = subdomain
        self._transport.request("PUT", "/domains/tracking", query={"domain": domain, "lng": lng}, json_body=body)

    def check_spf(self, domain: str | None = None) -> list[DomainSpfCheck]:
        """Checks the SPF record of your domains for OxiMailing (valid and including OxiMailing).

        :param domain: one of your domains, or ``None`` to check all of them.
        :raises OxiMailingError: 400 when the domain is not on your account.
        See https://api.oximailing.com/doc/#/domains/get_domains_checkspf
        """
        json = self._transport.request("GET", "/domains/checkspf", query={"domain": domain}).json()
        # Answer grouped by result: {"OK": {"example.com": {...}}, "KO": {...}}
        result: list[DomainSpfCheck] = []
        for group in Data.of(json).to_dict().values():
            if not isinstance(group, dict):
                continue
            for name, check in group.items():
                values = Data.of(check).to_dict()
                values["Domain"] = str(name)
                result.append(DomainSpfCheck.from_dict(values))
        return result

    def get_reserved_domains(self) -> list[ReservedDomain]:
        """Gets the domains you reserved (bought) through OxiMailing (empty list if none).

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/domains/get_domains_reserved
        """
        json = self._transport.request("GET", "/domains/reserved").json()
        return [ReservedDomain._from_data(d) for d in Data.list_of(json)]


class ToolsAPI(Component):
    """Emailing tools.

    See https://api.oximailing.com/doc/#/tools
    """

    def check_spf(self, domain: str) -> SpfCheck:
        """Checks the syntax and the validity of the SPF record of any domain (RFC 7208). To check that
        one of your domains is prepared for OxiMailing, see ``domains_api.check_spf()``.

        :param domain: domain to analyze (e.g. ``"example.com"``).
        :raises OxiMailingError: 400 for an invalid domain.
        See https://api.oximailing.com/doc/#/tools/get_tools_checkspf
        """
        json = self._transport.request("GET", "/tools/checkspf", query={"domain": domain}).json()
        return SpfCheck._from_data(Data.of(json))

    def check_links(self, html: str) -> list[LinkCheck]:
        """Checks the links of an HTML content: format, and for HTTP(S) links, that they answer. The HTML
        is posted in the body of the request (no length limit of the URL).

        :return: one entry per link (empty when the HTML has no link).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/tools/get_tools_checklinks
        """
        json = self._transport.request("POST", "/tools/checklinks", form={"html": html}).json()
        return [LinkCheck._from_data(link) for link in Data.list_of(json)]
