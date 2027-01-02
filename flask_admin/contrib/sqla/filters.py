import enum
import typing as t

from sqlalchemy import Column
from sqlalchemy import inspect
from sqlalchemy.sql import and_
from sqlalchemy.sql import not_
from sqlalchemy.sql import or_
from sqlalchemy.sql.elements import ColumnElement

from flask_admin._types import T_COLUMN
from flask_admin._types import T_INSTRUMENTED_ATTRIBUTE
from flask_admin._types import T_OPTIONS
from flask_admin._types import T_SQLALCHEMY_COLUMN
from flask_admin._types import T_TRANSLATABLE
from flask_admin._types import T_WIDGET_TYPE
from flask_admin.babel import lazy_gettext
from flask_admin.contrib.sqla import tools
from flask_admin.contrib.sqla._types import T_SQLALCHEMY_QUERY
from flask_admin.contrib.sqla.tools import is_relationship
from flask_admin.model import filters


class BaseSQLAFilter(filters.BaseFilter):
    """
    Base SQLAlchemy filter.

    The ``column`` argument accepts either a SQLAlchemy column /
    ``InstrumentedAttribute`` or a dotted-path string that walks
    relationships on the view's model. String paths are resolved when the
    filter is attached to a view, and any joins required to reach the
    target column are added automatically.

    .. note::

        A filter constructed with a dotted-path string caches its
        resolved attribute and join path against the first model it
        sees. Re-using the same filter instance across views with
        *different* models raises ``RuntimeError`` -- construct a new
        filter instance per view in that case. Filters constructed with
        a real column / ``InstrumentedAttribute`` are freely shareable.

    Example::

        class PostAdmin(ModelView):
            column_filters = [
                # Pass a column object directly:
                FilterEqual(column=Post.title, name="Title"),
                # Or use a dotted path resolved against the view's model:
                FilterLike(column="author.account.email", name="Author Email"),
            ]
    """

    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        data_type: T_WIDGET_TYPE = None,
    ) -> None:
        """
        Constructor.

        :param column:
            Model field. Either a SQLAlchemy column / ``InstrumentedAttribute``,
            or a dotted-path string (e.g. ``"author.account.email"``) that will
            be resolved against the view's model when the filter is bound.
        :param name:
            Display name
        :param options:
            Fixed set of options
        :param data_type:
            Client data type
        """
        super().__init__(name, options, data_type)

        self.column = column
        self._joins: list[t.Any] | None = None
        self._bound = False
        self._bound_model: type | None = None

        # Eagerly finalize when we already have a real attribute. String
        # columns can only be resolved once the view supplies its model, so
        # they stay deferred until :meth:`bind` is called.
        if not isinstance(column, str):
            self._on_column_resolved()
            self._bound = True

    def bind(self, model: type) -> None:
        """
        Resolve a string column against ``model`` and record any joins
        needed to reach it. No-op for filters constructed with a real
        ``Column``/``InstrumentedAttribute`` (those auto-bind in ``__init__``).

        A filter resolved from a dotted-path string caches its resolved
        attribute and join path against the first model it sees.
        Rebinding to the same model is a no-op; rebinding to a *different*
        model raises ``RuntimeError`` -- the caller must construct a new
        filter instance per view in that case.

        Subclasses that need to introspect ``self.column`` should override
        :meth:`_on_column_resolved` rather than ``__init__`` so the hook
        works for both eager (real column) and deferred (string path) inputs.
        """
        if self._bound:
            if self._bound_model is not None and self._bound_model is not model:
                raise RuntimeError(
                    f"Filter {self.name!r} is already bound to "
                    f"{self._bound_model.__name__}; cannot rebind to "
                    f"{model.__name__}. Construct a new filter instance "
                    "per view when using a dotted-path string column."
                )
            return

        # `__init__` binds if given a Column; if we still need to bind then it's a str
        path = t.cast(str, self.column)
        try:
            attr, joins = tools.get_field_with_path(model, path)
        except AttributeError as exc:
            raise ValueError(
                f"Could not resolve filter path {path!r} on {model.__name__}: {exc}"
            ) from exc
        if attr is None:
            raise ValueError(
                f"Could not resolve filter path {path!r} on {model.__name__}"
            )
        if is_relationship(attr):
            raise ValueError(
                f"Cannot filter on relationship {path!r} on {model.__name__}; "
                "use a real column instead."
            )
        self.key_name = path
        self.column = attr
        self._joins = joins
        self._bound_model = model
        self._on_column_resolved()
        self._bound = True

    def _on_column_resolved(self) -> None:
        """
        Hook called once ``self.column`` is guaranteed to be a real SQLAlchemy
        attribute. Override in subclasses to introspect column type, options,
        etc. Default is a no-op.
        """

    def get_column(
        self, alias: t.Any
    ) -> T_SQLALCHEMY_COLUMN | T_INSTRUMENTED_ATTRIBUTE:
        """
        Return the filter column on the given alias, if any.

        .. versionchanged:: unreleased
            Related columns use their mapped attribute name on the alias
            even when the database column has a different name.
        """
        if isinstance(self.column, str):
            raise RuntimeError(
                "Filter must be bound to a model before use; "
                f"{self.column!r} has not been resolved."
            )
        if alias is None:
            return self.column

        key = self.column.key
        if isinstance(self.column, Column):
            key = inspect(alias).mapper.get_property_by_column(self.column).key
        return getattr(alias, key)

    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        return super().apply(query, value)


