"""Shared pytest fixtures keeping the entire test suite hermetic."""
from __future__ import annotations

import pytest

from app.config import settings
from app.core.audit import timestamping


@pytest.fixture(autouse=True)
def _hermetic_tsa_settings(monkeypatch):
    """Disable external TSA network requests across all tests by default.

    Tests that exercise TSAService HTTP handling pass an explicit ``tsa_url``
    and monkeypatch ``timestamping.urllib.request.urlopen``.
    """
    monkeypatch.setattr(settings, "TSA_URL", "")

    def _block_tsa_network(*args, **kwargs):
        raise AssertionError("pytest must not make real network requests to a TSA")

    monkeypatch.setattr(timestamping.urllib.request, "urlopen", _block_tsa_network)
