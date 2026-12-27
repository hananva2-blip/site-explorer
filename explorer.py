"""Walks through a site like a curious tester: opens pages, clicks buttons and writes down problems.

It never changes data: every request that is not a plain read (POST, PUT, DELETE) is blocked.
"""

import os
import re
from collections import Counter
from dataclasses import dataclass, field
from urllib.parse import urldefrag, urljoin, urlsplit

from playwright.sync_api import Error, sync_playwright

from links import check_links

MAX_CLICKS = 15  # on each page
# Messages of the browser itself. Failed resources are reported by on_response, with the address
NOT_FROM_THE_SITE = ("Failed to load resource", "Permissions policy violation")
READS = ("GET", "HEAD", "OPTIONS")
# Buttons and links that could do something even without sending a form
RISKY = re.compile(
    r"log.?out|sign.?out|delete|remove|unsubscribe|cancel|\bbuy\b|\bpay\b|checkout|purchase"
    r"|התנתק|יציאה|מחק|הסר|קנה|קניה|תשלום|שלם|בטל",
    re.I,
)
FIND_IMAGES = """all => all.filter(i => i.complete && !i.naturalWidth && i.currentSrc)
    .map(i => i.currentSrc)"""
FIND_LINKS = """all => all.map(a => ({
    url: a.href, raw: a.getAttribute("href"), text: (a.innerText || a.title || "").trim() }))"""


@dataclass
class Problem:
    kind: str  # broken link, broken image, page error, script error or failed request
    text: str
    steps: list[str]  # how to see it
    pages: list[str] = field(default_factory=list)


@dataclass
class Report:
    url: str
    pages: list[str] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    links: int = 0
    clicks: int = 0
    blocked: int = 0  # requests that could change data

    def add(self, kind: str, text: str, steps: list[str], page: str) -> None:
        for problem in self.problems:
            if (problem.kind, problem.text) == (kind, text):
                if page not in problem.pages:
                    problem.pages.append(page)
                return
        self.problems.append(Problem(kind, text, steps, [page]))


def same_site(url: str, other: str) -> bool:
    """shop.example.com and api.example.com are the same site."""
    first, second = (urlsplit(address).hostname or "" for address in (url, other))
    return first.split(".")[-2:] == second.split(".")[-2:]


