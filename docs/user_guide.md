# VERA User Guide & Walkthrough

## 1. Introduction & Scope

VERA (*Verified Erasure and Recovery Audit*) combines secure drive erasure,
secure file/folder erasure, and forensic file recovery in one desktop
application. Every action is recorded in a tamper-evident audit log and can be
exported as a PDF/JSON report.

VERA is a **research prototype**, not a certified sanitization or forensic
product. Read [claims.md](claims.md) before relying on it for anything beyond
evaluation. In short:
- Erasure is software overwrite (NIST 800-88 Clear level at most, unless Linux
  firmware Purge is explicitly run). Software overwrite does not guarantee
  physical destruction on SSDs, USB flash drives, or memory cards.
- On internal copy-on-write drives (macOS APFS, Btrfs, ReFS), a file overwrite
  may land on new blocks while older copies remain in snapshots or freed blocks.
- On FAT/exFAT disks, file **contents** are destroyed, while a deleted directory
  entry may still retain most of the original file **name**.
- Recovery results and confidence scores are triage aids, not certified
  findings. **The Recovery page is not an "undo" button** — once a file is
  securely erased by VERA, only external backups can restore it.
- Certificates follow the structure of a BSA 2023 Section 63 certificate, are
  signed with Ed25519, and carry an RFC 3161 TSA checkpoint anchor when online,
  but have not been legally reviewed and have no CA/PKI identity binding.

## 2. Installation & Starting VERA

- **Supported platforms:** Windows 10/11, Linux, and macOS (automated tests run
  on all three in CI; day-to-day development and manual walkthroughs were run on
  macOS; physical-drive erasure has not been tested on any OS — see
  [methods.md](methods.md)).
- **Python:** 3.10–3.13 (CI uses 3.12).

### Setup & Launch

