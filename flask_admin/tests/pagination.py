from collections.abc import Callable

from flask import Flask

from flask_admin import Admin
from flask_admin import BaseView


def check_page_sizes(
    app: Flask, admin: Admin, make_view: Callable[..., BaseView]
) -> None:
    """Exercise the same pagination settings on a backend seeded with 101 rows."""
    admin.add_view(make_view(endpoint="view1", page_size=20, can_set_page_size=False))
    admin.add_view(make_view(endpoint="view2", page_size=5, can_set_page_size=False))
    admin.add_view(make_view(endpoint="view3", page_size=20, can_set_page_size=True))
    admin.add_view(
        make_view(
            endpoint="view4",
            page_size=5,
            page_size_options=(5, 10, 15),
            can_set_page_size=True,
        )
    )

    client = app.test_client()
    for url, expected in (
        # Fixed page sizes ignore the request parameter.
        ("/admin/view1/", 20),
        ("/admin/view1/?page_size=50", 20),
        ("/admin/view2/", 5),
        # Invalid sizes fall back to the view's default.
        ("/admin/view3/", 20),
        ("/admin/view3/?page_size=50", 50),
        ("/admin/view3/?page_size=100", 100),
        ("/admin/view3/?page_size=1", 20),
        # Custom page size options.
        ("/admin/view4/", 5),
        ("/admin/view4/?page_size=1", 5),
        ("/admin/view4/?page_size=10", 10),
        ("/admin/view4/?page_size=15", 15),
    ):
        response = client.get(url)
        assert response.status_code == 200, url
        assert f"instance-{expected:03d}" in response.text, url
        assert f"instance-{expected + 1:03d}" not in response.text, url
