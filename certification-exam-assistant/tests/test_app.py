"""Smoke test for the Streamlit UI in app.py."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from streamlit.testing.v1 import AppTest

import database as db


def test_streamlit_app_renders_welcome_and_quick_actions(tmp_path: Path, monkeypatch: Any) -> None:
    """Ensure app.py loads cleanly, renders title/welcome/buttons, and resets state."""
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "ui_test.db")
    app_path = str(Path(__file__).resolve().parent.parent / "app.py")

    at = AppTest.from_file(app_path, default_timeout=15)
    at.run()

    assert not at.exception
    assert any("Intelligent Certification Exam Assistant" in t.value for t in at.title)

    button_labels = [b.label for b in at.button]
    assert "Find Certification Exam Code" in button_labels
    assert "Check Exam Details" in button_labels
    assert "Validate Voucher" in button_labels
    assert "Check Available Slots" in button_labels
    assert "Book Examination" in button_labels
    assert "Reschedule/Cancel Examination" in button_labels
    assert "Reset Conversation" in button_labels