# Common filters
class FilterEqual(BaseSQLAFilter):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        return query.filter(self.get_column(alias) == value)

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("equals")


class FilterNotEqual(BaseSQLAFilter):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        return query.filter(self.get_column(alias) != value)

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("not equal")


class FilterLike(BaseSQLAFilter):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        stmt = tools.parse_like_term(value)
        return query.filter(self.get_column(alias).ilike(stmt))

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("contains")


class FilterNotLike(BaseSQLAFilter):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        stmt = tools.parse_like_term(value)
        return query.filter(~self.get_column(alias).ilike(stmt))

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("not contains")


class FilterGreater(BaseSQLAFilter):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        return query.filter(self.get_column(alias) > value)

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("greater than")


class FilterSmaller(BaseSQLAFilter):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        return query.filter(self.get_column(alias) < value)

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("smaller than")


class FilterEmpty(BaseSQLAFilter, filters.BaseBooleanFilter):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        if value == "1":
            return query.filter(self.get_column(alias) == None)  # noqa: E711
        else:
            return query.filter(self.get_column(alias) != None)  # noqa: E711

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("empty")


class FilterInList(BaseSQLAFilter):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        data_type: T_WIDGET_TYPE = None,
    ) -> None:
        super().__init__(column, name, options, data_type="select2-tags")

    def clean(self, value: str) -> list[str]:
        return [v.strip() for v in value.split(",") if v.strip()]

    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        return query.filter(self.get_column(alias).in_(value))

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("in list")


class FilterNotInList(FilterInList):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        # NOT IN can exclude NULL values, so "or_ == None" needed to be added
        column = self.get_column(alias)
        return query.filter(or_(~column.in_(value), column == None))  # noqa: E711

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("not in list")


# Customized type filters
class BooleanEqualFilter(FilterEqual, filters.BaseBooleanFilter):
    def clean(self, value: str) -> bool:
        """
        Convert string value to boolean for database comparison.
        Required for compatibility with psycopg3 which is stricter about type coercion.
        """
        return value == "1"


class BooleanNotEqualFilter(FilterNotEqual, filters.BaseBooleanFilter):
    def clean(self, value: str) -> bool:
        """
        Convert string value to boolean for database comparison.
        Required for compatibility with psycopg3 which is stricter about type coercion.
        """
        return value == "1"


class IntEqualFilter(FilterEqual, filters.BaseIntFilter):
    pass


class IntNotEqualFilter(FilterNotEqual, filters.BaseIntFilter):
    pass


class IntGreaterFilter(FilterGreater, filters.BaseIntFilter):
    pass


class IntSmallerFilter(FilterSmaller, filters.BaseIntFilter):
    pass


class IntInListFilter(filters.BaseIntListFilter, FilterInList):  # type: ignore[misc]
    pass


class IntNotInListFilter(filters.BaseIntListFilter, FilterNotInList):  # type: ignore[misc]
    pass


