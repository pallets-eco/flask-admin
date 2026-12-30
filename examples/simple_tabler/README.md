# Simple Flask-Admin Example with Tabler Theme

This example shows how to add some simple views to your admin interface. The views do not have to be associated to any of your models, and you can fill them with whatever content you want.

## How to run this example

Clone the repository and navigate to this example:

```shell
git clone https://github.com/pallets-eco/flask-admin.git
cd flask-admin/examples/simple_tabler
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
