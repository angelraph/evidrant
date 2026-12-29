"""Reads the latest rows from a shared Google Sheet. It can only ever contact Google Sheets.

The person's text is never used as an address: only the sheet's id and tab number are taken from it.
"""
from __future__ import annotations

import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from .intake import FileProblem

MAX_BYTES = 4 * 1024 * 1024
SHARED = re.compile(r"^https://docs\.google\.com/spreadsheets/d/(?:e/(2PACX-[\w-]{20,200})|([\w-]{20,100}))(?:[/?#]|$)")
TAB = re.compile(r"[?&#]gid=(\d{1,12})(?:\D|$)")
PRIVATE = "Google did not let us read this sheet. In Google Sheets choose Share, then 'Anyone with the link' as Viewer, and try again."


def address(link: str) -> str:
    link = link.strip()
    m, tab = SHARED.match(link), TAB.search(link)
    if not m:
        raise FileProblem("Please paste a Google Sheets link. It starts with https://docs.google.com/spreadsheets/")
    gid = f"&gid={tab[1]}" if tab else ""
    if m[1]:
        return f"https://docs.google.com/spreadsheets/d/e/{m[1]}/pub?output=csv&single=true{gid}"
    return f"https://docs.google.com/spreadsheets/d/{m[2]}/export?format=csv{gid}"


def allowed(url: str) -> bool:
    u = urlsplit(url)
    host = u.hostname or ""
    return u.scheme == "https" and u.port in (None, 443) and not u.username and (host == "docs.google.com" or host.endswith(".googleusercontent.com"))


class _OnlyGoogle(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):       # A private sheet sends visitors to a sign-in page.
            raise FileProblem(PRIVATE)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(link: str, opener=None) -> bytes:
    opener = opener or urllib.request.build_opener(_OnlyGoogle)
    try:
        with opener.open(urllib.request.Request(address(link), headers={"User-Agent": "Mozilla/5.0 (compatible; spreadsheet reader)"}), timeout=20) as r:
            if "text/csv" not in (r.headers.get("content-type") or ""):
                raise FileProblem(PRIVATE)
            body = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise FileProblem(PRIVATE if e.code in (400, 401, 403, 404, 410) else "Google Sheets is busy right now. Please try again in a minute.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise FileProblem("We could not reach Google Sheets. Please try again.") from None
    if len(body) > MAX_BYTES:
        raise FileProblem("This sheet is larger than 4 MB. Try daily totals per category, or upload it as a file.")
    if not body.strip():
        raise FileProblem("This sheet is empty.")
    return body
