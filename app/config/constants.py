"""Shared constants used across erasure, recovery, and audit modules."""

APP_NAME = "VERA — Verified Erasure and Recovery Audit"
APP_VERSION = "0.1.0-mvp"

# I/O chunk size for erasure writers and verification readers.
CHUNK_SIZE = 4 * 1024 * 1024  # 4 MiB

# Fraction (and cap) of a target's blocks sampled during post-wipe verification.
# VERIFY_SAMPLE_MAX_BLOCKS is kept for legacy_capped comparison/reproducibility;
# the default capacity_aware policy scales sublinearly past VERIFY_SAMPLE_KNEE_BLOCKS.
VERIFY_SAMPLE_FRACTION = 0.01
VERIFY_SAMPLE_MIN_BLOCKS = 16
VERIFY_SAMPLE_MAX_BLOCKS = 512
VERIFY_SAMPLE_KNEE_BLOCKS = 131_072  # 512 MiB at 4 KiB blocks
VERIFY_DEFAULT_TARGET_BOUND = 0.05  # 5% 95%-confidence upper bound floor
VERIFY_DEFAULT_CONFIDENCE = 0.95

VERIFY_POLICY_CAPACITY_AWARE = "capacity_aware"
VERIFY_POLICY_LEGACY_CAPPED = "legacy_capped"
VERIFY_POLICY_PROPORTIONAL = "proportional"
VERIFY_POLICY_TARGET_BOUND = "target_bound"
VERIFY_POLICY_FULL = "full"

# Wipe standard identifiers (see app/core/erasure/standards/).
STANDARD_SINGLE_PASS_ZERO = "single_pass_zero"
STANDARD_SINGLE_PASS_RANDOM = "single_pass_random"
STANDARD_NIST_800_88_CLEAR = "nist_800_88_clear"
STANDARD_DOD_5220_22_M = "dod_5220_22_m"

ALL_STANDARDS = (
    STANDARD_SINGLE_PASS_ZERO,
    STANDARD_SINGLE_PASS_RANDOM,
    STANDARD_NIST_800_88_CLEAR,
    STANDARD_DOD_5220_22_M,
)

# Audit action names — kept as constants so ledger entries stay consistent.
ACTION_DRIVE_ERASE = "drive_erase"
ACTION_DRIVE_ERASE_STARTED = "drive_erase_started"
ACTION_FILE_ERASE = "file_erase"
ACTION_RECOVERY_SCAN = "recovery_scan"
ACTION_POST_ERASE_VERIFICATION = "post_erase_verification"
ACTION_FIRMWARE_SANITIZE = "firmware_sanitize"
ACTION_REPORT_EXPORT = "report_export"

# Recovery candidate confidence bands (0-100 score -> label), used by GUI + reports.
CONFIDENCE_HIGH = 75
CONFIDENCE_MEDIUM = 40
