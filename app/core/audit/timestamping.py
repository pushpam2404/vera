"""RFC 3161 Time-Stamping Authority (TSA) client and verifier."""
from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.utils.logging_setup import get_logger

logger = get_logger(__name__)

_GRANTED_PKI_STATUSES = frozenset({"granted", "granted with modifications", "grantedwithmods"})


def _parse_ts_reply_text(text: str) -> tuple[str | None, str | None, str | None, str | None, str | None]:
    """Parse ``openssl ts -reply -text`` output.

    Returns ``(pki_status, status_desc, failure_info, hash_alg, message_digest_hex)``.
    """
    pki_status: str | None = None
    status_desc: str | None = None
    failure_info: str | None = None
    hash_alg: str | None = None
    digest_chunks: list[str] = []
    in_message_data = False

    for line in text.splitlines():
        if in_message_data:
            match = re.match(r"^\s+[0-9a-fA-F]+\s+-\s+([0-9a-fA-F]{2}(?:[ -][0-9a-fA-F]{2})*)", line)
            if match:
                digest_chunks.append(re.sub(r"[^0-9a-fA-F]", "", match.group(1)))
                continue
            in_message_data = False

        stripped = line.strip()
        if stripped.startswith("Status:") and pki_status is None:
            pki_status = stripped.split(":", 1)[1].strip().rstrip(".")
        elif stripped.startswith("Status description:") and status_desc is None:
            status_desc = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Failure info:") and failure_info is None:
            failure_info = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Hash Algorithm:") and hash_alg is None:
            hash_alg = stripped.split(":", 1)[1].strip()
        elif stripped == "Message data:":
            in_message_data = True

    message_digest = "".join(digest_chunks).lower() if digest_chunks else None
    return pki_status, status_desc, failure_info, hash_alg, message_digest


