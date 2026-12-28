import errno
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

    def test_index_with_broken_symlink(
        self, app: Flask, admin: Admin, tmp_path: Path
    ) -> None:
        root = str(tmp_path)
        file_name = "broken-link.txt"
        file_path = op.join(root, file_name)
        empty_file_name = "empty-file.txt"
        broken_dir_name = "broken-directory"
        broken_dir_path = op.join(root, broken_dir_name)
        loop_name = "loop-link"
        with open(op.join(root, empty_file_name), "wb"):
            pass
        os.symlink("missing.txt", file_path)
        os.symlink("missing-directory", broken_dir_path)
        os.symlink(loop_name, op.join(root, loop_name))

        view = FileAdmin(root, "/files", name="Files")
        admin.add_view(view)
        storage = view.storage
        assert isinstance(storage, fileadmin.LocalFileStorage)

        client = app.test_client()
        rv = client.get("/admin/fileadmin/")

        assert rv.status_code == 200
        assert f"path={file_name}" in rv.data.decode("utf-8")
        assert storage.path_exists(file_path)
        assert storage.path_exists(broken_dir_path)
        items = {item[0]: item for item in storage.get_files("", root)}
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

    def test_broken_symlink_target_is_not_used(
        self, app: Flask, admin: Admin, tmp_path: Path
    ) -> None:
        root = str(tmp_path)
        file_name = "broken-link.txt"
        file_path = op.join(root, file_name)
        target_path = op.join(root, "missing-target.txt")
        os.symlink("missing-target.txt", file_path)

        class MyFileAdmin(FileAdmin):
            editable_extensions = ("txt",)

        # No base_url, so downloads are served by the view itself.
        view = MyFileAdmin(root, name="Files")
        admin.add_view(view)
        client = app.test_client()

        rv = client.get(f"/admin/myfileadmin/download/{file_name}")
        assert rv.status_code == 404

        rv = client.post(
            f"/admin/myfileadmin/edit/?path={file_name}",
            data=dict(content="new_string\n"),
        )
        assert rv.status_code == 200
        assert f"Error saving changes to {file_name}." in rv.data.decode("utf-8")
        assert not op.exists(target_path)
        assert op.islink(file_path)

        with pytest.raises(OSError):
            fileadmin.LocalFileStorage(file_path)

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

    def test_broken_symlink_views(
        self, app: Flask, admin: Admin, tmp_path: Path
    ) -> None:
        root = str(tmp_path)
        with open(op.join(root, "file.txt"), "w"):
            pass
        os.symlink("loop-link", op.join(root, "loop-link"))
        os.symlink("file.txt/missing", op.join(root, "notdir-link"))
        os.symlink("missing-directory", op.join(root, "broken-directory"))
        os.symlink("missing.txt", op.join(root, "dummy.txt"))
        os.symlink("missing-old.txt", op.join(root, "old.txt"))

        view = FileAdmin(root, name="Files")
        admin.add_view(view)
        client = app.test_client()

        # Every kind of broken link is listed.
        rv = client.get("/admin/fileadmin/")
        assert rv.status_code == 200
        data = rv.data.decode("utf-8")
        for name in ("loop-link", "notdir-link", "broken-directory", "dummy.txt"):
            assert f"path={name}" in data

        # Opening or downloading one is a 404, as is opening a file as a
        # directory.
        for name in ("loop-link", "notdir-link", "broken-directory", "file.txt"):
            assert client.get(f"/admin/fileadmin/b/{name}").status_code == 404
        for name in ("loop-link", "notdir-link", "dummy.txt"):
            rv = client.get(f"/admin/fileadmin/download/{name}")
            assert rv.status_code == 404

        # Uploading over a broken link does not create its missing target.
        rv = client.post(
            "/admin/fileadmin/upload/",
            data=dict(upload=(BytesIO(b"data"), "dummy.txt")),
            follow_redirects=True,
        )
        assert rv.status_code == 200
        assert "already exists." in rv.data.decode("utf-8")
        assert not op.exists(op.join(root, "missing.txt"))

        # Creating a directory inside a broken directory link shows an error.
        rv = client.post(
            "/admin/fileadmin/mkdir/broken-directory",
            data=dict(name="new"),
            follow_redirects=True,
        )
        assert rv.status_code == 200
        assert "Failed to create directory" in rv.data.decode("utf-8")
        assert not op.exists(op.join(root, "missing-directory"))

        # A broken link can be renamed; the link itself moves.
        rv = client.post(
            "/admin/fileadmin/rename/?path=old.txt",
            data=dict(name="new.txt", path="old.txt"),
        )
        assert rv.status_code == 302
        assert not op.lexists(op.join(root, "old.txt"))
        assert os.readlink(op.join(root, "new.txt")) == "missing-old.txt"

        # Every kind of broken link can be deleted.
        for name in ("loop-link", "notdir-link", "broken-directory"):
            rv = client.post("/admin/fileadmin/delete/", data=dict(path=name))
            assert rv.status_code == 302
            assert not op.lexists(op.join(root, name))

    def test_get_files_does_not_hide_other_errors(
        self, app: Flask, admin: Admin, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = str(tmp_path)
        with open(op.join(root, "file.txt"), "w"):
            pass
        admin.add_view(FileAdmin(root, name="Files"))

        def getsize(path: str) -> int:
            raise PermissionError(errno.EACCES, "Permission denied", path)

        monkeypatch.setattr(fileadmin.op, "getsize", getsize)

        rv = app.test_client().get("/admin/fileadmin/")
        assert rv.status_code == 500

    def test_broken_symlink_outside_base(
        self, app: Flask, admin: Admin, tmp_path: Path
    ) -> None:
        root = op.join(str(tmp_path), "base")
        os.mkdir(root)
        outside_file = op.join(str(tmp_path), "outside.txt")
        with open(outside_file, "w") as f:
            f.write("secret")
        os.symlink(op.join(str(tmp_path), "gone", "abs.txt"), op.join(root, "abs.txt"))
        os.symlink("../gone.txt", op.join(root, "rel.txt"))
        os.symlink("../gone-bulk.txt", op.join(root, "bulk.txt"))
        os.symlink(outside_file, op.join(root, "valid.txt"))
        os.symlink("missing.txt", op.join(str(tmp_path), "beside.txt"))

        class MyFileAdmin(FileAdmin):
            editable_extensions = ("txt",)

        admin.add_view(MyFileAdmin(root, name="Files"))
        client = app.test_client()

        rv = client.get("/admin/myfileadmin/")
        assert rv.status_code == 200
        data = rv.data.decode("utf-8")
        for name in ("abs.txt", "rel.txt", "bulk.txt", "valid.txt"):
            assert f"path={name}" in data

        # Following a link whose target is outside the base path is refused.
        for url in (
            "/admin/myfileadmin/download/abs.txt",
            "/admin/myfileadmin/download/valid.txt",
            "/admin/myfileadmin/b/rel.txt",
            "/admin/myfileadmin/edit/?path=valid.txt",
        ):
            assert client.get(url).status_code == 404

        # A broken link can still be deleted or renamed, because that acts on
        # the link itself.
        rv = client.post("/admin/myfileadmin/delete/", data=dict(path="abs.txt"))
        assert rv.status_code == 302
        assert not op.lexists(op.join(root, "abs.txt"))

        rv = client.post(
            "/admin/myfileadmin/rename/?path=rel.txt",
            data=dict(name="renamed.txt", path="rel.txt"),
        )
        assert rv.status_code == 302
        assert os.readlink(op.join(root, "renamed.txt")) == "../gone.txt"

        rv = client.post(
            "/admin/myfileadmin/action/",
            data=dict(action="delete", rowid=["bulk.txt"]),
        )
        assert rv.status_code == 302
        assert not op.lexists(op.join(root, "bulk.txt"))

        # A working link to a file outside the base path is still refused,
        # and so is a broken link outside the base path.
        rv = client.post("/admin/myfileadmin/delete/", data=dict(path="valid.txt"))
        assert rv.status_code == 404
        assert op.lexists(op.join(root, "valid.txt"))
        rv = client.post("/admin/myfileadmin/delete/", data=dict(path="../beside.txt"))
        assert rv.status_code == 404
        assert op.lexists(op.join(str(tmp_path), "beside.txt"))
        with open(outside_file) as f:
            assert f.read() == "secret"

    def test_get_files_windows_symlink_loop(
        self, app: Flask, admin: Admin, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        root = str(tmp_path)
        with open(op.join(root, "loop-link"), "w"):
            pass
        storage = fileadmin.LocalFileStorage(root)

        def getsize(path: str) -> int:
            # How Python reports a symlink loop on Windows.
            ex = OSError(errno.EINVAL, "The name of the file cannot be resolved")
            ex.winerror = 1921  # type: ignore[attr-defined]
            raise ex

        monkeypatch.setattr(fileadmin.op, "getsize", getsize)

        assert storage.get_files("", root) == [
            ("loop-link", "loop-link", False, 0, 0.0)
        ]

        def getsize_einval(path: str) -> int:
            raise OSError(errno.EINVAL, "Invalid argument")

        monkeypatch.setattr(fileadmin.op, "getsize", getsize_einval)

        with pytest.raises(OSError):
            storage.get_files("", root)

    def test_write_file(self, tmp_path: Path) -> None:
        root = str(tmp_path)
        storage = fileadmin.LocalFileStorage(root)

        new_path = op.join(root, "new.txt")
        assert storage.write_file(new_path, "new\n") == 4
        assert storage.read_file(new_path) == b"new\n"

        target_path = op.join(root, "target.txt")
        link_path = op.join(root, "link.txt")
        with open(target_path, "w") as f:
            f.write("old content")
        os.symlink("target.txt", link_path)
        storage.write_file(link_path, "linked")
        assert storage.read_file(target_path) == b"linked"

        os.remove(target_path)
        with pytest.raises(FileNotFoundError):
            storage.write_file(link_path, "linked")
        assert not op.exists(target_path)
