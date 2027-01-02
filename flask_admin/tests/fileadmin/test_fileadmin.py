import os
import os.path as op
import shutil
import tempfile
import typing as t
from contextlib import suppress
from io import BytesIO
from pathlib import Path

import pytest
from flask import Flask
from werkzeug.exceptions import NotFound

from flask_admin import Admin
from flask_admin.contrib import fileadmin
from flask_admin.contrib.fileadmin import FileAdmin
from flask_admin.contrib.fileadmin.azure import AzureFileAdmin
from flask_admin.contrib.fileadmin.s3 import S3FileAdmin
from flask_admin.theme import Bootstrap4Theme


@pytest.fixture(scope="function", autouse=True)
def initial_files() -> None:
    os.makedirs(op.join(op.dirname(__file__), "files"), exist_ok=True)
    if not op.exists(op.join(op.dirname(__file__), "files", "dummy.txt")):
        with open(op.join(op.dirname(__file__), "files", "dummy.txt"), "w") as fp:
            fp.write("any string")


class Base:
    class FileAdminTests:
        _test_files_root = op.join(op.dirname(__file__), "files")

        def fileadmin_class(self) -> type[S3FileAdmin | AzureFileAdmin]:
            raise NotImplementedError

        def fileadmin_args(self) -> tuple[tuple[t.Any, t.Any], dict[t.Any, t.Any]]:
            raise NotImplementedError

        def test_file_admin(
            self, app: Flask, admin: Admin, request: pytest.FixtureRequest
        ) -> None:
            fileadmin_class = self.fileadmin_class()
            fileadmin_args, fileadmin_kwargs = self.fileadmin_args()

            def finalizer() -> None:
                try:
                    os.remove(op.join(self._test_files_root, "dummy_renamed.txt"))
                    os.remove(op.join(self._test_files_root, "dummy2.txt"))
                    os.remove(op.join(self._test_files_root, "dummy-pdf.pdf"))
                except OSError:
                    pass

            request.addfinalizer(finalizer)

            class MyFileAdmin(fileadmin_class):  # type: ignore[valid-type, misc]
                editable_extensions = ("txt",)
                allowed_extensions = ("txt",)

            view_kwargs = dict(fileadmin_kwargs)
            view_kwargs.setdefault("name", "Files")
            view = MyFileAdmin(*fileadmin_args, **view_kwargs)

            admin.add_view(view)

            client = app.test_client()

            # index
            rv = client.get("/admin/myfileadmin/")
            assert rv.status_code == 200
            assert "path=dummy.txt" in rv.data.decode("utf-8")

            # rename
            rv = client.get("/admin/myfileadmin/rename/?path=dummy.txt")
            assert rv.status_code == 200
            assert "dummy.txt" in rv.data.decode("utf-8")
            assert 'value="dummy.txt"' in rv.data.decode("utf-8")

            rv = client.post(
                "/admin/myfileadmin/rename/?path=dummy.txt",
                data=dict(name="dummy_renamed.txt", path="dummy.txt"),
            )
            assert rv.status_code == 302

            rv = client.get("/admin/myfileadmin/")
            assert rv.status_code == 200
            assert "path=dummy_renamed.txt" in rv.data.decode("utf-8")
            assert "path=dummy.txt" not in rv.data.decode("utf-8")

            # upload
            rv = client.get("/admin/myfileadmin/upload/")
            assert rv.status_code == 200

            rv = client.post(
                "/admin/myfileadmin/upload/",
                data=dict(upload=(BytesIO(b""), "dummy.txt")),
            )
            data = rv.data.decode("utf-8")
            assert rv.status_code == 302

            rv = client.get("/admin/myfileadmin/")
            assert rv.status_code == 200
            assert "path=dummy.txt" in rv.data.decode("utf-8")
            assert "path=dummy_renamed.txt" in rv.data.decode("utf-8")

            # upload existing file
            rv = client.post(
                "/admin/myfileadmin/upload/",
                data=dict(upload=(BytesIO(b""), "dummy.txt")),
                follow_redirects=True,
            )
            data = rv.data.decode("utf-8")
            assert rv.status_code == 200
            assert "already exists." in data

            # upload invalid file type
            rv = client.post(
                "/admin/myfileadmin/upload/",
                data=dict(upload=(BytesIO(b""), "dummy-pdf.pdf")),
                follow_redirects=True,
            )
            data = rv.data.decode("utf-8")
            assert rv.status_code == 200
            assert "Invalid file type" in data

            # delete
            rv = client.post(
                "/admin/myfileadmin/delete/", data=dict(path="dummy_renamed.txt")
            )
            assert rv.status_code == 302

            rv = client.get("/admin/myfileadmin/")
            assert rv.status_code == 200
            assert "path=dummy_renamed.txt" not in rv.data.decode("utf-8")
            assert "path=dummy.txt" in rv.data.decode("utf-8")

            # mkdir
            rv = client.get("/admin/myfileadmin/mkdir/")
            assert rv.status_code == 200

            rv = client.post("/admin/myfileadmin/mkdir/", data=dict(name="dummy_dir"))
            assert rv.status_code == 302

            rv = client.get("/admin/myfileadmin/")
            assert rv.status_code == 200
            assert "path=dummy.txt" in rv.data.decode("utf-8")
            assert "path=dummy_dir" in rv.data.decode("utf-8")

            # rename - directory
            rv = client.get("/admin/myfileadmin/rename/?path=dummy_dir")
            assert rv.status_code == 200
            assert "dummy_dir" in rv.data.decode("utf-8")

            rv = client.post(
                "/admin/myfileadmin/rename/?path=dummy_dir",
                data=dict(name="dummy_renamed_dir", path="dummy_dir"),
            )
            assert rv.status_code == 302

            rv = client.get("/admin/myfileadmin/")
            assert rv.status_code == 200
            assert "path=dummy_renamed_dir" in rv.data.decode("utf-8")
            assert "path=dummy_dir" not in rv.data.decode("utf-8")

            # delete - directory
            rv = client.post(
                "/admin/myfileadmin/delete/", data=dict(path="dummy_renamed_dir")
            )
            assert rv.status_code == 302

            rv = client.get("/admin/myfileadmin/")
            assert rv.status_code == 200
            assert "path=dummy_renamed_dir" not in rv.data.decode("utf-8")
            assert "path=dummy.txt" in rv.data.decode("utf-8")

        def test_file_admin_edit(self, app: Flask, admin: Admin) -> None:
            fileadmin_class = self.fileadmin_class()
            fileadmin_args, fileadmin_kwargs = self.fileadmin_args()

            class MyFileAdmin(fileadmin_class):  # type: ignore[valid-type, misc]
                editable_extensions = ("txt",)

            view_kwargs = dict(fileadmin_kwargs)
            view_kwargs.setdefault("name", "Files")
            view = MyFileAdmin(*fileadmin_args, **view_kwargs)

            admin.add_view(view)

            client = app.test_client()

            # edit
            rv = client.get("/admin/myfileadmin/edit/?path=dummy.txt")
            assert rv.status_code == 200
            assert "dummy.txt" in rv.data.decode("utf-8")

            rv = client.post(
                "/admin/myfileadmin/edit/?path=dummy.txt",
                data=dict(content="new_string\n"),
            )
            assert rv.status_code == 302

            rv = client.post(
                "/admin/myfileadmin/edit/?path=dummy.txt",
                data=dict(content="new_string 😁\n"),
            )
            assert rv.status_code == 302

            rv = client.get("/admin/myfileadmin/edit/?path=dummy.txt")
            assert rv.status_code == 200
            assert "dummy.txt" in rv.data.decode("utf-8")
            assert "new_string" in rv.data.decode("utf-8")
            assert "😁" in rv.data.decode("utf-8")

        def test_modal_edit_bs4(self, app: Flask, babel: object | None) -> None:
            admin_bs4 = Admin(app, theme=Bootstrap4Theme())

            fileadmin_class = self.fileadmin_class()
            fileadmin_args, fileadmin_kwargs = self.fileadmin_args()

            class EditModalOn(fileadmin_class):  # type: ignore[valid-type, misc]
                edit_modal = True
                editable_extensions = ("txt",)

            class EditModalOff(fileadmin_class):  # type: ignore[valid-type, misc]
                edit_modal = False
                editable_extensions = ("txt",)

            on_view_kwargs = dict(fileadmin_kwargs)
            on_view_kwargs.setdefault("endpoint", "edit_modal_on")
            edit_modal_on = EditModalOn(*fileadmin_args, **on_view_kwargs)

            off_view_kwargs = dict(fileadmin_kwargs)
            off_view_kwargs.setdefault("endpoint", "edit_modal_off")
            edit_modal_off = EditModalOff(*fileadmin_args, **off_view_kwargs)

            admin_bs4.add_view(edit_modal_on)
            admin_bs4.add_view(edit_modal_off)

            client_bs4 = app.test_client()

            # bootstrap 3 - ensure modal window is added when edit_modal is
            # enabled
            rv = client_bs4.get("/admin/edit_modal_on/")
            assert rv.status_code == 200
            data = rv.data.decode("utf-8")
            assert "fa_modal_window" in data

            # bootstrap 3 - test modal disabled
            rv = client_bs4.get("/admin/edit_modal_off/")
            assert rv.status_code == 200
            data = rv.data.decode("utf-8")
            assert "fa_modal_window" not in data

        @pytest.mark.parametrize(
            "path, expected",
            [
                ("dummy.txt", True),
                ("folder/dummy.txt", True),
                ("folder/../secret.txt", True),
                ("../secret.txt", False),
                ("folder/../../secret.txt", False),
                ("../../secret.txt", False),
                ("/etc/passwd", False),
                ("", True),
                (".", True),
            ],
        )
        def test_is_in_folder(self, path: str, expected: bool) -> None:
            fileadmin_class = self.fileadmin_class()
            fileadmin_args, fileadmin_kwargs = self.fileadmin_args()

            class MyFileAdmin(fileadmin_class):  # type: ignore[valid-type, misc]
                editable_extensions = ("txt",)

            view_kwargs = dict(fileadmin_kwargs)
            view_kwargs.setdefault("name", "Files")
            view = MyFileAdmin(*fileadmin_args, **view_kwargs)

            base_path = view.storage.get_base_path()
            assert view.is_in_folder(base_path, path) is expected

        @pytest.mark.parametrize(
            "base_path, target, expected",
            [
                (".", "public.txt", True),
                (".", "folder/../public.txt", True),
                (".", "../secret.txt", False),
                (".", "../../secret.txt", False),
                ("..", "public.txt", True),
                ("..", "../secret.txt", False),
                ("..", "../../secret.txt", False),
                ("/app/uploads", "/app/uploads/file.txt", True),
                ("/app/uploads", "/app/uploads_secret/secret.txt", False),
                ("uploads", "../uploads_secret/secret.txt", False),
                ("", "public.txt", True),
                ("", "../secret.txt", False),
                (".", "../__root__/secret.txt", False),
            ],
        )
        def test_is_in_folder_relative_and_prefix_cases(
            self,
            base_path: str,
            target: str,
            expected: bool,
        ) -> None:
            fileadmin_class = self.fileadmin_class()
            fileadmin_args, fileadmin_kwargs = self.fileadmin_args()

            class MyFileAdmin(fileadmin_class):  # type: ignore[valid-type, misc]
                pass

            view_kwargs = dict(fileadmin_kwargs)
            view_kwargs.setdefault("name", "Files")
            view = MyFileAdmin(*fileadmin_args, **view_kwargs)

            assert view.is_in_folder(base_path, target) is expected

        @pytest.mark.parametrize(
            "path, expected",
            [
                ("dummy.txt", True),
                ("folder/../dummy.txt", True),
                ("../secret.txt", False),
                ("../uploads_secret/secret.txt", False),
            ],
        )
        def test_normalize_path_relative_base(self, path: str, expected: bool) -> None:
            fileadmin_class = self.fileadmin_class()
            fileadmin_args, fileadmin_kwargs = self.fileadmin_args()

            class MyFileAdmin(fileadmin_class):  # type: ignore[valid-type, misc]
                checked: bool | None = None

                def get_base_path(self) -> str:
                    return "uploads"

                def is_in_folder(self, base_path: str, directory: str) -> bool:
                    self.checked = super().is_in_folder(base_path, directory)
                    return self.checked

            view = MyFileAdmin(*fileadmin_args, **fileadmin_kwargs)

            # A missing file also gives 404, so assert on the folder check itself
            with suppress(NotFound):
                view._normalize_path(path)

            assert view.checked is expected

        @pytest.mark.parametrize(
            "wrongname",
            [
                ("../x"),
                ("./x"),
                ("x/x"),
                ("x`x"),
                ("x'x"),
                ("y<script>y"),
                ("y<script>alert('err')</script>y"),
            ],
        )
        @pytest.mark.parametrize(
            "ep, data",
            [
                ("/admin/fa/mkdir/", {"name": ""}),
                ("/admin/fa/rename/?path=dummy.txt", {"name": "", "path": "dummy.txt"}),
            ],
        )
        def test_invalid_names(
            self,
            app: Flask,
            admin: Admin,
            ep: str,
            data: dict[str, str],
            wrongname: str,
        ) -> None:
            fileadmin_class = self.fileadmin_class()
            fileadmin_args, fileadmin_kwargs = self.fileadmin_args()

            class MyFileAdmin(fileadmin_class):  # type: ignore[valid-type, misc]
                allowed_extensions = ("txt",)

            view_kwargs = dict(fileadmin_kwargs)
            view_kwargs.setdefault("name", "Files")
            view_kwargs.setdefault("endpoint", "fa")
            view = MyFileAdmin(*fileadmin_args, **view_kwargs)

            admin.add_view(view)
            client = app.test_client()

            # mkdir/rename with invalid name
            data.update({"name": wrongname})

            rv = client.post(ep, data=data, follow_redirects=True)
            data = rv.data.decode("utf-8")
            assert rv.status_code == 200
            assert "Invalid name" in data