def _validate_ts_reply(reply_path: str, expected_digest_hex: str) -> str | None:
    """Validate an RFC 3161 TimeStampResp via ``openssl ts -reply -text``.

    Returns ``None`` if valid (PKIStatus granted/grantedWithMods and message
    imprint matches ``expected_digest_hex``), or a human-readable rejection reason.
    """
    proc = subprocess.run(
        ["openssl", "ts", "-reply", "-in", reply_path, "-text"],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        return f"invalid TSA reply: {detail or f'exit {proc.returncode}'}"

    pki_status, status_desc, failure_info, hash_alg, message_digest = _parse_ts_reply_text(proc.stdout)
    if not pki_status or pki_status.lower() not in _GRANTED_PKI_STATUSES:
        parts = [f"status={pki_status or 'unknown'}"]
        if failure_info and failure_info.lower() != "unspecified":
            parts.append(f"failure={failure_info}")
        if status_desc and status_desc.lower() != "unspecified":
            parts.append(f"description={status_desc}")
        return f"TSA rejected request ({'; '.join(parts)})"

    if hash_alg:
        alg_norm = hash_alg.lower().replace("-", "").replace(" ", "")
        if alg_norm not in {"sha256", "2.16.840.1.101.3.4.2.1"}:
            return f"unexpected TSA hash algorithm: {hash_alg}"

    if not message_digest:
        return "TSA reply missing message imprint"
    if message_digest != expected_digest_hex.strip().lower():
        return "TSA reply message imprint does not match requested hash"

    return None


class TSAService:
    """RFC 3161 Time-Stamping Authority (TSA) client.

    Explicitly reports ``status="unavailable"`` when no TSA URL is configured,
    ``openssl ts`` is missing, or the TSA cannot be reached — never fabricates
    a local substitute token, and never verifies a token without a CA cert.
    """

    def __init__(
        self,
        tsa_url: str | None = None,
        ca_file: str | Path | None = None,
    ):
        self.tsa_url = (tsa_url if tsa_url is not None else settings.TSA_URL).strip()
        resolved_ca = ca_file if ca_file is not None else settings.TSA_CA_FILE
        self.ca_file = str(resolved_ca).strip() if resolved_ca else ""

    def get_timestamp_token(self, data_hash: str) -> dict:
        """Obtain an RFC 3161 timestamp token for a SHA-256 hex digest."""
        local_time = datetime.now(timezone.utc).isoformat()

        def _unavailable(reason: str) -> dict:
            return {
                "status": "unavailable",
                "timestamp": local_time,
                "hash": data_hash,
                "rfc3161_der_b64": None,
                "reason": reason,
            }

        if not self.tsa_url:
            return _unavailable("no TSA URL configured")

        if not shutil.which("openssl"):
            logger.warning("openssl not found; external timestamping unavailable")
            return _unavailable("openssl executable not found")

        try:
            with tempfile.TemporaryDirectory() as tempdir:
                query_file = os.path.join(tempdir, "query.tsq")
                cmd_query = [
                    "openssl",
                    "ts",
                    "-query",
                    "-sha256",
                    "-digest",
                    data_hash,
                    "-cert",
                    "-out",
                    query_file,
                ]
                subprocess.run(cmd_query, check=True, capture_output=True)

                with open(query_file, "rb") as f:
                    req_data = f.read()

                req = urllib.request.Request(
                    self.tsa_url,
                    data=req_data,
                    headers={"Content-Type": "application/timestamp-query"},
                )
                with urllib.request.urlopen(req, timeout=5) as response:
                    http_status = getattr(response, "status", None)
                    if http_status is None and hasattr(response, "getcode"):
                        http_status = response.getcode()
                    if http_status is not None and http_status != 200:
                        return _unavailable(f"unexpected HTTP status {http_status}")

                    headers = getattr(response, "headers", None)
                    raw_ct = headers.get("Content-Type", "") if headers is not None else ""
                    content_type = raw_ct.split(";")[0].strip().lower()
                    if content_type != "application/timestamp-reply":
                        return _unavailable(
                            f"unexpected Content-Type: {raw_ct or 'missing'}"
                        )

                    res_data = response.read()

                if not res_data:
                    return _unavailable("empty TSA reply")

                reply_file = os.path.join(tempdir, "reply.tsr")
                with open(reply_file, "wb") as f:
                    f.write(res_data)

                rejection_reason = _validate_ts_reply(reply_file, data_hash)
                if rejection_reason is not None:
                    logger.warning("TSA reply rejected: %s", rejection_reason)
                    return _unavailable(rejection_reason)

                token_b64 = base64.b64encode(res_data).decode("ascii")
                return {
                    "status": "granted",
                    "tsa_url": self.tsa_url,
                    "timestamp": local_time,
                    "hash": data_hash,
                    "rfc3161_der_b64": token_b64,
                }
        except Exception as exc:  # noqa: BLE001
            logger.warning("TSA request failed: %s", exc)
            return _unavailable(str(exc))

    def verify_timestamp_token(
        self,
        token: dict,
        data_hash: str,
        ca_file: str | Path | None = None,
    ) -> bool:
        """Cryptographically verify an RFC 3161 DER response against a TSA CA cert."""
        if not token or token.get("hash") != data_hash:
            return False

        # Never accept fabricated or unavailable tokens (including legacy "Offline/Local").
        if token.get("status") != "granted":
            return False

        token_b64 = token.get("rfc3161_der_b64")
        if not token_b64 or not shutil.which("openssl"):
            return False

        resolved_ca = ca_file if ca_file is not None else self.ca_file
        if not resolved_ca:
            logger.warning("TSA verification skipped: no CA certificate file configured")
            return False
        ca_path = Path(resolved_ca)
        if not ca_path.is_file():
            logger.warning("TSA verification failed: CA file does not exist: %s", ca_path)
            return False

        try:
            res_data = base64.b64decode(token_b64)
            with tempfile.TemporaryDirectory() as tempdir:
                res_file = os.path.join(tempdir, "response.tsr")
                with open(res_file, "wb") as f:
                    f.write(res_data)

                cmd_verify = [
                    "openssl",
                    "ts",
                    "-verify",
                    "-digest",
                    data_hash,
                    "-in",
                    res_file,
                    "-CAfile",
                    str(ca_path),
                ]
                proc = subprocess.run(cmd_verify, capture_output=True, text=True, timeout=15)
                if proc.returncode == 0:
                    return True
                logger.warning("openssl ts -verify failed: %s", (proc.stderr or proc.stdout).strip())
        except Exception as exc:  # noqa: BLE001
            logger.warning("TSA verification failed: %s", exc)

        return False