class FloatEqualFilter(FilterEqual, filters.BaseFloatFilter):
    pass


class FloatNotEqualFilter(FilterNotEqual, filters.BaseFloatFilter):
    pass


class FloatGreaterFilter(FilterGreater, filters.BaseFloatFilter):
    pass


class FloatSmallerFilter(FilterSmaller, filters.BaseFloatFilter):
    pass


class FloatInListFilter(filters.BaseFloatListFilter, FilterInList):  # type: ignore[misc]
    pass


class FloatNotInListFilter(filters.BaseFloatListFilter, FilterNotInList):  # type: ignore[misc]
    pass


class DateEqualFilter(FilterEqual, filters.BaseDateFilter):
    pass


class DateNotEqualFilter(FilterNotEqual, filters.BaseDateFilter):
    pass


class DateGreaterFilter(FilterGreater, filters.BaseDateFilter):
    pass


class DateSmallerFilter(FilterSmaller, filters.BaseDateFilter):
    pass


class DateBetweenFilter(BaseSQLAFilter, filters.BaseDateBetweenFilter):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        data_type: T_WIDGET_TYPE = None,
    ) -> None:
        super().__init__(column, name, options, data_type="daterangepicker")

    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        start, end = value
        return query.filter(self.get_column(alias).between(start, end))


class DateNotBetweenFilter(DateBetweenFilter):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        start, end = value
        return query.filter(not_(self.get_column(alias).between(start, end)))

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("not between")


class DateTimeEqualFilter(FilterEqual, filters.BaseDateTimeFilter):
    pass


class DateTimeNotEqualFilter(FilterNotEqual, filters.BaseDateTimeFilter):
    pass


class DateTimeGreaterFilter(FilterGreater, filters.BaseDateTimeFilter):
    pass


class DateTimeSmallerFilter(FilterSmaller, filters.BaseDateTimeFilter):
    pass


class DateTimeBetweenFilter(BaseSQLAFilter, filters.BaseDateTimeBetweenFilter):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        data_type: T_WIDGET_TYPE = None,
    ) -> None:
        super().__init__(column, name, options, data_type="datetimerangepicker")

    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        start, end = value
        return query.filter(self.get_column(alias).between(start, end))


class DateTimeNotBetweenFilter(DateTimeBetweenFilter):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        start, end = value
        return query.filter(not_(self.get_column(alias).between(start, end)))

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("not between")


class TimeEqualFilter(FilterEqual, filters.BaseTimeFilter):
    pass


class TimeNotEqualFilter(FilterNotEqual, filters.BaseTimeFilter):
    pass


class TimeGreaterFilter(FilterGreater, filters.BaseTimeFilter):
    pass


class TimeSmallerFilter(FilterSmaller, filters.BaseTimeFilter):
    pass


class TimeBetweenFilter(BaseSQLAFilter, filters.BaseTimeBetweenFilter):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        data_type: T_WIDGET_TYPE = None,
    ) -> None:
        super().__init__(column, name, options, data_type="timerangepicker")

    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        start, end = value
        return query.filter(self.get_column(alias).between(start, end))


class TimeNotBetweenFilter(TimeBetweenFilter):
    def apply(
        self, query: T_SQLALCHEMY_QUERY, value: t.Any, alias: t.Any = None
    ) -> t.Any:
        start, end = value
        return query.filter(not_(self.get_column(alias).between(start, end)))

    def operation(self) -> T_TRANSLATABLE:
        return lazy_gettext("not between")


class EnumEqualFilter(FilterEqual):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        **kwargs: t.Any,
    ) -> None:
        self.enum_class = None
        super().__init__(column, name, options, **kwargs)

    def _on_column_resolved(self) -> None:
        super()._on_column_resolved()
        if self.enum_class is None:
            if isinstance(self.column, str):
                raise RuntimeError(
                    "_on_column_resolved called before column was resolved."
                )
            self.enum_class = self.column.type.enum_class  # type: ignore[union-attr]

    def clean(self, value: t.Any) -> t.Any:
        if self.enum_class is None:
            return super().clean(value)
        return self.enum_class[value]


