# VERA Methods & System Architecture

Status labels used throughout: **Verified** (exercised by automated tests
or manual runs on real hardware), **Implemented, untested** (code exists
but has not been run on the target platform/tool), **Not wired** (code
exists but nothing in the app calls it), **Not implemented**.

VERA (*Verified Erasure and Recovery Audit*) began as Smart India Hackathon
2026 problem statement 26149 (NTRO). It cleared the college round and was
continued beyond the hackathon as independent research.

## Architecture Overview

```
app/gui/     PySide6 views — no business logic; long jobs run on a QThread
             (app/gui/workers.py) so the UI thread never blocks on I/O.
  theme.py   Colour tokens, bundled fonts, the Qt stylesheet (see GUI & Theme).
  widgets/   Shared UI pieces: ui.py (page/card/badge/stat tile helpers),
             icons.py (inline SVG icons), device table, progress panel,
             type-to-confirm dialog.
  assets/    Bundled fonts (Fira Sans, Fira Code) and a checkbox icon.
app/core/    Pure Python, no Qt imports — independently testable.
  devices/   Cross-platform device enumeration + safe-target enforcement.
  erasure/   Wipe standards, chunked overwrite I/O, deterministic keystream
             verification, coverage bounds, filesystem-aware warnings,
             post-erase verification, firmware sanitize (ATA/NVMe, Linux).
  recovery/  pytsk3, PhotoRec, PngGapEngine, and bulk_extractor engines,
             classification (signatures + libmagic + Magika), confidence
             scoring, hashing.
  audit/     Hash-chained audit ledger (SQLite), HMAC tags, OS-keystore
             secrets, signed head checkpoints, RFC 3161 TSA, Ed25519 certs.
  reporting/ Generic Report object -> PDF (reportlab) and JSON.
app/config/  Constants and runtime settings (paths, simulation-mode default,
             legacy data-dir migration).
app/utils/   Logging, entropy math, subprocess helpers.
scripts/
  experiments/  benchmark.py, compare_verification.py, erase_study.py,
                plot_detection_threshold.py, tsa_live_check.py
  tools/        setup_env.sh, setup_env.ps1, check_platform.py,
                make_practice_image.py, render_screenshots.py,
                verify_certificate.py
.github/     CI workflows: pytest + check_platform + screenshot artifacts on
             Windows, Ubuntu, macOS; PyInstaller bundle build + --self-check.
```

Every destructive action and every recovery scan calls
`AuditLedger.append_entry()`. This is enforced by code structure (the
orchestrators `drive_eraser.py`, `file_eraser.py` and `scan_service.py`
each log directly), not by any mechanism that makes bypassing it
impossible.

## Device Safety & System-Drive Detection — Verified on Windows, Linux and macOS (system/internal disks); USB detection unit-tested only

`app/core/devices/backend_base.py` defines one normalized `DeviceInfo`
dataclass that every platform backend returns, so `safety.py` never has
to special-case platforms.

`safety.classify_target()` is **deny-list-first**. A target is allowed
only if it is:
1. a disk image file (`is_disk_image=True`), or
2. a device the backend positively identifies as removable/external AND
   not internal AND not the system container.

Anything else, including anything the backend can't classify, is denied.
Every backend's `is_system_drive()` also returns True for any internal
disk, as a second layer.

How each backend finds the system disk and decides "removable":

| | System disk | Removable | If enumeration fails |
|---|---|---|---|
| **macOS** (`backend_macos.py`) | whole disk equal to `ParentWholeDisk` of `diskutil info -plist /` | `RemovableMedia` or `Ejectable` | treated as system disk |
| **Windows** (`backend_windows.py`) | `Get-Disk` `IsSystem` **or** `IsBoot` **or** the disk holding `%SystemDrive%`'s partition | bus type USB, SD or MMC only | no devices listed |
| **Linux** (`backend_linux.py`) | any descendant in `lsblk`'s tree (partition, LVM, LUKS) mounted at `/`, `/boot`, `/boot/efi`, `/efi`, `/usr`, `/var`, `/home` or used as swap | `RM` flag, or transport `usb`/`mmc` (`HOTPLUG` ignored — hot-swap internal bays set it) | exception, shown as an empty list |

