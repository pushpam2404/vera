"""Tests for RFC 3161 timestamping client/verifier and checkpoint anchoring (M4)."""
from __future__ import annotations

import base64
import hashlib
import importlib
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.config import settings
from app.core.audit.checkpoint import InMemoryCheckpointStore
from app.core.audit.ledger import AuditLedger
from app.core.audit.signing import CertificateSigner
from app.core.audit.timestamping import TSAService


class _FakeHTTPResponse:
    def __init__(self, body: bytes, status: int = 200, content_type: str = "application/timestamp-reply"):
        self._body = body
        self.status = status
        self.headers = {"Content-Type": content_type} if content_type is not None else {}

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _create_throwaway_tsa(tmp_path: Path) -> tuple[Path, Path]:
    """Create a throwaway CA + TSA signer cert and OpenSSL TSA config."""
    if not shutil.which("openssl"):
        pytest.skip("openssl executable required")

    ca_key = tmp_path / "ca.key"
    ca_crt = tmp_path / "ca.crt"
    tsa_key = tmp_path / "tsa.key"
    tsa_csr = tmp_path / "tsa.csr"
    tsa_crt = tmp_path / "tsa.crt"
    ts_cnf = tmp_path / "ts.cnf"
    serial_file = tmp_path / "tsaserial"
    serial_file.write_text("01\n", encoding="utf-8")

    ts_cnf.write_text(
        f"""
[ req ]
distinguished_name = dn
prompt = no
[ dn ]
CN = Throwaway Test TSA
[ tsa_ext ]
keyUsage = critical, digitalSignature
extendedKeyUsage = critical, timeStamping
[ tsa ]
default_tsa = tsa_config1
[ tsa_config1 ]
serial = {serial_file}
crypto_device = builtin
signer_cert = {tsa_crt}
certs = {ca_crt}
signer_key = {tsa_key}
signer_digest = sha256
default_policy = 1.2.3.4
digests = sha256
accuracy = secs:1
clock_precision_digits = 0
ordering = yes
tsa_name = yes
ess_cert_id_chain = no
""",
        encoding="utf-8",
    )

    subprocess.run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(ca_key), "-out", str(ca_crt),
            "-days", "1", "-subj", "/CN=Throwaway Test Root CA",
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes",
            "-keyout", str(tsa_key), "-out", str(tsa_csr),
            "-subj", "/CN=Throwaway Test TSA",
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "openssl", "x509", "-req", "-in", str(tsa_csr),
            "-CA", str(ca_crt), "-CAkey", str(ca_key), "-CAcreateserial",
            "-out", str(tsa_crt), "-days", "1",
            "-extfile", str(ts_cnf), "-extensions", "tsa_ext",
        ],
        check=True,
        capture_output=True,
    )
    return ts_cnf, ca_crt