class EnumFilterNotEqual(FilterNotEqual):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        **kwargs: t.Any,
    ) -> None:
        self.enum_class = None
        super().__init__(column, name, options, **kwargs)

    def _on_column_resolved(self) -> None:
        super()._on_column_resolved()
        if self.enum_class is None:
            if isinstance(self.column, str):
                raise RuntimeError(
                    "_on_column_resolved called before column was resolved."
                )
            self.enum_class = self.column.type.enum_class  # type: ignore[union-attr]

    def clean(self, value: t.Any) -> t.Any:
        if self.enum_class is None:
            return super().clean(value)
        return self.enum_class[value]


class EnumFilterEmpty(FilterEmpty):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        **kwargs: t.Any,
    ) -> None:
        self.enum_class = None
        super().__init__(column, name, options, **kwargs)

    def _on_column_resolved(self) -> None:
        super()._on_column_resolved()
        if self.enum_class is None:
            if isinstance(self.column, str):
                raise RuntimeError(
                    "_on_column_resolved called before column was resolved."
                )
            self.enum_class = self.column.type.enum_class  # type: ignore[union-attr]


class EnumFilterInList(FilterInList):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        **kwargs: t.Any,
    ) -> None:
        self.enum_class = None
        super().__init__(column, name, options, **kwargs)

    def _on_column_resolved(self) -> None:
        super()._on_column_resolved()
        if self.enum_class is None:
            if isinstance(self.column, str):
                raise RuntimeError(
                    "_on_column_resolved called before column was resolved."
                )
            self.enum_class = self.column.type.enum_class  # type: ignore[union-attr]

    def clean(self, value: t.Any) -> t.Any:
        values = super().clean(value)
        if self.enum_class is not None:
            values = [
                v if isinstance(v, self.enum_class) else self.enum_class[v]
                for v in values
            ]
        return values


class EnumFilterNotInList(FilterNotInList):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        **kwargs: t.Any,
    ) -> None:
        self.enum_class = None
        super().__init__(column, name, options, **kwargs)

    def _on_column_resolved(self) -> None:
        super()._on_column_resolved()
        if self.enum_class is None:
            if isinstance(self.column, str):
                raise RuntimeError(
                    "_on_column_resolved called before column was resolved."
                )
            self.enum_class = self.column.type.enum_class  # type: ignore[union-attr]

    def clean(self, value: t.Any) -> t.Any:
        values = super().clean(value)
        if self.enum_class is not None:
            values = [
                v if isinstance(v, self.enum_class) else self.enum_class[v]
                for v in values
            ]
        return values


def _iter_choice_pairs(
    column: T_SQLALCHEMY_COLUMN | T_INSTRUMENTED_ATTRIBUTE,
) -> t.Iterator[tuple[t.Any, str]]:
    """Yield ``(stored value, label)`` pairs from a ``ChoiceType`` column.

    ``ChoiceType.choices`` is either an ``Enum`` class, whose member names are
    the labels, or a sequence of ``(value, label)`` tuples.
    """
    choices = column.type.choices  # type: ignore[union-attr]
    if isinstance(choices, enum.EnumMeta):
        # mypy cannot infer the member type when iterating an ``EnumMeta``.
        members: t.Iterable[enum.Enum] = choices
        for member in members:
            yield member.value, member.name
    else:
        for value, label in choices:
            # Keep ``str`` subclasses: ``str()`` turns a ``(str, Enum)`` label
            # into ``Class.member`` instead of its text.
            yield value, label if isinstance(label, str) else str(label)


def _choice_values_with_label(
    column: T_SQLALCHEMY_COLUMN | T_INSTRUMENTED_ATTRIBUTE, user_query: str
) -> list[t.Any]:
    """Return the stored value whose label equals ``user_query``, if any."""
    for value, label in _iter_choice_pairs(column):
        if label == user_query:
            return [value]
    return []


def _choice_values_containing(
    column: T_SQLALCHEMY_COLUMN | T_INSTRUMENTED_ATTRIBUTE, user_query: str
) -> list[t.Any]:
    """Return the stored values whose label contains ``user_query``, ignoring case.

    An empty ``user_query`` matches no choice.
    """
    if not user_query:
        return []
    needle = user_query.lower()
    return [
        value for value, label in _iter_choice_pairs(column) if needle in label.lower()
    ]


