"""Live end-to-end RFC 3161 timestamping proof against the default TSA.

Creates a temporary hermetic ledger (explicit random HMAC key, in-memory
checkpoint store, and an ephemeral Ed25519 test signer — never touches the OS
keystore), appends one synthetic entry, anchors the signed checkpoint against
the default TSA (only the SHA-256 checkpoint digest leaves the machine),
generates a JSON certificate, and verifies it offline via
``scripts/tools/verify_certificate.py --ca-file <bundled PEM>``.

Usage:
    .venv/bin/python -m scripts.experiments.tsa_live_check
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.config import settings
from app.core.audit.certificate import CertificateGenerator
from app.core.audit.checkpoint import InMemoryCheckpointStore
from app.core.audit.ledger import AuditLedger
from app.core.audit.signing import CertificateSigner


def _make_ephemeral_signer() -> CertificateSigner:
    """Create an in-memory Ed25519 signer without touching the OS keystore."""
    signer = CertificateSigner.__new__(CertificateSigner)
    signer._private_key = Ed25519PrivateKey.generate()
    signer._available = True
    signer._used_keystore = False
    return signer


def main() -> int:
    ca_file = Path(settings.TSA_CA_FILE)
    print(f"TSA_URL: {settings.TSA_URL}")
    print(f"TSA_CA_FILE: {ca_file} (exists={ca_file.is_file()})")

    with tempfile.TemporaryDirectory(prefix="vera_tsa_live_") as tmp:
        tmp_dir = Path(tmp)
        db_path = tmp_dir / "audit_live_check.sqlite3"
        cert_path = tmp_dir / "live_check_certificate.json"
        signer = _make_ephemeral_signer()

        ledger = AuditLedger(
            db_path,
            hmac_key=os.urandom(32),
            signer=signer,
            checkpoints=InMemoryCheckpointStore(),
        )
        try:
            ledger.append_entry(
                "drive_erase",
                "synthetic-live-check-target",
                {"standard": "nist_800_88_clear", "result": "PASS", "simulation_mode": True},
            )
            anchor = ledger.anchor_checkpoint()
            print(f"Anchor status: {anchor.get('status')}")
            if anchor.get("status") != "granted":
                print(f"Anchor failed: {anchor.get('reason')}")
                return 1
            print(f"Anchored digest (SHA-256): {anchor.get('hash')}")

            cert = CertificateGenerator(
                ledger,
                "Live Check Operator",
                "VERA Live Check",
                signer=signer,
            ).generate_json_certificate(
                "synthetic-live-check-target",
                "Clear - live TSA check",
                cert_path,
            )
            ext_anchor = cert["certificate"]["ledger_checkpoint"]["external_anchor"]
            print(f"Certificate external_anchor status: {ext_anchor.get('status')}")
        finally:
            ledger.close()

        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.tools.verify_certificate",
                str(cert_path),
                "--ca-file",
                str(ca_file),
            ],
            capture_output=True,
            text=True,
        )
        if proc.stdout:
            print(proc.stdout.rstrip())
        if proc.stderr:
            print(proc.stderr.rstrip(), file=sys.stderr)
        return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
