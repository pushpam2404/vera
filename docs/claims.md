# VERA Claims & Limitations Register

This document states plainly what VERA (*Verified Erasure and Recovery Audit*) does and does not claim. It
exists so the gap between "a standard's procedure is implemented" and
"certified compliant" is never ambiguous to a user, reviewer, or auditor.

**Ground rules we hold ourselves to:**
- We say "implements the procedure of X", never "certified/compliant with X",
  unless an accredited body has certified it. None has.
- Every limitation below is also stated in the reports and certificates the
  tool generates, not only in this document.
- If a feature is simulated, unwired, or untested, we say so.

## Claims Register

| We claim | We do NOT claim |
|---|---|
| Overwrite procedures of NIST SP 800-88 Rev.1 **Clear** and DoD 5220.22-M (3-pass) are implemented and verified by exact read-back (deterministic keystream for random passes, constant fill for zero/ones passes; the `single_pass_zero` and `single_pass_random` standards ran on one physical USB 2.0 stick on macOS, n=1 run each, 2026-12-04/05; the `nist_clear` and `dod` standard ids themselves have not run on hardware) | NIST 800-88 **Purge** or **Destroy**; IEEE 2883 sanitization; any certification; Windows/Linux physical-hardware validation |
| Post-erase verification `verdict="clean"` indicates that every non-`bulk_extractor` engine was installed, completed without crashing or being skipped, and found zero file candidates (if any crashed, were skipped due to cancellation, or were unavailable/not installed with zero candidates, `verdict="incomplete"`, and `engines_crashed`/`engines_skipped`/`engines_unavailable` list them; the GUI now images the target first when `>= size_bytes + 512 MiB` free space is available, then deletes the temporary image — **not yet re-tested on hardware**) | That `"clean"` rules out data invisible to these engines (e.g. flash/FTL remapped blocks, unimplemented formats), or that the new `"incomplete"` / abort / GUI image-then-scan paths have been re-validated on physical USB hardware yet (the earlier 2026-12-04 `/dev/disk4` direct-device runs hit PhotoRec's 600 s timeout before this fix) |
| Overwrites every *logical* sector of the target | Physical destruction of data on SSDs, flash, or copy-on-write filesystems |
| File eraser overwrites content, renames to a random name, clears extended attributes, then unlinks | Removal of every trace: journal entries, snapshots, filesystem free-space remnants, backups, cloud copies |
| The audit log is hash-chained, MAC-tagged, and anchored by an Ed25519-signed head checkpoint; `verify_chain()` detects modified, stripped-tag, truncated, deleted, or reordered entries | That tampering is *impossible* or that the ratchet provides forward security — someone who can read the keystore or fallback key files can rebuild a valid chain and checkpoint |
| Recovered files are SHA-256 hashed at recovery time | Formal forensic certification (ISO/IEC 27037, NIST CFTT), hardware write-blocker enforcement |
| Certificates are *structured after* the BSA 2023 Section 63 certificate and signed with Ed25519 (`scripts/tools/verify_certificate.py` verifies offline) | Legal admissibility, legal review, or PKI identity binding |
| Confidence score ranks candidates within one scan | That the score is a calibrated probability |
| Repeated verification timing on one macOS arm64 host (2026-12-07; 1 warm-up + 5 repeats per cell, 55 runs per size): mean, SD and range per method at 16 MiB, 512 MiB and 2 GiB, with verdicts identical across all repeats (`study/timing_repeats/`, `docs/evaluation.md` 3a) | Timings on other hardware, physical drives or a cold page cache; that the 2 GiB M3 Recovery timings are stable (per-fixture means ran 0.99-3.93x the 2026-12-03 single run and the cause is not identified; a fresh-process re-run of 2 GiB `metadata_only_survivor` took 24.8 +/- 0.4 s over 6 runs against 33-132 s in the long run) |
| On macOS 27.2.1, a zero-fill wipe with full read-back by VERA (`nist_800_88_clear`) completed in less total wall time than `dc3dd 7.3.1` `hwipe` at 16 MiB, 512 MiB and 2 GiB, and every run was independently confirmed all-zero (`study/dc3dd_baseline/`, `docs/evaluation.md` 7) | That VERA is faster than dc3dd in general; that the comparison holds for physical drives (the targets were attached disk images on an SSD), for random-fill wipes, or on Linux or Windows (nwipe was not run); that the totals isolate wipe speed (VERA's wall includes unmount and ledger writes; dc3dd hashes input and output) |

## NIST SP 800-88 Rev.1

| Level | Status | Notes |
|---|---|---|
| **Clear** | Procedure implemented | `app/core/erasure/standards/nist_800_88.py` — one overwrite pass, verified by read-back (`app/core/erasure/verifier.py`). Zero/ones passes check exact constant bytes; random passes write a fresh 32-byte-seeded deterministic keystream (`aes-ctr` via `cryptography`, or `sha256-ctr` fallback) and verify by exact byte comparison (`verification_mode="exact"`), logging the seed and sampled offsets. Verification samples blocks under the `capacity_aware` policy by default (at least 16 blocks; 1% of blocks up to a 131,072-block knee, then square-root growth; raised further if needed so the exact 95% hypergeometric upper bound on unverified blocks is at most 5%). Blocks are the production write chunk (4 MiB), so the bound is in chunks, not sectors, and first/last blocks are not always read. The old 1%-capped-at-512 plan remains available as `legacy_capped`. Every block is read when `verify_fraction=1.0` ("Full verification" in the GUI). Real device writes unmount/offline target volumes via `prepare_for_raw_write()` first and use `/dev/rdiskN` on macOS and cache-flush/fadvise on POSIX. **Hardware evidence (2026-12-04/05, macOS arm64, one 7.75 GB USB 2.0 stick `/dev/disk4`, n=1 run each):** `prepare_for_raw_write()` executed `diskutil unmountDisk disk4` with no mid-run remount; Single Pass Zero (`constant`, `0/58` blocks, ~31 min user-observed) and Single Pass Random (`exact`/`aes-ctr`, `1848/1848` blocks, `0` failures, `37.8 min` write+verify from a user-reported start) passed; a post-replug independent full raw read (`/dev/rdisk4`, `390 s`, `18.94 MiB/s`) matched the H3 keystream byte-for-byte (`7,751,073,792/7,751,073,792` bytes, `0` mismatches), agreeing with the in-app `"exact"` verdict in that run. Windows and Linux physical-hardware raw-write/USB-detection paths remain **untested**. |
| **Purge** | Implemented on Linux for external/removable drives, gated behind explicit double-confirmation and `prepare_for_raw_write()` unmounting; ATA path via `hdparm` two-step Security Erase + `hdparm -I` post-check, NVMe path via `nvme sanitize` + structured `nvme sanitize-log -o json` polling, followed by host-side read-back verification (`post_sanitize_readback`); **not validated against physical hardware**; not available on macOS/Windows (no safe firmware-execution path exists there). | Needs drive-native commands (ATA Secure Erase/Sanitize, NVMe Format/Sanitize). |
| **Destroy** | Not implemented | Physical destruction is outside any software tool's scope. |

## DoD 5220.22-M

Implemented as the classic 3-pass overwrite (0x00, 0xFF, random) in
`app/core/erasure/standards/dod_522022m.py`, with verification after each
pass. DoD 5220.22-M predates flash storage, and the DoD itself no longer
references it as a sanitization method; we include it because many
procurement checklists still ask for it. It is a Clear-equivalent
software overwrite with the same SSD caveat below.

## The SSD / Wear-Leveling Caveat (applies to every overwrite standard)

On an SSD, the flash translation layer (FTL) remaps logical sectors to
physical NAND cells. An OS-level overwrite may land on a *different*
physical cell than the one holding the original data, leaving the original
physically intact and potentially recoverable via chip-off or direct NAND
access. Over-provisioned and retired blocks are never reachable by an
OS-level write at all. This is a property of all overwrite-based wiping on
flash, not a bug specific to this tool.

**This tool does not claim physical-media-level destruction on SSDs,
USB flash drives, or memory cards.** Reports should be read as "logical
erasure with verified overwrite."

TRIM: after a file erase the tool attempts a best-effort `fstrim` on
Linux (needs root). On macOS it does nothing (no safe per-volume TRIM
trigger is available from user space), and on Windows it is not attempted
(NTFS sends TRIM for freed clusters on its own schedule).

## Secure File & Folder Eraser

The SSD caveat applies, and more strongly: copy-on-write filesystems
(APFS, Btrfs, ZFS) write an "overwrite" to new blocks by design, and APFS
local snapshots or Time Machine may retain earlier versions. The tool
detects the filesystem and shows specific warnings (APFS copy-on-write,
NTFS small files resident in the MFT, ext3/ext4 journaling) in the GUI and
the audit entry. Windows adds NTFS Volume Shadow Copy / alternate data
stream warnings, ReFS is treated as copy-on-write, and FAT/exFAT volumes
get a warning that most of the original file name stays recoverable from
the deleted directory entry (seen in our own recovery tests). It **warns only** — it never deletes snapshots or edits
the MFT/journal. Every file-erasure report states that the overwrite is
**best-effort logical erasure**.

Not cleared: filesystem journal entries, directory-entry slack, the
original file name in journal records, macOS Spotlight/QuickLook caches,
backups, and copies in other locations.

## Cryptographic Erase Design Rationale

NIST SP 800-88 Rev. 2 and IEEE 2883-2022 recognise cryptographic erase (key
destruction on an encrypted volume or Self-Encrypting Drive) as a first-class
sanitization technique for flash media. This tool intentionally uses overwrite
plus independent host-side verification rather than offering crypto-erase as a
general wipe method for two reasons:

1. **Not retroactive for plaintext media.** Encrypting an already-populated
   plaintext drive and destroying the key leaves original plaintext blocks
   intact underneath. ITAD and decommissioning targets often hold unencrypted
   legacy data.
2. **Firmware trust opacity.** Hardware SED key handling cannot be inspected
   from host software (Meijer & van Gastel, IEEE S&P 2019). Host-side
   overwrite + deterministic keystream read-back + independent recovery scanning
   provides directly measurable host-interface evidence, within the stated
   flash/FTL limitation above.

## Tamper-Evident Audit Ledger

| Mechanism | What it actually provides | Limitation |
|---|---|---|
| SHA-256 hash chain (`prev_hash` → `entry_hash`) | Detects edited, deleted, or reordered entries | An attacker who rewrites *every* entry from the tampered point onward can produce a self-consistent chain |
| Key-ratcheting HMAC tag per entry (`hmac_auth.py`) | Defence in depth: requires the root key to forge tags, and `verify_chain()` rejects any missing `mac_tag` after a leading legacy untagged prefix | **Not forward-secure as deployed:** the app is both logger and verifier and keeps the root key in the OS keystore (or mode-0600 file fallback under `DATA_DIR`), so anyone who can read that key can regenerate all tags. |
| Ed25519-signed head checkpoint (`checkpoint.py`) | Stores `{entry_count, head_hash, issued_at}` signed with Ed25519 outside SQLite (`keystore.py`) under a per-ledger key `ledger-head-checkpoint:<sha256(resolved db_path)[:16]>` (adopting a legacy `"ledger-head-checkpoint"` item only if signature, count, and head hash match); detects ledger truncation/emptying/deletion at that path and strip-all-and-rewrite attacks, isolates separate ledgers on the same machine, and travels inside exported certificates. Since 2026-12-03 a new checkpoint is only signed if the previous one still matches the ledger, so the next ordinary action can no longer re-sign over a truncation (before this fix it did, which hid the deletion; regression test `test_exporting_a_truncated_ledger_does_not_re_approve_it`) | Same-machine keystore/fallback caveat applies; once tampering is detected the checkpoint stops advancing, so the ledger stays reported as broken until a human investigates; checkpoints are bound per resolved ledger path (moving/copying a `.sqlite3` file to a different path, reinstalling, or moving to a new machine leaves that path without a local keystore checkpoint; the exported certificate copy survives). |
| SQLite triggers blocking `UPDATE`/`DELETE` | Stops accidental edits and edits made through ordinary SQL | Anyone with file access can drop the triggers or edit the file directly. The chain + MAC + checkpoint checks detect tampering after the fact. |
| Whole-ledger PDF/JSON export (`build_ledger_report`) | Exports every entry plus the `verify_chain()` result and checkpoint status; a broken chain is labelled BROKEN, never intact; the export logs itself after taking the snapshot | Same-machine software reporting on itself; not a third-party attestation |
| Trusted timestamping (`timestamping.py`) | **Enabled by default** (`http://timestamp.digicert.com` with bundled `app/config/tsa/digicert_tsa_ca.pem`, DigiCert Trusted Root G4; overridable via `APP_TSA_URL` / `APP_TSA_CA_FILE`). Triggered automatically in the Audit Log GUI before generating a certificate (`AuditLedger.anchor_checkpoint()`). `get_timestamp_token()` validates HTTP `200`, `Content-Type: application/timestamp-reply`, PKIStatus `Granted`/`Granted with modifications`, and SHA-256 message imprint equality; `verify_timestamp_token()` verifies via `openssl ts -verify -CAfile ...` (never accepts unverified/offline tokens). **Verified live 2026-12-03** against `http://timestamp.digicert.com` and verified with `scripts/tools/verify_certificate.py --ca-file app/config/tsa/digicert_tsa_ca.pem` (`scripts/experiments/tsa_live_check.py`). | Proves only that the checkpoint digest existed by the TSA-stated time, **not** who created it; requires network access at certificate generation time (falls back to `status="unavailable"` and "locally signed only" when offline or unreachable); local entry timestamps still come from the system clock. |

"Blockchain & Cybersecurity" theme: this is a single-machine hash chain with
a best-effort external RFC 3161 checkpoint anchor (enabled by default when
online). There is no distributed ledger or consensus.

### Independent Post-Erase Verification

Automatic on real (non-simulation) erases, `run_verified_drive_erase()` logs an
`ACTION_POST_ERASE_VERIFICATION` entry linked directly via `erase_entry_id`,
records per-engine `EngineRun` status (`ran` / `crashed` / `unavailable` / `skipped`),
`check_performed`, `scan_source` (`image` / `device`), `engines_unavailable`,
`engines_crashed`, `engines_skipped`, and an
explicit `verdict` (`clean` / `clean_sampled` / `data_found` / `incomplete` / `readback_failed` / `not_performed`), and
surfaces them in the report and certificate. `clean` means every byte was compared with
the fill (a full read-back, or a full comparison of the local copy that was scanned);
`clean_sampled` means only a sample was. A copy that differs from the fill gives
`readback_failed`. A zero-candidate result is only
`clean` or `clean_sampled` when at least one non-`bulk_extractor` engine ran and **no**
non-`bulk_extractor` engine crashed, was skipped, or was unavailable: if all fail, are skipped, or are unavailable, `verdict` is
`not_performed`; if at least one ran and another crashed, was skipped due to cancellation, or was unavailable (not installed), `verdict` is
`incomplete` (not `clean`). If the erase or its read-back failed (not cancelled) and no file was found, `verdict` is `readback_failed` (added 2026-12-26; shown on image files with an injected no-op writer, `study/readback_failed/`, not on hardware). If the erase itself is cancelled via `cancel_event`, `drive_erase` logs `"result": "CANCELLED"` and the recovery scan is skipped (`verdict="not_performed"`). The GUI passes `image_before_scan=True` (with a
`>= size_bytes + 512 MiB` free-space check, falling back to direct device scan
when space is insufficient, and deleting the temporary image afterward when
`keep_image=False`). The verdict and image-then-scan path is unit/integration/GUI-tested and was
re-run once on hardware: H6 (2026-12-06, `study/hw_rerun/run.py`, sudo): `run_verified_drive_erase()` on the same stick with `single_pass_random`, `verify_fraction=1.0`, `image_before_scan=True` (the GUI path): wipe PASS, `exact` 1,848/1,848 blocks, 0 failures, erase 37.6 min (write 31.0 + verify 6.5), imaging 6.5 min, all four engines `ran` on the image in 94 s (PhotoRec 10 s, bulk_extractor 79 s). PhotoRec carved one false 2,585,449,472-byte `swf` (chance `ZWS` signature at image offset 1,018,387,456) and the verdict was `triage` (a verdict since removed); bulk_extractor 5 hits; ledger chain verified. The abort path has not been run on hardware.
Only file-recovery engines decide the verdict: `bulk_extractor` hits are logged
as `pii_artifacts_found` but excluded, because its email/domain patterns match
random bytes by chance (measured: false hits on every random-filled image of
512 MiB and above; see [evaluation.md](evaluation.md)). A `bulk_extractor`
non-zero exit is recorded as `crashed`, not as "ran, found nothing".
**Random-fill false-positive limitation:** PhotoRec itself can also match a
file signature by chance in uniform random-fill bytes — on 5,000 independent
16 MiB AES-CTR keystream images (`scripts/experiments/photorec_random_fp.py`,
2026-12-03), PhotoRec carved false candidates on `1/5000` images (`0.02%`,
95% Wilson CI `0.00%–0.11%`, type `swf`; an earlier 5,000-trial run hit
`3/5000` / `0.06%`, 95% Wilson CI `0.02%–0.18%`, types `swf` and `diskimage`).
Consequently, each PhotoRec hit is compared with the fill on its own, and one that cannot be
compared, or whose carved copy differs from the scanned source, stays `"data_found"` even after a
full read-back. (Build `0615700` set such hits aside once every byte had matched, and dismissed a
real file that way: `study/unseen_faults/`.) The earlier `"triage"` verdict is gone. If another
file engine crashed, was skipped, or was unavailable, the result is `"incomplete"`.
A PhotoRec hit is compared byte for byte with the wipe's own fill on the
scanned source (`app/core/erasure/fill_check.py`, added 2026-12-26). A hit whose
every carved byte equals the fill is set aside: still listed in the report,
certificate, GUI and ledger, but not counted as a found file. A hit that differs
from the fill after a full match is `data_found`. A hit that cannot be compared
(no offsets, a run starting past the end of the source, read error, no recorded fill, carved
file no longer there) counts as a found file. A PhotoRec run that exits non-zero or writes no readable report
is recorded as `crashed`, and each scan uses a fresh output folder.
On the earlier rule (before ignoring bytes past the image end), only 1 of 11
recorded 1 and 4 GiB hit images was set aside (`study/recheck_replay/`, image
files, not hardware). On the final build (`0615700`, `study/final_build/`), bytes
of a run past the end of the scanned image are ignored and the rest is compared:
all 11 rebuilt 1 and 4 GiB hits plus the rebuilt H6 image (12 of 12) were set
aside (`clean_sampled` after sampled read-back alone, `clean` with the copy
compared). On 100 new 4 GiB random-fill images with fresh seeds, 9 had a hit
(7 `swf`, 1 `wad`, 1 `gpg`) and all 9 were set aside (`clean_sampled`). Three
planted leftovers (a PDF, a half-overwritten BMP, and an end-of-image SWF
claiming more bytes than exist) stayed `data_found` (the end-of-image SWF also
reported `readback_ok=False`). None of these runs used real hardware.
If the local image cannot be made (for example `dd` hits a read error), no scan runs, the
partial image is deleted and the verdict is `not_performed`, or `readback_failed` after a failed
erase (2026-12-26, tested with a stub `dd`, not on hardware). Before that, `dd conv=noerror,sync`
could replace unreadable blocks with zeros and the scan could read `clean`.
**Wrong verdicts found in build `0615700` and fixed on 2026-12-30:** eight new faults chosen by a
separate AI instance got an unsafe verdict in seven cases (five with the default local copy), and
code reviews by two AI tools found more. Now a refused flush fails the erase; a target of unknown or zero
size is refused before any write; a disk image replaced or resized since it was selected gives
`readback_failed`, or `incomplete` if it happens after the read-back; a local copy that changes during
the scan gives `incomplete`; a source `pytsk3` cannot open counts as a crashed engine; `pytsk3` and
`png_gap_carver` no longer report "ran" when they stopped early or hit read errors and found nothing;
a whole PNG seen by `png_gap_carver` is reported. Tests: `tests/unit/test_unfinished_checks.py`.
**Still true:** `clean` means only that every byte compared matched at the time. A drive that reports
a flush it did not do, or data that changes after the last check, is not detected. The replaced and
resized checks work on image files only. `pytsk3` lists deleted files, not live ones, and does not
enter deleted folders. With too little free space for a local copy the drive itself is scanned, and
PhotoRec can skip sectors it cannot read there; `clean` then still needs a full read-back.
**Wrong verdicts still in `v1.3` (`d341fd3`), found on 2026-12-30 and not fixed:** of 32 more faults written
for that build, 11 ended in `clean` against their author's rules (by our own count after the runs, 21 of the 32 were new to us, and 9 of those did).
Five are mistakes in the code: `pytsk3` read errors taken for "no file system"; PhotoRec disappearing during the
scan; two PhotoRec report layouts the parser does not read; and recovered bytes past the end of the drive, which are
ignored. The other six the tool cannot see or does not check: hidden sectors, two drives that swap names before the
first write, a cache that brings old data back later, a target changed during the scan (two faults), and a local
copy changed during the scan with its time stamp put back. In two more runs the tool stopped with an error and gave
no verdict. Details: `docs/evaluation.md`, `study/final_faults/`.

When `image_before_scan=True` (and in `scripts/experiments/erase_study.py`), the target is
first imaged via `dd` and SHA-256 hashed so carving runs against a fixed image
rather than the live device. This still represents same-machine software
checking itself, not a third party.

**Hardware evidence (2026-12-04/05, macOS arm64, one 7.75 GB USB 2.0 stick `/dev/disk4`, n=1 valid study run `run-02`):** On an imaged `single_pass_random` + full-verify run (`37.6 min` erase+verify), all 4 engines ran on both `before.img` and `after.img`: before erase, union exact-SHA-256 recovery was `16/20` ground-truth files (`pytsk3` `9/10` deleted, `0/10` kept; `PhotoRec` `7/10` deleted + `7/10` kept, `0/5` TXT; `png_gap_carver` `0`; `bulk_extractor` `0` GT / `9` artifacts); after erase, `0/20` were recovered by all engines (`verdict="clean"`, `bulk_extractor` `5` random-fill PII artifacts excluded).

**Partial-coverage `"clean"` verdict gap (fixed in code, not yet re-tested on hardware):** Previously (`2026-12-04` `/dev/disk4` direct-device GUI scans), PhotoRec timed out at 600 s and crashed while `pytsk3` and `png_gap_carver` ran, yet `verdict` was `"clean"`. `ScanSummary.erase_verdict` now returns `"incomplete"` when any non-`bulk_extractor` engine crashes, is skipped, or is unavailable (not installed) with zero candidates found, and the GUI now images the target first (`image_before_scan=True`) when disk space permits; this fix is verified by unit tests and **not yet re-tested on hardware**.

## Certificates (BSA 2023 Section 63-style)

The Audit Log page generates a JSON certificate for a chosen target. It
contains operator/organization details, the target's audit entries with
their hashes, whether the audit chain verified at issue time, and an
embedded `limitations` list.

- It is **structured after** the Section 63 certificate. It has not been
  reviewed by a lawyer, and generating it does not make evidence admissible.
- The operator types the wipe status. The tool does not derive it
  automatically, but the underlying audit entries (with PASS/FAIL and the
  standard used) are included so a reviewer can check it.
- In the GUI (`audit_log_view.py`), "Generate certificate" runs
  `AuditLedger.anchor_checkpoint()` in a background `Worker` before building the
  certificate so the embedded `ledger_checkpoint` carries the external RFC 3161
  timestamp token when `http://timestamp.digicert.com` (or `APP_TSA_URL`) is
  reachable. If the TSA is unreachable or disabled (`APP_TSA_URL=""`), the
  certificate is still generated and explicitly states in `limitations` that the
  checkpoint is locally signed only.
- `integrity_digest` (a SHA-384 digest of the certificate) is now signed
  with **Ed25519** (`signature_ed25519`, `public_key_ed25519` — see
  `signing.py`). The private key lives in the OS keystore (same mechanism
  as the ledger's HMAC key above) and never leaves this machine; the
  public key travels inside the certificate, so a reviewer can verify the
  certificate was not altered after signing with no access to this app,
  this machine, or any shared secret. This is **not PKI**: there is no
  certificate authority binding that public key to an operator's or
  organization's identity — it proves integrity since signing, not who
  signed it. If the `cryptography` package is unavailable at generation
  time, the certificate falls back to the old unsigned SHA-384 digest and
  says so explicitly in its own `limitations` list and `signature_algorithm`
  field.

## Advanced File Carving and Recovery — Evidentiary Integrity

- Recovery engines only **read** the source. They do not enforce read-only
  access at the OS level, though — use a hardware write-blocker or a
  read-only image for real evidence.
- Split (two-fragment) files: only PNG can be reassembled, by
  `carve_png_bifragment_gap()`, which accepts a result only if every chunk
  CRC, the compressed image stream and scanline lengths validate. Other
  formats and files in three or more pieces are not reassembled. See
  [methods.md](methods.md) for how `PngGapEngine` is wired into the scan pipeline.
- Measured 2026-12-18 (`scripts/experiments/png_gap_recall.py`, 200 seeds per
  condition, synthetic images only): `PngGapEngine` recovered 1,200/1,200
  two-fragment PNGs (gaps 4 KiB-2 MiB of random, zero or decoy bytes) and
  1,000/1,000 with five interleaved per image; 0/200 for each case outside its
  design (gap > 16 MiB, three fragments, reversed order); 0 false outputs in
  2,200 scans. On public corpora (`scripts/experiments/corpus_eval.py`) it
  recovered 1 file (the braided PNG in CFReDS L5). These are not claims about
  real-disk recall.
- Every candidate is SHA-256 hashed when recovered, and reports carry a
  "do not modify" notice.
- On one physical 7.75 GB USB 2.0 stick on macOS (2026-12-04/05, H5 `run-02`, n=1 valid run), `pytsk3` recovered `9/10` deleted ground-truth files (including both deleted `.txt` files) and `0/10` kept files; `PhotoRec` recovered `7/10` deleted + `7/10` kept (`0/5` `.txt`); neither recovered kept `.txt` (`003`/`011`/`019`) or `gt_000.png` (union `16/20` before erase, `0/20` after).
- The tool has **not** been validated against ISO/IEC 27037 or NIST CFTT.
  Those require process controls (write-blockers, custody procedures,
  examiner qualification) beyond a software tool.

## Summary Against Core Objectives

| Requirement | Status |
|---|---|
| Compliance with data destruction standards | **Partial** — Clear-level overwrite procedures implemented; Purge implemented for external drives on Linux; nothing certified |
| Tamper-resistant reporting | **Implemented as tamper-evident** (detects, does not prevent); HMAC key and certificate signing key now come from the OS keystore, not a hardcoded literal — see the ledger table above for what that does and doesn't change |
| Preserving evidential integrity | **Partial** — hashing and read-only access by convention; no enforced write-blocking, not certified |
| Compliance with forensic standards | **Not claimed** |
| Cross-platform (Windows, Linux, macOS) | **Partial** — the test suite and a real-machine self-check pass on all three in CI; physical-drive raw read/erase, real USB detection, `prepare_for_raw_write()`, and post-erase verification have been tested on **macOS only** (one 7.75 GB USB 2.0 stick, 2026-12-04/05, H1–H5, n=1 run each), and **never** on Windows or Linux physical hardware. Firmware Purge still never run on hardware. Packaged builds: built and self-checked on CI Windows and Linux runners and on a Mac (2026-12-03); not used on a physical Windows PC or Linux desktop |
