"""End-to-end tests for FileAdmin."""

import typing as t
from pathlib import Path

from playwright.sync_api import Dialog
from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page


def test_file_list_renders(page: Page, live_server: dict[str, t.Any]) -> None:
    response = page.goto(f"{live_server['url']}/admin/fileadmin/")
    assert response is not None and response.ok
    expect(page.get_by_text("hello.txt")).to_be_visible()


def test_file_upload(page: Page, live_server: dict[str, t.Any], tmp_path: Path) -> None:
    upload_file = tmp_path / "upload.txt"
    upload_file.write_text("uploaded via e2e")
    page.goto(f"{live_server['url']}/admin/fileadmin/upload/")
    page.locator('input[name="upload"]').set_input_files(str(upload_file))
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("link", name="upload.txt")).to_be_visible()
    assert (live_server["files_dir"] / "upload.txt").read_text() == "uploaded via e2e"


def _row(page: Page, name: str) -> Locator:
    return page.locator("table.model-list tbody tr").filter(has_text=name)


def test_mkdir_creates_directory(page: Page, live_server: dict[str, t.Any]) -> None:
    page.goto(f"{live_server['url']}/admin/fileadmin/")
    page.get_by_role("link", name="Create Directory").click()
    page.locator("#name").fill("docs")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(_row(page, "docs").get_by_role("link", name="docs")).to_be_visible()
    assert (live_server["files_dir"] / "docs").is_dir()
    # The new directory can be opened and shows the breadcrumb.
    with page.expect_navigation():
        page.get_by_role("link", name="docs").click()
    assert page.url.endswith("/admin/fileadmin/b/docs")
    expect(page.locator("ol.breadcrumb")).to_contain_text("docs")


def test_mkdir_rejects_invalid_name(page: Page, live_server: dict[str, t.Any]) -> None:
    page.goto(f"{live_server['url']}/admin/fileadmin/mkdir/")
    page.locator("#name").fill("bad/name")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator("form.admin-form")).to_contain_text("Invalid")
    assert not (live_server["files_dir"] / "bad").exists()


def test_rename_file(page: Page, live_server: dict[str, t.Any]) -> None:
    page.goto(f"{live_server['url']}/admin/fileadmin/")
    _row(page, "hello.txt").locator('a[title="Rename File"]').click()
    name_input = page.locator("#name")
    expect(name_input).to_have_value("hello.txt")
    name_input.fill("renamed.txt")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("link", name="renamed.txt")).to_be_visible()
    expect(page.get_by_role("link", name="hello.txt")).to_have_count(0)
    assert not (live_server["files_dir"] / "hello.txt").exists()
    assert (live_server["files_dir"] / "renamed.txt").read_text() == "hello e2e"


def test_delete_file_accepting_confirm(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    page.goto(f"{live_server['url']}/admin/fileadmin/")
    messages: list[str] = []

    def accept(dialog: Dialog) -> None:
        messages.append(dialog.message)
        dialog.accept()

    page.once("dialog", accept)
    with page.expect_navigation():
        _row(page, "hello.txt").locator("form.icon button").click()
    assert messages == ["Are you sure you want to delete 'hello.txt'?"]
    expect(page.get_by_role("link", name="hello.txt")).to_have_count(0)
    assert not (live_server["files_dir"] / "hello.txt").exists()
    assert (live_server["files_dir"] / "data.csv").exists()


def test_delete_file_dismissing_confirm_keeps_file(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    page.goto(f"{live_server['url']}/admin/fileadmin/")
    page.once("dialog", lambda dialog: dialog.dismiss())
    _row(page, "hello.txt").locator("form.icon button").click()
    expect(page.get_by_role("link", name="hello.txt")).to_be_visible()
    assert (live_server["files_dir"] / "hello.txt").exists()


def test_delete_directory_recursively(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    folder = live_server["files_dir"] / "old"
    folder.mkdir()
    (folder / "nested.txt").write_text("nested")
    page.goto(f"{live_server['url']}/admin/fileadmin/")
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        _row(page, "old").locator("form.icon button").click()
    expect(page.get_by_role("link", name="old", exact=True)).to_have_count(0)
    assert not folder.exists()


def test_edit_text_file(page: Page, live_server: dict[str, t.Any]) -> None:
    page.goto(f"{live_server['url']}/admin/fileadmin/")
    # Editable files (``txt``) link to the editor instead of a download.
    with page.expect_navigation():
        page.get_by_role("link", name="hello.txt").click()
    assert "/admin/fileadmin/edit/" in page.url
    content = page.locator("#content")
    expect(content).to_have_value("hello e2e")
    content.fill("edited via e2e")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("Changes to hello.txt saved successfully.")).to_be_visible()
    assert (live_server["files_dir"] / "hello.txt").read_text() == "edited via e2e"


def test_edit_rejects_empty_content(page: Page, live_server: dict[str, t.Any]) -> None:
    page.goto(f"{live_server['url']}/admin/fileadmin/edit/?path=hello.txt")
    content = page.locator("#content")
    # Bypass browser-native validation to exercise the server-side path.
    page.eval_on_selector("#content", "el => el.removeAttribute('required')")
    content.fill("")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator("form.admin-form")).to_contain_text("This field is required.")
    assert (live_server["files_dir"] / "hello.txt").read_text() == "hello e2e"


def test_download_file(page: Page, live_server: dict[str, t.Any]) -> None:
    page.goto(f"{live_server['url']}/admin/fileadmin/")
    # Non-editable files (``csv``) link straight to the download view.
    with page.expect_download() as download_info:
        page.get_by_role("link", name="data.csv").click()
    download = download_info.value
    assert download.suggested_filename == "data.csv"
    assert download.path().read_text() == "a,b\n1,2\n"
