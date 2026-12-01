import hashlib
import hmac

class ForwardSecureAuthenticator:
    """Key-ratcheting HMAC authenticator for audit log entries.

    Generates a MAC tag for each entry using a key that ratchets forward via a
    one-way hash. This protects past entries only against an attacker who learns
    the *current* ratcheted key in memory without access to the root key.

    Because this application acts as both logger and verifier and retains the
    root key in the OS keystore (or its DATA_DIR fallback), the deployed system
    is NOT forward-secure against an attacker with keystore/file access. The
    ratchet serves as defence in depth alongside the Ed25519 checkpoint.
    """
    def __init__(self, initial_key: bytes):
        self._current_key = initial_key

    def generate_mac(self, data: str) -> str:
        """Generate MAC for the data using current key."""
        return hmac.new(self._current_key, data.encode("utf-8"), hashlib.sha256).hexdigest()
    
    def verify_mac(self, data: str, expected_mac: str) -> bool:
        """Verify the MAC for the data using current key."""
        if not expected_mac:
            return False
        expected_bytes = bytes.fromhex(expected_mac)
        actual_bytes = bytes.fromhex(self.generate_mac(data))
        return hmac.compare_digest(actual_bytes, expected_bytes)
    
    def ratchet(self) -> None:
        """Derive the next key using a one-way function and discard the old key."""
        self._current_key = hashlib.sha256(self._current_key + b"ratchet").digest()
