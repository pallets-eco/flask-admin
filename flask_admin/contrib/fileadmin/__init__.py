import errno
import ntpath
import os
import os.path as op
import platform
import posixpath
import re
import shutil
import typing as t
import warnings
from datetime import datetime
from datetime import UTC
from functools import partial
from operator import itemgetter
from urllib.parse import quote
from urllib.parse import urljoin

from flask import abort
from flask import flash
from flask import redirect
from flask import request
from flask import send_file
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename
from wtforms import Field
from wtforms import fields
from wtforms import validators

from flask_admin import form
from flask_admin import helpers
from flask_admin._compat import as_unicode
from flask_admin._types import T_PATH_LIKE
from flask_admin._types import T_RESPONSE
from flask_admin._types import T_TRANSLATABLE
from flask_admin.actions import action
from flask_admin.actions import ActionsMixin
from flask_admin.babel import gettext
from flask_admin.babel import lazy_gettext
from flask_admin.base import BaseView
from flask_admin.base import expose

utc_fromtimestamp = partial(datetime.fromtimestamp, tz=UTC)

# errno values raised when a path cannot be followed: a missing target, a
# symlink loop, or a path that passes through a regular file (for example a
# broken symlink, or a file opened as a directory).
_BROKEN_LINK_ERRNOS = frozenset((errno.ENOENT, errno.ELOOP, errno.ENOTDIR))
# Windows reports a symlink loop as ERROR_CANT_RESOLVE_FILENAME, which Python
# maps to EINVAL instead of ELOOP.
_ERROR_CANT_RESOLVE_FILENAME = 1921


def _is_broken_link_error(ex: OSError) -> bool:
    return (
        ex.errno in _BROKEN_LINK_ERRNOS
        or getattr(ex, "winerror", None) == _ERROR_CANT_RESOLVE_FILENAME
    )


class BaseFileStorage:
    def __init__(self, on_windows: bool) -> None:
        """
        Constructor.

        :param on_windows:
            True for Windows storage, this parameter is needed only if your storage
            is placed externally on a platform different than the one of you are
            hosting your flask project on. e.g if Flask app runs on Windows with
            S3 storage (on Linux), then on_windows must be set to False.
        """
        self.on_windows = on_windows

    def normpath(self, path: str) -> str:
        """
        returns the correct normalized path based on the platform of the storage.

        :param path:
            path to be normalized.
        """
        if self.on_windows:
            return op.normpath(path)
        else:
            return posixpath.normpath(path)


class LocalFileStorage(BaseFileStorage):
    def __init__(self, base_path: str | bytes) -> None:
        """
        Constructor.

        :param base_path:
            Base file storage location
        """

        on_windows = platform.system() == "Windows"
        super().__init__(on_windows=on_windows)

        self.base_path = as_unicode(base_path)

        self.separator = os.sep

        # Follow symlinks here: a dangling base path cannot be browsed, even
        # though path_exists() reports the link itself as existing.
        if not op.exists(self.base_path):
            raise OSError(
                f'FileAdmin path "{self.base_path}" does not exist or is not accessible'
            )

    def get_base_path(self) -> str:
        """
        Return base path. Override to customize behavior (per-user
        directories, etc)
        """
        return op.normpath(self.base_path)

    def make_dir(self, path: str, directory: str) -> None:
        """
        Creates a directory `directory` under the `path`
        """
        os.mkdir(op.join(path, directory))

    def get_files(
        self, path: str, directory: str
    ) -> list[tuple[str, str, bool, int, float]]:
        """
        Gets a list of tuples representing the files in the `directory`
        under the `path`

        :param path:
            The path up to the directory

        :param directory:
            The directory that will have its files listed

        Each tuple represents a file and it should contain the file name,
        the relative path, a flag signifying if it is a directory, the file
        size in bytes and the time last modified in seconds since the epoch

        A broken symlink is listed as a file with size ``0`` and a last
        modified time of ``0.0``.

        .. versionchanged:: 2.2.3
            Broken symlinks are listed instead of raising an error.
        """
        items: list[tuple[str, str, bool, int, float]] = []
        for f in os.listdir(directory):
            fp = op.join(directory, f)
            rel_path = op.join(path, f)
            is_dir = self.is_dir(fp)
            try:
                size = op.getsize(fp)
                last_modified = op.getmtime(fp)
            except OSError as ex:
                # Broken symlink. Other errors, such as permission
                # problems, are not hidden.
                if not _is_broken_link_error(ex):
                    raise
                size = 0
                last_modified = 0.0
            items.append((f, rel_path, is_dir, size, last_modified))
        return items

    def delete_tree(self, directory: str) -> None:
        """
        Deletes the directory `directory` and all its files and subdirectories
        """
        shutil.rmtree(directory)

    def delete_file(self, file_path: T_PATH_LIKE) -> None:
        """
        Deletes the file located at `file_path`
        """
        os.remove(file_path)

    def path_exists(self, path: T_PATH_LIKE) -> bool:
        """
        Check if `path` exists. A symlink counts as existing even when its
        target does not, so a broken symlink can be deleted or renamed.

        .. versionchanged:: 2.2.3
            Returns ``True`` for broken symlinks.
        """
        return op.lexists(path)

    def rename_path(self, src: T_PATH_LIKE, dst: T_PATH_LIKE) -> None:
        """
        Renames `src` to `dst`
        """
        os.rename(src, dst)

    def is_dir(self, path: T_PATH_LIKE) -> bool:
        """
        Check if `path` is a directory
        """
        return op.isdir(path)

    def send_file(self, file_path: T_PATH_LIKE) -> T_RESPONSE:
        """
        Sends the file located at `file_path` to the user
        """
        return send_file(
            file_path,  # type: ignore[arg-type, type-var]
            as_attachment=True,
            mimetype="application/octet-stream",
        )

    def read_file(self, path: T_PATH_LIKE) -> bytes:
        """
        Reads the content of the file located at `file_path`.
        """
        with open(path, "rb") as f:
            return f.read()

    def write_file(self, path: T_PATH_LIKE, content: str) -> int:
        """
        Writes `content` to the file located at `path`.

        Raises ``FileNotFoundError`` if `path` is a broken symlink, instead
        of creating its missing target.
        """
        flags = os.O_WRONLY | os.O_TRUNC | getattr(os, "O_BINARY", 0)
        try:
            # Open without O_CREAT first, so the missing target of a broken
            # symlink is never created, even if it disappears after a check.
            fd = os.open(path, flags)
        except FileNotFoundError:
            if op.lexists(path):
                raise FileNotFoundError(
                    f"Broken symbolic link: {os.fsdecode(path)}"
                ) from None
            fd = os.open(path, flags | os.O_CREAT, 0o666)
        with open(fd, "w", encoding="utf-8") as f:
            return f.write(content)

    def save_file(self, path: str, file_data: FileStorage) -> None:
        """
        Save uploaded file to the disk

        :param path:
            Path to save to
        :param file_data:
            Werkzeug `FileStorage` object
        """
        file_data.save(path)


