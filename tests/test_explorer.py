import json
import sys

import pytest

import links
import main
from demo import server
from explorer import RISKY, Explorer, Report, same_site


@pytest.fixture
def site():
    server.changes.clear()
    with server.serve() as address:
        yield address


def explore(url, pages=10):
    return Explorer(url, pages, report=lambda text: None).run()


@pytest.fixture(scope="module")
def explored():
    """The whole demo site, once for all the tests that need it."""
    server.changes.clear()
    with server.serve() as address:
        yield address, explore(address), list(server.changes)


def test_every_known_problem_and_nothing_else(explored):
    site, report, _ = explored
    expected = json.loads((server.SITE.parent / "expected.json").read_text())
    found = {(problem.kind, problem.text.replace(site, "/")) for problem in report.problems}
    assert found == {(kind, text) for kind, texts in expected.items() for text in texts}

    [sort] = [problem for problem in report.problems if "'sort'" in problem.text]
    assert sort.steps == [f"Open {site}products", 'Click the button "Sort by price"']
    [sale] = [problem for problem in report.problems if "summer-sale" in problem.text]
    assert sale.steps == [f"Open {site}", 'Click the link "Summer sale"']


def test_it_never_changes_data(explored):
    _, report, changes = explored
    assert report.blocked >= 2  # "Add to cart" and "Send"
    assert changes == []


def test_page_that_only_a_button_opens(explored):
    site, report, _ = explored
    assert f"{site}details" in report.pages


def test_page_limit(site):
    report = explore(site, pages=2)
    assert len(report.pages) == 2
    assert any("summer-sale" in problem.text for problem in report.problems)  # still checked


def test_site_that_does_not_answer(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["main.py", "http://127.0.0.1:9"])
    assert main.main() == 2
    assert "The page did not open" in capsys.readouterr().out


@pytest.mark.parametrize("name", ["Log out", "Sign Out", "Delete account", "Buy now", "התנתקות"])
def test_risky_names(name):
    assert RISKY.search(name)


@pytest.mark.parametrize("name", ["Log in", "Show more", "Display", "Next"])
def test_names_that_are_not_risky(name):
    assert not RISKY.search(name)


def test_same_site():
    assert same_site("https://api.shop.com/x", "https://www.shop.com")
    assert not same_site("https://ads.com/x", "https://www.shop.com")


def test_same_problem_on_two_pages_is_one_problem():
    report = Report("x")
    for page in ("a", "b", "b"):
        report.add("script error", "boom", [], page)
    assert [problem.pages for problem in report.problems] == [["a", "b"]]


@pytest.mark.parametrize(("status", "broken"), [(200, False), (403, False), (404, True)])
def test_link_status(monkeypatch, status, broken):
    class Response:
        status_code = status
        close = staticmethod(lambda: None)

    monkeypatch.setattr(links.requests, "get", lambda *args, **options: Response())
    assert bool(links.check_link("https://x.com")) == broken