def _make_local_tsr(
    tmp_path: Path,
    ts_cnf: Path,
    digest_hex: str,
    *,
    name: str = "reply",
    use_sha1_rejection: bool = False,
) -> bytes:
    """Generate a real RFC 3161 TimeStampResp (.tsr) with ``openssl ts -reply``."""
    tsq = tmp_path / f"{name}.tsq"
    tsr = tmp_path / f"{name}.tsr"
    query_cmd = (
        ["openssl", "ts", "-query", "-sha1", "-digest", "a" * 40, "-out", str(tsq)]
        if use_sha1_rejection
        else ["openssl", "ts", "-query", "-sha256", "-digest", digest_hex, "-cert", "-out", str(tsq)]
    )
    proc = subprocess.run(query_cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        pytest.skip(f"openssl ts -query not supported here: {proc.stderr.strip()}")

    subprocess.run(
        ["openssl", "ts", "-reply", "-config", str(ts_cnf), "-queryfile", str(tsq), "-out", str(tsr)],
        capture_output=True,
    )
    if not tsr.is_file():
        pytest.skip("openssl ts -reply did not produce a response")
    return tsr.read_bytes()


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


def test_get_timestamp_token_granted_reply_verifies_locally(tmp_path, monkeypatch):
    ts_cnf, ca_crt = _create_throwaway_tsa(tmp_path)
    digest = hashlib.sha256(b"checkpoint-payload-granted").hexdigest()
    tsr_bytes = _make_local_tsr(tmp_path, ts_cnf, digest, name="granted")

    monkeypatch.setattr(
        "app.core.audit.timestamping.urllib.request.urlopen",
        lambda req, timeout=5: _FakeHTTPResponse(tsr_bytes),
    )

    tsa = TSAService(tsa_url="http://tsa.local.test/tsr", ca_file=ca_crt)
    token = tsa.get_timestamp_token(digest)
    assert token["status"] == "granted"
    assert token["hash"] == digest
    assert token["rfc3161_der_b64"] is not None
    assert tsa.verify_timestamp_token(token, digest) is True


def test_get_timestamp_token_rejection_reply_returns_unavailable(tmp_path, monkeypatch):
    ts_cnf, ca_crt = _create_throwaway_tsa(tmp_path)
    digest = hashlib.sha256(b"checkpoint-payload-rejected").hexdigest()
    rejection_tsr = _make_local_tsr(
        tmp_path, ts_cnf, digest, name="rejected", use_sha1_rejection=True
    )

    monkeypatch.setattr(
        "app.core.audit.timestamping.urllib.request.urlopen",
        lambda req, timeout=5: _FakeHTTPResponse(rejection_tsr),
    )

    tsa = TSAService(tsa_url="http://tsa.local.test/tsr", ca_file=ca_crt)
    token = tsa.get_timestamp_token(digest)
    assert token["status"] == "unavailable"
    assert token["rfc3161_der_b64"] is None
    assert "reject" in token["reason"].lower()
    assert tsa.verify_timestamp_token(token, digest) is False


def test_get_timestamp_token_imprint_mismatch_returns_unavailable(tmp_path, monkeypatch):
    ts_cnf, ca_crt = _create_throwaway_tsa(tmp_path)
    digest_requested = hashlib.sha256(b"digest-one").hexdigest()
    digest_other = hashlib.sha256(b"digest-two").hexdigest()
    wrong_tsr = _make_local_tsr(tmp_path, ts_cnf, digest_other, name="mismatch")

    monkeypatch.setattr(
        "app.core.audit.timestamping.urllib.request.urlopen",
        lambda req, timeout=5: _FakeHTTPResponse(wrong_tsr),
    )

    tsa = TSAService(tsa_url="http://tsa.local.test/tsr", ca_file=ca_crt)
    token = tsa.get_timestamp_token(digest_requested)
    assert token["status"] == "unavailable"
    assert token["rfc3161_der_b64"] is None
    assert "imprint" in token["reason"].lower()


@pytest.mark.parametrize(
    "status,content_type,expected_fragment",
    [
        (503, "application/timestamp-reply", "503"),
        (200, "text/html; charset=utf-8", "content-type"),
    ],
)
def test_get_timestamp_token_rejects_bad_http_status_or_content_type(
    tmp_path, monkeypatch, status, content_type, expected_fragment
):
    digest = hashlib.sha256(b"http-error-case").hexdigest()
    monkeypatch.setattr(
        "app.core.audit.timestamping.urllib.request.urlopen",
        lambda req, timeout=5: _FakeHTTPResponse(b"error", status=status, content_type=content_type),
    )

    tsa = TSAService(tsa_url="http://tsa.local.test/tsr")
    token = tsa.get_timestamp_token(digest)
    assert token["status"] == "unavailable"
    assert token["rfc3161_der_b64"] is None
    assert expected_fragment in token["reason"].lower()


def test_settings_default_to_digicert_tsa_and_bundled_ca(monkeypatch):
    monkeypatch.delenv("APP_TSA_URL", raising=False)
    monkeypatch.delenv("APP_TSA_CA_FILE", raising=False)
    reloaded = importlib.reload(settings)
    try:
        assert reloaded.TSA_URL == "http://timestamp.digicert.com"
        ca_path = Path(reloaded.TSA_CA_FILE)
        assert ca_path.is_file()
        assert "BEGIN CERTIFICATE" in ca_path.read_text(encoding="utf-8")

        monkeypatch.setenv("APP_TSA_URL", "")
        disabled = importlib.reload(settings)
        assert disabled.TSA_URL == ""
    finally:
        monkeypatch.delenv("APP_TSA_URL", raising=False)
        monkeypatch.delenv("APP_TSA_CA_FILE", raising=False)
        importlib.reload(settings)