**Windows (PowerShell):**
```powershell
powershell -ExecutionPolicy Bypass -File scripts\tools\setup_env.ps1
.venv\Scripts\python.exe -m app.main
```
PhotoRec is optional on Windows: download *TestDisk & PhotoRec* from
[cgsecurity.org](https://www.cgsecurity.org/wiki/TestDisk_Download) and add the
folder containing `photorec_win.exe` to `PATH`. Start PowerShell as
**Administrator** if you intend to scan or erase a physical drive.

**Linux / macOS:**
```bash
./scripts/tools/setup_env.sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.main
```
Scanning or erasing a **physical** drive requires `sudo` on Linux/macOS; disk
image files need no elevated rights. Keep the terminal window open while using
the app.

### Optional Components

| Component | If missing |
|---|---|
| `pytsk3` | No filesystem-aware recovery; only PhotoRec / PNG gap carving |
| `photorec` | No PhotoRec signature carving; only filesystem-aware / PNG gap recovery |
| `bulk_extractor` | The PII / Metadata Artifacts tab stays empty |
| `python-magic`, `magika` | Classification uses only the built-in signature table (`python-magic` is not installed on Windows by design) |
| `ppdeep` | Fuzzy hash column shows N/A |

The app keeps running when optional dependencies are missing and lists
unavailable engines at the end of a scan.

## 3. Interface Overview

The left sidebar holds six pages grouped under **Dashboard**, **Erase** (Drive
Eraser, File & Folder Eraser), **Recover** (Recovery), and **Evidence** (Audit
Log, Reports). A badge at the bottom reminds you that **Simulation mode** is on
by default. Every long-running job shows a **Progress** card with a status badge
(`Idle`, `Running`, `Done`, `Failed`) and an event log.

| Page | Purpose |
|---|---|
| **Dashboard** | Summary tiles (audit entry count, chain integrity status, PDF report count, last action), module shortcuts, and the 15 most recent audit entries. Reads directly from the real ledger and `reports/` folder (empty on a fresh install). |
| **Drive Eraser** | Wipes a whole drive or disk image. Internal/system drives are always `BLOCKED`. Simulation mode is checked by default (wipes a scratch copy). |
| **File & Folder Eraser** | Securely overwrites, renames, clears extended attributes, and unlinks individual files or folders. |
| **Recovery** | Scans a disk image or attached drive for deleted files and artifacts. Results appear in two tabs: **Recovered Files** and **PII / Metadata Artifacts**. |
| **Audit Log** | Hash-chained record of every action, with **Verify chain integrity**, **Generate certificate (Sec. 63-style)**, and **Export ledger**. |
| **Reports** | Lists generated PDF reports; select one and click **Open PDF**, or double-click it. |

**Cross-platform file picker:** VERA uses Qt's non-native file dialog so the
dialog looks and behaves identically on Windows, Linux, and macOS (showing home
folders and mounted drives in its sidebar, plus a **File name** text box and
**Files of type** filter). Drive Eraser and Recovery filter to disk images
(`.img`, `.dd`, `.dmg`) by default; change **Files of type** to `All files (*)`
if needed. Drives are enumerated when the dialog opens — close and reopen it if
you plug in a drive while it is open.

**Colours & status text:** Blue buttons trigger normal actions, red buttons
erase data, amber notes show warnings. Status is always written in text (for
example `SAFE` / `BLOCKED`), never conveyed by colour alone.

## 4. Safety Model — What VERA Will and Won't Wipe

The Drive Eraser only allows:
1. A disk image file you select (`.img`, `.dd`, `.dmg`), or
2. A drive the OS reports as external/removable.

Your internal system/boot drive is **never** a valid target. It is shown as
`BLOCKED` in the device table and enforced in `app/core/devices/safety.py`
before any write, even outside the GUI.

**Be careful:** any external drive the OS reports as removable *is* allowed,
including one holding important data. The type-to-confirm dialog (**Erase
permanently** stays disabled until you type the exact confirmation token and
tick the checkbox) is the final guard. Double-check the device name and size.

**Simulation mode** (on by default) redirects disk-image erasures to a scratch
copy, leaving the source image untouched. Simulation mode cannot target a real
device; uncheck it explicitly for physical hardware.

## 5. Module Guides

### Drive Eraser

1. Open **Drive Eraser**. Click **Refresh devices** to list attached drives, or
   **Select disk image file...** to pick an image.
2. Select a `SAFE` row in **Targets** (`BLOCKED` rows show the denial reason;
   hover for full text).
3. Choose a wipe standard (Single pass zero, Single pass random, NIST 800-88
   Clear, or DoD 5220.22-M) and verify **Simulation mode** is set as intended.
4. Click **Erase selected target**, type the confirmation token, tick the box,
   and click **Erase permanently**.
5. Progress and per-pass verification appear in **Progress**, and PDF/JSON
   reports are written to `reports/`.

After a real (non-simulation) erase, VERA automatically runs a post-erase
recovery scan against the target and logs `clean` / `clean_sampled` /
`data_found` / `incomplete` / `readback_failed` / `not_performed`. A file PhotoRec
reports whose bytes all equal the wipe's own fill is listed as set aside and not
counted. `clean` means every byte was compared with the fill, either on the drive or
in the local copy VERA scans. `clean_sampled` means only a sample was compared: use
**Full verification**, or free enough disk space for the copy, to get `clean`. A `PASS` verdict means every pass completed and the sampled (or
full, if **Full verification** was enabled) blocks matched the expected zero,
ones, or deterministic keystream bytes. On SSDs, overwrite verification proves
logical sector state, not destruction of wear-leveled physical NAND cells.

Real drives erase at the drive's write speed (e.g. a 64 GB USB stick at
20–30 MB/s takes ~35–55 minutes per pass, and ~3× that for DoD 5220.22-M).

### File & Folder Eraser

1. Open **File & Folder Eraser** and click **Add files...** or **Add folder...**
   (erases contents and removes the folder).
2. Click **Securely erase queue**, type `ERASE FILES` (or `ERASE FOLDER`), tick
   the box, and click **Erase permanently**.
