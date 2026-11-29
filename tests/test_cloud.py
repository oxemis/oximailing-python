from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from conftest import MockApi, form, query, raises_reason, route
from oximailing import CloudFile, OxiMailingClient, OxiMailingError


def file(name: str, kind: str = "file") -> dict[str, Any]:
    return {
        "name": name,
        "modify": "20261129102022",
        "size": 20,
        "type": kind,
        "http": "https://files.example.com/" + name,
        "path": "/images",
    }


def test_space(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"max": 500, "used_for_files": 12.5, "used_for_campaigns": "2", "available": 485.5})
    space = client.cloud_api.get_space()
    assert route(api.last) == ("GET", "/cloud/space")
    assert space.max == 500.0
    assert space.used_for_files == 12.5
    assert space.used_for_campaigns == 2.0
    assert space.available == 485.5


def test_listings_send_true_or_false(api: MockApi, client: OxiMailingClient) -> None:
    api.json([file("logo.png")])
    files = client.cloud_api.list_files("/images", False)
    assert route(api.last) == ("GET", "/cloud/files")
    assert query(api.last) == {"path": "/images", "recursive": "false"}
    assert files[0].name == "logo.png"
    assert files[0].modified_at is not None
    assert files[0].modified_at.strftime("%Y-%m-%d %H:%M:%S") == "2026-11-29 10:20:22"
    assert not files[0].is_folder

    api.json([file("images", CloudFile.TYPE_DIR)])
    folders = client.cloud_api.list_folders()
    assert route(api.last) == ("GET", "/cloud/folders")
    assert query(api.last) == {"recursive": "true"}
    assert folders[0].is_folder

    api.json([file("offer.oximailing", CloudFile.TYPE_CAMPAIGN)])
    client.cloud_api.list_campaigns()
    assert route(api.last) == ("GET", "/cloud/campaigns")

    api.json([])
    assert client.cloud_api.list_campaign_folders("/Archive", recursive=False) == []
    assert route(api.last) == ("GET", "/cloud/campaignsfolders")
    assert query(api.last) == {"path": "/Archive", "recursive": "false"}


def test_download_is_binary(api: MockApi, client: OxiMailingClient) -> None:
    binary = b"\x89PNG\r\n\x1a\n\x00\x01\xff"
    api.raw(binary, 200, {"Content-Type": "application/octet-stream"})
    assert client.cloud_api.download_file("logo.png", "/images") == binary
    assert route(api.last) == ("GET", "/cloud/file")
    assert query(api.last) == {"filename": "logo.png", "path": "/images"}
    assert api.last.headers["Accept"] == "*/*"

    api.raw(b"campaign")
    assert client.cloud_api.download_campaign("offer.oximailing") == b"campaign"
    assert route(api.last) == ("GET", "/cloud/campaign")
    assert query(api.last) == {"filename": "offer.oximailing"}


def test_download_error_is_an_exception(api: MockApi, client: OxiMailingClient) -> None:
    api.json({"Code": 404, "Message": "File not found"}, 404)
    with pytest.raises(OxiMailingError) as info:
        client.cloud_api.download_file("missing.png")
    assert info.value.code == 404
    assert info.value.reason is None


def test_upload_is_multipart(api: MockApi, client: OxiMailingClient) -> None:
    api.json(file("logo.png"))
    uploaded = client.cloud_api.upload_file_content(b"PNGDATA", "logo.png", "/images", True)
    request = api.last
    assert route(request) == ("POST", "/cloud/file")
    assert request.headers["Content-Type"].startswith("multipart/form-data")
    body = request.content
    assert b'name="file"; filename="logo.png"' in body
    assert b"PNGDATA" in body
    assert re.search(rb'name="overwrite"\r\n\r\ntrue\r\n', body)
    assert re.search(rb'name="path"\r\n\r\n/images\r\n', body)
    assert uploaded.http == "https://files.example.com/logo.png"

    api.json(file("logo.png"))
    client.cloud_api.upload_file_content("text", "notes.txt")
    body = api.last.content
    assert re.search(rb'name="overwrite"\r\n\r\nfalse\r\n', body)
    assert b'name="path"' not in body


