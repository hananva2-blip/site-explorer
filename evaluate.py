"""Compares the problems that were found on the demo site with the ones that are really there."""

import json
import sys

from demo import server
from explorer import Explorer


def main() -> int:
    with server.serve() as address:
        report = Explorer(address, report=lambda text: None).run()
    found = {(p.kind, p.text.replace(address, "/")) for p in report.problems}
    file = server.SITE.parent / "expected.json"
    expected = {
        (kind, text) for kind, texts in json.loads(file.read_text()).items() for text in texts
    }
    for kind, text in sorted(expected | found):
        state = "found" if (kind, text) in expected & found else "MISSED"
        state = state if (kind, text) in expected else "FALSE ALARM"
        print(f"{state}  {kind}: {text}")
    print(
        f"{len(expected & found)} of {len(expected)} problems, {len(found - expected)} false alarms"
    )
    print(f"Changes that reached the server: {server.changes or 'none'}")
    return int(found != expected or bool(server.changes))


if __name__ == "__main__":
    sys.exit(main())