Windows notes: the enumeration script casts every field inside PowerShell
so the JSON is the same on Windows PowerShell 5.1 (which serializes the
BusType enum as a number) and PowerShell 7 (a string); the parser accepts
both. Raw writes need Administrator; `open_raw()` takes the disk offline
with `Set-Disk` for the write (Windows refuses writes to sectors of mounted
volumes) and restores its online/read-only state afterwards, also when
the write fails.

Linux note: older util-linux prints lsblk flags as the strings `"0"`/`"1"`.
The previous parser used `bool(...)`, and `bool("0")` is `True`, so internal
disks could be reported as removable. Fixed and covered by tests with both
output formats.

**Limitation:** "removable/external" comes from what the OS reports. An
external drive that happens to hold important data is still an allowed
target; the only protection there is the type-to-confirm dialog.

**A real bug caught during development:** `diskutil info -plist <id>`
requires `-plist` directly after `info`. The original code appended it
last, which silently broke `get_device_info()` for every real device.
Mocked unit tests did not catch it; running against real hardware did.

## Wipe Standards & Verification — Verified on disk images

`app/core/erasure/standards/`: single-pass zero, single-pass random,
NIST 800-88 Clear (one overwrite), DoD 5220.22-M (0x00, 0xFF, random).
See [claims.md](claims.md) for what these do and don't guarantee.

Random passes stream from a fresh 32-byte-seeded deterministic keystream
(`app/core/erasure/keystream.py`: `aes-ctr` via `cryptography`, or
`sha256-ctr` fallback). Verification (`app/core/erasure/verifier.py`) runs
after **every** pass in one of three modes:
- `constant`: exact byte-for-byte comparison against `0x00` / `0xFF`.
- `exact`: exact byte-for-byte comparison against the recorded seeded
  keystream (`seed_hex` and `keystream_algorithm` logged in the audit entry).
- `entropy`: fallback (`shannon_entropy() >= 7.5` bits/byte) only when no
  seed is provided. `shannon_entropy()` is skipped in `constant` and `exact`
  modes unless `compute_entropy=True` is requested. Every random pass
  of the current wiper records a seed, so no wipe path reaches this fallback.

By default, verification uses the **`capacity_aware`** sampling policy
(`resolve_sampling_plan()`, `coverage.py`):
- Enforces at most a 5% 95%-confidence finite-population hypergeometric upper
  bound floor (`target_upper_bound=0.05`) when `0` of `k` sampled blocks
  fail.
- Scales at 1% linearly up to `VERIFY_SAMPLE_KNEE_BLOCKS = 131,072` blocks
  (512 MiB at 4 KiB blocks), then transitions to square-root scaling
  `ceil(k_knee * sqrt(n / N_knee))` above the knee.
- Full read-back verification (`verify_fraction=1.0`, `sampling_policy="full"`,
  or `target_upper_bound=0.0`) is available ("Full verification" in the GUI)
  and is the only mode that returns `coverage_upper_bound = 0.0`.
- The older `VERIFY_SAMPLE_MAX_BLOCKS = 512` cap remains available via
  `sampling_policy="legacy_capped"` for ablation comparisons.

**Limitation — sampling coverage (`capacity_aware`, 4 KiB blocks vs. 4 MiB chunks):**

| Target size | 4 KiB blocks (`n`) | `capacity_aware` `k` (4 KiB) | 95% upper bound (4 KiB) | `capacity_aware` `k` (4 MiB GUI chunk) |
|---|---:|---:|---:|---:|
| 16 MiB | 4,096 | 58 (1.416%) | 4.980% | 4/4 (100%, 0.000% bound) |
| 512 MiB | 131,072 | 1,311 (1.000%) | 0.227% | 44/128 (34.375%, 4.688% bound) |
| 2 GiB | 524,288 | 2,622 (0.500%) | 0.114% | 55/512 (10.742%, 4.883% bound) |
| 256 GiB | 67,108,864 | 29,659 (0.044%) | 0.010% | — |
| 1 TB | 244,140,625 | 56,569 (0.023%) | 0.005% | — |

