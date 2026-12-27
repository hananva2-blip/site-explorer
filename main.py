"""python main.py https://example.com [--pages 10]    Without an address it explores a demo site."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from demo.server import serve
from explorer import Explorer, Report


def show(report: Report) -> None:
    for problem in report.problems:
        print(f"\n{problem.kind}: {problem.text}")
        for number, step in enumerate(problem.steps, start=1):
            print(f"  {number}. {step}")
        if len(problem.pages) > 1:
            print(f"  Also on {len(problem.pages) - 1} more pages")
    print(f"\n{len(report.pages)} pages, {report.clicks} clicks, {report.links} links")
    print(f"{len(report.problems)} problems")


def main() -> int:
    """Returns 0 when the site is fine, 1 when there are problems, 2 when it did not open."""
    command = argparse.ArgumentParser(description="Explore a site and find what is broken")
    command.add_argument("url", nargs="?", help="leave it out to see a demo")
    command.add_argument("--pages", type=int, default=10, help="the most pages to open")
    command.add_argument("--json", type=Path, help="also save the report for another program")
    options = command.parse_args()
    if options.url and not options.url.startswith(("http://", "https://")):
        command.error("the address must start with http:// or https://")

    def progress(text):
        print(text, file=sys.stderr)

    if options.url:
        report = Explorer(options.url, options.pages, progress).run()
    else:
        with serve() as address:
            report = Explorer(address, options.pages, progress).run()
    show(report)
    if options.json:
        options.json.write_text(json.dumps(asdict(report)), encoding="utf-8")
    first = report.problems[0] if report.problems else None
    if len(report.pages) == 1 and first and first.text == "The page did not open":
        return 2
    return 1 if report.problems else 0


if __name__ == "__main__":
    sys.exit(main())