# ``ColumnElement[bool]`` is quoted below: SQLAlchemy 1.4 can't subscript it at runtime.
def _in_choice_values(
    column: T_SQLALCHEMY_COLUMN | T_INSTRUMENTED_ATTRIBUTE, values: list[t.Any]
) -> "ColumnElement[bool]":
    """Match rows holding one of ``values``; a ``None`` value matches NULL."""
    not_null = [value for value in values if value is not None]
    if len(not_null) < len(values):
        return or_(column.in_(not_null), column.is_(None))
    return column.in_(not_null)


def _not_in_choice_values(
    column: T_SQLALCHEMY_COLUMN | T_INSTRUMENTED_ATTRIBUTE, values: list[t.Any]
) -> "ColumnElement[bool]":
    """Match rows holding none of ``values``.

    NULL rows are kept unless ``values`` holds ``None``: SQL ``NOT IN`` alone
    would drop them.
    """
    not_null = [value for value in values if value is not None]
    if len(not_null) < len(values):
        return and_(column.not_in(not_null), column.is_not(None))
    return or_(column.not_in(not_null), column.is_(None))


class ChoiceTypeEqualFilter(FilterEqual):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        **kwargs: t.Any,
    ) -> None:
        super().__init__(column, name, options, **kwargs)

    def apply(
        self, query: T_SQLALCHEMY_QUERY, user_query: str, alias: t.Any = None
    ) -> T_SQLALCHEMY_QUERY:
        column = self.get_column(alias)
        values = _choice_values_with_label(column, user_query)
        return query.filter(_in_choice_values(column, values))


class ChoiceTypeNotEqualFilter(FilterNotEqual):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        **kwargs: t.Any,
    ) -> None:
        super().__init__(column, name, options, **kwargs)

    def apply(
        self, query: T_SQLALCHEMY_QUERY, user_query: str, alias: t.Any = None
    ) -> T_SQLALCHEMY_QUERY:
        column = self.get_column(alias)
        values = _choice_values_with_label(column, user_query)
        if not values:
            return query
        return query.filter(_not_in_choice_values(column, values))


class ChoiceTypeLikeFilter(FilterLike):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        **kwargs: t.Any,
    ) -> None:
        super().__init__(column, name, options, **kwargs)

    def apply(
        self, query: T_SQLALCHEMY_QUERY, user_query: str, alias: t.Any = None
    ) -> T_SQLALCHEMY_QUERY:
        column = self.get_column(alias)
        values = _choice_values_containing(column, user_query) if user_query else []
        if not values:
            return query
        return query.filter(_in_choice_values(column, values))


class ChoiceTypeNotLikeFilter(FilterNotLike):
    def __init__(
        self,
        column: T_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        **kwargs: t.Any,
    ) -> None:
        super().__init__(column, name, options, **kwargs)

    def apply(
        self, query: T_SQLALCHEMY_QUERY, user_query: str, alias: t.Any = None
    ) -> T_SQLALCHEMY_QUERY:
        column = self.get_column(alias)
        values = _choice_values_containing(column, user_query) if user_query else []
        if not values:
            return query
        return query.filter(_not_in_choice_values(column, values))


class UuidFilterEqual(FilterEqual, filters.BaseUuidFilter):
    pass


class UuidFilterNotEqual(FilterNotEqual, filters.BaseUuidFilter):
    pass


class UuidFilterInList(filters.BaseUuidListFilter, FilterInList):
    pass


class UuidFilterNotInList(filters.BaseUuidListFilter, FilterNotInList):
    pass


