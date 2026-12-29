from __future__ import annotations
import io, urllib.error
from email.message import Message

import pytest

from evidrant import sheet
from evidrant.intake import FileProblem

ID = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789abcd"


class Fake:
    def __init__(self, body=b"date,amount\n2026-01-01,5\n", kind="text/csv; charset=utf-8", error=None):
        self.body, self.kind, self.error, self.asked = body, kind, error, []

    def open(self, req, timeout):
        self.asked.append(req.full_url)
        if self.error:
            raise self.error
        r = io.BytesIO(self.body)
        r.headers = Message()
        r.headers["content-type"] = self.kind
        return r


def test_links_people_really_paste():
    base = f"https://docs.google.com/spreadsheets/d/{ID}"
    assert sheet.address(f"  {base}/edit?usp=sharing ") == f"{base}/export?format=csv"
    assert sheet.address(f"{base}/edit?gid=77#gid=77") == f"{base}/export?format=csv&gid=77"
    assert sheet.address(base) == f"{base}/export?format=csv"
    pub = "https://docs.google.com/spreadsheets/d/e/2PACX-" + "a" * 40
    assert sheet.address(pub + "/pubhtml") == pub + "/pub?output=csv&single=true"


@pytest.mark.parametrize("bad", ["", "http://docs.google.com/spreadsheets/d/" + ID, "https://docs.google.com.evil.com/spreadsheets/d/" + ID, "https://evil.com/?u=https://docs.google.com/spreadsheets/d/" + ID,
                                 "https://docs.google.com@169.254.169.254/spreadsheets/d/" + ID, "http://localhost:8000/", "file:///etc/passwd", f"https://docs.google.com/spreadsheets/d/{ID}@evil.com"])
def test_nothing_but_a_sheet_is_ever_contacted(bad):
    f = Fake()
    with pytest.raises(FileProblem, match="Google Sheets link"):
        sheet.fetch(bad, f)
    assert not f.asked


@pytest.mark.parametrize("url,ok", [("https://doc-0c-sheets.googleusercontent.com/export/x", True), ("https://docs.google.com/x", True), ("https://accounts.google.com/signin", False), ("http://docs.google.com/x", False),
                                    ("https://googleusercontent.com.evil.com/x", False), ("https://evilgoogleusercontent.com/", False), ("https://docs.google.com:8443/", False), ("https://10.0.0.1/", False)])
def test_redirects_stay_with_google(url, ok):
    assert sheet.allowed(url) is ok
    if not ok:
        with pytest.raises(FileProblem, match="Anyone with the link"):
            sheet._OnlyGoogle().redirect_request(None, None, 302, "", {}, url)


def test_problems_are_explained():
    link = f"https://docs.google.com/spreadsheets/d/{ID}/edit"
    assert sheet.fetch(link, Fake()).startswith(b"date,amount")
    for f, words in ((Fake(kind="text/html"), "Anyone with the link"), (Fake(error=urllib.error.HTTPError("u", 404, "", None, None)), "Anyone with the link"), (Fake(error=urllib.error.HTTPError("u", 503, "", None, None)), "busy"),
                     (Fake(error=TimeoutError()), "could not reach"), (Fake(body=b"x" * (sheet.MAX_BYTES + 1)), "larger than 4 MB"), (Fake(body=b" "), "empty")):
        with pytest.raises(FileProblem, match=words):
            sheet.fetch(link, f)


def test_the_page_gets_the_rows(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from tests.test_api import app
    monkeypatch.setattr(sheet, "fetch", lambda link: b"date,amount\n2026-01-01,5\n")
    with TestClient(app(tmp_path)) as c:
        r = c.post("/api/sheet", data={"link": "x"})
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and r.headers["cache-control"] == "no-store" and r.text.startswith("date,")
        assert c.post("/api/sheet", data={"link": "x" * 3000}).status_code == 422