class BaseFileAdmin(BaseView, ActionsMixin):
    can_upload = True
    """
        Is file upload allowed.
    """

    can_download = True
    """
        Is file download allowed.
    """

    can_delete = True
    """
        Is file deletion allowed.
    """

    can_delete_dirs = True
    """
        Is recursive directory deletion is allowed.
    """

    can_mkdir = True
    """
        Is directory creation allowed.
    """

    can_rename = True
    """
        Is file and directory renaming allowed.
    """

    allowed_extensions = None
    """
        List of allowed extensions for uploads, in lower case.

        Example::

            class MyAdmin(FileAdmin):
                allowed_extensions = ('swf', 'jpg', 'gif', 'png')
    """

    editable_extensions: t.Collection[str] = tuple()
    """
        List of editable extensions, in lower case.

        Example::

            class MyAdmin(FileAdmin):
                editable_extensions = ('md', 'html', 'txt')
    """

    list_template = "admin/file/list.html"
    """
        File list template
    """

    upload_template = "admin/file/form.html"
    """
        File upload template
    """

    upload_modal_template = "admin/file/modals/form.html"
    """
        File upload template for modal dialog
    """

    mkdir_template = "admin/file/form.html"
    """
        Directory creation (mkdir) template
    """

    mkdir_modal_template = "admin/file/modals/form.html"
    """
        Directory creation (mkdir) template for modal dialog
    """

    rename_template = "admin/file/form.html"
    """
        Rename template
    """

    rename_modal_template = "admin/file/modals/form.html"
    """
        Rename template for modal dialog
    """

    edit_template = "admin/file/form.html"
    """
        Edit template
    """

    edit_modal_template = "admin/file/modals/form.html"
    """
        Edit template for modal dialog
    """

    form_base_class = form.BaseForm
    """
        Base form class. Will be used to create the upload, rename, edit, and delete
        form.

        Allows enabling CSRF validation and useful if you want to have custom
        constructor or override some fields.

        Example::

            class MyBaseForm(Form):
                def do_something(self):
                    pass

            class MyAdmin(FileAdmin):
                form_base_class = MyBaseForm

    """

    # Modals
    rename_modal = False
    """Setting this to true will display the rename view as a modal dialog."""

    upload_modal = False
    """Setting this to true will display the upload view as a modal dialog."""

    mkdir_modal = False
    """Setting this to true will display the mkdir view as a modal dialog."""

    edit_modal = False
    """Setting this to true will display the edit view as a modal dialog."""

    # List view
    possible_columns = "name", "rel_path", "is_dir", "size", "date"
    """A list of possible columns to display."""

    column_list = "name", "size", "date"
    """A list of columns to display."""

    column_sortable_list = column_list
    """A list of sortable columns."""

    default_sort_column = None
    """The default sort column."""

    default_desc = 0
    """The default desc value."""

    column_labels: dict[str, T_TRANSLATABLE] = dict(
        (column, column.capitalize()) for column in column_list
    )
    """A dict from column names to their labels."""

    date_format = "%Y-%m-%d %H:%M:%S"
    """Date column display format."""

    def __init__(
        self,
        base_url: str | None = None,
        name: str | None = None,
        category: str | None = None,
        endpoint: str | None = None,
        url: str | None = None,
        verify_path: bool = True,
        menu_class_name: str | None = None,
        menu_icon_type: str | None = None,
        menu_icon_value: str | None = None,
        storage: BaseFileStorage | None = None,
    ) -> None:
        """
        Constructor.

        :param base_url:
            Base URL for the files
        :param name:
            Name of this view. If not provided, will default to the class name.
        :param category:
            View category
        :param endpoint:
            Endpoint name for the view
        :param url:
            URL for view
        :param verify_path:
            Verify if path exists. If set to `True` and path does not exist
            will raise an exception.
        :param storage:
            The storage backend that the `BaseFileAdmin` will use to operate on the
            files.
        """
        self.base_url = base_url
        self.storage = storage

        self.init_actions()

        self._on_windows = platform.system() == "Windows"

        # Convert allowed_extensions to set for quick validation
        if self.allowed_extensions and not isinstance(self.allowed_extensions, set):
            self.allowed_extensions = set(self.allowed_extensions)

        # Convert editable_extensions to set for quick validation
        if self.editable_extensions and not isinstance(self.editable_extensions, set):
            self.editable_extensions = set(self.editable_extensions)

        super().__init__(
            name,
            category,
            endpoint,
            url,
            menu_class_name=menu_class_name,
            menu_icon_type=menu_icon_type,
            menu_icon_value=menu_icon_value,
        )

    def is_accessible_path(self, path: str) -> bool:
        """
        Verify if the provided path is accessible for the current user.

        Override to customize behavior.

        :param path:
            Relative path to the root
        """
        return True

    def get_base_path(self) -> str:
        """
        Return base path. Override to customize behavior (per-user
        directories, etc)
        """
        return self.storage.get_base_path()  # type: ignore[union-attr]

    def get_base_url(self) -> str | None:
        """
        Return base URL. Override to customize behavior (per-user
        directories, etc)
        """
        return self.base_url

    def get_upload_form(self) -> type[form.BaseForm]:
        """
        Upload form class for file upload view.

        Override to implement customized behavior.
        """

        class UploadForm(self.form_base_class):  # type: ignore[name-defined, misc]
            """
            File upload form. Works with FileAdmin instance to check if it
            is allowed to upload file with given extension.
            """

            upload = fields.FileField(lazy_gettext("File to upload"))

            def __init__(self, *args: t.Any, **kwargs: t.Any) -> None:
                super().__init__(*args, **kwargs)
                self.admin = kwargs["admin"]

            def validate_upload(self, field: Field) -> None:
                if not self.upload.data:
                    raise validators.ValidationError(gettext("File required."))

                filename = self.upload.data.filename

                if not self.admin.is_file_allowed(filename):
                    raise validators.ValidationError(gettext("Invalid file type."))

        return UploadForm

    def get_edit_form(self) -> type[form.BaseForm]:
        """
        Create form class for file editing view.

        Override to implement customized behavior.
        """

        class EditForm(self.form_base_class):  # type: ignore[name-defined, misc]
            content = fields.TextAreaField(
                lazy_gettext("Content"), (validators.InputRequired(),)
            )

        return EditForm

    def get_name_form(self) -> type[form.BaseForm]:
        """
        Create form class for renaming and mkdir views.

        Override to implement customized behavior.
        """

        def validate_name(self: type[form.BaseForm], field: Field) -> None:
            regexp = re.compile(
                r"^(?!^(PRN|AUX|CLOCK\$|NUL|CON|COM\d|LPT\d|\..*)(\..+)?$)[^\x00-\x1f\\?*:\";|/]+$"
            )
            if not regexp.match(field.data):
                raise validators.ValidationError(gettext("Invalid name"))

        class NameForm(self.form_base_class):  # type: ignore[name-defined, misc]
            """
            Form with a filename input field.

            Validates if provided name is valid for *nix and Windows systems.
            """

            name = fields.StringField(
                lazy_gettext("Name"),
                validators=[validators.InputRequired(), validate_name],
            )
            path = fields.HiddenField()

        return NameForm

    def get_delete_form(self) -> type[form.BaseForm]:
        """
        Create form class for model delete view.

        Override to implement customized behavior.
        """

        class DeleteForm(self.form_base_class):  # type: ignore[name-defined, misc]
            path = fields.HiddenField(validators=[validators.InputRequired()])

        return DeleteForm

    def get_action_form(self) -> type[form.BaseForm]:
        """
        Create form class for model action.

        Override to implement customized behavior.
        """

        class ActionForm(self.form_base_class):  # type: ignore[name-defined, misc]
            action = fields.HiddenField()
            url = fields.HiddenField()
            # rowid is retrieved using getlist, for backward compatibility

        return ActionForm

    def upload_form(self) -> form.BaseForm:
        """
        Instantiate file upload form and return it.

        Override to implement custom behavior.
        """
        upload_form_class = self.get_upload_form()
        if request.form:
            # Workaround for allowing both CSRF token + FileField to be submitted
            # https://bitbucket.org/danjac/flask-wtf/issue/12/fieldlist-filefield-does-not-follow
            formdata = request.form.copy()  # as request.form is immutable
            formdata.update(request.files)  # type: ignore[arg-type]

            # admin=self allows the form to use self.is_file_allowed
            return upload_form_class(formdata, admin=self)
        elif request.files:
            return upload_form_class(request.files, admin=self)
        else:
            return upload_form_class(admin=self)

    def name_form(self) -> form.BaseForm:
        """
        Instantiate form used in rename and mkdir then return it.

        Override to implement custom behavior.
        """
        name_form_class = self.get_name_form()
        if request.form:
            return name_form_class(request.form)
        elif request.args:
            return name_form_class(request.args)
        else:
            return name_form_class()

    def edit_form(self) -> form.BaseForm:
        """
        Instantiate file editing form and return it.

        Override to implement custom behavior.
        """
        edit_form_class = self.get_edit_form()
        if request.form:
            return edit_form_class(request.form)
        else:
            return edit_form_class()

    def delete_form(self) -> form.BaseForm:
        """
        Instantiate file delete form and return it.

        Override to implement custom behavior.
        """
        delete_form_class = self.get_delete_form()
        if request.form:
            return delete_form_class(request.form)
        else:
            return delete_form_class()

    def action_form(self) -> form.BaseForm:
        """
        Instantiate action form and return it.

        Override to implement custom behavior.
        """
        action_form_class = self.get_action_form()
        if request.form:
            return action_form_class(request.form)
        else:
            return action_form_class()

    def is_file_allowed(self, filename: str) -> bool:
        """
        Verify if file can be uploaded.

        Override to customize behavior.

        :param filename:
            Source file name
        """
        ext = op.splitext(filename)[1].lower()

        if ext.startswith("."):
            ext = ext[1:]

        if self.allowed_extensions and ext not in self.allowed_extensions:
            return False

        return True

    def is_file_editable(self, filename: str) -> bool:
        """
        Determine if the file can be edited.

        Override to customize behavior.

        :param filename:
            Source file name
        """
        ext = op.splitext(filename)[1].lower()

        if ext.startswith("."):
            ext = ext[1:]

        if not self.editable_extensions or ext not in self.editable_extensions:
            return False

        return True

    def is_in_folder(self, base_path: str, directory: str) -> bool:
        """
        Verify that `directory` is in `base_path` folder

        :param base_path:
            Base directory path
        :param directory:
            Directory path to check
        """
        base = os.fspath(base_path)
        target = os.fspath(directory)
        path_mod = ntpath if getattr(self.storage, "on_windows", False) else posixpath

        if path_mod.isabs(base):
            root = path_mod.normcase(path_mod.normpath(base))
            full = path_mod.normcase(path_mod.normpath(path_mod.join(root, target)))
            inside = full == root or full.startswith(path_mod.join(root, ""))
        else:
            rel = path_mod.normpath(target)
            inside = not (
                path_mod.splitdrive(rel)[0]
                or rel.startswith(path_mod.sep)
                or rel.split(path_mod.sep)[0] == ".."
            )

        if not inside:
            return False

        if isinstance(self.storage, LocalFileStorage):
            real_base = op.realpath(base)
            real_target = op.realpath(op.join(real_base, target))
            try:
                return op.commonpath([real_base, real_target]) == real_base
            except ValueError:
                return False

        return True

    def save_file(self, path: str, file_data: FileStorage) -> None:
        """
        Save uploaded file to the storage

        :param path:
            Path to save to
        :param file_data:
            Werkzeug `FileStorage` object
        """
        self.storage.save_file(path, file_data)  # type: ignore[union-attr]

    def validate_form(self, form: form.BaseForm) -> bool:
        """
        Validate the form on submit.

        :param form:
            Form to validate
        """
        return helpers.validate_form_on_submit(form)

    def _get_dir_url(
        self, endpoint: str, path: str | None = None, **kwargs: t.Any
    ) -> str:
        """
        Return prettified URL

        :param endpoint:
            Endpoint name
        :param path:
            Directory path
        :param kwargs:
            Additional arguments
        """
        if not path:
            return self.get_url(endpoint, **kwargs)
        else:
            if self._on_windows:
                path = path.replace("\\", "/")

            kwargs["path"] = path

            return self.get_url(endpoint, **kwargs)

    def _get_file_url(self, path: str, **kwargs: t.Any) -> str:
        """
        Return static file url

        :param path:
            Static file path
        """
        if self._on_windows:
            path = path.replace("\\", "/")

        if self.is_file_editable(path):
            route = ".edit"
        else:
            route = ".download"

        return self.get_url(route, path=path, **kwargs)

    def _normalize_path(
        self, path: str | None, *, allow_broken_link: bool = False
    ) -> tuple[str, str, str]:
        """
        Verify and normalize path.

        If the path is not relative to the base directory, will raise a 404 exception.

        If the path does not exist, this will also raise a 404 exception.

        With `allow_broken_link`, a broken symlink in a local storage is checked
        by the folder that holds it instead of by its target, which may be
        outside the base directory. Use it only for operations that act on the
        link itself and never follow it, such as delete and rename.
        """
        base_path = self.get_base_path()
        if path is None:
            directory = base_path
            path = ""
        else:
            path = self.normpath(path)
            if base_path:
                directory = self._separator.join([base_path, path])
            else:
                directory = path

            directory = self.normpath(directory)

            if allow_broken_link and self._is_local_broken_link(directory):
                inside = op.basename(path) not in ("", ".", "..") and (
                    self.is_in_folder(base_path, op.dirname(path))
                )
            else:
                inside = self.is_in_folder(base_path, path)

            if not inside:
                abort(404)

        if not self.storage.path_exists(directory):  # type: ignore[union-attr]
            abort(404)

        return base_path, directory, path

    def _is_local_broken_link(self, path: str) -> bool:
        return (
            isinstance(self.storage, LocalFileStorage)
            and op.islink(path)
            and not op.exists(path)
        )

    def is_action_allowed(self, name: str) -> bool:
        if name == "delete" and not self.can_delete:
            return False
        elif name == "edit" and len(self.editable_extensions) == 0:
            return False

        return True

    def on_rename(self, full_path: str, dir_base: T_PATH_LIKE, filename: str) -> None:
        """
        Perform some actions after a file or directory has been renamed.

        Called from rename method

        By default do nothing.
        """
        pass

    def on_edit_file(self, full_path: str, path: str) -> None:
        """
        Perform some actions after a file has been successfully changed.

        Called from edit method

        By default do nothing.
        """
        pass

    def on_file_upload(self, directory: T_PATH_LIKE, path: str, filename: str) -> None:
        """
        Perform some actions after a file has been successfully uploaded.

        Called from upload method

        By default do nothing.
        """
        pass

    def on_mkdir(self, parent_dir: str, dir_name: str) -> None:
        """
        Perform some actions after a directory has successfully been created.

        Called from mkdir method

        By default do nothing.
        """
        pass

    def before_directory_delete(self, full_path: str, dir_name: str) -> None:
        """
        Perform some actions before a directory has successfully been deleted.

        Called from delete method

        By default do nothing.
        """
        pass

    def before_file_delete(self, full_path: str, filename: str) -> None:
        """
        Perform some actions before a file has successfully been deleted.

        Called from delete method

        By default do nothing.
        """
        pass

    def on_directory_delete(self, full_path: str, dir_name: str) -> None:
        """
        Perform some actions after a directory has successfully been deleted.

        Called from delete method

        By default do nothing.
        """
        pass

    def on_file_delete(self, full_path: str, filename: str) -> None:
        """
        Perform some actions after a file has successfully been deleted.

        Called from delete method

        By default do nothing.
        """
        pass

    def is_column_visible(self, column: str) -> bool:
        """
        Determines if the given column is visible.
        :param column: The column to query.
        :return: Whether the column is visible.
        """
        return column in self.column_list

    def is_column_sortable(self, column: str) -> bool:
        """
        Determines if the given column is sortable.
        :param column: The column to query.
        :return: Whether the column is sortable.
        """
        return column in self.column_sortable_list

    def column_label(self, column: str) -> T_TRANSLATABLE:
        """
        Gets the column's label.
        :param column: The column to query.
        :return: The column's label.
        """
        return self.column_labels[column]

    def timestamp_format(self, timestamp: float) -> str:
        """
        Formats the timestamp to a date format.
        :param timestamp: The timestamp to format.
        :return: A formatted date.
        """
        if timestamp == 0:
            return ""
        return datetime.fromtimestamp(timestamp).strftime(self.date_format)

    def _save_form_files(self, directory: str, path: str, form: t.Any) -> None:
        filename = self._separator.join(
            [directory, secure_filename(form.upload.data.filename)]
        )

        if self.storage.path_exists(filename):  # type: ignore[union-attr]
            secure_name = self._separator.join(
                [path, secure_filename(form.upload.data.filename)]
            )
            raise Exception(
                gettext('File "%(name)s" already exists.', name=secure_name)
            )
        else:
            self.save_file(filename, form.upload.data)
            self.on_file_upload(directory, path, filename)

    def normpath(self, path: str) -> str:
        return self.storage.normpath(path)  # type: ignore[union-attr]

    @property
    def _separator(self) -> str:
        return self.storage.separator  # type: ignore[union-attr]

    def _get_breadcrumbs(self, path: str) -> list[tuple[str, str]]:
        """
        Returns a list of tuples with each tuple containing the folder and
        the tree up to that folder when traversing down the `path`
        """
        accumulator: list[str] = []
        breadcrumbs: list[tuple[str, str]] = []

        for n in path.split(self._separator):
            accumulator.append(n)
            breadcrumbs.append((n, self._separator.join(accumulator)))
        return breadcrumbs

    @expose("/old_index")
    @expose("/old_b/<path:path>")
    def index(self, path: str | None = None) -> T_RESPONSE:
        warnings.warn(
            "deprecated: use index_view instead.", DeprecationWarning, stacklevel=1
        )
        return redirect(self.get_url(".index_view", path=path))

    @expose("/")
    @expose("/b/<path:path>")
    def index_view(self, path: str | None = None) -> T_RESPONSE | str:
        """
        Index view method

        :param path:
            Optional directory path. If not provided, will use the base directory
        """
        if self.can_delete:
            delete_form = self.delete_form()
        else:
            delete_form = None

        # Get path and verify if it is valid
        base_path, directory, path = self._normalize_path(path)
        if not self.is_accessible_path(path):
            flash(gettext("Permission denied."), "error")
            return redirect(self._get_dir_url(".index_view"))

        # Get directory listing
        items: list[tuple[str, str | None, bool, int, int]] = []

        # Parent directory
        if directory != base_path:
            parent_path: str | None = self.normpath(self._separator.join([path, ".."]))
            if parent_path == ".":
                parent_path = None

            items.append(("..", parent_path, True, 0, 0))

        try:
            files = self.storage.get_files(path, directory)  # type: ignore[union-attr]
        except OSError as ex:
            # e.g. a broken symlink, or a file opened as a directory
            if not _is_broken_link_error(ex):
                raise
            abort(404)

        for item in files:
            file_name, rel_path, is_dir, size, last_modified = item
            if self.is_accessible_path(rel_path):
                items.append(item)

        sort_column = (
            request.args.get("sort", None, type=str) or self.default_sort_column
        )
        sort_desc = request.args.get("desc", 0, type=int) or self.default_desc

        if sort_column is None:
            if self.default_sort_column:
                sort_column = self.default_sort_column
            if self.default_desc:
                sort_desc = self.default_desc

        try:
            column_index = self.possible_columns.index(sort_column)
        except ValueError:
            sort_column = self.default_sort_column

        if sort_column is None:
            # Sort by name
            items.sort(key=itemgetter(0))
            # Sort by type
            items.sort(key=itemgetter(2), reverse=True)
            if not self._on_windows:
                # Sort by modified date
                items.sort(
                    key=lambda x: (x[0], x[1], x[2], x[3], utc_fromtimestamp(x[4])),
                    reverse=True,
                )
        else:
            items.sort(
                key=itemgetter(column_index),  # type: ignore[call-overload]
                reverse=sort_desc,
            )

        # Generate breadcrumbs
        breadcrumbs = self._get_breadcrumbs(path)

        # Actions
        actions, actions_confirmation = self.get_actions_list()
        if actions:
            action_form = self.action_form()
        else:
            action_form = None

        def sort_url(column: str, path: str | None, invert: bool = False) -> str:
            desc = None

            if not path:
                path = None

            if invert and not sort_desc:
                desc = 1

            return self.get_url(".index_view", path=path, sort=column, desc=desc)

        return self.render(
            self.list_template,
            dir_path=path,
            breadcrumbs=breadcrumbs,
            get_dir_url=self._get_dir_url,
            get_file_url=self._get_file_url,
            items=items,
            actions=actions,
            actions_confirmation=actions_confirmation,
            action_form=action_form,
            delete_form=delete_form,
            sort_column=sort_column,
            sort_desc=sort_desc,
            sort_url=sort_url,
            timestamp_format=self.timestamp_format,
        )

    @expose("/upload/", methods=("GET", "POST"))
    @expose("/upload/<path:path>", methods=("GET", "POST"))
    def upload(self, path: str | None = None) -> T_RESPONSE | str:
        """
        Upload view method

        :param path:
            Optional directory path. If not provided, will use the base directory
        """
        # Get path and verify if it is valid
        base_path, directory, path = self._normalize_path(path)

        if not self.can_upload:
            flash(gettext("File uploading is disabled."), "error")
            return redirect(self._get_dir_url(".index_view", path))

        if not self.is_accessible_path(path):
            flash(gettext("Permission denied."), "error")
            return redirect(self._get_dir_url(".index_view"))

        form = self.upload_form()
        if self.validate_form(form):
            try:
                self._save_form_files(directory, path, form)
                flash(
                    gettext(
                        "Successfully saved file: %(name)s",
                        name=form.upload.data.filename,  # type: ignore[attr-defined]
                    ),
                    "success",
                )
                return redirect(self._get_dir_url(".index_view", path))
            except Exception as ex:
                flash(
                    gettext(
                        "Failed to save file: %(error)s",
                        error=ex,  # type: ignore[arg-type]
                    ),
                    "error",
                )
        else:
            helpers.flash_errors(form, message="Failed to upload file: %(error)s")

        if self.upload_modal and request.args.get("modal"):
            template = self.upload_modal_template
        else:
            template = self.upload_template

        return self.render(
            template,
            form=form,
            header_text=gettext("Upload File"),
            modal=request.args.get("modal"),
        )

    @expose("/download/<path:path>")
    def download(self, path: str | None = None) -> T_RESPONSE:
        """
        Download view method.

        :param path:
            File path.
        """
        if not self.can_download:
            flash(gettext("File downloading is disabled."), "error")
            return redirect(self._get_dir_url(".index_view", path))

        if path is None or not self.is_accessible_path(path):
            flash(gettext("Permission denied."), "error")
            return redirect(self._get_dir_url(".index_view"))

        base_path, directory, path = self._normalize_path(path)

        # backward compatibility with base_url
        base_url = self.get_base_url()
        if base_url:
            base_url = urljoin(self.get_url(".index_view"), base_url)
            return redirect(urljoin(quote(base_url), quote(path)))

        try:
            return self.storage.send_file(directory)  # type: ignore[union-attr]
        except OSError as ex:
            # e.g. a broken symlink
            if not _is_broken_link_error(ex):
                raise
            abort(404)

    @expose("/mkdir/", methods=("GET", "POST"))
    @expose("/mkdir/<path:path>", methods=("GET", "POST"))
    def mkdir(self, path: str | None = None) -> T_RESPONSE | str:
        """
        Directory creation view method

        :param path:
            Optional directory path. If not provided, will use the base directory
        """
        # Get path and verify if it is valid
        base_path, directory, path = self._normalize_path(path)

        dir_url = self._get_dir_url(".index_view", path)

        if not self.can_mkdir:
            flash(gettext("Directory creation is disabled."), "error")
            return redirect(dir_url)

        if not self.is_accessible_path(path):
            flash(gettext("Permission denied."), "error")
            return redirect(self._get_dir_url(".index_view"))

        form = self.name_form()

        if self.validate_form(form):
            try:
                self.storage.make_dir(  # type: ignore[union-attr]
                    directory,
                    form.name.data,  # type: ignore[attr-defined]
                )
                self.on_mkdir(
                    directory,
                    form.name.data,  # type: ignore[attr-defined]
                )
                flash(
                    gettext(
                        "Successfully created directory: %(directory)s",
                        directory=form.name.data,  # type: ignore[attr-defined]
                    ),
                    "success",
                )
                return redirect(dir_url)
            except Exception as ex:
                flash(
                    gettext(
                        "Failed to create directory: %(error)s",
                        error=ex,  # type: ignore[arg-type]
                    ),
                    "error",
                )
        else:
            helpers.flash_errors(form, message="Failed to create directory: %(error)s")

        if self.mkdir_modal and request.args.get("modal"):
            template = self.mkdir_modal_template
        else:
            template = self.mkdir_template

        return self.render(
            template,
            form=form,
            dir_url=dir_url,
            header_text=gettext("Create Directory"),
        )

    def delete_file(self, file_path: str) -> None:
        """
        Deletes the file located at `file_path`
        """
        self.storage.delete_file(file_path)  # type: ignore[union-attr]

    @expose("/delete/", methods=("POST",))
    def delete(self) -> T_RESPONSE:
        """
        Delete view method
        """
        form = self.delete_form()

        path = form.path.data  # type: ignore[attr-defined]
        if path:
            return_url = self._get_dir_url(".index_view", op.dirname(path))
        else:
            return_url = self.get_url(".index_view")

        if self.validate_form(form):
            # Get path and verify if it is valid
            base_path, full_path, path = self._normalize_path(
                path, allow_broken_link=True
            )

            if not self.can_delete:
                flash(gettext("Deletion is disabled."), "error")
                return redirect(return_url)

            if not self.is_accessible_path(path):
                flash(gettext("Permission denied."), "error")
                return redirect(self._get_dir_url(".index_view"))

            if self.storage.is_dir(full_path):  # type: ignore[union-attr]
                if not self.can_delete_dirs:
                    flash(gettext("Directory deletion is disabled."), "error")
                    return redirect(return_url)
                try:
                    self.before_directory_delete(full_path, path)
                    self.storage.delete_tree(full_path)  # type: ignore[union-attr]
                    self.on_directory_delete(full_path, path)
                    flash(
                        gettext(
                            'Directory "%(path)s" was successfully deleted.', path=path
                        ),
                        "success",
                    )
                except Exception as ex:
                    flash(
                        gettext(
                            "Failed to delete directory: %(error)s",
                            error=ex,  # type: ignore[arg-type]
                        ),
                        "error",
                    )
            else:
                try:
                    self.before_file_delete(full_path, path)
                    self.delete_file(full_path)
                    self.on_file_delete(full_path, path)
                    flash(
                        gettext('File "%(name)s" was successfully deleted.', name=path),
                        "success",
                    )
                except Exception as ex:
                    flash(
                        gettext(
                            "Failed to delete file: %(name)s",
                            name=ex,  # type: ignore[arg-type]
                        ),
                        "error",
                    )
        else:
            helpers.flash_errors(form, message="Failed to delete file. %(error)s")

        return redirect(return_url)

    @expose("/rename/", methods=("GET", "POST"))
    def rename(self) -> T_RESPONSE | str:
        """
        Rename view method
        """
        form = self.name_form()

        path = form.path.data  # type: ignore[attr-defined]

        if request.method == "GET" and hasattr(form, "name"):
            form.name.data = op.basename(path)

        if path:
            base_path, full_path, path = self._normalize_path(
                path, allow_broken_link=True
            )

            return_url = self._get_dir_url(".index_view", op.dirname(path))
        else:
            return redirect(self.get_url(".index_view"))

        if not self.can_rename:
            flash(gettext("Renaming is disabled."), "error")
            return redirect(return_url)

        if not self.is_accessible_path(path):
            flash(gettext("Permission denied."), "error")
            return redirect(self._get_dir_url(".index_view"))

        if not self.storage.path_exists(full_path):  # type: ignore[union-attr]
            flash(gettext("Path does not exist."), "error")
            return redirect(return_url)

        if self.validate_form(form):
            try:
                dir_base = op.dirname(full_path)
                filename = secure_filename(form.name.data)  # type: ignore[attr-defined]
                self.storage.rename_path(  # type: ignore[union-attr]
                    full_path, self._separator.join([dir_base, filename])
                )
                self.on_rename(full_path, dir_base, filename)
                flash(
                    gettext(
                        'Successfully renamed "%(src)s" to "%(dst)s"',
                        src=op.basename(path),
                        dst=filename,
                    ),
                    "success",
                )
            except Exception as ex:
                flash(
                    gettext(
                        "Failed to rename: %(error)s",
                        error=ex,  # type: ignore[arg-type]
                    ),
                    "error",
                )

            return redirect(return_url)
        else:
            helpers.flash_errors(form, message="Failed to rename: %(error)s")
            if hasattr(form, "name"):
                form.name.data = op.basename(path)

        if self.rename_modal and request.args.get("modal"):
            template = self.rename_modal_template
        else:
            template = self.rename_template

        return self.render(
            template,
            form=form,
            path=op.dirname(path),
            name=op.basename(path),
            dir_url=return_url,
            header_text=gettext("Rename %(name)s", name=op.basename(path)),
        )

    @expose("/edit/", methods=("GET", "POST"))
    def edit(self) -> T_RESPONSE | str:
        """
        Edit view method
        """
        next_url = None

        path: str | list[str] = request.args.getlist("path")
        if not path:
            return redirect(self.get_url(".index_view"))

        if len(path) > 1:
            next_url = self.get_url(".edit", path=path[1:])

        path = path[0]

        base_path, full_path, path = self._normalize_path(path)

        if not self.is_accessible_path(path) or not self.is_file_editable(path):
            flash(gettext("Permission denied."), "error")
            return redirect(self._get_dir_url(".index_view"))

        dir_url = self._get_dir_url(".index_view", op.dirname(path))
        next_url = next_url or dir_url

        form = self.edit_form()
        error = False

        if self.validate_form(form):
            form.process(request.form, content="")
            if form.validate():
                try:
                    self.storage.write_file(  # type: ignore[union-attr]
                        full_path, request.form["content"]
                    )
                except OSError:
                    flash(
                        gettext("Error saving changes to %(name)s.", name=path), "error"
                    )
                    error = True
                else:
                    self.on_edit_file(full_path, path)
                    flash(
                        gettext("Changes to %(name)s saved successfully.", name=path),
                        "success",
                    )
                    return redirect(next_url)
        else:
            helpers.flash_errors(form, message="Failed to edit file. %(error)s")

            try:
                content = self.storage.read_file(full_path)  # type: ignore[union-attr]
            except OSError:
                flash(gettext("Error reading %(name)s.", name=path), "error")
                error = True
            except:  # noqa: E722
                flash(
                    gettext("Unexpected error while reading from %(name)s", name=path),
                    "error",
                )
                error = True
            else:
                try:
                    content = content.decode("utf-8")
                except UnicodeDecodeError:
                    flash(gettext("Cannot edit %(name)s.", name=path), "error")
                    error = True
                except:  # noqa: E722
                    flash(
                        gettext(
                            "Unexpected error while reading from %(name)s", name=path
                        ),
                        "error",
                    )
                    error = True
                else:
                    form.content.data = content  # type: ignore[attr-defined]

            if error:
                return redirect(next_url)

        if self.edit_modal and request.args.get("modal"):
            template = self.edit_modal_template
        else:
            template = self.edit_template

        return self.render(
            template,
            dir_url=dir_url,
            path=path,
            form=form,
            error=error,
            header_text=gettext("Editing %(path)s", path=path),
        )

    @expose("/action/", methods=("POST",))
    def action_view(self) -> T_RESPONSE:
        return self.handle_action()

    # Actions
    @action(
        "delete",
        lazy_gettext("Delete"),
        lazy_gettext("Are you sure you want to delete these files?"),
    )
    def action_delete(self, items: t.Iterable[str]) -> None:
        if not self.can_delete:
            flash(gettext("File deletion is disabled."), "error")
            return

        for path in items:
            base_path, full_path, path = self._normalize_path(
                path, allow_broken_link=True
            )

            if self.is_accessible_path(path):
                try:
                    self.delete_file(full_path)
                    flash(
                        gettext('File "%(name)s" was successfully deleted.', name=path),
                        "success",
                    )
                except Exception as ex:
                    flash(
                        gettext(
                            "Failed to delete file: %(name)s",
                            name=ex,  # type: ignore[arg-type]
                        ),
                        "error",
                    )

    @action("edit", lazy_gettext("Edit"))
    def action_edit(self, items: t.Iterable[str]) -> T_RESPONSE:
        return redirect(self.get_url(".edit", path=items))


class FileAdmin(BaseFileAdmin):
    """
    Simple file-management interface.

    :param base_path:
        Path to the directory which will be managed
    :param base_url:
        Optional base URL for the directory. Will be used to generate
        static links to the files. If not defined, a route will be created
        to serve uploaded files.

    Sample usage::

        import os.path as op

        from flask_admin import Admin
        from flask_admin.contrib.fileadmin import FileAdmin

        admin = Admin()

        path = op.join(op.dirname(__file__), 'static')
        admin.add_view(FileAdmin(path, '/static/', name='Static Files'))
    """

    def __init__(self, base_path: str | bytes, *args: t.Any, **kwargs: t.Any) -> None:
        storage = LocalFileStorage(base_path)
        super().__init__(*args, storage=storage, **kwargs)  # type: ignore[misc]