# Base SQLA filter field converter
class FilterConverter(filters.BaseFilterConverter):
    strings = (
        FilterLike,
        FilterNotLike,
        FilterEqual,
        FilterNotEqual,
        FilterEmpty,
        FilterInList,
        FilterNotInList,
    )
    string_key_filters = (
        FilterEqual,
        FilterNotEqual,
        FilterEmpty,
        FilterInList,
        FilterNotInList,
    )
    int_filters = (
        IntEqualFilter,
        IntNotEqualFilter,
        IntGreaterFilter,
        IntSmallerFilter,
        FilterEmpty,
        IntInListFilter,
        IntNotInListFilter,
    )
    float_filters = (
        FloatEqualFilter,
        FloatNotEqualFilter,
        FloatGreaterFilter,
        FloatSmallerFilter,
        FilterEmpty,
        FloatInListFilter,
        FloatNotInListFilter,
    )
    bool_filters = (BooleanEqualFilter, BooleanNotEqualFilter)
    enum = (
        EnumEqualFilter,
        EnumFilterNotEqual,
        EnumFilterEmpty,
        EnumFilterInList,
        EnumFilterNotInList,
    )
    date_filters = (
        DateEqualFilter,
        DateNotEqualFilter,
        DateGreaterFilter,
        DateSmallerFilter,
        DateBetweenFilter,
        DateNotBetweenFilter,
        FilterEmpty,
    )
    datetime_filters = (
        DateTimeEqualFilter,
        DateTimeNotEqualFilter,
        DateTimeGreaterFilter,
        DateTimeSmallerFilter,
        DateTimeBetweenFilter,
        DateTimeNotBetweenFilter,
        FilterEmpty,
    )
    time_filters = (
        TimeEqualFilter,
        TimeNotEqualFilter,
        TimeGreaterFilter,
        TimeSmallerFilter,
        TimeBetweenFilter,
        TimeNotBetweenFilter,
        FilterEmpty,
    )
    choice_type_filters = (
        ChoiceTypeEqualFilter,
        ChoiceTypeNotEqualFilter,
        ChoiceTypeLikeFilter,
        ChoiceTypeNotLikeFilter,
        FilterEmpty,
    )
    uuid_filters = (
        UuidFilterEqual,
        UuidFilterNotEqual,
        FilterEmpty,
        UuidFilterInList,
        UuidFilterNotInList,
    )
    arrow_type_filters = (DateTimeGreaterFilter, DateTimeSmallerFilter, FilterEmpty)

    def convert(
        self, type_name: str, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter] | None:
        filter_name = type_name.lower()

        if filter_name in self.converters:
            return self.converters[filter_name](column, name, **kwargs)

        return None

    @filters.convert(
        "string",
        "char",
        "unicode",
        "varchar",
        "tinytext",
        "text",
        "mediumtext",
        "longtext",
        "unicodetext",
        "nchar",
        "nvarchar",
        "ntext",
        "citext",
        "emailtype",
        "URLType",
        "IPAddressType",
    )
    def conv_string(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.strings]

    @filters.convert("UUIDType", "ColorType", "TimezoneType", "CurrencyType")
    def conv_string_keys(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.string_key_filters]

    @filters.convert("boolean", "tinyint")
    def conv_bool(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.bool_filters]

    @filters.convert(
        "int",
        "integer",
        "smallinteger",
        "smallint",
        "biginteger",
        "bigint",
        "mediumint",
    )
    def conv_int(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.int_filters]

    @filters.convert(
        "float", "real", "decimal", "numeric", "double_precision", "double"
    )
    def conv_float(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.float_filters]

    @filters.convert("date")
    def conv_date(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.date_filters]

    @filters.convert("datetime", "datetime2", "timestamp", "smalldatetime")
    def conv_datetime(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.datetime_filters]

    @filters.convert("time")
    def conv_time(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.time_filters]

    @filters.convert("ChoiceType")
    def conv_sqla_utils_choice(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.choice_type_filters]

    @filters.convert("ArrowType")
    def conv_sqla_utils_arrow(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.arrow_type_filters]

    @filters.convert("enum")
    def conv_enum(
        self,
        column: T_SQLALCHEMY_COLUMN,
        name: str,
        options: T_OPTIONS = None,
        **kwargs: t.Any,
    ) -> list[BaseSQLAFilter]:
        if not options:
            options = [(v, v) for v in column.type.enums]  # type: ignore[attr-defined]

        return [f(column, name, options, **kwargs) for f in self.enum]

    @filters.convert("uuid")
    def conv_uuid(
        self, column: T_SQLALCHEMY_COLUMN, name: str, **kwargs: t.Any
    ) -> list[BaseSQLAFilter]:
        return [f(column, name, **kwargs) for f in self.uuid_filters]
