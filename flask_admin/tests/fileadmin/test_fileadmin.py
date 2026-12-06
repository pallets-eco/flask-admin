import os
import os.path as op
import typing as t
from io import BytesIO

import pytest
from flask import Flask

from flask_admin import Admin
from flask_admin.contrib import fileadmin
from flask_admin.contrib.fileadmin import FileAdmin
from flask_admin.contrib.fileadmin.azure import AzureFileAdmin
from flask_admin.contrib.fileadmin.s3 import S3FileAdmin
from flask_admin.theme import Bootstrap4Theme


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


class TestLocalFileAdmin(Base.FileAdminTests):
    def fileadmin_class(self) -> type[FileAdmin]:  # type: ignore[override]
        return fileadmin.FileAdmin

    def fileadmin_args(self) -> tuple[tuple[t.Any, t.Any], dict[t.Any, t.Any]]:
        return (self._test_files_root, "/files"), {}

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

    def test_index_with_broken_symlink(self, app: Flask, admin: Admin) -> None:
        file_name = "broken-link.txt"
        file_path = op.join(self._test_files_root, file_name)
        empty_file_name = "empty-file.txt"
        empty_file_path = op.join(self._test_files_root, empty_file_name)
        broken_dir_name = "broken-directory"
        broken_dir_path = op.join(self._test_files_root, broken_dir_name)
        with open(empty_file_path, "wb"):
            pass
        os.symlink("missing.txt", file_path)
        os.symlink("missing-directory", broken_dir_path)
        loop_name = "loop-link"
        loop_path = op.join(self._test_files_root, loop_name)
        os.symlink(loop_name, loop_path)
        try:
            view = FileAdmin(self._test_files_root, "/files", name="Files")
            admin.add_view(view)
            storage = view.storage
            assert isinstance(storage, fileadmin.LocalFileStorage)

            client = app.test_client()
            rv = client.get("/admin/fileadmin/")

            assert rv.status_code == 200
            assert f"path={file_name}" in rv.data.decode("utf-8")
            assert storage.path_exists(file_path)
            assert storage.path_exists(broken_dir_path)
            items = {
                item[0]: item for item in storage.get_files("", self._test_files_root)
            }
            broken_link = items[file_name]
            assert broken_link[3:] == (0, 0.0)
            assert view.timestamp_format(broken_link[4]) == ""
            assert items[broken_dir_name][2:] == (False, 0, 0.0)
            assert items[loop_name][2:] == (False, 0, 0.0)
            assert items[empty_file_name][3] == 0
            assert items[empty_file_name][4] > 0
            assert view.timestamp_format(items[empty_file_name][4]) != ""
            rv = client.get(f"/admin/fileadmin/b/{broken_dir_name}")
            assert rv.status_code == 404

            rv = client.post("/admin/fileadmin/delete/", data=dict(path=file_name))

            assert rv.status_code == 302
            assert not op.lexists(file_path)
        finally:
            if op.lexists(file_path):
                os.remove(file_path)
            if op.lexists(broken_dir_path):
                os.remove(broken_dir_path)
            if op.lexists(loop_path):
                os.remove(loop_path)
            if op.lexists(empty_file_path):
                os.remove(empty_file_path)

    def test_broken_symlink_target_is_not_used(self, app: Flask, admin: Admin) -> None:
        file_name = "broken-link.txt"
        file_path = op.join(self._test_files_root, file_name)
        target_path = op.join(self._test_files_root, "missing-target.txt")
        os.symlink("missing-target.txt", file_path)
        try:

            class MyFileAdmin(FileAdmin):
                editable_extensions = ("txt",)

            # No base_url, so downloads are served by the view itself.
            view = MyFileAdmin(self._test_files_root, name="Files")
            admin.add_view(view)
            client = app.test_client()

            rv = client.get(f"/admin/myfileadmin/download/{file_name}")
            assert rv.status_code == 404

            rv = client.post(
                f"/admin/myfileadmin/edit/?path={file_name}",
                data=dict(content="new_string\n"),
            )
            assert rv.status_code == 200
            assert not op.exists(target_path)
            assert op.islink(file_path)

            with pytest.raises(OSError):
                fileadmin.LocalFileStorage(file_path)
        finally:
            if op.lexists(file_path):
                os.remove(file_path)
            if op.lexists(target_path):
                os.remove(target_path)
