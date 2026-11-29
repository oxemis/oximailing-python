"""Cloud component."""

from __future__ import annotations

import os

from .._data import Data
from ..message import StrPath, read_local_file
from ..objects import CloudFile, CloudSpace
from ._base import Component


def _bool(value: bool) -> str:
    """The Cloud of the API expects the strings "true" / "false" (not "1" / "0")."""
    return "true" if value else "false"


def _path(path: str) -> str | None:
    return None if path == "" else path


class CloudAPI(Component):
    """OxiMailing cloud: files used in your messages (images, documents...), with a public URL, and
    campaigns of the OxiMailing software (``.oximailing`` and former ``.emailing`` files).

    ``path`` is the folder (``""`` or ``"/"`` = root, ``"/images/2026"`` = subfolder).

    See https://api.oximailing.com/doc/#/cloud
    """

    def get_space(self) -> CloudSpace:
        """Gets the usage of your cloud storage (MB).

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/get_cloud_space
        """
        return CloudSpace._from_data(Data.of(self._transport.request("GET", "/cloud/space").json()))

    # -- Files -----------------------------------------------------------------------------------

    def list_files(self, path: str = "", recursive: bool = True) -> list[CloudFile]:
        """Lists the files of a folder.

        :param path: folder (``""`` = root).
        :param recursive: also list the files of the subfolders (default).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/get_cloud_files
        """
        return self._listing("/cloud/files", path, recursive)

    def download_file(self, file_name: str, path: str = "") -> bytes:
        """Downloads a file.

        :param path: folder of the file (``""`` = root).
        :return: raw content of the file.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/get_cloud_file
        """
        return self._download("/cloud/file", file_name, path)

    def upload_file(
        self, local_file: StrPath, path: str = "", overwrite: bool = False, file_name: str | None = None
    ) -> CloudFile:
        """Uploads a file of the disk.

        :param local_file: path of the file to upload.
        :param path: destination folder (``""`` = root).
        :param overwrite: replace a file of the same name.
        :param file_name: name on the cloud (default: name of the local file).
        :return: the uploaded file (with its public URL in ``http``).
        :raises OxiMailingError: also ``REASON_FILE_NOT_FOUND`` / ``REASON_INVALID_FILE`` for the local file.
        See https://api.oximailing.com/doc/#/cloud/post_cloud_file
        """
        name = file_name or os.path.basename(os.fspath(local_file))
        return self.upload_file_content(read_local_file(local_file), name, path, overwrite)

    def upload_file_content(
        self, content: bytes | str, file_name: str, path: str = "", overwrite: bool = False
    ) -> CloudFile:
        """Uploads a file from memory.

        :param content: raw content (a ``str`` is encoded in UTF-8).
        :param file_name: name on the cloud (e.g. ``"logo.png"``).
        :param path: destination folder (``""`` = root).
        :param overwrite: replace a file of the same name.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/post_cloud_file
        """
        data = content.encode("utf-8") if isinstance(content, str) else bytes(content)
        return self._upload("/cloud/file", data, file_name, path, overwrite)

    def rename_file(self, file_name: str, new_name: str, path: str = "", overwrite: bool = False) -> CloudFile:
        """Renames a file.

        :param overwrite: replace a file named ``new_name``.
        :return: the renamed file.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/post_cloud_file_rename
        """
        return self._rename("/cloud/file/rename", file_name, new_name, path, overwrite)

    def delete_file(self, file_name: str, path: str = "") -> None:
        """Deletes a file.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/delete_cloud_file
        """
        self._transport.request("DELETE", "/cloud/file", query={"filename": file_name, "path": _path(path)})

    # -- Folders ---------------------------------------------------------------------------------

    def list_folders(self, path: str = "", recursive: bool = True) -> list[CloudFile]:
        """Lists the folders of the files.

        :param path: parent folder (``""`` = root).
        :param recursive: also list the subfolders (default).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/get_cloud_folders
        """
        return self._listing("/cloud/folders", path, recursive)

    def create_folder(self, folder_name: str, path: str = "") -> None:
        """Creates a folder.

        :param path: parent folder (``""`` = root).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/post_cloud_folders
        """
        self._transport.request("POST", "/cloud/folders", form={"foldername": folder_name, "path": _path(path)})

    def rename_folder(self, folder_name: str, new_name: str, path: str = "") -> None:
        """Renames a folder.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/post_cloud_folders_rename
        """
        self._transport.request(
            "POST",
            "/cloud/folders/rename",
            form={"foldername": folder_name, "newname": new_name, "path": _path(path)},
        )

    def delete_folder(self, folder_name: str, path: str = "") -> None:
        """Deletes a folder.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/delete_cloud_folders
        """
        self._transport.request("DELETE", "/cloud/folders", query={"foldername": folder_name, "path": _path(path)})

    # -- Campaigns of the OxiMailing software ----------------------------------------------------

    def list_campaigns(self, path: str = "", recursive: bool = True) -> list[CloudFile]:
        """Lists the campaigns of the OxiMailing software stored on the cloud.

        :param path: folder (``""`` = root).
        :param recursive: also list the campaigns of the subfolders (default).
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/get_cloud_campaigns
        """
        return self._listing("/cloud/campaigns", path, recursive)

    def download_campaign(self, file_name: str, path: str = "") -> bytes:
        """Downloads a campaign file.

        :return: raw content of the file.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/get_cloud_campaign
        """
        return self._download("/cloud/campaign", file_name, path)

    def upload_campaign(
        self, local_file: StrPath, path: str = "", overwrite: bool = False, file_name: str | None = None
    ) -> CloudFile:
        """Uploads a campaign file. Its name must end with ``.oximailing`` (or ``.emailing``, former
        software).

        :param local_file: path of the file to upload.
        :param path: destination folder (``""`` = root).
        :param overwrite: replace a campaign of the same name.
        :param file_name: name on the cloud (default: name of the local file).
        :raises OxiMailingError: also ``REASON_FILE_NOT_FOUND`` / ``REASON_INVALID_FILE`` for the local file.
        See https://api.oximailing.com/doc/#/cloud/post_cloud_campaign
        """
        name = file_name or os.path.basename(os.fspath(local_file))
        return self._upload("/cloud/campaign", read_local_file(local_file), name, path, overwrite)

    def rename_campaign(self, file_name: str, new_name: str, path: str = "", overwrite: bool = False) -> CloudFile:
        """Renames a campaign (the new name must keep the extension of the file).

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/post_cloud_campaign_rename
        """
        return self._rename("/cloud/campaign/rename", file_name, new_name, path, overwrite)

    def move_campaign(self, file_name: str, target_path: str, path: str = "", overwrite: bool = False) -> CloudFile:
        """Moves a campaign to another folder.

        :param target_path: destination folder.
        :param path: current folder (``""`` = root).
        :param overwrite: replace a campaign of the same name in the destination.
        :return: the moved campaign.
        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/post_cloud_campaign_move
        """
        json = self._transport.request(
            "POST",
            "/cloud/campaign/move",
            form={"filename": file_name, "target": target_path, "path": _path(path), "overwrite": _bool(overwrite)},
        ).json()
        return CloudFile._from_data(Data.of(json))

    def delete_campaign(self, file_name: str, path: str = "") -> None:
        """Deletes a campaign.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/delete_cloud_campaign
        """
        self._transport.request("DELETE", "/cloud/campaign", query={"filename": file_name, "path": _path(path)})

    def list_campaign_folders(self, path: str = "", recursive: bool = True) -> list[CloudFile]:
        """Lists the folders of the campaigns.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/get_cloud_campaignsfolders
        """
        return self._listing("/cloud/campaignsfolders", path, recursive)

    def create_campaign_folder(self, folder_name: str, path: str = "") -> None:
        """Creates a folder of campaigns.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/post_cloud_campaignsfolders
        """
        self._transport.request(
            "POST", "/cloud/campaignsfolders", form={"foldername": folder_name, "path": _path(path)}
        )

    def rename_campaign_folder(self, folder_name: str, new_name: str, path: str = "") -> None:
        """Renames a folder of campaigns.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/post_cloud_campaignsfolders_rename
        """
        self._transport.request(
            "POST",
            "/cloud/campaignsfolders/rename",
            form={"foldername": folder_name, "newname": new_name, "path": _path(path)},
        )

    def delete_campaign_folder(self, folder_name: str, path: str = "") -> None:
        """Deletes a folder of campaigns.

        :raises OxiMailingError:
        See https://api.oximailing.com/doc/#/cloud/delete_cloud_campaignsfolders
        """
        self._transport.request(
            "DELETE", "/cloud/campaignsfolders", query={"foldername": folder_name, "path": _path(path)}
        )

    # --------------------------------------------------------------------------------------------

    def _listing(self, route: str, path: str, recursive: bool) -> list[CloudFile]:
        json = self._transport.request("GET", route, query={"path": _path(path), "recursive": _bool(recursive)}).json()
        return [CloudFile._from_data(f) for f in Data.list_of(json)]

    def _download(self, route: str, file_name: str, path: str) -> bytes:
        response = self._transport.request(
            "GET", route, query={"filename": file_name, "path": _path(path)}, accept="*/*"
        )
        return response.content

    def _rename(self, route: str, file_name: str, new_name: str, path: str, overwrite: bool) -> CloudFile:
        json = self._transport.request(
            "POST",
            route,
            form={"filename": file_name, "newname": new_name, "path": _path(path), "overwrite": _bool(overwrite)},
        ).json()
        return CloudFile._from_data(Data.of(json))

    def _upload(self, route: str, content: bytes, file_name: str, path: str, overwrite: bool) -> CloudFile:
        form: dict[str, str | None] = {"overwrite": _bool(overwrite), "path": _path(path)}
        json = self._transport.request("POST", route, files={"file": (file_name, content, None)}, form=form).json()
        return CloudFile._from_data(Data.of(json))