3. If the volume uses copy-on-write, snapshots, journaling, or FAT directory
   entries, an **Erase Complete with Filesystem Warnings** dialog summarizes the
   risks and stores them in the audit log.
4. A report records per-file `PASS`/`FAIL`, bytes overwritten, and extended
   attribute clearing.

What file erasure does **not** remove: APFS snapshots and Time Machine backups,
Volume Shadow Copies, NTFS resident MFT data (<~700–800 bytes) or alternate
data streams, filesystem journal records, Spotlight/QuickLook caches, or cloud
backups.

### Recovery

1. Open **Recovery** and pick a disk image (**Browse image...**) or an attached
   device from the dropdown.
2. Click **Start recovery scan**. Available engines (`pytsk3`, `photorec`,
   `png_gap_carver`, `bulk_extractor`) run in sequence.
3. Inspect **Recovered Files** (name, engine, type, size, 0–100 confidence
   score, fragmentation flag, SHA-256, and `ppdeep` fuzzy hash — skipped for
   files > 4 MiB to keep scans fast) and **PII / Metadata Artifacts**
   (`bulk_extractor` feature files, click a row to preview).
4. Select a recovered file and click **Export selected file...**, or click
   **Generate forensic report** for PDF/JSON output.

How to read recovery results:
- **Confidence** ranks candidates *within a single scan* only; scores are
  uncalibrated heuristics, not probabilities.
- **Fragmented = yes** means PhotoRec or `png_gap_carver` reassembled multiple
  fragments (or a split PNG gap). Open exported files to inspect integrity.
- **PhotoRec vs. pytsk3:** PhotoRec carves by file signature and does not
  recover plain-text files without headers; `pytsk3` can recover plain-text
  files when filesystem directory metadata survives.
- **Evidence handling:** VERA only reads the scan source, but does not enforce
  OS-level read-only locking. Use a hardware write-blocker or a read-only
  forensic image for real evidence.

### Audit Log, Certificates & Reports

- **Verify chain integrity** checks every entry's SHA-256 link, ratcheting HMAC
  tag, and signed head checkpoint. It *detects* tampering after the fact; it
  cannot prevent someone with file and keystore access from rewriting the DB.
- **Generate certificate (Sec. 63-style)** asks for target, operator,
  organization, and wipe status, anchors the checkpoint with DigiCert's RFC 3161
  TSA when online (falling back to `"locally signed only"` when offline), and
  writes an Ed25519-signed JSON certificate with an explicit `limitations` list.
  Verify any certificate offline with:
  ```bash
  .venv/bin/python -m scripts.tools.verify_certificate path/to/certificate.json \
      --ca-file app/config/tsa/digicert_tsa_ca.pem
  ```
- **Export ledger** saves the complete audit log as PDF and JSON in `reports/`
  and logs a `report_export` entry.

## 6. Hands-On Walkthrough: Erase vs. Recover

Practice only on files you have copies of.

### Option A: macOS Disk-Image Exercise (No real drive touched)

1. **Create and attach a 64 MB disk image** in Terminal:
   ```bash
   cd ~/Desktop
   dd if=/dev/zero of=demo.img bs=1m count=64
   hdiutil attach -imagekey diskimage-class=CRawDiskImage -nomount demo.img
   ```
   Note the printed `/dev/diskN` (e.g. `/dev/disk4`; **never** use `disk0`–`disk3`).
2. **Verify and format it** as `DEMOVOL` (`MS-DOS`):
   ```bash
   diskutil list /dev/diskN   # must say "(disk image)" and ~67.1 MB
   diskutil eraseVolume MS-DOS DEMOVOL /dev/diskN
   ```
3. **Disable `.fseventsd` background logging** on the image so macOS does not
   overwrite freed sectors before your scan:
   ```bash
   touch /Volumes/DEMOVOL/.fseventsd/no_log
   diskutil unmount /dev/diskN
   diskutil mount /dev/diskN
   ```
