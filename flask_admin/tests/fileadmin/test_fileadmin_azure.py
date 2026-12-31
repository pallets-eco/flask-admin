import os
import typing as t
from uuid import uuid4

import pytest
from azure.storage.blob import BlobServiceClient

from flask_admin.contrib.fileadmin import azure
from flask_admin.contrib.fileadmin.azure import AzureFileAdmin

from .test_fileadmin import Base


class TestAzureFileAdmin(Base.FileAdminTests):
    @pytest.fixture(autouse=True)
    def setup_and_teardown(self) -> t.Generator[None, t.Any, None]:
        azure_connection_string = os.getenv(
            "AZURE_STORAGE_CONNECTION_STRING",
            "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;BlobEndpoint=http://localhost:10000/devstoreaccount1;",
        )
        self._container_name = f"fileadmin-tests-{uuid4()}"

        if not azure_connection_string or not self._container_name:
            raise ValueError("AzureFileAdmin test credentials not set, tests will fail")

        self._client = azure.BlobServiceClient.from_connection_string(
            azure_connection_string
        )
        self._client.create_container(self._container_name)
        file_name = "dummy.txt"
        file_path = os.path.join(self._test_files_root, file_name)
        blob_client = self._client.get_blob_client(self._container_name, file_name)
        with open(file_path, "rb") as file:
            blob_client.upload_blob(file)

        yield

        self._client.delete_container(self._container_name)

    def fileadmin_class(self) -> type[AzureFileAdmin]:
        return azure.AzureFileAdmin

    def fileadmin_args(
        self,
    ) -> tuple[tuple[BlobServiceClient, str], dict[t.Any, t.Any]]:
        return (self._client, self._container_name), {}

    def test_folder_operations_leave_name_prefix_siblings(self) -> None:
        storage = azure.AzureStorage(self._client, self._container_name)
        for name in ("img/.dir", "img/a.png", "img.png", "img2/b.png"):
            storage.write_file(name, b"data")

        def names() -> list[str]:
            container = self._client.get_container_client(self._container_name)
            blobs = container.list_blobs()
            return sorted(b.name for b in blobs if b.name != "dummy.txt")

        assert not storage.path_exists("im")
        assert not storage.is_dir("im")
        assert [f[1] for f in storage.get_files("img", "img")] == ["img/a.png"]

        storage.rename_path("img", "pics")
        assert names() == ["img.png", "img2/b.png", "pics/.dir", "pics/a.png"]

        storage.write_file("pics.png", b"data")
        storage.delete_tree("pics")
        assert names() == ["img.png", "img2/b.png", "pics.png"]

        storage.write_file("pics.png.bak", b"data")
        # a file is not a folder just because other names start with its name
        assert not storage.is_dir("pics.png")
        storage.delete_file("pics.png")
        assert names() == ["img.png", "img2/b.png", "pics.png.bak"]
