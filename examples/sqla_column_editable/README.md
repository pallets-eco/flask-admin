# SQLAlchemy column_editable_list Example

This example demonstrates inline editing in Flask-Admin list views using `column_editable_list` and the Tabler theme. It covers these field types:

- **StringField** - text input
- **TextAreaField** - text area
- **IntegerField** - number input
- **DecimalField** - number input, for a `Float` column
- **BooleanField** - Yes/No select
- **DateField** - date picker
- **TimeField** - time picker
- **DateTimeField** - datetime picker
- **Enum (SelectField)** - dropdown
- **ForeignKey (QuerySelectField)** - relation dropdown

## How to run this example

Clone the repository and navigate to this example:

```shell
git clone https://github.com/pallets-eco/flask-admin.git
cd flask-admin/examples/sqla_column_editable
```

> This example uses [`uv`](https://docs.astral.sh/uv/) to manage its dependencies and developer environment.

The Tabler theme's assets are not part of the repository yet. Install them once from the repository root (requires NPM):

```shell
make setup-assets
```

Run the example using `uv`, which will manage the environment and dependencies automatically:

```shell
uv run main.py
```

Then visit http://127.0.0.1:5000/admin/dish/ and click any value in the editable columns to edit inline.
