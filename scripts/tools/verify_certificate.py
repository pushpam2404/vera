"""Standalone offline verifier for exported BSA-63-style JSON certificates.

Verifies `integrity_digest`, `signature_ed25519`, and (when present)
`ledger_checkpoint` using only the embedded Ed25519 public keys and
`cryptography`. Optional `--ca-file` also verifies an attached RFC 3161 anchor.

Usage:
    .venv/bin/python -m scripts.tools.verify_certificate path/to/certificate.json
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def _ed25519_verify(public_key_b64: str, data: bytes, signature_hex: str) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    try:
        pub = Ed25519PublicKey.from_public_bytes(base64.b64decode(public_key_b64))
        pub.verify(bytes.fromhex(signature_hex), data)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def verify_certificate_file(cert_path: Path, ca_file: Path | None = None) -> tuple[bool, list[str]]:
    messages: list[str] = []
    try:
        raw = json.loads(Path(cert_path).read_text(encoding="utf-8"))
        cert_data = raw["certificate"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        return False, [f"FAIL: could not read certificate JSON: {exc}"]

    expected_digest = hashlib.sha384(json.dumps(cert_data, sort_keys=True).encode("utf-8")).hexdigest()
    if raw.get("integrity_digest") != expected_digest:
        return False, ["FAIL: integrity_digest does not match certificate body (file was modified)"]
    messages.append("OK: integrity_digest (SHA-384) matches certificate body")

    sig = raw.get("signature_ed25519")
    pub = raw.get("public_key_ed25519")
    if not sig or not pub:
        return False, messages + ["FAIL: certificate is unsigned (missing Ed25519 signature/public key)"]
    if not _ed25519_verify(pub, expected_digest.encode("ascii"), sig):
        return False, messages + ["FAIL: signature_ed25519 is invalid for integrity_digest"]
    messages.append("OK: signature_ed25519 verified against embedded public_key_ed25519")

    cp = cert_data.get("ledger_checkpoint")
    if cp is None:
        messages.append("WARN: no ledger_checkpoint embedded (completeness unverified)")
    else:
        cp_bytes = json.dumps(
            {
                "entry_count": cp["entry_count"],
                "head_hash": cp["head_hash"],
                "issued_at": cp["issued_at"],
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        if not cp.get("signature_ed25519") or not cp.get("public_key_ed25519"):
            return False, messages + ["FAIL: ledger_checkpoint is missing signature or public key"]
        if not _ed25519_verify(cp["public_key_ed25519"], cp_bytes, cp["signature_ed25519"]):
            return False, messages + ["FAIL: ledger_checkpoint Ed25519 signature is invalid"]
        messages.append(
            f"OK: ledger_checkpoint verified (entry_count={cp['entry_count']}, head_hash={cp['head_hash'][:12]}...)"
        )

        anchor = cp.get("external_anchor") or {}
        if anchor.get("status") == "granted" and anchor.get("rfc3161_der_b64"):
            cp_digest = hashlib.sha256(cp_bytes).hexdigest()
            if anchor.get("hash") != cp_digest:
                return False, messages + ["FAIL: external_anchor hash does not match ledger_checkpoint"]
            if ca_file is not None:
                if not shutil.which("openssl"):
                    return False, messages + ["FAIL: openssl not available to verify RFC 3161 anchor"]
                with tempfile.TemporaryDirectory() as tempdir:
                    tsr = os.path.join(tempdir, "anchor.tsr")
                    Path(tsr).write_bytes(base64.b64decode(anchor["rfc3161_der_b64"]))
                    proc = subprocess.run(
                        ["openssl", "ts", "-verify", "-digest", cp_digest, "-in", tsr, "-CAfile", str(ca_file)],
                        capture_output=True,
                        text=True,
                    )
                    if proc.returncode != 0:
                        return False, messages + [f"FAIL: RFC 3161 anchor verification failed: {proc.stderr.strip()}"]
                messages.append("OK: RFC 3161 external anchor verified against CA certificate")
            else:
                messages.append("INFO: RFC 3161 anchor present (pass --ca-file to verify cryptographically)")

    return True, messages


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify an exported JSON certificate offline.")
    parser.add_argument("certificate", type=Path, help="Path to certificate JSON file")
    parser.add_argument("--ca-file", type=Path, default=None, help="Optional TSA CA PEM to verify RFC 3161 anchor")
    args = parser.parse_args(argv)

    ok, messages = verify_certificate_file(args.certificate, ca_file=args.ca_file)
    for line in messages:
        print(line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
