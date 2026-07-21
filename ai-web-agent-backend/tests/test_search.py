from unittest.mock import MagicMock, patch

from app.services.search import search_web


def test_search_web_maps_ddgs_results_to_expected_shape():
    fake_results = [
        {"title": "Title A", "href": "https://a.com", "body": "Snippet A"},
        {"title": "Title B", "href": "https://b.com", "body": "Snippet B"},
    ]

    fake_ddgs = MagicMock()
    fake_ddgs.__enter__.return_value.text.return_value = fake_results
    fake_ddgs.__exit__.return_value = False

    with patch("app.services.search.DDGS", return_value=fake_ddgs):
        results = search_web("some query")

    assert results == [
        {"title": "Title A", "url": "https://a.com", "snippet": "Snippet A"},
        {"title": "Title B", "url": "https://b.com", "snippet": "Snippet B"},
    ]


def test_search_web_passes_max_results_through():
    fake_ddgs = MagicMock()
    fake_ddgs.__enter__.return_value.text.return_value = []
    fake_ddgs.__exit__.return_value = False

    with patch("app.services.search.DDGS", return_value=fake_ddgs):
        search_web("some query", max_results=2)

    fake_ddgs.__enter__.return_value.text.assert_called_once_with("some query", max_results=2)
