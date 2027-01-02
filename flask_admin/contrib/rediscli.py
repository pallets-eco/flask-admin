import logging
import shlex
import typing as t

import wtforms
from flask import abort
from flask import request
from flask import Response
from wtforms import StringField

from flask_admin._types import T_REDIS
from flask_admin.babel import gettext
from flask_admin.base import BaseView
from flask_admin.base import expose
from flask_admin.form import BaseForm

# Set up logger
log = logging.getLogger("flask-admin.redis")


class CommandError(Exception):
    """
    RedisCli error exception.
    """

    pass


class TextWrapper(str):
    """
    Small text wrapper for result formatter to distinguish between
    different string types.
    """

    pass


class RedisCli(BaseView):
    """
    Simple redis console.

    To use it, simply pass `Redis` connection object to the constructor.
    """

    remapped_commands = {"del": "delete"}
    """
        List of redis remapped commands.
    """

    excluded_commands = {
        "pubsub",
        "set_response_callback",
        "from_url",
        "execute_command",
        "eval",
        "evalsha",
        "eval_ro",
        "evalsha_ro",
        "fcall",
        "fcall_ro",
        "function_load",
        "function_restore",
        "script",
        "script_load",
    }
    """
        List of excluded commands.

        Most are redis-py method names. ``script`` covers the raw
        ``SCRIPT ...`` form, and ``execute_command`` is the generic dispatcher
        that would otherwise bypass the other entries.
    """

    def __init__(
        self,
        redis: T_REDIS,
        name: str | None = None,
        category: t.Any = None,
        endpoint: str | None = None,
        url: str | None = None,
        form_base_class: type[wtforms.Form] = BaseForm,
    ) -> None:
        """
        Constructor.

        :param redis:
            Redis connection
        :param name:
            View name. If not provided, will use the model class name
        :param category:
            View category
        :param endpoint:
            Base endpoint. If not provided, will use the model name + 'view'.
            For example if model name was 'User', endpoint will be
            'userview'
        :param url:
            Base URL. If not provided, will use endpoint as a URL.
        :param form_base_class:
            Base form class. Pass SecureForm to enable WTForms
            session-based CSRF protection (requires an application
            ``SECRET_KEY``). Alternatively, enable Flask-WTF
            ``CSRFProtect`` globally; the two mechanisms should not be
            used together.
        """
        super().__init__(name, category, endpoint, url)

        self.redis = redis

        self.commands: dict[str, t.Any] = {}

        self._inspect_commands()
        self._contribute_commands()

        class RedisCliForm(form_base_class):  # type: ignore[valid-type,misc]
            cmd = StringField()

        self.redis_cli_form = RedisCliForm

    def _inspect_commands(self) -> None:
        """
        Inspect connection object and extract command names.
        """
        for name in dir(self.redis):
            if not name.startswith("_"):
                attr = getattr(self.redis, name)
                if callable(attr) and name not in self.excluded_commands:
                    doc = (getattr(attr, "__doc__", "") or "").strip()
                    self.commands[name] = (attr, doc)

        for new, old in self.remapped_commands.items():
            self.commands[new] = self.commands[old]

    def _contribute_commands(self) -> None:
        """
        Contribute custom commands.
        """
        self.commands["help"] = (self._cmd_help, "Help!")

    def _execute_command(self, name: str, args: t.Any) -> str | Response:
        """
        Execute single command.

        :param name:
            Command name (case-insensitive)
        :param args:
            Command arguments
        """
        name = name.lower()  # make commands case-insensitive
        name = self.remapped_commands.get(name, name)  # Do some remapping

        # Check whether the command is explicitly excluded.
        if name in self.excluded_commands:
            return self._error(gettext("Cli: Command not allowed."))

        # Execute command
        if name not in self.commands:
            return self._error(gettext("Cli: Invalid command."))

        handler, _ = self.commands[name]
        return self._result(handler(*args))

    def _parse_cmd(self, cmd: str) -> tuple[str, ...]:
        """
        Parse command by using shlex module.

        :param cmd:
            Command to parse
        """
        return tuple(shlex.split(cmd))

    def _error(self, msg: str) -> Response:
        """
        Format error message as HTTP response.

        :param msg:
            Message to format
        """
        return Response(msg, status=400, mimetype="text/plain")

    def _result(self, result: t.Any) -> str:
        """
        Format result message as HTTP response.

        :param msg:
            Result to format.
        """
        return self.render(
            "admin/rediscli/response.html",
            type_name=lambda d: type(d).__name__,
            result=result,
        )

    # Commands
    def _cmd_help(self, *args: str) -> TextWrapper:
        """
        Help command implementation.
        """
        if not args:
            help = "Usage: help <command>.\nList of supported commands: "
            help += ", ".join(n for n in sorted(self.commands))
            return TextWrapper(help)

        cmd = args[0]
        if cmd not in self.commands:
            raise CommandError("Invalid command.")

        help = self.commands[cmd][1]
        if not help:
            return TextWrapper("Command does not have any help.")

        return TextWrapper(help)

    # Views
    @expose("/")
    def console_view(self) -> str:
        """
        Console view.
        """
        form = self.redis_cli_form()
        return self.render("admin/rediscli/console.html", form=form)

    @expose("/run/", methods=("POST",))
    def execute_view(self) -> str | Response:
        """
        AJAX API.
        """
        form = self.redis_cli_form(request.form)
        if not form.validate():
            if "csrf_token" in form.errors:
                return self._error("Cli: Invalid CSRF token.")
            abort(400)
        try:
            cmd = request.form.get("cmd")
            if not cmd:
                return self._error("Cli: Empty command.")

            parts = self._parse_cmd(cmd)
            if not parts:
                return self._error("Cli: Failed to parse command.")

            return self._execute_command(parts[0], parts[1:])
        except CommandError as err:
            return self._error(f"Cli: {err}")
        except Exception as ex:
            log.exception(ex)
            return self._error(f"Cli: {ex}")
