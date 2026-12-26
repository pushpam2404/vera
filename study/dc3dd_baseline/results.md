# dc3dd vs VERA Zero-Fill + Full Read-Back Baseline

Date: `2026-12-07T20:25:25+05:30` | OS: `macOS 27.2.1 (26B131)` | `dc3dd (dc3dd) 7.3.1` | Python: `3.12.16` | VERA standard: `nist_800_88_clear` (`verify_fraction=1.0`) | Warmup: `1` | Repeats: `5` | Total wall time: `248.93 s`

- **dc3dd I/O path**: `/dev/rdiskN (via hdiutil attach -imagekey diskimage-class=CRawDiskImage -nomount)`
- **VERA I/O path**: `/dev/diskN -> /dev/rdiskN via MacOSDeviceBackend.open_raw()`

## Timing & Throughput (decimal MB/s = bytes / 1e6 / s)

| Size | Tool | Phase | Mean (s) | SD (s) | Min (s) | Median (s) | Max (s) | Mean Rate (MB/s) | Median Rate (MB/s) | Verified & Zeroed |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| 16 MiB | dc3dd hwipe | Write | 0.2081 | 0.0027 | 0.2057 | 0.2068 | 0.2110 | 80.65 | 81.14 | yes |
| 16 MiB | dc3dd hwipe | Verify | 0.0001 | 0.0000 | 0.0001 | 0.0001 | 0.0001 | 187319.58 | 182361.04 | yes |
| 16 MiB | dc3dd hwipe | Total (wall) | 0.2152 | 0.0027 | 0.2128 | 0.2141 | 0.2183 | 77.96 | 78.36 | yes |
| 16 MiB | VERA | Write | 0.0043 | 0.0003 | 0.0039 | 0.0043 | 0.0047 | 3883.99 | 3895.34 | yes |
| 16 MiB | VERA | Verify | 0.0133 | 0.0001 | 0.0130 | 0.0133 | 0.0133 | 1266.09 | 1260.69 | yes |
| 16 MiB | VERA | Total (wall) | 0.0423 | 0.0012 | 0.0410 | 0.0424 | 0.0437 | 396.87 | 396.14 | yes |
| 512 MiB | dc3dd hwipe | Write | 2.0564 | 0.0091 | 2.0508 | 2.0517 | 2.0722 | 261.07 | 261.67 | yes |
| 512 MiB | dc3dd hwipe | Verify | 0.9225 | 0.0070 | 0.9174 | 0.9192 | 0.9346 | 581.98 | 584.07 | yes |
| 512 MiB | dc3dd hwipe | Total (wall) | 2.0683 | 0.0088 | 2.0625 | 2.0637 | 2.0835 | 259.57 | 260.14 | yes |
| 512 MiB | VERA | Write | 0.1330 | 0.0058 | 0.1247 | 0.1334 | 0.1407 | 4042.55 | 4024.88 | yes |
| 512 MiB | VERA | Verify | 0.4514 | 0.0075 | 0.4443 | 0.4512 | 0.4629 | 1189.66 | 1189.78 | yes |
| 512 MiB | VERA | Total (wall) | 0.6096 | 0.0062 | 0.6025 | 0.6099 | 0.6181 | 880.82 | 880.22 | yes |
| 2 GiB | dc3dd hwipe | Write | 10.2558 | 2.6736 | 8.5814 | 9.2140 | 14.9855 | 218.36 | 233.07 | yes |
| 2 GiB | dc3dd hwipe | Verify | 4.8972 | 1.1778 | 4.1563 | 4.3324 | 6.9669 | 454.86 | 495.67 | yes |
| 2 GiB | dc3dd hwipe | Total (wall) | 10.2766 | 2.6776 | 8.5957 | 9.2423 | 15.0129 | 217.92 | 232.35 | yes |
| 2 GiB | VERA | Write | 0.6946 | 0.0370 | 0.6687 | 0.6845 | 0.7590 | 3098.31 | 3137.49 | yes |
| 2 GiB | VERA | Verify | 2.4396 | 0.1027 | 2.3474 | 2.4047 | 2.5760 | 881.48 | 893.05 | yes |
| 2 GiB | VERA | Total (wall) | 3.1740 | 0.1371 | 3.0515 | 3.1111 | 3.3834 | 677.58 | 690.27 | yes |

## Verification Capability Matrix

| Capability | dc3dd (`hwipe`) | VERA | Status in This Study |
|---|---|---|---|
| Zero / pattern fill read-back | Yes (hwipe SHA-256 of device vs 00 / pat= / tpat=) | Yes (verify_pass constant mode: is_constant_fill) | Clean 16 MiB zero-fill wipe passed on both (independent zero-check OK); un-overwritten residue cannot be injected under full overwrite — by design (not measured) |
| Random fill exact read-back (recorded seed) | No (hwipe supports zeros or fixed pat=/tpat= only) | Yes (AES-CTR / SHA256-CTR keystream from recorded seed) | by design (not measured) |
| Sampling with statistical bound | No (full-device hash only) | Yes (capacity_aware / target_bound 95% hypergeometric upper bound) | by design (not measured) |
| Post-wipe recovery-engine scan | No | Yes (pytsk3, PhotoRec, PngGapEngine, bulk_extractor) | by design (not measured) |

## Measurement Notes

- `dc3dd` `Write` and `Verify` times are parsed from its `copied (100%)` and `hashed (100%)` log lines; `dc3dd` overlaps/pipelines `hwipe` hashing with writes, so `Verify` can reflect only the post-copy tail while `Total (wall)` captures end-to-end wipe + hash verification.
- `VERA` `Write` (`write_pass` + flush/`F_FULLFSYNC`) and `Verify` (`verify_pass`) are measured via high-resolution `perf_counter` hooks around `open_raw()`, because `drive_eraser.py` rounds `write_s`/`verify_s` to 0.1 s in the audit ledger; `Total (wall)` also includes `diskutil unmountDisk` and `AuditLedger` SQLite appends.

