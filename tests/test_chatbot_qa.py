"""
Unit tests for chatbot_qa.

Network calls are fully mocked, so the suite runs offline and never
touches a real API. Run with:  pytest
"""

from unittest.mock import MagicMock

import pandas as pd
import pytest
import requests

import chatbot_qa


class TestCleanHtml:
    """Tests for clean_html()."""

    def test_strips_tags(self):
        assert chatbot_qa.clean_html("<b>Hello</b> <i>World</i>") == "Hello World"

    def test_plain_text_unchanged(self):
        assert chatbot_qa.clean_html("no tags here") == "no tags here"

    def test_nested_tags(self):
        assert chatbot_qa.clean_html("<div><p>Hi</p></div>") == "Hi"

    @pytest.mark.parametrize("value", ["", None])
    def test_empty_and_none(self, value):
        assert chatbot_qa.clean_html(value) == ""


class TestGetAuthToken:
    """Tests for get_auth_token()."""

    def test_returns_token_on_success(self, monkeypatch):
        mock_response = MagicMock()
        mock_response.json.return_value = {"access_token": "abc123"}
        monkeypatch.setattr(requests, "post", lambda *a, **k: mock_response)

        assert chatbot_qa.get_auth_token() == "abc123"

    def test_returns_none_on_exception(self, monkeypatch):
        def boom(*a, **k):
            raise requests.exceptions.ConnectionError("down")

        monkeypatch.setattr(requests, "post", boom)
        assert chatbot_qa.get_auth_token() is None


class TestAskChatbot:
    """Tests for ask_chatbot()."""

    def test_returns_context_and_response(self, monkeypatch):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"context": {"k": "v"}, "response": "<b>Hi</b>"}
        monkeypatch.setattr(requests, "post", lambda *a, **k: mock_response)

        ctx, resp = chatbot_qa.ask_chatbot("token", "question", "session-1")
        assert ctx == {"k": "v"}
        assert resp == "<b>Hi</b>"

    @pytest.mark.parametrize("status", [500, 502, 503, 504])
    def test_server_errors_5xx(self, monkeypatch, status):
        mock_response = MagicMock()
        mock_response.status_code = status
        monkeypatch.setattr(requests, "post", lambda *a, **k: mock_response)

        ctx, resp = chatbot_qa.ask_chatbot("token", "question", "session-1")
        assert ctx is None
        assert resp == "SERVER_ERROR"

    def test_client_error_4xx(self, monkeypatch):
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError()
        monkeypatch.setattr(requests, "post", lambda *a, **k: mock_response)

        ctx, resp = chatbot_qa.ask_chatbot("token", "question", "session-1")
        assert ctx is None
        assert resp == "HTTP_ERROR"

    def test_error_sentinels_are_not_real_answers(self):
        for sentinel in ("SERVER_ERROR", "TIMEOUT", "HTTP_ERROR", "REQUEST_ERROR"):
            assert sentinel in chatbot_qa.ERROR_RESPONSES

    def test_timeout(self, monkeypatch):
        def timeout(*a, **k):
            raise requests.exceptions.Timeout()

        monkeypatch.setattr(requests, "post", timeout)
        ctx, resp = chatbot_qa.ask_chatbot("token", "question", "session-1")
        assert ctx is None
        assert resp == "TIMEOUT"


class TestClassify:
    """Tests for classify()."""

    def test_match_is_case_insensitive_substring(self):
        assert chatbot_qa.classify("24", "The anger score was 24%.") == "yes"

    def test_mismatch(self):
        assert chatbot_qa.classify("24", "The score was 17%.") == "no"

    def test_no_data(self):
        assert chatbot_qa.classify("No Data", "anything at all") == "no data"


class TestIsDataRow:
    """Tests for is_data_row()."""

    @pytest.mark.parametrize("cell,expected", [
        ("1", True), (5, True), ("No", False), ("", False), ("nan", False),
    ])
    def test_only_numeric_first_cells_are_data(self, cell, expected):
        assert chatbot_qa.is_data_row(cell) is expected


class TestBuildConversationColumns:
    """Tests for build_conversation_columns()."""

    def test_inserts_columns_and_builds_map(self):
        df = pd.DataFrame(columns=[
            "No",
            "Question (Conv 1)", "Expected Answer (Conv 1)", "Answer (Conv 1)",
            "Question (Conv 2)", "Expected Answer (Conv 2)", "Answer (Conv 2)",
        ])

        df, conv_maps = chatbot_qa.build_conversation_columns(df)

        assert list(df.columns) == [
            "No",
            "Question (Conv 1)", "Expected Answer (Conv 1)",
            "Expected Context (Conv 1)", "Answer (Conv 1)", "Same? (Conv 1)",
            "Question (Conv 2)", "Expected Answer (Conv 2)",
            "Expected Context (Conv 2)", "Answer (Conv 2)", "Same? (Conv 2)",
        ]
        assert conv_maps[0] == {
            "q": 1, "exp": 2, "ctx": 3, "ans": 4, "same": 5, "label": "Conversation 1"
        }
        assert conv_maps[1] == {
            "q": 6, "exp": 7, "ctx": 8, "ans": 9, "same": 10, "label": "Conversation 2"
        }

    def test_idempotent_when_already_prepared(self):
        df = pd.DataFrame(columns=[
            "No",
            "Question (Conv 1)", "Expected Answer (Conv 1)",
            "Expected Context (Conv 1)", "Answer (Conv 1)", "Same? (Conv 1)",
        ])
        df, conv_maps = chatbot_qa.build_conversation_columns(df)
        assert len(df.columns) == 6
        assert len(conv_maps) == 1
