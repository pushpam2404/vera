# VERA: Verified Erasure and Recovery Audit

[![tests](https://github.com/pushpam2404/vera/actions/workflows/tests.yml/badge.svg)](https://github.com/pushpam2404/vera/actions/workflows/tests.yml)
[![build](https://github.com/pushpam2404/vera/actions/workflows/build.yml/badge.svg)](https://github.com/pushpam2404/vera/actions/workflows/build.yml)

**VERA** (*Verified Erasure and Recovery Audit*) is a cross-platform PySide6
desktop prototype that combines logical drive and file erasure, deterministic
post-wipe read-back verification, multi-engine forensic file recovery, and a
hash-chained audit ledger in one application. Erasure targets are restricted by
a deny-list-first safety policy that blocks internal and system drives, and every
erasure or recovery action is logged to an append-protected SQLite ledger
backed by OS-keystore HMAC keys, an external Ed25519-signed head checkpoint,
RFC 3161 timestamp anchoring (on by default; needs network), and BSA 2023
Section 63-style JSON/PDF reports.

VERA began as Smart India Hackathon 2026 problem statement 26149 (NTRO). It
cleared the college round and was continued beyond the hackathon as independent
research.

## Research Question and Contributions

**Research question:** How can host-side software combine logical data
destruction and forensic recovery auditing so that incomplete, simulated, or
high-entropy-mimicking wipes are detected and recorded in a tamper-evident,
independently verifiable log without overclaiming hardware-level destruction?

Supported contributions (see [docs/claims.md](docs/claims.md) for exact claim
boundaries):

- **Deterministic keystream verification and capacity-aware sampling
  (`app/core/erasure/`):** Random-pass overwrites stream from a recorded 32-byte
  seed (`aes-ctr`, or `sha256-ctr` fallback) so `verify_pass()` compares bytes
  exactly (`verification_mode="exact"`) rather than relying on Shannon entropy,
  which mistakes un-wiped foreign ciphertext for a random wipe. Default
  `capacity_aware` sampling enforces at most a 5% 95%-confidence finite-population
  hypergeometric upper bound (`coverage.py`) and scales linearly at 1% up to
  `131,072` blocks (`512 MiB` at 4 KiB) before transitioning to `sqrt(n)`
  growth.
- **Multi-engine recovery and post-erase verification (`app/core/recovery/`,
  `post_erase_verification.py`):** Combines `pytsk3` (filesystem metadata),
  `PhotoRec` (signature carving via `/cmd <image> search`), a pure-Python
  streaming PNG bifragment gap carver (`PngGapEngine` with CRC-32 and `IDAT`
  zlib validation), and `bulk_extractor` (PII/metadata extraction, excluded
  from `erase_verdict` to avoid false-positive `DIRTY` verdicts on random
  ciphertext). Non-simulation erases run post-erase recovery automatically and
  record `clean` (every byte compared), `clean_sampled`, `data_found`, `incomplete`, `readback_failed`, or `not_performed`. PhotoRec hits whose bytes equal the wipe's
  own fill are listed but not counted.
- **Tamper-evident audit ledger and offline-verifiable certificates
  (`app/core/audit/`):** Links entries via SHA-256 hash chaining, per-entry
  ratcheted HMAC tags, SQLite `UPDATE`/`DELETE` triggers, an external
  Ed25519-signed head checkpoint stored in the OS keystore (`keyring` service
  `"VERA"`, with mode-0600 file fallback), and RFC 3161 TSA checkpoint
  anchoring (on by default, requested when a certificate is generated) (`http://timestamp.digicert.com`). Exported JSON certificates embed
  the Ed25519 public key and explicit machine-readable `limitations`.
- **Deny-list-first target safety and filesystem warnings (`app/core/devices/`,
  `fs_aware.py`):** Normalizes Windows (`Get-Disk`), Linux (`lsblk`), and macOS
  (`diskutil`) metadata into one `DeviceInfo` model, blocks all system/internal
  disks, defaults to simulation mode on scratch copies, and emits non-destructive
  filesystem warnings (APFS/Btrfs/ReFS copy-on-write, NTFS resident MFT/VSS,
  ext3/4 journals, FAT deleted directory names).

## Key Results

All timing and detection figures below were measured on **2026-12-03** on an
**Apple M4** (`macOS 27.2.1`, 16 GiB RAM, internal SSD, Python 3.12.16) against
disk-image files, not physical drives (the USB stick runs are listed under
[Project Status](#project-status)). The only
exceptions are the labelled *pre-fix* baselines (`43.06 s`, `50.36 MB/s`), which
come from an earlier run dated in the evaluation doc. Full tables,
methodology, and hardware caveats are in [docs/evaluation.md](docs/evaluation.md).

- **Exact keystream vs. sampled entropy (`compare_verification.py`, `2 GiB`,
  `4 KiB` blocks):** On `encrypted_residue` (foreign `aes-ctr` ciphertext,
  entropy ~8.0 bits/byte), sampled entropy (`M1`) and file recovery (`M3`)
  both falsely report `CLEAN`, whereas exact keystream verification (`M2`,
  sampled and full) detects `DIRTY` (`27.8 ms` sampled, `3.30 s` full).
- **Skipping `shannon_entropy()` in `exact` mode:** On `2 GiB` (`524,288`
  blocks), full read-back mean time drops from `43.06 s` (`50.36 MB/s`, pre-fix)
  to **`2.83 s`** (**`765.09 MB/s`**), a **15.2×** speedup (`2.60 s` /
  `824.6 MB/s` on `clean_control_wiped`). Under `capacity_aware` sampling
  (`k = 2,622`), `M2 Exact Sampled` (`19.45 ms` mean) runs **9.5× faster**
  than `M1 Sampled Entropy` (`183.81 ms` mean).
- **Capacity-aware vs. legacy 512-block cap (`200` Monte Carlo trials):**
  Replacing `legacy_capped` (`k = 512` at 2 GiB) with `capacity_aware`
  (`k = 2,622` at 2 GiB) raises empirical partial-wipe detection from
  `45.0%` to **`93.5%`** at `0.1%` dirty and from `26.5%` to **`74.5%`** at
  `0.05%` dirty, while reducing `1 TB` random seeks ~43× relative to uncapped 1%
  (`56,569` vs. `2,441,407` seeks; 95% upper bound `0.005%`).
- **Disk-image benchmarks (`benchmark.py`, median of 3 runs):** `512 MB`
  simulation-mode NIST 800-88 Clear finishes in **`0.42 s`** (`1,213 MB/s`) and
  DoD 5220.22-M in **`1.11 s`** (`461 MB/s`); file erasure of `100 × 64 KB`
  files takes **`0.04 s`**; recovery on a `128 MB` FAT image takes **`0.02 s`**
  with `pytsk3` (`3/3` deleted plain-text recovered) and **`0.33 s`** with
  `PhotoRec` (`0/3` on plain text, which lacks a file signature).
- **Bulk Extractor blind spots:** On synthetic non-PII images at `512 MiB` and
  `2 GiB`, `bulk_extractor 2.2.0` produced `5` regex matches on random AES-CTR
  ciphertext (`encrypted_residue`) and `duplicates.txt` hits on repeated zero
  pages, motivating `ScanSummary.erase_verdict` separation.

![Detection probability vs. surviving unwiped fraction](docs/figures/detection_threshold.svg)

## Screenshots

Rendered on macOS (dark theme, 1280×820 window) via
`scripts/tools/render_screenshots.py`:

| Dashboard | Drive Eraser | Recovery |
|---|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Drive Eraser](docs/screenshots/drive_eraser.png) | ![Recovery](docs/screenshots/recovery.png) |

## Reproduce

Run all commands from the repository root after setup:

| Claim / Figure | Command | Output |
|---|---|---|
| Full automated suite (`302` tests on macOS) | `.venv/bin/python -m pytest tests/ -q` | Pass/fail summary (`tests/unit`, `tests/integration`, `tests/gui`) |
| Drive, file, and recovery benchmarks | `.venv/bin/python -m scripts.experiments.benchmark` | Markdown tables on stdout (`docs/evaluation.md` Part I) |
| M1 / M2 / M3 comparison + 200-trial curves | `.venv/bin/python -m scripts.experiments.compare_verification --sizes 16M,512M,2G --trials 200 --out-dir ./study/compare` | `comparison_results.json` and `comparison_results.md` (`docs/evaluation.md` Part II) |
| Repeated verification timing (1 warm-up + 5 repeats per cell) | `.venv/bin/python -m scripts.experiments.compare_verification --sizes 16M,512M,2G --warmup 1 --repeats 5 --out-dir study/timing_repeats` | `study/timing_repeats/comparison_results.json` and `.md` (`docs/evaluation.md` section 3a) |
| dc3dd 7.3.1 baseline vs VERA zero-fill wipe (macOS; needs `brew install dc3dd`) | `.venv/bin/python -m scripts.experiments.dc3dd_baseline --sizes 16M,512M,2G --warmup 1 --repeats 5` | `study/dc3dd_baseline/results.json` and `results.md` (`docs/evaluation.md` section 7) |
| PhotoRec random-fill false-positive rate (16 MiB AES-CTR) | `.venv/bin/python -m scripts.experiments.photorec_random_fp --trials 5000` | Hit count, carved file types, and 95% Wilson CI (`docs/evaluation.md` §5b) |
| Detection-threshold figure (SVG + PNG) | `.venv/bin/python -m scripts.experiments.plot_detection_threshold --input ./study/compare/comparison_results.json` | `docs/figures/detection_threshold.svg` and `.png` |
| Live RFC 3161 TSA anchor + offline check | `.venv/bin/python -m scripts.experiments.tsa_live_check` | Sends only SHA-256 digest to DigiCert TSA; verifies cert offline |
| Offline certificate verification | `.venv/bin/python -m scripts.tools.verify_certificate path/to/cert.json --ca-file app/config/tsa/digicert_tsa_ca.pem` | Verifies SHA-384 digest, Ed25519 signature, checkpoint, and TSA anchor |
| Public carving images (DFRWS 2006, NIST CFReDS; download them first) | `.venv/bin/python -m scripts.experiments.corpus_eval --help` | `study/corpus_eval/`, `study/corpus_eval_fix/` |
| PNG carver recall | `.venv/bin/python -m scripts.experiments.png_gap_recall --help` | `study/png_gap_recall/` |
| USB stick run (**erases the stick**) | `sudo .venv/bin/python -m scripts.experiments.hardware_rerun wipe --device /dev/diskN --out-dir OUT` | `result.json` |
| nwipe controls, compressed controls, 1 and 4 GiB trials and every other run | see [study/README.md](study/README.md) | raw results in `study/` |
| Host platform & safety self-check | `.venv/bin/python -m scripts.tools.check_platform --gui` | Lists devices, confirms system disk `BLOCKED`, builds GUI offscreen |
| Packaged executable + `--self-check` | `.venv/bin/pyinstaller vera.spec --clean --noconfirm && QT_QPA_PLATFORM=offscreen dist/VERA --self-check` | `dist/VERA` binary + module load and offscreen window report |

## Project Status

Labels: **Done and tested**, **Partly tested on real hardware**, **Done, not tested on real hardware**, **Gap**, **Not done**.

| Feature / Area | Status | Notes |
|---|---|---|
| Deny-list-first target safety & system-disk block | Done and tested | Unit-tested across mocked backends (`test_safety.py`, `test_backend_*.py`) and verified on CI VMs |
| Simulation-mode drive erasure & exact keystream verification | Done and tested | Tested on disk images (`aes-ctr` / `sha256-ctr`, `capacity_aware` + `verify_fraction=1.0`) |
| Secure file & folder erasure + filesystem warnings | Done and tested | Overwrite, rename, xattr clear, unlink, and warning detection tested; logical erasure only |
| `pytsk3` + `PhotoRec` recovery & PNG bifragment gap carving (`PngGapEngine`) | Done and tested | Tested on synthetic FAT/FAT16 images and split PNGs, and run on DFRWS 2006 and NIST CFReDS L0-L5 (PhotoRec rebuilt 14 of 32 DFRWS files exactly) |
| Hash-chained audit ledger, HMAC, checkpoint & migration | Done and tested | Tamper/truncation detection and legacy `SIH149-SecureEraseRecovery` → `VERA` migration unit-tested |
| PDF/JSON reports & Ed25519-signed Sec. 63-style certificates | Done and tested | Structure modelled on BSA 2023 Sec. 63; not legally reviewed |
| Real USB wipe / recovery | Partly tested on real hardware | Six runs on one 7.75 GB USB 2.0 stick, macOS only, 4-6 December 2026 ([notes](study/h-notes.txt), [H6](study/hw_rerun/)). They predate the end-block reads, the PhotoRec byte comparison and the imaging fix. No other drive, no Windows or Linux hardware |
| Windows PC / Linux desktop execution | Done, not tested on real hardware | real Windows PC / Linux desktop: only CI VMs (`windows-latest`, `ubuntu-latest` VMs + PyInstaller `--self-check`) |
| Firmware Purge (Linux `hdparm` / `nvme sanitize`) | Done, not tested on real hardware | firmware purge: never run on hardware (unit-tested with mocked subprocesses only) |
| Keystore-backed Ed25519 certificate signing | Done and tested | Offline-verifiable with `scripts/tools/verify_certificate.py` |
| Binding the signing key to a person or organization (PKI) | Gap | signing: not a PKI (no CA binds the embedded public key to an operator or organization) |
| RFC 3161 trusted timestamping (DigiCert default) | Done and tested | Verified live against DigiCert on 2026-12-03. Limits: needs network; proves time, not identity (falls back to `"locally signed only"` offline) |
| Non-PNG bifragment gap carving | Not done | non-PNG bifragment carving: not supported (`carve_bifragment_gap()` returns `None` for non-PNGs) |
| Partition-table recovery (`TestDiskEngine`) | Not done | TestDisk: not wired (`analyze_partitions()` exists but has no caller in the scan pipeline or GUI) |

## Installation

Python 3.10–3.13 (3.12 recommended) and `git` are required.

### Windows (PowerShell)

```powershell
git clone https://github.com/pushpam2404/vera.git
cd vera
powershell -ExecutionPolicy Bypass -File scripts\tools\setup_env.ps1
```

`pytsk3` installs as a prebuilt wheel with `libtsk` included. Optional: for
PhotoRec carving on Windows, download *TestDisk & PhotoRec* from
[cgsecurity.org](https://www.cgsecurity.org/wiki/TestDisk_Download) and add
the folder containing `photorec_win.exe` to `PATH`.

### Linux / macOS

```bash
git clone https://github.com/pushpam2404/vera.git
cd vera
./scripts/tools/setup_env.sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Quick Start

```bash
# Linux / macOS
.venv/bin/python -m app.main

# Windows
.venv\Scripts\python.exe -m app.main
```

From source, runtime data and reports are written to `data/` and `reports/` in
the repository root (packaged builds use the per-user app-data folder under
`VERA` and copy legacy `SIH149-SecureEraseRecovery` state automatically on
startup). Physical-drive access requires Administrator (Windows) or `sudo`
(Linux/macOS); disk-image workflows need no elevated privileges. See
[docs/user_guide.md](docs/user_guide.md) for the full GUI walkthrough and
[docs/methods.md](docs/methods.md) for architecture details.

## Project Layout

```text
app/
  config/       Runtime settings, constants, legacy migration, DigiCert TSA CA PEM
  core/
    devices/    Cross-platform device enumeration and deny-list-first safety
    erasure/    Standards (NIST Clear, DoD, single-pass), keystream verifier,
                coverage bounds, fs_aware warnings, post-erase verification, firmware purge
    recovery/   pytsk3, PhotoRec, PngGapEngine, bulk_extractor, classifier, confidence
    audit/      Hash-chained SQLite ledger, HMAC ratchet, keystore, checkpoint, TSA, certs
    reporting/  PDF (reportlab) and JSON report builders
  gui/          PySide6 views, theme, non-native dialogs, QThread workers
scripts/
  experiments/  benchmark.py, compare_verification.py, erase_study.py,
                plot_detection_threshold.py, tsa_live_check.py, hardware_rerun.py, ...
  tools/        setup_env.sh, setup_env.ps1, check_platform.py,
                make_practice_image.py, render_screenshots.py, verify_certificate.py
tests/          Unit, integration, and headless Qt GUI tests
study/          Raw results of the recorded runs, with the scripts that made them
docs/           methods.md, evaluation.md, claims.md, user_guide.md, figures/, screenshots/
vera.spec       PyInstaller spec producing dist/VERA
```

## Authors & Affiliation

- **Pushpam Raj Satyarthi** — GITAM (Deemed to be University), Visakhapatnam
- **N V Kasturi** — GITAM (Deemed to be University), Visakhapatnam

## How to Cite

See [CITATION.cff](CITATION.cff) or cite as:

```bibtex
@software{satyarthi2026vera,
  author    = {Satyarthi, Pushpam Raj and Kasturi, N V},
  title     = {{VERA: Verified Erasure and Recovery Audit}},
  year      = {2026},
  url       = {https://github.com/pushpam2404/vera},
  note      = {GITAM (Deemed to be University), Visakhapatnam}
}
```

## License

MIT, see [LICENSE](LICENSE). Bundled third-party assets: Fira Sans / Fira Code
fonts (SIL Open Font License, `app/gui/assets/fonts/OFL.txt`) and Lucide icons
(ISC License, `app/gui/assets/icons/LUCIDE_LICENSE.txt`).
