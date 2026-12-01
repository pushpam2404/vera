"""RFC 3161 Time-Stamping Authority (TSA) client and verifier."""
from __future__ import annotations

import base64
import os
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
                    res_data = response.read()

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
