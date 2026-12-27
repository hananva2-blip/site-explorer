"""Checks many addresses at the same time, without a browser."""

from concurrent.futures import ThreadPoolExecutor

import requests

MAX_LINKS = 200
BROKEN = {404, 410, 500, 502, 504}  # others, such as 403, often mean "no robots" and not "broken"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; site-explorer)"}


def check_links(urls: list[str]) -> dict[str, str]:
    """Returns only the broken ones: {address: what is wrong}"""
    with ThreadPoolExecutor(8) as pool:
        answers = pool.map(check_link, urls[:MAX_LINKS])
    return {url: answer for url, answer in zip(urls, answers, strict=False) if answer}


def check_link(url: str) -> str:
    try:
        response = requests.get(url, headers=HEADERS, timeout=10, stream=True)
        response.close()
    except requests.exceptions.SSLError:
        return "the certificate is not valid"
    except requests.ConnectionError:
        return "the server does not answer"
    except requests.RequestException:
        return ""  # too slow, or something else that is not clear
    return f"answers {response.status_code}" if response.status_code in BROKEN else ""