4. **Copy two sample photos onto `/Volumes/DEMOVOL`:**
   ```bash
   cp "/path/to/photo1.png" /Volumes/DEMOVOL/photo1.png
   cp "/path/to/photo2.jpg" /Volumes/DEMOVOL/photo2.jpg
   sync
   ```
5. **Securely erase `photo2.jpg` first** using VERA's **File & Folder Eraser**
   (if macOS denies access to `/Volumes/DEMOVOL`, allow **Removable Volumes**
   under **System Settings → Privacy & Security → Files & Folders → Terminal**).
6. **Delete `photo1.png` normally last** and eject immediately:
   ```bash
   rm /Volumes/DEMOVOL/photo1.png
   sync
   diskutil eject /dev/diskN
   ```
   *(Erasing `photo2` first and deleting `photo1` last prevents VERA's temp
   rename/directory entries from overwriting `photo1`'s header in FAT's first
   free cluster.)*
7. **Scan `~/Desktop/demo.img`** in VERA's **Recovery** page:
   - `_hoto1.png` (`pytsk3`) and `f000….png` (`photorec`) recover `photo1.png`
     byte-exact (confidence `100`).
   - `_hoto2.jpg` / randomized filename (`pytsk3`) shows type `unknown` and low
     confidence (`20`) with random overwritten contents that will not open as an
     image.
8. Clean up with `rm ~/Desktop/demo.img`.

### Option B: Windows / Linux Practice Image (No admin rights needed)

Build a pure-Python 16 MiB FAT16 image containing a deleted copy of any photo
under 15 MB:
```bash
# Linux / macOS:
.venv/bin/python -m scripts.tools.make_practice_image ~/Pictures/holiday.jpg
# Windows:
.venv\Scripts\python.exe -m scripts.tools.make_practice_image "C:\Users\you\Pictures\holiday.jpg"
```
Scan the generated `practice.img` on the **Recovery** page to see `_HOTO1.JPG`
(`pytsk3`) and `f….jpg` (`photorec`, if installed) recover the deleted photo.
(Because this script only creates a normally deleted file, it does not test the
File & Folder Eraser; use a spare FAT32 USB stick and follow the same "erase
photo2 first, Shift+Delete/`rm` photo1 last, do not unplug" order to test both
on Windows/Linux — noting that physical USB runs on Windows/Linux have not been
recorded yet.)

## 7. Troubleshooting & FAQ

- **"unknown wipe standard":** shouldn't occur through the GUI; verify the ID in
  `app/core/erasure/standards/__init__.py`.
- **Recovery finds 0 candidates:** check `engines_unavailable` in the scan log;
  if both `pytsk3` and `photorec` are missing, re-run setup. A genuinely wiped or
  empty image also returns `0`.
- **Device table is empty:** ensure `diskutil` (macOS), `Get-Disk` (Windows
  PowerShell Storage module), or `lsblk` (Linux) is available.
- **"Can't read this device" / "Not enough permissions":** scanning or erasing
  physical drives requires Administrator (Windows) or `sudo` (Linux/macOS);
  disk images do not.
- **Mac `hdiutil` / `DEMOVOL` issues:** use `hdiutil attach` (not `diskutil image
  attach`); quote paths containing spaces; if `photo1` returns as tiny `GZIP`/
  `unknown`, `.fseventsd` or step ordering overwrote its header — recreate
  `demo.img` ensuring step 3 (`no_log`) and step order (erase first, `rm` last).
- **Can VERA permanently sanitize an SSD?** Firmware sanitize (`hdparm` /
  `nvme sanitize`) is implemented for external drives on Linux only and **has
  not been validated on physical hardware**. Software overwrite cannot reach
  wear-leveled or over-provisioned flash cells.
- **Is the certificate legally admissible on its own?** No — it is modelled on
  BSA 2023 Section 63, signed with Ed25519, and optionally RFC 3161 anchored,
  but has not been legally reviewed and has no CA identity binding.
- **Does recovery modify the source?** Engines only open the source for reading,
  but OS-level write-blocking is not enforced — use a write-blocker or read-only
  image for real evidence.
