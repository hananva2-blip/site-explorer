# Site explorer

Give it a website. It opens the pages in a real browser, clicks the buttons, and reports what is broken with the steps to see it. No AI, and no test code to write.

```
$ python main.py https://shop.example.com --pages 10

script error: Cannot read properties of null (reading 'sort')
  1. Open https://shop.example.com/products
  2. Click the button "Sort by price"

broken link: https://shop.example.com/summer-sale: answers 404
  1. Open https://shop.example.com/
  2. Click the link "Summer sale"
```

## What it finds

Broken links and images, pages that answer with an error, JavaScript errors on loading or after a click, and requests to the site's own API that fail.

## It does not change data

Every request that is not a plain read (POST, PUT, DELETE) is blocked in the browser, so "Add to cart" never reaches the server. Buttons and links such as "Log out", "Delete" and "Buy" are not clicked at all. Errors that come from a blocked request are not reported.

A site can still change something on a plain read, which is bad practice. Use it on sites that you are allowed to test.

## Run it

```bash
pip install -r requirements.txt
playwright install chromium          # or set BROWSER_CHANNEL=chrome to use your Chrome

python main.py https://example.com --pages 10
python main.py                       # a demo shop with known problems
```

The exit code is 1 when there are problems, so it can run every night in CI.

## Is it right?

The demo shop has 8 known problems, a few traps that look like problems, and a list of what must never be sent to the server. `python evaluate.py` compares, and it runs on every push. Current result: 8 of 8 found, 0 false alarms, 0 changes sent.

## Limits

- It does not log in or fill in forms, so it sees only what a visitor sees.
- It clicks up to 15 buttons on a page, one at a time. A problem that needs two clicks in a row can be missed.
- A link to another site that needs a login can answer 404 and look broken. Check those by hand.
- A link such as `#tab` that only JavaScript handles is reported as a missing anchor.