def test_upload_from_disk(api: MockApi, client: OxiMailingClient, tmp_path: Path) -> None:
    local = tmp_path / "banner.png"
    local.write_bytes(b"BANNER")
    api.json(file("banner.png"))
    client.cloud_api.upload_file(local, "/images")
    assert b'filename="banner.png"' in api.last.content
    assert b"BANNER" in api.last.content

    campaign = tmp_path / "offer.oximailing"
    campaign.write_bytes(b"CAMPAIGN")
    api.json(file("renamed.oximailing", CloudFile.TYPE_CAMPAIGN))
    client.cloud_api.upload_campaign(campaign, overwrite=True, file_name="renamed.oximailing")
    assert route(api.last) == ("POST", "/cloud/campaign")
    assert b'filename="renamed.oximailing"' in api.last.content


def test_upload_of_missing_local_file(client: OxiMailingClient, tmp_path: Path) -> None:
    with raises_reason(OxiMailingError.REASON_FILE_NOT_FOUND):
        client.cloud_api.upload_campaign(tmp_path / "missing.oximailing")
    with raises_reason(OxiMailingError.REASON_FILE_NOT_FOUND):
        client.cloud_api.upload_file(str(tmp_path / "missing.png"))


def test_rename_move_delete(api: MockApi, client: OxiMailingClient) -> None:
    api.json(file("new.png"))
    renamed = client.cloud_api.rename_file("old.png", "new.png", "/images", True)
    assert renamed.name == "new.png"
    assert route(api.last) == ("POST", "/cloud/file/rename")
    assert form(api.last) == {"filename": "old.png", "newname": "new.png", "path": "/images", "overwrite": "true"}

    api.json(file("offer.oximailing", CloudFile.TYPE_CAMPAIGN))
    client.cloud_api.move_campaign("offer.oximailing", "/archive")
    assert route(api.last) == ("POST", "/cloud/campaign/move")
    assert form(api.last) == {"filename": "offer.oximailing", "target": "/archive", "overwrite": "false"}

    api.json(file("b.oximailing", CloudFile.TYPE_CAMPAIGN))
    client.cloud_api.rename_campaign("a.oximailing", "b.oximailing")
    assert route(api.last) == ("POST", "/cloud/campaign/rename")
    assert form(api.last) == {"filename": "a.oximailing", "newname": "b.oximailing", "overwrite": "false"}

    api.ok()
    client.cloud_api.delete_file("new.png", "/images")
    assert route(api.last) == ("DELETE", "/cloud/file")
    assert query(api.last) == {"filename": "new.png", "path": "/images"}

    api.ok()
    client.cloud_api.delete_campaign("b.oximailing")
    assert route(api.last) == ("DELETE", "/cloud/campaign")
    assert query(api.last) == {"filename": "b.oximailing"}


def test_folders(api: MockApi, client: OxiMailingClient) -> None:
    api.ok()
    client.cloud_api.create_folder("2026", "/images")
    assert route(api.last) == ("POST", "/cloud/folders")
    assert form(api.last) == {"foldername": "2026", "path": "/images"}

    api.ok()
    client.cloud_api.rename_folder("2026", "2027")
    assert route(api.last) == ("POST", "/cloud/folders/rename")
    assert form(api.last) == {"foldername": "2026", "newname": "2027"}

    api.ok()
    client.cloud_api.delete_folder("2027")
    assert route(api.last) == ("DELETE", "/cloud/folders")
    assert query(api.last) == {"foldername": "2027"}

    api.ok()
    client.cloud_api.create_campaign_folder("Archive")
    assert route(api.last) == ("POST", "/cloud/campaignsfolders")
    assert form(api.last) == {"foldername": "Archive"}
    api.ok()
    client.cloud_api.rename_campaign_folder("Archive", "Old", "/")
    assert route(api.last) == ("POST", "/cloud/campaignsfolders/rename")
    assert form(api.last) == {"foldername": "Archive", "newname": "Old", "path": "/"}
    api.ok()
    client.cloud_api.delete_campaign_folder("Old")
    assert route(api.last) == ("DELETE", "/cloud/campaignsfolders")
    assert query(api.last) == {"foldername": "Old"}