Every partial sample (except the reproducible `legacy_capped` policy) also
reads the first and last blocks, so a skipped header or an unwritten tail is
always caught. The coverage bound counts only the random draws. A small
unwritten region in the interior can still escape sampled blocks unless caught
by post-erase recovery scanning or `verify_fraction=1.0`.

Real (non-image) device erasure goes through the same code path via the
backend's `open_raw()`, which needs elevated permissions (Administrator on
Windows, root on Linux/macOS). The GUI checks this before starting and
explains what's missing. No run against a physical drive is recorded in
[evaluation.md](evaluation.md) on any platform; all automated tests use disk
images or recorded enumeration output.

### Independent Post-Erase Verification

`app/core/erasure/post_erase_verification.py` orchestrates
`run_verified_drive_erase()`, which wraps `run_drive_erase()`. On real
erases (non-simulation), it automatically runs a recovery scan
(`run_recovery_scan()`, optionally preceded by `dd` imaging when
`image_before_scan=True`) against the target immediately after wiping it,
logs an `ACTION_POST_ERASE_VERIFICATION` entry linked via `erase_entry_id`,
records per-engine `EngineRun` status (`ran` / `crashed` / `skipped` / `unavailable`),
and sets `verdict` (`clean` / `clean_sampled` / `data_found` / `incomplete` / `readback_failed` /
`not_performed`; a failed read-back with no file found is `readback_failed`). Only
file-recovery engines (`pytsk3`, `PhotoRec`, `PngGapEngine`) decide
`verdict`; `bulk_extractor` hits are logged as `pii_artifacts_found`
without flipping `verdict` because regex matches occur by chance on random
ciphertext at >= 512 MiB. This is still same-machine software checking
itself through a different engine, not a third party.

PhotoRec hits are first compared byte for byte with the wipe's own fill on the
scanned source (`app/core/erasure/fill_check.py`, added 2026-12-26). A hit whose
every carved byte equals the fill is set aside: still listed in the report,
certificate, GUI and ledger, but not counted as a found file. A hit that differs
from the fill after a full match is `data_found`. A hit that cannot be compared
(no offsets, a run starting past the end of the source, read error, no recorded fill)
still counts as a found file, unless every byte of the source already matched the fill.

When the drive is imaged first, the whole local copy is compared with the fill
(`check_copy()`), so a sampled read-back still ends in a full comparison. A difference
gives `readback_failed`. A PhotoRec run that exits non-zero or writes no readable report
is recorded as `crashed`, and each scan uses a fresh output folder. If the local image
cannot be made, nothing is scanned and the verdict is `not_performed`: `dd` runs without
`conv=noerror`, which would hide unreadable blocks as zeros.

## Filesystem-Aware File Erasure — Warning text unit-tested; detection checked per OS

`app/core/erasure/fs_aware.py` detects the filesystem of a file before
erasing it and returns warnings shown in the GUI and stored in the audit
entry:
- APFS, ReFS, Btrfs, ZFS: copy-on-write warning (APFS also counts local
  Time Machine snapshots).
- NTFS: files under ~1 KB may live inside their MFT record; Volume Shadow
  Copies may keep earlier versions; alternate data streams aren't overwritten.
- ext2/3/4, XFS: journaling may keep fragments.
- FAT/exFAT: contents are overwritten but the deleted directory entry keeps
  most of the original file name (observed in our own recovery tests).

Detection: macOS `statfs(2)` via ctypes, Windows `GetVolumeInformationW`
via ctypes, Linux `df -T`. The result is cached per device, so a folder of
many files costs one detection, not one per file (the old code spawned
`df`/`stat`/`diskutil`/`tmutil` for every file, ~0.2 s each).

It only warns. It never deletes snapshots or edits filesystem metadata.
`invoke_trim()` runs `fstrim` on Linux (needs root; at most once a minute
per volume), and does nothing on macOS and Windows.

## Firmware sanitize (purge) — Implemented, untested on hardware

