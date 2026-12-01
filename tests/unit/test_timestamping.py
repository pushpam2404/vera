"""Tests for RFC 3161 timestamping client/verifier and checkpoint anchoring (M4)."""
from __future__ import annotations

import base64
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.audit.checkpoint import InMemoryCheckpointStore
from app.core.audit.ledger import AuditLedger
from app.core.audit.signing import CertificateSigner
from app.core.audit.timestamping import TSAService


def test_verify_timestamp_token_rejects_fabricated_offline_local_tokens(tmp_path):
    ca = tmp_path / "ca.pem"
    ca.write_text("dummy")
    tsa = TSAService(ca_file=ca)
    digest = "a" * 64
    forged = {
        "status": "Offline/Local",
        "timestamp": "2026-12-01T00:00:00+00:00",
        "hash": digest,
        "signature": f"local_signature_for_{digest[:8]}",
        "rfc3161_der_b64": None,
    }
    assert tsa.verify_timestamp_token(forged, digest) is False


def test_get_timestamp_token_returns_unavailable_when_no_tsa_url():
    tsa = TSAService(tsa_url="")
    token = tsa.get_timestamp_token("b" * 64)
    assert token["status"] == "unavailable"
    assert token["rfc3161_der_b64"] is None
    assert tsa.verify_timestamp_token(token, "b" * 64) is False


def test_verify_timestamp_token_requires_ca_file():
    tsa = TSAService(tsa_url="http://example.invalid/tsr", ca_file="")
    token = {
        "status": "granted",
        "hash": "c" * 64,
        "rfc3161_der_b64": base64.b64encode(b"der-bytes").decode("ascii"),
    }
    assert tsa.verify_timestamp_token(token, "c" * 64) is False


def test_verify_timestamp_token_invokes_openssl_ts_verify(tmp_path, monkeypatch):
    ca = tmp_path / "tsa-ca.pem"
    ca.write_text("-----BEGIN CERTIFICATE-----\nMII=\n-----END CERTIFICATE-----\n")
    called = []

    def fake_run(cmd, capture_output=True, text=True, timeout=15):
        called.append(cmd)
        return SimpleNamespace(returncode=0, stdout="Verification: OK\n", stderr="")

    monkeypatch.setattr("app.core.audit.timestamping.shutil.which", lambda name: "/usr/bin/openssl")
    monkeypatch.setattr("app.core.audit.timestamping.subprocess.run", fake_run)

    tsa = TSAService(ca_file=ca)
    token = {
        "status": "granted",
        "hash": "d" * 64,
        "rfc3161_der_b64": base64.b64encode(b"fake-tsr").decode("ascii"),
    }
    assert tsa.verify_timestamp_token(token, "d" * 64) is True
    assert len(called) == 1
    assert called[0][:4] == ["openssl", "ts", "-verify", "-digest"]
    assert "-CAfile" in called[0]


def test_anchor_checkpoint_attaches_granted_token(tmp_path, monkeypatch):
    pytest.importorskip("cryptography")
    monkeypatch.setattr(
        "app.core.audit.signing.get_or_create_secret",
        lambda key_name, nbytes=32: b"\x04" * 32,
    )
    monkeypatch.setattr("app.core.audit.signing.used_keystore", lambda: True)

    store = InMemoryCheckpointStore()
    led = AuditLedger(
        tmp_path / "audit.sqlite3",
        hmac_key=b"test-only-fixed-key",
        signer=CertificateSigner(),
        checkpoints=store,
    )
    led.append_entry("file_erase", "/tmp/x.txt", {"ok": True})

    class _FakeTSA:
        def get_timestamp_token(self, data_hash: str) -> dict:
            return {
                "status": "granted",
                "tsa_url": "https://tsa.example/tsr",
                "timestamp": "2026-12-01T00:00:00+00:00",
                "hash": data_hash,
                "rfc3161_der_b64": base64.b64encode(b"tsr-der").decode("ascii"),
            }

    tok = led.anchor_checkpoint(tsa=_FakeTSA())
    assert tok["status"] == "granted"
    cp = led.current_checkpoint()
    assert cp is not None and cp.anchor == tok
    assert led.verify_chain().ok
    led.close()