class TestLocalFileAdmin(Base.FileAdminTests):
    def fileadmin_class(self) -> type[FileAdmin]:  # type: ignore[override]
        return fileadmin.FileAdmin

    def fileadmin_args(self) -> tuple[tuple[t.Any, t.Any], dict[t.Any, t.Any]]:
        return (self._test_files_root, "/files"), {}

    @pytest.mark.parametrize(
        "wrongname",
        [
            ("AUX"),
            ("COM1"),
            ("LPT1"),
        ],
    )
    @pytest.mark.parametrize(
        "ep, data",
        [
            ("/admin/fa/mkdir/", {"name": ""}),
            ("/admin/fa/rename/?path=dummy.txt", {"name": "", "path": "dummy.txt"}),
        ],
    )
    def test_invalid_windows_names(
        self,
        app: Flask,
        admin: Admin,
        ep: str,
        data: dict[str, str],
        wrongname: str,
    ) -> None:
        if os.name != "nt":
            pytest.skip("Windows-specific test")

        super().test_invalid_names(app, admin, ep, data, wrongname)

    def test_fileadmin_sort_bogus_url_param(self, app: Flask, admin: Admin) -> None:
        fileadmin_class = self.fileadmin_class()
        fileadmin_args, fileadmin_kwargs = self.fileadmin_args()

        class MyFileAdmin(fileadmin_class):  # type: ignore[valid-type, misc]
            editable_extensions = ("txt",)

        view_kwargs = dict(fileadmin_kwargs)
        view_kwargs.setdefault("name", "Files")
        view = MyFileAdmin(*fileadmin_args, **view_kwargs)

        admin.add_view(view)

        client = app.test_client()
        with open(op.join(self._test_files_root, "dummy2.txt"), "w") as fp:
            # make sure that 'files/dummy2.txt' exists, is newest and has bigger size
            fp.write("test")

            rv = client.get("/admin/myfileadmin/?sort=bogus")
            assert rv.status_code == 200
            assert rv.data.decode("utf-8").find("path=dummy2.txt") < rv.data.decode(
                "utf-8"
            ).find("path=dummy.txt")

            rv = client.get("/admin/myfileadmin/?sort=name")
            assert rv.status_code == 200
            assert rv.data.decode("utf-8").find("path=dummy.txt") < rv.data.decode(
                "utf-8"
            ).find("path=dummy2.txt")
        try:
            # clean up
            os.remove(op.join(self._test_files_root, "dummy2.txt"))
        except OSError:
            pass

    def test_directory_traversal(self, app: Flask, admin: Admin) -> None:
        fileadmin_class = self.fileadmin_class()
        fileadmin_args, fileadmin_kwargs = self.fileadmin_args()

        class MyFileAdmin(fileadmin_class):  # type: ignore[valid-type, misc]
            editable_extensions = ("txt",)

        view_kwargs = dict(fileadmin_kwargs)
        view_kwargs.setdefault("name", "Files")
        view = MyFileAdmin(*fileadmin_args, **view_kwargs)

        admin.add_view(view)
        client = app.test_client()

        root_parent = op.dirname(self._test_files_root)
        sibling_dir = tempfile.mkdtemp(
            prefix=f"{op.basename(self._test_files_root)}_evil_",
            dir=root_parent,
        )

        secret_file = op.join(sibling_dir, "secret.txt")
        secret = "outside_directory_secret"

        try:
            with open(secret_file, "w") as fp:
                fp.write(secret)

            rv = client.get(
                "/admin/myfileadmin/edit/",
                query_string={"path": f"../{op.basename(sibling_dir)}/secret.txt"},
            )

            assert secret not in rv.get_data(as_text=True)

        finally:
            shutil.rmtree(sibling_dir, ignore_errors=True)

    def test_delete_symlink_to_directory(
        self, app: Flask, admin: Admin, tmp_path: Path
    ) -> None:
        (tmp_path / "photos").mkdir()
        (tmp_path / "photos" / "a.jpg").write_text("a")
        (tmp_path / "latest").symlink_to("photos")

        admin.add_view(FileAdmin(str(tmp_path), name="Files"))
        client = app.test_client()

        rv = client.post("/admin/fileadmin/delete/", data=dict(path="latest"))
        assert rv.status_code == 302
        assert not op.lexists(tmp_path / "latest")
        assert (tmp_path / "photos" / "a.jpg").read_text() == "a"

    def test_symlink_traversal(self, app: Flask, admin: Admin) -> None:
        fileadmin_class = self.fileadmin_class()
        fileadmin_args, fileadmin_kwargs = self.fileadmin_args()

        class MyFileAdmin(fileadmin_class):  # type: ignore[valid-type, misc]
            editable_extensions = ("txt",)

        view_kwargs = dict(fileadmin_kwargs)
        view_kwargs.setdefault("name", "Files")
        view = MyFileAdmin(*fileadmin_args, **view_kwargs)

        admin.add_view(view)

        root_parent = op.dirname(self._test_files_root)
        outside_dir = tempfile.mkdtemp(prefix="fileadmin_outside_", dir=root_parent)
        link_name = f"outside_link_{next(tempfile._get_candidate_names())}"  # type: ignore[attr-defined]
        link_path = op.join(self._test_files_root, link_name)
        secret = "outside_directory_secret"

        try:
            secret_file = op.join(outside_dir, "secret.txt")

            with open(secret_file, "w") as fp:
                fp.write("outside_directory_secret")

            os.symlink(outside_dir, link_path)

            assert not view.is_in_folder(
                self._test_files_root,
                f"{link_name}/secret.txt",
            )

            rv = app.test_client().get(
                "/admin/myfileadmin/edit/",
                query_string={"path": f"{link_name}/secret.txt"},
            )

            assert rv.status_code == 404
            assert secret not in rv.get_data(as_text=True)

        finally:
            if os.path.islink(link_path):
                os.unlink(link_path)

            shutil.rmtree(outside_dir, ignore_errors=True)


def test_fileadmin_rename_refuses_existing_target(
    app: Flask, admin: Admin, tmp_path: os.PathLike[str]
) -> None:
    draft = op.join(tmp_path, "draft.txt")
    report = op.join(tmp_path, "report.txt")
    with open(draft, "w", encoding="utf-8") as fp:
        fp.write("draft")
    with open(report, "w", encoding="utf-8") as fp:
        fp.write("important report")

    admin.add_view(FileAdmin(str(tmp_path), name="Files"))

    client = app.test_client()
    rv = client.post(
        "/admin/fileadmin/rename/?path=draft.txt",
        data={"name": "report.txt", "path": "draft.txt"},
        follow_redirects=True,
    )
    assert rv.status_code == 200
    assert op.exists(draft)
    with open(report, encoding="utf-8") as fp:
        assert fp.read() == "important report"
    assert "already exists" in rv.get_data(as_text=True)