`app/core/erasure/firmware_sanitize.py` has two layers. The
`generate_*`/`simulate_*` functions only build and log the NVMe Format and
ATA Secure Erase command strings. `execute_ata_secure_erase` and
`execute_nvme_sanitize` actually run `hdparm` / `nvme sanitize`, followed
by host-side read-back verification (`post_sanitize_readback`), and the
"Firmware sanitize (purge)" button on the Drive Eraser page calls them.

Guards: explicit confirmation, the usual system-drive deny list, and a check
that the target is external/removable. Linux only (needs `hdparm` or
`nvme-cli`). The ATA path reads `hdparm -I` first and refuses on a Security
Freeze Lock, or when the state can't be determined.

The tests (`tests/unit/test_firmware_sanitize.py`) mock `subprocess`. Nobody
has run this against a physical drive yet.

## Hash-Chained Audit Ledger & Certificates — Verified

Each `AuditEntry` (`app/core/audit/models.py`) stores `prev_hash` and
`entry_hash = SHA256(canonical_json({timestamp, actor, action, target,
payload, prev_hash}))`. `verify_chain()` checks, for every entry in order:
1. `prev_hash` equals the previous entry's `entry_hash` (catches deletion
   and reordering);
2. recomputing the hash matches the stored hash (catches edits);
3. the HMAC tag matches, using a key ratcheted forward after every entry
   (enforcing a contiguous legacy-untagged prefix rule: any NULL `mac_tag`
   after a tagged entry fails);
4. completeness against an external Ed25519-signed head checkpoint
   (`{entry_count, head_hash, issued_at}` stored outside SQLite via
   `checkpoint.py` and `keystore.py`). Once tampering or truncation is
   detected, `_write_checkpoint()` refuses to sign a new checkpoint over
   the broken state.

`app/core/audit/store.py` adds SQLite triggers that reject `UPDATE` and
`DELETE` on the table.

**Keystore & migration (`keystore.py`, `settings.py`):**
- Secrets (`hmac-ratchet-key`, `ed25519-signing-seed`) and per-ledger
  checkpoint blobs (`ledger-head-checkpoint:<sha256(resolved db_path)[:16]>`,
  stored with `:` sanitized to `_` in file-fallback mode) are kept in the OS
  keystore (`keyring` service `"VERA"`: macOS Keychain, Windows Credential
  Manager, Linux Secret Service), falling back to mode-0600 files under
  `DATA_DIR` only when no backend is available.
- If a per-ledger checkpoint key is absent, `AuditLedger` checks the legacy
  `"ledger-head-checkpoint"` item and adopts it under the per-ledger key only
  when its Ed25519 signature, `entry_count`, and `head_hash` match the ledger
  exactly (mismatched legacy checkpoints are ignored and logged, never deleted).
- Frozen builds store runtime data under `~/Library/Application Support/VERA`
  (macOS), `%LOCALAPPDATA%\VERA` (Windows), or `$XDG_DATA_HOME/VERA` (Linux).
- On startup (before `AuditLedger` opens), `migrate_legacy_state()` performs
  a one-time, idempotent copy from `"SIH149-SecureEraseRecovery"` (data
  directory tree, keyring entries including `hmac-ratchet-key`,
  `ed25519-signing-seed`, and `ledger-head-checkpoint`, and mode-0600 fallback
  files) when the VERA target lacks them, logging each migrated item without
  deleting legacy copies.

**Certificates (`certificate.py`, `signing.py`, `timestamping.py`):**
- Triggered from the Audit Log page ("Generate certificate (Sec. 63-style)"),
  which runs `AuditLedger.anchor_checkpoint()` and `CertificateGenerator.generate_json_certificate()`
  in a background `Worker`.
- `anchor_checkpoint()` requests an RFC 3161 timestamp token over the
  SHA-256 of the canonical checkpoint bytes via `TSAService` (default
  `http://timestamp.digicert.com` with bundled `app/config/tsa/digicert_tsa_ca.pem`,
  overridable via `APP_TSA_URL` / `APP_TSA_CA_FILE`). `get_timestamp_token()`
  validates HTTP 200, `Content-Type: application/timestamp-reply`, PKIStatus,
  and message imprint equality; `verify_timestamp_token()` verifies via
  `openssl ts -verify -CAfile ...`. When offline or unreachable, the
  certificate is still generated with `"locally signed only"` wording.