class Explorer:
    def __init__(self, url: str, max_pages: int = 10, report=print):
        url = url if urlsplit(url).path else f"{url}/"
        self.start = url
        self.max_pages = max_pages
        self.say = report
        self.report = Report(url)
        self.queue = [url]
        self.links: dict[str, tuple[str, str]] = {}  # address: (its text, the page it is on)
        self.current = url  # the page that is open now
        self.steps: list[str] = []  # what was done on it
        self.sent = False  # the last step tried to change data, so errors after it are expected

    def run(self) -> Report:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=os.getenv("BROWSER_CHANNEL"))
            context = browser.new_context(service_workers="block", accept_downloads=False)
            context.set_default_timeout(5000)
            context.route("**/*", self.only_reads)
            page = context.new_page()
            context.on("page", lambda other: other.close() if other != page else None)
            self.listen(page)
            while self.queue and len(self.report.pages) < self.max_pages:
                url = self.queue.pop(0)
                if url not in self.report.pages:
                    self.visit(page, url)
            browser.close()
        self.check_the_links()
        return self.report

    def only_reads(self, route) -> None:
        if route.request.method in READS:
            route.continue_()
        else:
            self.sent = True
            self.report.blocked += 1
            route.abort()

    def listen(self, page) -> None:
        page.on("dialog", lambda dialog: dialog.dismiss())
        page.on("pageerror", self.on_script_error)
        page.on("console", self.on_console)
        page.on("response", self.on_response)

    def problem(self, kind: str, text: str) -> None:
        if not self.sent:
            self.report.add(kind, text, list(self.steps), self.current)

    def on_script_error(self, error) -> None:
        sources = re.findall(r"https?://[^\s)]+", error.stack or "")
        if not sources or any(same_site(source, self.start) for source in sources):
            self.problem("script error", error.message.strip()[:300])

    def on_console(self, message) -> None:
        source = message.location.get("url", "")
        if message.type == "error" and not message.text.startswith(NOT_FROM_THE_SITE):
            if source and same_site(source, self.start):
                self.problem("script error", message.text.strip()[:300])

    def on_response(self, response) -> None:
        request = response.request
        page_itself = request.is_navigation_request()
        if response.status >= 400 and same_site(response.url, self.start) and not page_itself:
            if request.resource_type != "image":  # broken images are checked on the page
                self.problem("failed request", f"{response.status} from {response.url}")

    def visit(self, page, url: str) -> None:
        self.say(f"page {len(self.report.pages) + 1}: {url}")
        self.report.pages.append(url)
        status = self.open(page, url)
        if status is None:
            self.report.add("page error", "The page did not open", list(self.steps), url)
            return
        if status >= 400:
            if url == self.start or status not in (401, 403, 429):
                self.report.add("page error", f"The page answers {status}", list(self.steps), url)
            return
        if not same_site(page.url, self.start):
            return  # it moved to another site
        for source in page.locator("img").evaluate_all(FIND_IMAGES):
            self.report.add("broken image", source, list(self.steps), url)
        self.collect_links(page, url)
        self.click_buttons(page, url)

    def open(self, page, url: str) -> int | None:
        self.current, self.sent = url, False
        self.steps = [f"Open {url}"]
        for attempt in (1, 2):  # one failure can be an accident
            try:
                response = page.goto(url, wait_until="load", timeout=20000)
                break
            except Error as error:
                if "ERR_INVALID_AUTH_CREDENTIALS" in error.message:
                    return 401
                if attempt == 2:
                    return None
                page.wait_for_timeout(500)
        self.wait(page)
        return response.status if response else 200

    def wait(self, page) -> None:
        try:
            page.wait_for_timeout(200)
            page.wait_for_load_state("networkidle", timeout=2000)
        except Error:
            pass  # some sites never stop loading

    def collect_links(self, page, url: str) -> None:
        ids = set(page.locator("[id], a[name]").evaluate_all("all => all.map(e => e.id || e.name)"))
        for link in page.locator("a[href]").evaluate_all(FIND_LINKS):
            raw, text = link["raw"], link["text"] or link["raw"]
            anchor = re.fullmatch(r"#([\w-]+)", raw)
            if anchor and anchor[1] not in ids | {"top"}:
                steps = [*self.steps, f'Click the link "{text}"']
                self.report.add("broken link", f"{raw} is not on the page", steps, url)
            address = urldefrag(urljoin(page.url, link["url"])).url
            if address.rstrip("/") == page.url.rstrip("/"):
                continue
            risky = RISKY.search(text) or RISKY.search(urlsplit(address).path)
            if address.startswith("http") and not risky:
                self.links.setdefault(address, (text, url))
                if urlsplit(address).netloc == urlsplit(self.start).netloc:
                    self.queue.append(address)

    def click_buttons(self, page, url: str) -> None:
        buttons = page.get_by_role("button")
        clicked = Counter()
        for number in range(min(buttons.count(), MAX_CLICKS)):
            try:
                button = buttons.nth(number)
                if not button.is_visible() or not button.is_enabled():
                    continue
                name = (button.inner_text() or button.get_attribute("aria-label") or "").strip()
                name = name.splitlines()[0][:60] if name else f"number {number + 1}"
                if RISKY.search(name) or clicked[name] == 2:  # 50 "Add" buttons do the same
                    continue
                clicked[name] += 1
                self.steps = [f"Open {url}", f'Click the button "{name}"']
                self.sent = False
                button.click(timeout=2000)
                self.report.clicks += 1
                self.wait(page)
            except Error:
                pass  # something covers it, or it is gone
            if urldefrag(page.url).url != urldefrag(url).url:
                if urlsplit(page.url).netloc == urlsplit(self.start).netloc:
                    self.queue.append(urldefrag(page.url).url)
                if self.open(page, url) is None:
                    return

    def check_the_links(self) -> None:
        opened = {urldefrag(url).url for url in self.report.pages}
        rest = [url for url in self.links if url not in opened]
        self.say(f"checking {len(rest)} links")
        self.report.links = len(self.links)
        failed = {problem.pages[0]: problem for problem in self.report.problems}
        for url, reason in check_links(rest).items():
            self.add_broken_link(url, reason)
        for url in opened & set(self.links):  # a page that did not open is a broken link
            problem = failed.get(url)
            if problem and problem.kind == "page error" and url != self.start:
                self.report.problems.remove(problem)
                self.add_broken_link(url, problem.text.replace("The page answers", "answers"))

    def add_broken_link(self, url: str, reason: str) -> None:
        text, page = self.links[url]
        steps = [f"Open {page}", f'Click the link "{text}"']
        self.report.add("broken link", f"{url}: {reason}", steps, page)
