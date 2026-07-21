from unittest.mock import patch

from app.services.scraper import fetch_page_content


class _FakeResponse:
    def __init__(self, text: str):
        self.text = text


def test_fetch_page_content_extracts_paragraph_text():
    html = "<html><body><p>Hello world.</p><p>Second paragraph.</p></body></html>"
    with patch("app.services.scraper.requests.get", return_value=_FakeResponse(html)):
        content = fetch_page_content("https://example.com")

    assert "Hello world." in content
    assert "Second paragraph." in content


def test_fetch_page_content_truncates_to_4000_chars():
    html = "<p>" + ("a" * 5000) + "</p>"
    with patch("app.services.scraper.requests.get", return_value=_FakeResponse(html)):
        content = fetch_page_content("https://example.com")

    assert len(content) == 4000


def test_fetch_page_content_returns_empty_string_on_error():
    with patch("app.services.scraper.requests.get", side_effect=Exception("network error")):
        content = fetch_page_content("https://example.com")

    assert content == ""