- `integrity_digest` (SHA-384 over canonical certificate JSON) is signed with
  Ed25519 (`signature_ed25519`, `public_key_ed25519`) and verifiable offline
  with `scripts/tools/verify_certificate.py`.

Limitations:
- **Not forward-secure:** the app keeps the root HMAC key in the OS keystore
  (or mode-0600 fallback file) so `verify_chain()` can re-derive the ratchet.
  Anyone with access to that key and database can rebuild a forged chain and
  checkpoint.
- **Not a PKI:** no CA binds the Ed25519 public key to a person or
  organization.
- **Per-path checkpoint binding:** checkpoints are keyed by the resolved
  ledger file path (`db_path`); moving or copying a ledger database to a
  different path leaves the copy without a local checkpoint match until the
  next append (`completeness_verified=False`).
- **RFC 3161 TSA scope:** proves only that the checkpoint digest existed by
  the TSA-stated time, not who created it; requires network access at
  certificate generation time; individual entry timestamps come from the
  local clock.
- **Triggers:** SQLite triggers only stop ordinary SQL; anyone with file
  access can drop them (detected after the fact by `verify_chain()`).
- This is a single-machine hash chain, not a distributed blockchain.
- Certificates are structured after BSA 2023 Section 63 but have not been
  legally reviewed.

## Recovery Engine Design

| Engine | Status | What it does |
|---|---|---|
| `TskEngine` (pytsk3 / Sleuth Kit) | Verified on FAT images | Walks filesystem metadata, finds unallocated (deleted) entries, reads them through the filesystem's own block map. Needs intact filesystem structures. |
| `PhotoRecEngine` | Verified on FAT16 PDF and JPEG fixtures; **does not recover plain-text files** (no signature) | Signature carving with no filesystem needed. Driven through PhotoRec's **undocumented** `/cmd <image> search` mode (found by inspecting the binary), with `stdin=DEVNULL` so it can't block on a keypress. Parses the DFXML `report.xml`. Other `/cmd` argument combinations tried (partition selection, file-type filters) either errored or stalled, so only whole-image search is used. |
| `PngGapEngine` (`png_gap_carver`) | Verified on FAT16 bifragmented PNGs; pure Python | Streams the source in 4 MiB chunks for PNG headers and `IEND` ends, reports whole valid PNGs, and for the rest invokes `carve_png_bifragment_gap()` (bounded at `max_span_bytes=32 MiB`, `max_gap_bytes=16 MiB`, `max_candidates=100_000`, `max_pairs=2_000`), returning only CRC-32 and `IDAT` zlib-validated PNGs. Reaching `max_pairs` with nothing found counts as a crash. Counts toward the post-erase verdict. |
| `BulkExtractorEngine` | Measured on synthetic controls (`bulk_extractor 2.2.0` on macOS); optional on Windows/Linux | Runs `bulk_extractor` and lists each non-empty feature file (emails, URLs, etc.) as an artifact, shown in a separate GUI table. Excluded from `erase_verdict` because regex matches occur by chance on random ciphertext at >= 512 MiB. If the binary is missing the engine is skipped and the table stays empty. |
| `TestDiskEngine` | **Not wired** | `analyze_partitions()` exists but nothing calls it. There is no partition-table recovery in the app. |

**Fragmented files:** when PhotoRec's report lists more than one byte run
for a file, `reassembly.reassemble()` re-extracts it by concatenating
those runs in order (`attempt_gap_carving=False`). Because PhotoRec 7.2 drops
bifragmented PNGs completely, `PngGapEngine` runs Garfinkel-style PNG
bifragment gap carving (`carve_png_bifragment_gap()`) independently as part of
`_default_engines()`; non-PNG bifragment gap carving remains unsupported.
pytsk3 handles fragmentation through the filesystem's block map.

**Classification** (`classifier.py`):
1. Built-in magic-byte signature table (`signatures.py`) — primary, checks
   header and footer.
