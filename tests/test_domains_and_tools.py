from __future__ import annotations

from typing import Any

from conftest import MockApi, form, json_body, query, route
from oximailing import Domain, OxiMailingClient


def domain(name: str) -> dict[str, Any]:
    return {
        "Domain": name,
        "Documentation": "https://auth.example.com/guide",
        "SPF_valid": True,
        "DKIM_valid": False,
        "TRCK_valid": "1",
        "DMARC_valid": 1,
        "Auth_detail": {"TRCK": {"TRCK_dns_redirectto": "trk.example.net", "TRCK_https": True}},
    }


def test_get_domains_with_language_and_auth_detail(api: MockApi, client: OxiMailingClient) -> None:
    api.json([domain("example.com"), domain("example.org")])
    domains = client.domains_api.get_domains("fr")
    assert len(domains) == 2
    assert route(api.last) == ("GET", "/domains")
    assert query(api.last) == {"lng": "fr"}

    first = domains[0]
    assert first.domain == "example.com"
    assert first.spf_valid is True
    assert first.dkim_valid is False
    assert first.trck_valid is True
    assert first.dmarc_valid is True
    assert first.auth_detail is not None
    assert first.auth_detail["TRCK"]["TRCK_dns_redirectto"] == "trk.example.net"

    api.no_content()
    assert client.domains_api.get_domains() == []


def test_get_domain(api: MockApi, client: OxiMailingClient) -> None:
    api.json(domain("example.com"))
    found = client.domains_api.get_domain("example.com")
    assert isinstance(found, Domain)
    assert query(api.last) == {"domain": "example.com"}

    api.json([domain("example.org")])  # an array of one domain is tolerated
    found = client.domains_api.get_domain("example.org", "en")
    assert found is not None and found.domain == "example.org"
    assert query(api.last) == {"domain": "example.org", "lng": "en"}

    api.no_content()
    assert client.domains_api.get_domain("unknown.example") is None


def test_add_delete_refresh(api: MockApi, client: OxiMailingClient) -> None:
    api.ok()
    client.domains_api.add_domain("example.com", "fr")
    assert route(api.last) == ("POST", "/domains")
    assert query(api.last) == {"domain": "example.com", "lng": "fr"}
    api.ok()
    client.domains_api.delete_domain("example.com")
    assert route(api.last) == ("DELETE", "/domains")
    assert query(api.last) == {"domain": "example.com"}
    api.ok()
    client.domains_api.refresh_domain("example.com")
    assert route(api.last) == ("GET", "/domains/refresh")
    assert query(api.last) == {"domain": "example.com"}


def test_tracking_by_dns(api: MockApi, client: OxiMailingClient) -> None:
    api.ok()
    client.domains_api.set_tracking_by_dns("example.com", "stats")
    assert route(api.last) == ("PUT", "/domains/tracking")
    assert query(api.last) == {"domain": "example.com"}
    assert json_body(api.last) == {"method": "dns", "subdomain": "stats"}


def test_tracking_by_files(api: MockApi, client: OxiMailingClient) -> None:
    api.ok()
    client.domains_api.set_tracking_by_files("example.com", "/o.php", "/c.php", "/d.php", True, "www", "fr")
    assert query(api.last) == {"domain": "example.com", "lng": "fr"}
    assert json_body(api.last) == {
        "method": "files",
        "https": True,
        "path_open": "/o.php",
        "path_click": "/c.php",
        "path_unsub": "/d.php",
        "subdomain": "www",
    }
    api.ok()
    client.domains_api.set_tracking_by_files("example.com", "/o.php", "/c.php", "/d.php")
    body = json_body(api.last)
    assert body["https"] is False and "subdomain" not in body


def test_check_spf_flattens_the_groups(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        {
            "OK": {
                "example.com": {
                    "SPF_Value": "v=spf1 include:_spf.example.net ~all",
                    "Result": "OK",
                    "Detail": "SPF Valid",
                }
            },
            "KO": {
                "example.org": {
                    "SPF_Value": "",
                    "Result": "KO",
                    "Detail": "SPF is invalid",
                    "Errors": ["[fatal] no record"],
                }
            },
        }
    )
    checks = client.domains_api.check_spf()
    assert route(api.last) == ("GET", "/domains/checkspf")
    assert query(api.last) == {}
    assert [c.domain for c in checks] == ["example.com", "example.org"]
    assert checks[0].is_valid
    assert not checks[1].is_valid
    assert checks[1].errors == ("[fatal] no record",)

    api.json({"OK (with notices)": {"example.net": {"Result": "OK (with notices)", "Notices": ["no mx"]}}})
    checks = client.domains_api.check_spf("example.net")
    assert query(api.last) == {"domain": "example.net"}
    assert checks[0].is_valid and checks[0].notices == ("no mx",)


def test_reserved_domains(api: MockApi, client: OxiMailingClient) -> None:
    api.json(
        [
            {
                "Domain": "example-mail.com",
                "EmailRedirection": "contact@example.com",
                "WebRedirection": "https://www.example.com",
                "CreatedAt": "2026-01-10T00:00:00+01:00",
                "ExpirationDate": "2027-01-10T00:00:00+01:00",
                "Ready": True,
            }
        ]
    )
    domains = client.domains_api.get_reserved_domains()
    assert route(api.last) == ("GET", "/domains/reserved")
    assert domains[0].domain == "example-mail.com"
    assert domains[0].ready
    assert domains[0].expiration_date is not None and domains[0].expiration_date.date().isoformat() == "2027-01-10"

    api.no_content()
    assert client.domains_api.get_reserved_domains() == []


def test_tools(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"SPF": "v=spf1 -all", "Result": "OK", "Errors": [], "Notices": ["no mx"]})
    spf = client.tools_api.check_spf("example.com")
    assert route(api.last) == ("GET", "/tools/checkspf")
    assert query(api.last) == {"domain": "example.com"}
    assert spf.is_valid
    assert spf.spf == "v=spf1 -all"
    assert spf.notices == ("no mx",)

    html = '<a href="https://www.example.com">x</a>'
    api.json(
        [
            {
                "Link": "https://www.example.com",
                "IsFormatValid": True,
                "IsLinkAccessible": False,
                "Scheme": "https",
                "Status": 404,
            }
        ]
    )
    links = client.tools_api.check_links(html)
    assert route(api.last) == ("POST", "/tools/checklinks")
    assert form(api.last) == {"html": html}, "The HTML is posted, not put in the URL."
    assert api.last.url.query == b""
    assert links[0].format_valid
    assert not links[0].link_accessible
    assert links[0].status == 404

    api.no_content()
    assert client.tools_api.check_links("<p>no link</p>") == []