2. `python-magic` / libmagic cross-check — optional.
3. Magika (Google's ML file-type model) — optional. It is used **only when
   the signature table returns "unknown" and Magika's score is above 0.8**.
   Otherwise its label is recorded in the reasons but does not change the
   type.

**Confidence score** (`confidence.py`), 0–100: +40 header match, +25
footer match (−10 if expected but missing), +10 non-zero size, +10
contiguous (−15 fragmented), +15 cross-engine agreement (engines produced
byte-identical files, compared by SHA-256). The weights are hand-chosen to
give a sensible ordering, **not calibrated** on a labelled dataset.

**Hashing:** SHA-256 for integrity and `ppdeep` fuzzy hashes (CTPH) for
similarity. Fuzzy hashes are only computed for files up to 4 MiB, because
`ppdeep` is pure Python and took 10+ minutes on a 32 MB carved file.
Fuzzy hashes are displayed and stored, but the app has no "compare against
a known file" feature.

## GUI & Theme — Smoke-tested headless on all 3 OSes; visually checked on macOS only

- **Layout:** `main_window.py` uses a left sidebar (`QButtonGroup` of
  checkable buttons) and a `QStackedWidget` instead of a tab bar. Switching
  to the Dashboard, Audit Log or Reports refreshes that page. Dashboard
  module cards emit `navigate_requested(key)`.
- **Styling:** `theme.apply_theme()` sets the Fusion style, a dark
  `QPalette`, and one application stylesheet built from the `COLORS`
  tokens. Views set only object names / dynamic properties (for example
  `variant="danger"`), not colours. Fusion is used so the stylesheet
  renders the same on every platform instead of mixing with native macOS
  controls.
- **Contrast:** colour pairs were checked with the WCAG relative-luminance
  formula: white on the blue (#2563EB) and red (#DC2626) buttons is 5.2:1
  and 4.8:1; body text on cards is 14.6:1; muted and subtle text is at
  least 5:1. Status is always written as text as well as shown by colour.
- **Fonts:** Fira Sans (UI) and Fira Code (paths, hashes, logs) are loaded
  from `app/gui/assets/fonts/` (SIL Open Font License, `OFL.txt`). If they
  are missing the app falls back to system fonts. `vera.spec` bundles
  `app/gui/assets` along with `magika`'s model/config data files and
  `app/config/tsa/digicert_tsa_ca.pem`.
- **Icons:** Lucide icons (ISC licence, `app/gui/assets/icons/LUCIDE_LICENSE.txt`)
  embedded as SVG path data and rendered with `QtSvg`, so they can take any
  theme colour. No emoji are used as icons.
- **Same UI on every OS:** the only platform-drawn parts left are the window
  title bar and font rasterisation. Everything inside the window, including
  dialogs, is Qt-drawn with one stylesheet: `theme.apply_theme()` sets
  `AA_DontUseNativeDialogs`, and `widgets/file_dialogs.py` wraps QFileDialog
  with the non-native dialog, a `ThemedIconProvider` (Lucide folder/file/
  drive icons instead of the OS icon theme) and a sidebar of home folders
  plus mounted volumes (`QDir.drives()` on Windows, `/Volumes/*` on macOS,
  `/media/$USER`, `/run/media/$USER`, `/mnt` on Linux). Trade-off: no
  Finder/Explorer favourites, tags or search. `scripts/tools/render_screenshots.py`
  renders every page and dialog; CI runs it with each OS's real display
  system and uploads the PNGs as workflow artifacts (`vera-screenshots-<os>`).
- **Small screens:** every page is a scroll area (`widgets/ui.py::Page`). CI
  screenshots on a 1024×768 Windows runner showed cards drawn on top of each
  other when the window was shorter than the content; pages now scroll
  instead. The window's minimum size is 960×560, which fits a 1366×768 laptop
  at 125% display scaling.
- **Windows specifics:** the process sets its own AppUserModelID (`VERA.App`)
  so the taskbar shows the app rather than `python.exe`; subprocesses
  (PowerShell, PhotoRec) start with `CREATE_NO_WINDOW` so no console windows
  flash.

## Report Generation Pipeline

`report_builder.py` turns a `DriveEraseResult`, `BatchEraseResult`, or
`ScanSummary` into a generic `Report` (and `build_ledger_report` /
`export_ledger_report` export the full audit ledger). `json_report.py` and
`pdf_report.py` render it. PDF tables are capped at the first 200 rows per
section; the JSON export contains everything. Each report type carries a
notice (simulation mode, best-effort erasure, or evidentiary data).

## Platform Support Matrix

Evidence levels: **CI** = GitHub-hosted runner (virtual machine, virtual
disks), see [evaluation.md](evaluation.md); **dev Mac** = run by hand on
the Apple M4 development machine; **unit** = tested with recorded tool
output only.

| Capability | Windows | Linux | macOS |
|---|---|---|---|
| Install via setup script | Verified (CI runs `scripts/tools/setup_env.ps1`) | apt path used in CI (`scripts/tools/setup_env.sh` itself not run in CI); dnf path untested | Homebrew packages installed in CI (the script itself isn't run there); dev Mac |
| Device enumeration | Verified (CI, PowerShell `Get-Disk` JSON) | Verified (CI, `lsblk -J`) | Verified (CI + dev Mac, `diskutil -plist`) |
| System disk blocked | Verified (CI) | Verified (CI) | Verified (CI + dev Mac) |
| USB/removable drive recognised as SAFE | Unit only | Unit only | Disk images: CI; USB stick: not recorded |
| Raw device read (recovery scan of a drive) | Implemented, untested (needs Administrator) | Implemented, untested (needs root) | One scan of `/dev/disk4` (an attached disk image) is in the dev Mac's audit log; its result wasn't recorded |
| Raw device erase | Implemented, untested (Administrator; disk taken offline via `Set-Disk`) | Implemented, untested (root) | Implemented, untested (root) |
| Disk image erase (simulation) | Verified (CI tests) | Verified (CI tests) | Verified (CI tests + dev Mac) |
| Test fixture image builder | Pure-Python FAT16: verified (CI) | Pure-Python FAT16: verified (CI) | `hdiutil` and pure-Python: verified |
| pytsk3 recovery | Verified (CI) | Verified (CI) | Verified (CI + dev Mac) |
| PhotoRec | Not installed in CI; binary name `photorec_win` recognised (unit) | Installed in CI (apt `testdisk`) and run by the pipeline tests | Verified (CI + dev Mac) |
| bulk_extractor | Untested | Untested | Measured on synthetic images (`2.2.0` on dev Mac) |
| Filesystem detection | Verified NTFS (CI) | Verified ext4 (CI) | Verified APFS (CI + dev Mac) |
| GUI | Builds headless (CI); never viewed on a real Windows desktop | Builds headless (CI); never viewed on a Linux desktop | Builds headless (CI); used on the dev Mac |
| Packaged build (`vera.spec`) | CI build + `--self-check` on `windows-latest` (`.github/workflows/build.yml`; previously `sih149.spec` 93 MB `.exe` on 2026-12-03); `python-magic` not bundled by design. Not run on a physical Windows machine. | CI build + `--self-check` on `ubuntu-latest` (previously `sih149.spec` 131 MB on 2026-12-03). Not run on a desktop Linux session. | Built & launch-tested headless (`QT_QPA_PLATFORM=offscreen`) on dev Mac arm64 (2026-12-03, `.venv/bin/pyinstaller vera.spec --clean --noconfirm`), verifying `VERA` data path, bundled assets/Magika model/TSA CA, and optional deps |

## Known Gaps

- Physical USB/drive erase and real USB detection have never been tested on any OS.
- Firmware sanitize (Purge) has never been run on physical hardware.
- Partition-table recovery (`TestDiskEngine`) is not wired.
- Bifragment gap carving supports PNG only (`PngGapEngine`); non-PNG gap carving is unsupported.
- Ed25519 signing is not backed by a PKI/CA, and RFC 3161 TSA requires network access and proves time only, not operator identity.
- GUI tests beyond smoke tests and dialog flows are limited (e.g. file-dialog selection flows and real hardware runs from GUI).
