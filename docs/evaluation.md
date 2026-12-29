# VERA Evaluation: Benchmarks, Verification Study & Validation

> **Scope and hardware caveat:** Every timing and detection measurement in this
> document was collected on **disk-image files on an internal SSD (macOS APFS /
> OS page cache)**, not on physical HDDs, SSDs, or USB flash drives. No
> physical hardware media, host bus, `/dev/rdiskN` cache bypass, or firmware
> sanitize path was exercised. Blocks not addressable through the host
> interface (remapped, wear-levelled, or over-provisioned flash blocks) were
> not examined. Values shown for `256 GiB` and `1 TB` are exact `coverage.py`
> sampling-plan counts and bounds, not measured I/O runs.

## Measured Environment

- **Latest measurement run:** **2026-12-03** on **Apple M4** (`macOS-27.2.1-arm64-arm-64bit`, 10 cores, 16 GiB RAM, internal SSD)
- **Python:** `3.12.16`
- **Libraries & tools:** `pytsk3`, `PhotoRec 7.2`, `bulk_extractor 2.2.0` (`/opt/homebrew/bin/bulk_extractor`), `libmagic`, `Magika`, `ppdeep`, `cryptography` (`aes-ctr`)
- **Benchmarks harness:** `.venv/bin/python -m scripts.experiments.benchmark` (median of 3 runs, min–max shown)
- **Verification comparison harness:** `.venv/bin/python -m scripts.experiments.compare_verification --sizes 16M,512M,2G --trials 200` (`rng_seed=0` for single-run comparison; `--trials 200` with seeds `0..199` for detection curves; `4,096`-byte blocks)
- **Figure generator:** `.venv/bin/python -m scripts.experiments.plot_detection_threshold` → [`docs/figures/detection_threshold.svg`](figures/detection_threshold.svg) ([PNG](figures/detection_threshold.png))
- **OS coverage:** Only macOS is benchmarked here. The test suite and `scripts/tools/check_platform.py --gui` run on Windows, Linux, and macOS in CI (GitHub-hosted VMs), where timings are not recorded.

### Where Sparseness Was Used (and Why It Never Fakes a Wipe)

- **Fully populated (non-sparse) bytes:** `clean_control_wiped` (100% `aes-ctr` wipe keystream), `encrypted_residue` (100% foreign `aes-ctr` ciphertext), all wiped prefixes of `partial_wipe_*` and `tail_only_survivor`, and all wiped data clusters (`data_offset .. size_bytes`) of `metadata_only_survivor` were streamed to disk as real bytes in 4 MiB chunks.
- **Sparse `0x00` extents (`f.truncate(size_bytes)`):** Used only for legitimately unwiped zero-filled sectors: the unallocated clusters of `positive_control_fat16_plaintext` and `positive_control_unwiped`, and the unwiped zero padding following the planted `467`-byte PDF in the surviving tail of `partial_wipe_*` and `tail_only_survivor`. Reading a sparse hole returns `0x00`, which fails both `shannon_entropy() >= 7.5` (`0.0` bits/byte) and exact keystream comparison (`0x00 != keystream`) and therefore never fakes a clean wipe.

---

# Part I — Benchmarks (`scripts/experiments/benchmark.py`)

Measured on **2026-12-03, Apple M4, macOS 27.2.1, Python 3.12.16**.

## Read This First — What These Numbers Do and Don't Mean

1. **Targets are disk-image files on a fast internal SSD, not physical drives.**
   The numbers measure software overhead. A real USB stick or HDD is capped by
   its own write speed (often 10–100 MB/s), which dominates total wall-clock time.
2. **Erase source images are sparse files** (created with `truncate`), so
   creating the scratch copy in simulation mode is cheaper than for a full
   populated image.
3. **Recovery was measured on tiny, almost-empty FAT images holding one
   deleted text file.** This says nothing about recovery *rate* on real media,
   and scan time on a full multi-GB device is far higher.
4. Three runs on one machine is a small sample — treat these numbers as rough
   indicators, not a statistical characterization.

## Drive Erasure (simulation mode)

Time includes creating the scratch copy, all overwrite passes, and sampled
read-back verification after each pass.

| Standard | Size | Median time (2026-12-03) | Min–max | Median throughput | Verified | Prior (2026-09-17, pre-fix) |
|---|---|---:|---|---:|---|---:|
| Single pass (zero) | 64 MB | 0.08 s | 0.08–0.08 s | 819 MB/s | 3/3 PASS | 0.99 s |
| Single pass (random) | 64 MB | 0.07 s | 0.07–0.11 s | 909 MB/s | 3/3 PASS | 2.42 s |
| NIST 800-88 Clear | 64 MB | 0.08 s | 0.08–0.08 s | 830 MB/s | 3/3 PASS | 0.99 s |
| DoD 5220.22-M (3-pass) | 64 MB | 0.19 s | 0.18–0.19 s | 346 MB/s | 3/3 PASS | 4.36 s |
| Single pass (zero) | 512 MB | 0.59 s | 0.42–0.66 s | 875 MB/s | 3/3 PASS | 1.22 s |
| Single pass (random) | 512 MB | 0.40 s | 0.39–0.42 s | 1,282 MB/s | 3/3 PASS | 3.89 s |
| NIST 800-88 Clear | 512 MB | 0.42 s | 0.42–0.43 s | 1,213 MB/s | 3/3 PASS | 1.21 s |
| DoD 5220.22-M (3-pass) | 512 MB | 1.11 s | 0.96–1.14 s | 461 MB/s | 3/3 PASS | 6.11 s |

Observations:
- Removing unconditional `shannon_entropy()` from `constant`/`exact` verification
  (Part II §2) and using AES-CTR keystreams reduced 512 MB NIST 800-88 Clear
  from `1.21 s` to `0.42 s` and 512 MB DoD 5220.22-M from `6.11 s` to `1.11 s`.
  (In the 2026-09-17 baseline, an earlier run 1 before partial-write fixes
  measured `1.95–11.44 s`.)
- DoD 5220.22-M runs three passes (`0x00`, `0xFF`, `random`) and three
  verifications, so it takes ~2.6× single-pass time.
- **Real-device estimate (not measured):** throughput is capped by the device.
  For a 64 GB USB stick writing at 25 MB/s, one pass takes about 43 minutes,
  and DoD 5220.22-M about 2 hours 10 minutes.

## File & Folder Eraser (1 overwrite pass)

Measured on **2026-12-03, Apple M4, macOS 27.2.1, Python 3.12.16**:

| Scenario | Median time | Min–max | Per file | All PASS | Prior (2026-09-17) | Before `statfs` caching |
|---|---:|---|---|---|---:|---:|
| 100 files × 64 KB | 0.04 s | 0.04–0.08 s | ~0.4 ms | yes | 0.05 s | 23.37 s (~0.23 s/file) |
| 10 files × 10 MB | 0.32 s | 0.32–0.33 s | ~32 ms | yes | 0.34 s | 3.05 s |

**Fixed performance issue:** small files used to cost ~0.23 s each because the
tool spawned `df`, `stat`, `diskutil`, and `tmutil listlocalsnapshots` per file.
Detection now uses `statfs` (macOS) / `GetVolumeInformationW` (Windows) and is
cached per volume.

## Recovery Scan (`benchmark.py`)

FAT images built with `tests/fixtures/make_test_image.py` (`hdiutil`/`diskutil`),
each holding one kept file and one deleted 55-byte text file. Each engine is
timed on its own, including hashing, classification, and scoring. Measured
**2026-12-03, Apple M4, macOS 27.2.1, Python 3.12.16**:

| Image | Engine | Median time | Min–max | Candidates | Deleted file recovered byte-exact | Prior (2026-09-17) |
|---|---|---:|---|---:|---|---:|
| 32 MB | `pytsk3` | 0.01 s | 0.01–0.03 s | 2 | **3/3** | 0.01 s |
| 32 MB | `PhotoRec` | 0.09 s | 0.09–0.10 s | 3 | **0/3** | 0.08 s |
| 128 MB | `pytsk3` | 0.02 s | 0.01–0.02 s | 2 | **3/3** | 0.02 s |
| 128 MB | `PhotoRec` | 0.33 s | 0.31–0.36 s | 3 | **0/3** | 0.28 s |

Honest reading of this table:
- **Only `pytsk3` recovered the deleted plain-text file** because the FAT
  directory entry still exists. PhotoRec does not carve plain text (no file
  signature), returning only a large blob and two small gzip-signature
  fragments. **Carving without filesystem metadata is therefore not
  demonstrated by this fixture.** (A practice image built with
  `scripts/tools/make_practice_image.py` holding a deleted 10 MB JPEG was
  recovered byte-exact by *both* `pytsk3` and PhotoRec, though its FAT entry
  still existed too.)
- PhotoRec time scales with image size (`0.09 s` → `0.33 s` for 4× data) as a
  sector scan; `pytsk3` stays near-constant because it reads filesystem
  metadata.
- Nothing here measures recovery rate on real, used, fragmented, or damaged
  media.

## Bug Found by Benchmarking, Classification, Resources & Untested Scope

- **`ppdeep` 4 MiB cap (fixed 2026-09-17):** `ppdeep` is pure Python and spent
  10–60+ minutes on a single ~32 MB blob carved by PhotoRec. Fuzzy hashing is
  now skipped for files over 4 MiB (`"skipped (>4 MiB)"`), keeping SHA-256
  for all files. Trade-off: files > 4 MiB have no similarity hash.
- **Classification & confidence scoring:** accuracy has **not** been measured on
  any real corpus (only 7 unit tests on synthetic JPEG data; no precision or
  recall numbers). Confidence weights (`+40` header, `+25` footer, `-10`
  expected footer missing, `+10` non-zero size, `+10` contiguous, `-15`
  fragmented, `+15` cross-engine agreement) are hand-chosen heuristics to rank
  candidates within one scan. Magika's own published accuracy applies to Magika,
  not VERA (VERA uses Magika only when the built-in signature table returns
  `"unknown"` and Magika's score exceeds `0.8`).
- **Resource usage:** not profiled. Erasure writes in 4 MiB chunks and `pytsk3`
  reads in 1 MiB chunks; Magika model load time/memory is unmeasured.
- **Not benchmarked:** physical HDD/SSD/USB/SD targets; images > 512 MB
  (benchmark drive erase) or > 128 MB (benchmark recovery); Linux/Windows
  timings; GUI responsiveness under load.

---

# Part II — Verification Comparison Study (`scripts/experiments/compare_verification.py`)

Measured on **2026-12-03, Apple M4, macOS 27.2.1, Python 3.12.16** after
renaming negative-control seeds to `vera-experiment-wipe-seed-0001` /
`vera-foreign-aes-ctr-key--0002` and PDF messages to `VERA ...` (`467` bytes).

## 1. Capacity-Aware Sampling Policy vs. Legacy 512-Block Cap

Previously, `verify_pass()` used `VERIFY_SAMPLE_MAX_BLOCKS = 512` (`legacy_capped`), so the sampled fraction collapsed as capacity grew (`0.977%` at 16 MiB → `0.391%` at 512 MiB → `0.098%` at 2 GiB → `0.0002%` at 1 TB) and the 95% upper bound stagnated around `~0.583%` (reaching `1,424,304` possibly-dirty blocks at 1 TB).

The default **`capacity_aware`** policy (`app/core/erasure/verifier.py`, `resolve_sampling_plan()`) combines:
1. **A statistical bound floor via `coverage.required_samples_for_bound()`:** By default `target_upper_bound = 0.05` (`5%` at `95%` confidence; `0.0` maps to full verification). This eliminates the `7.18%` bound at 16 MiB (`4 KiB`) and `15.6–16.8%` bounds at `block_size = CHUNK_SIZE (4 MiB)`.
2. **Linear `1%` scaling up to `VERIFY_SAMPLE_KNEE_BLOCKS = 131,072` blocks (`512 MiB` at `4 KiB`)**, followed by **square-root scaling** `ceil(k_knee * sqrt(n / N_knee))` above the knee.
3. **Full verification (`verify_fraction=1.0`, `sampling_policy="full"`, or `target_upper_bound=0.0`)** remains the **only** path that produces `coverage_upper_bound == 0.0`.
4. **Explicit audit visibility:** Every pass in `VerificationResult`, the `drive_erase` audit payload, `build_drive_erase_report()`, and the JSON certificate records `sampling_policy`, `target_upper_bound`, `sampled_fraction`, and `coverage_upper_bound`.

### Before vs. After Across Capacities (`clean_control_wiped`, `block_size = 4,096`)

Measured **2026-12-03, Apple M4, macOS 27.2.1, Python 3.12.16**:

| Capacity | Total Blocks (`n`) | Legacy `k` (`frac`, 95% bound, wall-clock*) | `capacity_aware` `k` (`frac`, 95% bound, wall-clock) | Uncapped `1%` `proportional` `k` (`frac`, 95% bound, wall-clock) |
|---|---:|---|---|---|
| **16 MiB** (measured) | 4,096 | `40` (`0.977%`, `7.178%`, `0.35 ms`) | **`58`** (`1.416%`, **`4.980%`**, `0.56 ms`) | `41` (`1.001%`, `7.007%`, `0.27 ms`) |
| **512 MiB** (measured) | 131,072 | `512` (`0.391%`, `0.582%`, `3.33 ms`) | **`1,311`** (`1.000%`, **`0.227%`**, `8.31 ms`) | `1,311` (`1.000%`, `0.227%`, `6.77 ms`) |
| **2 GiB** (measured) | 524,288 | `512` (`0.098%`, `0.583%`, `3.48 ms`) | **`2,622`** (`0.500%`, **`0.114%`**, `19.17 ms`) | `5,243` (`1.000%`, `0.057%`, `40.08 ms`) |
| **256 GiB** (computed) | 67,108,864 | `512` (`0.0008%`, `0.583%`, *n/m*) | **`29,659`** (`0.044%`, **`0.010%`**, *n/m*) | `671,089` (`1.000%`, `0.0004%`, *n/m*) |
| **1 TB** (computed) | 244,140,625 | `512` (`0.0002%`, `0.583%`, *n/m*) | **`56,569`** (`0.023%`, **`0.005%`**, *n/m*) | `2,441,407` (`1.000%`, `0.0001%`, *n/m*) |

*\*Historical pre-`shannon_entropy()`-fix `legacy_capped` timings on `clean_control_wiped` were `2.83 ms` (16 MiB), `33.20 ms` (512 MiB), and `35.67 ms` (2 GiB).*

**Where the knee matters (`capacity_aware` vs. uncapped `1%`):**
In page cache at `2 GiB`, `capacity_aware` (`2,622` blocks = `10.2 MiB`, `19.17 ms`) and `1%` (`5,243` blocks = `20.5 MiB`, `40.08 ms`) are both fast. On **uncached physical media at `256 GiB–1 TB`**, uncapped `1%` at `1 TB` (`4 KiB` blocks) issues **2.44 million random 4 KiB reads (`9.3 GiB`)**, taking ~4.5 hours at ~150 random IOPS on a spinning HDD. Transitioning from `1%` to `sqrt(n)` at `131,072` blocks caps a `1 TB` sample to `56,569` seeks (~43× fewer seeks) while keeping the 95% bound at `0.005%`.

**Default `CHUNK_SIZE` (`4 MiB`) behavior (`drive_eraser.py`):**
Measured **2026-12-03**: at `block_size = 4 MiB`, `capacity_aware` checks `4/4` (`100%`, bound `0.000%`, `5.67 ms`) at `16 MiB`; `44/128` (`34.375%`, bound `4.688%`, `61.21 ms`) at `512 MiB` (vs. `16/128` / `15.625%` under legacy); and `55/512` (`10.742%`, bound `4.883%`, `93.57 ms`) at `2 GiB` (vs. `16/512` / `16.797%` under legacy).

---

## 2. Removing Unconditional `shannon_entropy()` in `exact` and `constant` Modes

`verify_pass()` skips pure-Python `shannon_entropy()` (`collections.Counter`) in `constant` and `exact` modes unless `compute_entropy=True` is requested. Comparing the historical pre-fix 2 GiB measurements (`shannon_entropy()` run on every block) against the **2026-12-03** post-fix measurements:

| Measurement (2 GiB, `block_size = 4,096`, `524,288` blocks) | Pre-fix (`shannon_entropy` unconditional) | Current (**2026-12-03**) | Speedup |
|---|---:|---:|---:|
| **11-fixture 2 GiB mean** (`M2 Exact Full`, `compare_verification.py`) | `43.06 s` (`49.9 MB/s` aggregate) | **`2.83 s`** (**`758.8 MB/s`** aggregate) | **15.2×** |
| **`clean_control_wiped` 2 GiB** (`M2 Exact Full`) | `50.07 s` (`42.90 MB/s`) | **`2.60 s`** (**`824.6 MB/s`**) | **19.2×** |
| **`M2 Exact Sampled` vs. `M1 Sampled Entropy` at 2 GiB** (`k = 2,622`) | `42.39 ms` vs `78.48 ms` (`k = 512`) | **`19.45 ms` vs `183.81 ms`** (`k = 2,622`) | **9.5× faster than M1** |

Checking **`2,622` blocks** under `capacity_aware` (`19.45 ms` mean, `14.6 ms` on `clean_control_wiped`) is faster than checking `512` blocks was prior to the fix (`42.39 ms` mean).

---

## 3. Throughput Summary & `M3 Recovery` Early-Exit Caveat

The single-run numbers below (2026-12-03) are kept as the pre/post-fix reference; section 3a has the repeated numbers.

Measured **2026-12-03, Apple M4, macOS 27.2.1, Python 3.12.16** (`pytsk3`, `PhotoRec 7.2`, and `bulk_extractor 2.2.0` all `status="ran"` on all `33/33` scans). Throughput is decimal **MB/s** (`bytes_processed / 10^6 / elapsed_s`): `bytes_read = k * 4,096` for sampled methods (`M1`, `M2 Sampled`), and full image `size_bytes` for `M2 Full` / `M3`.

> **Important caveat on `M3 Recovery` throughput:** Without `bulk_extractor` (measured in an earlier baseline), `pytsk3` exits immediately when no filesystem header exists and `PhotoRec` scans in C without extracting files on clean images (`1,231 ms` / `1,744.8 MB/s` on `clean_control_wiped` at 2 GiB vs. `4,284 ms` / `501.3 MB/s` when extracting a single PDF). With `bulk_extractor 2.2.0` enabled, `M3` scans the full stream (`25.5 s` / `84.1 MB/s` on `clean_control_wiped` at 2 GiB). **M3's cost on a densely populated disk image (many directories, fragments, reassembly, SHA-256 + `ppdeep`) remains unmeasured.**

| Image Size | Method | `samples_checked` (`sampled_fraction`) | Wall-Clock Mean (Min–Max) | Aggregate rate (`MB/s`, total bytes / total time) | Notes |
|---|---|---:|---:|---:|---|
| **16 MiB** | M1 Sampled Entropy | 58 (`1.416%`) | 14.25 ms (3.86–75.02 ms) | 16.7 MB/s | Single `shannon_entropy()` pass per block |
| **16 MiB** | M2 Exact (`capacity_aware`) | 58 (`1.416%`) | 1.23 ms (0.48–7.43 ms) | 193.1 MB/s | `<= 5%` 95% bound (`4.980%`) |
| **16 MiB** | M2 Exact (`100%`) | 4,096 (`100.000%`) | 23.79 ms (20.30–29.71 ms) | 705.2 MB/s | Full read-back + AES-CTR |
| **16 MiB** | M3 Recovery (`pytsk3` + `PhotoRec` + `bulk_extractor`) | full stream / early-exit | 415.91 ms (345.80–679.12 ms) | 40.3 MB/s | Subprocess startup + `bulk_extractor` |
| **512 MiB** | M1 Sampled Entropy | 1,311 (`1.000%`) | 90.09 ms (82.63–104.84 ms) | 59.6 MB/s | CPU-bound by Python `Counter` |
| **512 MiB** | M2 Exact (`capacity_aware`) | 1,311 (`1.000%`) | 9.33 ms (7.20–12.60 ms) | 575.5 MB/s | **~9.7×** faster than M1 (`0.227%` bound) |
| **512 MiB** | M2 Exact (`100%`) | 131,072 (`100.000%`) | 705.37 ms (655.02–818.86 ms) | 761.1 MB/s | Full read-back + AES-CTR |
| **512 MiB** | M3 Recovery (`pytsk3` + `PhotoRec` + `bulk_extractor`) | full stream / sparse early-exit | 4.98 s (0.89–6.16 s) | 107.8 MB/s | `894 ms` on sparse FAT16 vs `~6.0 s` on full-stream images |
| **2 GiB** | M1 Sampled Entropy | 2,622 (`0.500%`) | 183.81 ms (165.33–216.30 ms) | 58.4 MB/s | CPU-bound by Python `Counter` |
| **2 GiB** | M2 Exact (`capacity_aware`) | 2,622 (`0.500%`) | 19.45 ms (14.34–27.95 ms) | 552.2 MB/s | **9.5×** faster than M1 (`0.114%` bound) |
| **2 GiB** | M2 Exact (`100%`) | 524,288 (`100.000%`) | **2.83 s** (2.58–3.30 s) | **758.8 MB/s** | **15.2×** faster than pre-fix (`49.9 MB/s`) |
| **2 GiB** | M3 Recovery (`pytsk3` + `PhotoRec` + `bulk_extractor`) | full stream / sparse early-exit | 20.49 s (3.05–26.26 s) | 104.8 MB/s | `3.05 s` on sparse FAT16 vs `~25.5 s` on full-stream images |

### 3a. Repeated Timing (2026-12-07; 1 warm-up + 5 repeats per cell)

Command: `.venv/bin/python -m scripts.experiments.compare_verification --sizes 16M,512M,2G --warmup 1 --repeats 5 --out-dir study/timing_repeats`

Outputs: `study/timing_repeats/comparison_results.json` and `comparison_results.md`. Environment: **macOS 27.2.1 (arm64), Python 3.12.16**. Total wall time: **62 min** (`3,723.82 s`). Each size has 11 fixtures x 5 repeats = 55 timed runs per method. Values are mean +- sample SD (min-max) over those 55 runs. Rate is decimal MB/s = bytes per run / mean time (bytes read for the sampled methods, full image size for `M2 Full` and `M3`).

| Size | Method | Mean +- SD (min-max) | Rate (MB/s) |
|---|---|---|---:|
| 16 MiB | M1 Sampled Entropy (`1.416%`) | 4.004 +- 0.260 ms (3.621-4.693) | 59.3 |
| 16 MiB | M2 Exact Sampled (`1.416%`) | 0.535 +- 0.071 ms (0.447-0.641) | 444.4 |
| 16 MiB | M2 Exact Full (`100%`) | 20.544 +- 0.973 ms (19.646-24.407) | 816.6 |
| 16 MiB | M3 Recovery | 393.55 +- 57.80 ms (335.91-561.44) | 42.6 |
| 512 MiB | M1 Sampled Entropy (`1.000%`) | 93.435 +- 11.741 ms (79.721-122.757) | 57.5 |
| 512 MiB | M2 Exact Sampled (`1.000%`) | 8.890 +- 2.748 ms (6.480-13.782) | 604.0 |
| 512 MiB | M2 Exact Full (`100%`) | 667.402 +- 32.800 ms (626.842-749.205) | 804.4 |
| 512 MiB | M3 Recovery | 6.567 +- 2.866 s (0.896-9.545) | 81.8 |
| 2 GiB | M1 Sampled Entropy (`0.500%`) | 227.836 +- 63.411 ms (159.129-394.561) | 47.1 |
| 2 GiB | M2 Exact Sampled (`0.500%`) | 23.548 +- 8.989 ms (13.306-41.004) | 456.1 |
| 2 GiB | M2 Exact Full (`100%`) | 2.952 +- 0.490 s (2.540-4.732) | 727.5 |
| 2 GiB | M3 Recovery | 38.007 +- 27.328 s (2.781-132.281) | 56.5 |

**Verdicts were identical across all repeats** at every size (`all_repeats_consistent: true`).

**M3 drift caveat (2 GiB).** The 2 GiB `M3 Recovery` runs were slower than the 2026-12-03 single run in section 3. Per-fixture 2 GiB M3 means ran 0.99-3.93x that single run (about 1.0x for the two early-exit positive controls, 1.16-3.93x for the nine full-stream fixtures) (for example `clean_control_wiped`: 25.5 s in the single run, 36.5-43.5 s across the repeats). `metadata_only_survivor` took 33.4, 132.3, 112.4, 113.5 and 96.6 s over its five 2 GiB repeats, which is why the 2 GiB M3 SD is 27.328 s. The cause is not isolated: `pmset` recorded no thermal warning for the run. Each repeat gets a fresh scan directory, so scratch does not build up. A later fresh-process re-run of that one cell (2026-12-07, 1 untimed + 6 timed, nothing else running) took 24.8 +/- 0.4 s (24.4-25.5 s), so the 97-132 s repeats came from conditions late in the long run, not from M3 itself; the cause is still not identified. Treat the 2 GiB M3 means as unstable on this host; the 55-run M3 medians are 0.372 s (16 MiB), 7.947 s (512 MiB) and 32.473 s (2 GiB).

---

## 4. Side-by-Side Comparison by Size (`capacity_aware` Default)

Measured **2026-12-03, Apple M4, macOS 27.2.1, Python 3.12.16** (`rng_seed=0`).
`M3` recovery counts shown are `pytsk3 / PhotoRec` (the engines that decide
`ScanSummary.erase_verdict`; `bulk_extractor 2.2.0` wall-clock time is included
in the `M3` total, and its findings are analysed in Section 5a).

### 4a. 512 MiB Run (`131,072` blocks of 4 KiB; `k = 1,311` = `1.000%` sampled)

| Case | Surviving (Dirty Blocks) | M1 Entropy (`1.000%`) | M2 Exact (`1.000%`) | M2 Exact (`100%`) | M3 Recovery (`pytsk3` / `PhotoRec`) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.00% (131,072) | DIRTY (104.8 ms) | DIRTY (12.5 ms) | DIRTY (764.6 ms, 702.2 MB/s) | DIRTY (`1` / `0`, 894 ms) | no |
| `positive_control_unwiped` | 100.00% (131,072) | DIRTY (104.3 ms) | DIRTY (12.6 ms) | DIRTY (772.0 ms, 695.4 MB/s) | DIRTY (`1` / `1`, 1,402 ms) | no |
| `clean_control_wiped` | 0.00% (0) | CLEAN (85.5 ms) | CLEAN (7.4 ms) | CLEAN (655.0 ms, 819.6 MB/s) | CLEAN (`0` / `0`, 6,033 ms) | no |
| **`encrypted_residue`** (Case 1) | 100.00% (131,072) | **CLEAN** (83.6 ms) | **DIRTY** (12.3 ms) | **DIRTY** (818.9 ms, 655.6 MB/s) | **CLEAN** (`0` / `0`, 6,042 ms) | **YES (M1/M3 vs M2)** |
| `partial_wipe_50pct` | 50.00% (65,536) | DIRTY (99.2 ms) | DIRTY (12.2 ms) | DIRTY (713.2 ms, 752.8 MB/s) | DIRTY (`0` / `1`, 3,883 ms) | no |
| `partial_wipe_10pct` | 10.00% (13,107) | DIRTY (90.8 ms) | DIRTY (8.8 ms) | DIRTY (748.2 ms, 717.6 MB/s) | DIRTY (`0` / `1`, 6,037 ms) | no |
| `partial_wipe_1pct` | 1.00% (1,311) | DIRTY (86.5 ms) | DIRTY (7.7 ms) | DIRTY (658.8 ms, 814.9 MB/s) | DIRTY (`0` / `1`, 6,090 ms) | no |
| **`partial_wipe_0_1pct`** | 0.10% (131) | **CLEAN** (82.6 ms) | **CLEAN** (7.4 ms) | **DIRTY** (657.1 ms, 817.0 MB/s) | **DIRTY** (`0` / `1`, 6,041 ms) | **YES (Sampled vs Full/M3)** |
| **`partial_wipe_0_05pct`** | 0.05% (66) | **CLEAN** (84.4 ms) | **CLEAN** (7.2 ms) | **DIRTY** (657.4 ms, 816.7 MB/s) | **DIRTY** (`0` / `1`, 6,126 ms) | **YES (Sampled vs Full/M3)** |
| **`tail_only_survivor`** (8 KiB) | 0.0015% (2) | **CLEAN** (84.7 ms) | **CLEAN** (7.2 ms) | **DIRTY** (655.4 ms, 819.1 MB/s) | **DIRTY** (`0` / `1`, 6,119 ms) | **YES (Sampled vs Full/M3)** |
| `metadata_only_survivor` | 0.0282% (37) | DIRTY* (84.5 ms) | DIRTY* (7.2 ms) | DIRTY (658.5 ms, 815.3 MB/s) | DIRTY (`1` / `0`, 6,165 ms) | no* (missed in 64.5% of 200 draws) |

### 4b. 2 GiB Run (`524,288` blocks of 4 KiB; `k = 2,622` = `0.500%` sampled)

| Case | Surviving (Dirty Blocks) | M1 Entropy (`0.500%`) | M2 Exact (`0.500%`) | M2 Exact (`100%`) | M3 Recovery (`pytsk3` / `PhotoRec`) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.00% (524,288) | DIRTY (201.7 ms) | DIRTY (26.4 ms) | DIRTY (3,260.0 ms, 658.7 MB/s) | DIRTY (`1` / `0`, 3,049 ms) | no |
| `positive_control_unwiped` | 100.00% (524,288) | DIRTY (213.0 ms) | DIRTY (26.2 ms) | DIRTY (3,157.7 ms, 680.1 MB/s) | DIRTY (`1` / `1`, 4,870 ms) | no |
| `clean_control_wiped` | 0.00% (0) | CLEAN (170.7 ms) | CLEAN (14.6 ms) | CLEAN (2,604.4 ms, 824.6 MB/s) | CLEAN (`0` / `0`, 25,530 ms) | no |
| **`encrypted_residue`** (Case 1) | 100.00% (524,288) | **CLEAN** (169.2 ms) | **DIRTY** (27.8 ms) | **DIRTY** (3,301.1 ms, 650.5 MB/s) | **CLEAN** (`0` / `0`, 25,438 ms) | **YES (M1/M3 vs M2)** |
| `partial_wipe_50pct` | 50.00% (262,144) | DIRTY (216.3 ms) | DIRTY (27.9 ms) | DIRTY (3,014.2 ms, 712.5 MB/s) | DIRTY (`0` / `1`, 15,566 ms) | no |
| `partial_wipe_10pct` | 10.00% (52,429) | DIRTY (174.3 ms) | DIRTY (16.5 ms) | DIRTY (2,641.1 ms, 813.1 MB/s) | DIRTY (`0` / `1`, 23,050 ms) | no |
| `partial_wipe_1pct` | 1.00% (5,243) | DIRTY (194.6 ms) | DIRTY (16.4 ms) | DIRTY (2,703.3 ms, 794.4 MB/s) | DIRTY (`0` / `1`, 26,262 ms) | no |
| `partial_wipe_0_1pct` | 0.10% (524) | DIRTY (169.5 ms) | DIRTY (14.7 ms) | DIRTY (2,630.4 ms, 816.4 MB/s) | DIRTY (`0` / `1`, 25,533 ms) | no |
| `partial_wipe_0_05pct` | 0.05% (262) | DIRTY (171.0 ms) | DIRTY (14.6 ms) | DIRTY (2,649.8 ms, 810.4 MB/s) | DIRTY (`0` / `1`, 26,202 ms) | no |
| **`tail_only_survivor`** (8 KiB) | 0.0004% (2) | **CLEAN** (176.3 ms) | **CLEAN** (14.3 ms) | **DIRTY** (2,582.1 ms, 831.7 MB/s) | **DIRTY** (`0` / `1`, 25,120 ms) | **YES (Sampled vs Full/M3)** |
| `metadata_only_survivor` | 0.0177% (93) | DIRTY* (165.3 ms) | DIRTY* (14.4 ms) | DIRTY (2,607.4 ms, 823.6 MB/s) | DIRTY (`1` / `0`, 24,822 ms) | no* (missed in 58.0% of 200 draws) |

### 4c. 16 MiB Baseline (`4,096` blocks of 4 KiB; `k = 58` = `1.416%` sampled)

| Case | Surviving (Dirty Blocks) | M1 Entropy (`1.416%`) | M2 Exact (`1.416%`) | M2 Exact (`100%`) | M3 Recovery (`pytsk3` / `PhotoRec`) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.00% (4,096) | DIRTY (44.9 ms) | DIRTY (7.4 ms) | DIRTY (28.3 ms, 592.6 MB/s) | DIRTY (`1` / `0`, 679 ms) | no |
| `positive_control_unwiped` | 100.00% (4,096) | DIRTY (75.0 ms) | DIRTY (1.0 ms) | DIRTY (29.7 ms, 564.6 MB/s) | DIRTY (`1` / `1`, 560 ms) | no |
| `clean_control_wiped` | 0.00% (0) | CLEAN (4.2 ms) | CLEAN (0.5 ms) | CLEAN (23.5 ms, 713.4 MB/s) | CLEAN (`0` / `0`, 362 ms) | no |
| **`encrypted_residue`** (Case 1) | 100.00% (4,096) | **CLEAN** (4.0 ms) | **DIRTY** (0.7 ms) | **DIRTY** (23.6 ms, 711.5 MB/s) | **CLEAN** (`0` / `0`, 368 ms) | **YES (M1/M3 vs M2)** |
| `partial_wipe_50pct` | 50.00% (2,048) | DIRTY (4.3 ms) | DIRTY (0.7 ms) | DIRTY (23.6 ms, 711.3 MB/s) | DIRTY (`0` / `1`, 407 ms) | no |
| `partial_wipe_10pct` | 10.01% (410) | DIRTY (4.1 ms) | DIRTY (0.6 ms) | DIRTY (24.9 ms, 673.2 MB/s) | DIRTY (`0` / `1`, 358 ms) | no |
| **`partial_wipe_1pct`** | 1.00% (41) | **CLEAN** (3.9 ms) | **CLEAN** (0.5 ms) | **DIRTY** (23.9 ms, 700.9 MB/s) | **DIRTY** (`0` / `1`, 400 ms) | **YES (Sampled vs Full/M3)** |
| **`partial_wipe_0_1pct`** | 0.10% (4) | **CLEAN** (4.2 ms) | **CLEAN** (0.5 ms) | **DIRTY** (21.5 ms, 781.5 MB/s) | **DIRTY** (`0` / `1`, 362 ms) | **YES (Sampled vs Full/M3)** |
| **`partial_wipe_0_05pct`** | 0.05% (2) | **CLEAN** (4.2 ms) | **CLEAN** (0.6 ms) | **DIRTY** (21.2 ms, 790.5 MB/s) | **DIRTY** (`0` / `1`, 377 ms) | **YES (Sampled vs Full/M3)** |
| **`tail_only_survivor`** (8 KiB) | 0.05% (2) | **CLEAN** (4.1 ms) | **CLEAN** (0.5 ms) | **DIRTY** (21.1 ms, 796.0 MB/s) | **DIRTY** (`0` / `1`, 346 ms) | **YES (Sampled vs Full/M3)** |
| `metadata_only_survivor` | 0.32% (13) | DIRTY* (3.9 ms) | DIRTY* (0.5 ms) | DIRTY (20.3 ms, 826.3 MB/s) | DIRTY (`1` / `0`, 356 ms) | no* (missed in 85.0% of 200 draws) |

*\*Note on `metadata_only_survivor` (`rng_seed=0`):* Draw `0` happened to hit the intact FAT16 header; across 200 independent draws under `capacity_aware`, sampled verification missed the header `85.0%` (16 MiB), `64.5%` (512 MiB), and `58.0%` (2 GiB) of the time.

---

## 5. Detection-Threshold Curve Across 16 MiB, 512 MiB, and 2 GiB (Old vs. New Policy)

![Detection probability vs. surviving unwiped fraction](figures/detection_threshold.svg)

*Figure: Reproducible SVG ([`detection_threshold.svg`](figures/detection_threshold.svg), [PNG](figures/detection_threshold.png)) regenerated on **2026-12-03** via `.venv/bin/python -m scripts.experiments.plot_detection_threshold`. Across `50%` to `0.05%` partial wipes (`200` Monte Carlo trials per point, `4 KiB` blocks), replacing `legacy_capped` (`k=512` at 2 GiB) with `capacity_aware` (`k=58` at 16 MiB, `k=1,311` at 512 MiB, `k=2,622` at 2 GiB) raises `2 GiB` detection from `45.0%` → **`93.5%`** at `0.1%` dirty and from `26.5%` → **`74.5%`** at `0.05%` dirty.*

| Case | 16 MiB `capacity_aware` (`k=58`, `1.416%`) Emp. / Anal. | 512 MiB `capacity_aware` (`k=1,311`, `1.000%`) Emp. / Anal. | 2 GiB `legacy_capped` (`k=512`, `0.098%`) Emp. / Anal. | 2 GiB `capacity_aware` (`k=2,622`, `0.500%`) Emp. / Anal. | M2 Full (`100%`) | M3 `PhotoRec` / `pytsk3` |
|---|---:|---:|---:|---:|---|---|
| `partial_wipe_50pct` | **200/200 (100.0%)** / 100.0% | **200/200 (100.0%)** / 100.0% | 200/200 (100.0%) / 100.0% | **200/200 (100.0%)** / 100.0% | DIRTY | `1` / `0` |
| `partial_wipe_10pct` | **199/200 (99.5%)** / 99.8% | **200/200 (100.0%)** / 100.0% | 200/200 (100.0%) / 100.0% | **200/200 (100.0%)** / 100.0% | DIRTY | `1` / `0` |
| `partial_wipe_1pct` | **85/200 (42.5%)** / 44.4% | **200/200 (100.0%)** / 100.0% | 198/200 (99.0%) / 99.4% | **200/200 (100.0%)** / 100.0% | DIRTY | `1` / `0` |
| `partial_wipe_0_1pct` | **12/200 (6.0%)** / 5.5% | **151/200 (75.5%)** / 73.2% | 90/200 (45.0%) / 40.1% | **187/200 (93.5%)** / 92.8% | DIRTY | `1` / `0` |
| `partial_wipe_0_05pct` | **8/200 (4.0%)** / 2.8% | **105/200 (52.5%)** / 48.5% | 53/200 (26.5%) / 22.6% | **149/200 (74.5%)** / 73.1% | DIRTY | `1` / `0` |
| `tail_only_survivor` (8 KiB) | **8/200 (4.0%)** / 2.8% | **4/200 (2.0%)** / 2.0% | 1/200 (0.5%) / 0.2% | **3/200 (1.5%)** / 1.0% | DIRTY (`2` blks) | `1` / `0` |
| `metadata_only_survivor` | **30/200 (15.0%)** / 16.9% | **71/200 (35.5%)** / 31.1% | 23/200 (11.5%) / 8.7% | **84/200 (42.0%)** / 37.3% | DIRTY (`13/37/93` blks) | `0` / `1` |

*Independent-seed check (**2026-12-06**, `study/indep_seeds/run.py`): the table above reuses `Random(0..199)` for every fixture at a size, so its cells are correlated. Re-running the 200 trials with `Random(f"{case}/{size}/{i}")` (policy not in the seed, so 2 GiB legacy stays nested) put 9 of the 14 non-saturated `capacity_aware` cells above the analytical value and 5 below (mean +0.84 pp, two-sided sign test p = 0.42); 27/28 analytical values fell inside the 200-trial 95% Wilson CI (16 MiB `partial_wipe_10pct`: 198/200 vs 99.8%); and a full read-back counted exactly the nominal dirty blocks in every fixture. The earlier +1.49 pp excess came from shared draws, not a sampler bias.*

**Observed limitations of Method 3 (`pytsk3` + `PhotoRec`) and sampling:**
- **Signature dependence:** On `partial_wipe_*` and `tail_only_survivor`, the FAT16 header is wiped so `pytsk3` returns `0`; `PhotoRec` carves the `467`-byte `%PDF-1.4` fixture down to `0.0004%` (`8 KiB` on `2 GiB`). On `positive_control_fat16_plaintext`, `PhotoRec` returns `0` (does not carve plain text) while `pytsk3` returns `1`. Unindexed, non-signatured residual blocks are only reliably caught by **M2 Full (`verify_fraction=1.0`)**.
- **Fixed-size residue scaling:** Under sublinear `sqrt(n)` growth above `512 MiB`, a fixed-size `8 KiB` residue (`2` blocks) shrinks as a fraction of the drive (`2/131,072` → `2/524,288`), so sampled detection of fixed-byte tails (`1.5%` at `2 GiB`) remains low without `M3` carving or `M2 Full`.

### 5a. Measured `bulk_extractor 2.2.0` Blind Spots & Verdict Separation

Across all `33/33` fixture scans (`16 MiB`, `512 MiB`, `2 GiB` in the **2026-12-03** run with `vera-*` seeds, and a prior run with `sih149-*` seeds):
- When PII *is* present: rebuilt on **2026-12-26** as a 16 MiB FAT16 image with made-up emails, URLs and phone numbers in one kept and one deleted file, `bulk_extractor 2.2.0` wrote `10` non-empty text files (`email`, `domain`, `telephone`, `url`, their histograms, `email_domain_histogram` and `url_services`; `study/bulk_pii_control/`).
- On synthetic non-PII fixtures, `bulk_extractor 2.2.0` exhibited two false-positive mechanisms:
  1. **Accidental regex collisions in uniform random AES-CTR streams:** With the `vera-foreign-aes-ctr-key--0002` stream (`encrypted_residue`), `bulk_extractor` produced **`5`** feature files (`email`/`domain` regex matches) at `16 MiB`, `512 MiB`, and `2 GiB` (`verdict_including_bulk_extractor = DIRTY`), while `vera-experiment-wipe-seed-0001` (`clean_control_wiped`) produced `0` hits (under the prior `sih149-*` seed, `clean_control_wiped` triggered `5` hits at `512 MiB` and `2 GiB`).
  2. **Repeated all-zero `16 MiB` pages (`duplicates.txt`):** `positive_control_fat16_plaintext`, `positive_control_unwiped`, `partial_wipe_50pct`, and `partial_wipe_10pct` each triggered `1` hit (`duplicates.txt`) at `512 MiB` and `2 GiB`.
- **Verdict rule (`ScanSummary.erase_verdict`):** Only file-recovery engines (`pytsk3`, `PhotoRec`, `PngGapEngine`) decide `CLEAN`/`DIRTY` for post-erase verification and `compare_verification.py`'s `M3` column; `bulk_extractor` artifacts remain logged as `pii_artifacts_found` without flipping `erase_verdict`. Thus `clean_control_wiped` and `encrypted_residue` both evaluate to `M3 = CLEAN` (`encrypted_residue` remains the blind spot only M2 exact keystream comparison catches), while all 9 fixtures with recoverable data evaluate to `M3 = DIRTY`.

### 5b. Measured `PhotoRec 7.2` Random-Fill False-Positive Rate

Measured **2026-12-03** on **Apple M4** (`macOS-27.2.1-arm64-arm-64bit`, `arm64`, Python `3.12.16`, `PhotoRec 7.2` at `/opt/homebrew/bin/photorec`) across independent `16 MiB` images filled with fresh `32`-byte-seeded `aes-ctr` keystream (`scripts/experiments/photorec_random_fp.py`):

- **Pooled across all four runs:** **`5/11,100`** images (`0.045%`, 95% Wilson CI: **`0.02%–0.11%`**) produced `>= 1` carved candidate. This pooled rate is the headline figure; the runs below are replicates, listed in the order they were recorded where known.
- Earlier `5,000`-trial run (`87.10 s`): **`3/5000`** (`0.06%`, 95% Wilson CI: `0.02%–0.18%`), carving `swf` (`2` candidates across `2/5000` images) and `diskimage` (`1` candidate across `1/5000` images).
- Later `5,000`-trial run (`.venv/bin/python -m scripts.experiments.photorec_random_fp --trials 5000`, `89.03 s`): **`1/5000`** (`0.02%`, 95% Wilson CI: `0.00%–0.11%`), carving `swf` (`1` candidate).
- `1,000`-trial run (`16.96 s`): **`1/1000`** (`0.1%`, 95% Wilson CI: `0.0%–0.6%`), carving `swf` (`1` candidate). Order relative to the other runs not recorded.
- Default `100`-trial run (`.venv/bin/python -m scripts.experiments.photorec_random_fp`, `1.59 s`): `0/100` (`0.00%`, 95% Wilson CI: `0.00%–3.70%`). Order not recorded.
- **Cause of the `swf` hits (checked 2026-12-26):** `PhotoRec 7.2` accepts a `ZWS` header with a version byte of 13 to 50 and two trivial length checks (`src/file_swf.c`, `header_check_swfz`). On random 512-byte sectors that predicts about 3.2 `swf` hits over these `11,100` images (`4` recorded), and about 9.3 over the 200 images of 1 and 4 GiB in the later large-image run (`6` seen, all `ZWS`; `study/swf_cause/`).
- **Operational implication:** Because `PhotoRec` decides `erase_verdict`, a genuinely clean random-fill wipe (such as DoD 5220.22-M pass 3) can occasionally receive a false `"data_found"` verdict when random keystream bytes happen to match a carved signature (reproduced end-to-end in `erase_study.py::run_study()` with seed `ca74c55aebb0af9735696d4b82621468aeaba20325164c1b6499bf65f1d377f6`, yielding `erase_ok=True` and `after_scan.verdict="data_found"` with `photorec` `candidates_found=1`; re-run 2026-12-03 on commit `cf6651d`, where the study uses the app's `erase_verdict`, with the same result and `bulk_extractor` `candidates_found=0`). Exact keystream verification (`verification_mode="exact"`) remains the authoritative proof for random passes, while `tests/integration/test_erase_study.py::test_erase_study_end_to_end_on_disk_image` passes a verified-clean fixed seed (`b"vera-experiment-wipe-seed-0001"`).

---

## 6. Statistical Coverage Bounds (`app/core/erasure/coverage.py`)

Exact finite-population hypergeometric 95% upper confidence bounds when `0` of `k` sampled blocks retain data out of `n` addressable blocks (partial sampling with `k < n` is clamped to at least `1` unexamined block, so only `k == n` full verification returns `0.0%`):

| Policy / Regime | Total Blocks (`n`) | Sampled (`k`) | Actual `sampled_fraction` | 95% Upper Bound (%) | Max Possible Dirty Blocks |
|---|---:|---:|---:|---:|---:|
| `legacy_capped` (16 MiB @ 4 KiB) | 4,096 | 40 | 0.977% | 7.178% | 294 |
| `legacy_capped` (512 MiB @ 4 KiB) | 131,072 | 512 | 0.391% | 0.582% | 763 |
| `legacy_capped` (2 GiB @ 4 KiB) | 524,288 | 512 | 0.098% | 0.583% | 3,057 |
| `legacy_capped` (1 TB @ 4 KiB) | 244,140,625 | 512 | 0.0002% | 0.583% | 1,424,304 |
| **`capacity_aware` (16 MiB @ 4 KiB)** | 4,096 | 58 | 1.416% | **4.980%** | 204 |
| **`capacity_aware` (512 MiB @ 4 KiB)** | 131,072 | 1,311 | 1.000% | **0.227%** | 297 |
| **`capacity_aware` (2 GiB @ 4 KiB)** | 524,288 | 2,622 | 0.500% | **0.114%** | 597 |
| **`capacity_aware` (256 GiB @ 4 KiB)** | 67,108,864 | 29,659 | 0.044% | **0.010%** | 6,776 |
| **`capacity_aware` (1 TB @ 4 KiB)** | 244,140,625 | 56,569 | 0.023% | **0.005%** | 12,927 |
| **`capacity_aware` (2 GiB @ 4 MiB)** | 512 | 55 | 10.742% | **4.883%** | 25 |
| **Full verification (`verify_fraction=1.0`)** | 4,096 | 4,096 | 100.000% | **0.000%** | 0 |

---

# Part III — Validation & Test Coverage

## 7. External Wiper Baseline: dc3dd 7.3.1 (2026-12-07)

Command: `.venv/bin/python -m scripts.experiments.dc3dd_baseline --sizes 16M,512M,2G --warmup 1 --repeats 5`

Outputs: `study/dc3dd_baseline/results.json` and `results.md`. Environment: **macOS 27.2.1 (26B131), dc3dd 7.3.1 (Homebrew), Python 3.12.16**. Total wall time: 248.93 s.

**Setup**
- Each size is a random-filled image attached with `hdiutil attach -imagekey diskimage-class=CRawDiskImage -nomount`, which exposes it as a raw device. This works without sudo. dc3dd 7.3.1 refuses regular files, so the image must be a device.
- dc3dd: `hwipe=/dev/rdiskN hash=sha256 bufsz=4194304` (zero fill, then hash read-back).
- VERA: `run_drive_erase` with the `nist_800_88_clear` standard, `verify_fraction=1.0`, constant-mode verification, through `/dev/diskN`, with `open_raw` on `/dev/rdiskN`.
- After every run, an independent all-zero check of the target. Every run verified and confirmed all-zero.

**Total (wall), seconds**: mean +- SD (min-max), 5 timed runs after 1 warm-up

| Size | dc3dd `hwipe` | VERA |
|---|---|---|
| 16 MiB | 0.2152 +- 0.0027 (0.2128-0.2183) | 0.0423 +- 0.0012 (0.0410-0.0437) |
| 512 MiB | 2.0683 +- 0.0088 (2.0625-2.0835) | 0.6096 +- 0.0062 (0.6025-0.6181) |
| 2 GiB | 10.2766 +- 2.6776 (8.5957-15.0129) | 3.1740 +- 0.1371 (3.0515-3.3834) |

**Capability matrix** (from `results.md`)

| Capability | dc3dd (`hwipe`) | VERA | Status in This Study |
|---|---|---|---|
| Zero / pattern fill read-back | Yes (hwipe SHA-256 of device vs 00 / pat= / tpat=) | Yes (verify_pass constant mode: is_constant_fill) | Clean 16 MiB zero-fill wipe passed on both (independent zero-check OK); un-overwritten residue cannot be injected under full overwrite — by design (not measured) |
| Random fill exact read-back (recorded seed) | No (hwipe supports zeros or fixed pat=/tpat= only) | Yes (AES-CTR / SHA256-CTR keystream from recorded seed) | by design (not measured) |
| Sampling with statistical bound | No (full-device hash only) | Yes (capacity_aware / target_bound 95% hypergeometric upper bound) | by design (not measured) |
| Post-wipe recovery-engine scan | No | Yes (pytsk3, PhotoRec, PngGapEngine, bulk_extractor) | by design (not measured) |

**Fairness caveats**
- Not the same work: dc3dd hashes the input pattern and the output; VERA compares bytes.
- VERA's wall time includes `diskutil unmountDisk` and the audit-ledger SQLite appends.
- dc3dd's verify phase is only the post-copy tail (its hashing is pipelined with the writes), so only the total wall times are compared.
- The targets were attached disk images on the host's SSD, not physical drives. No USB stick was used.
- 5 timed runs per cell, on one machine, in one session.
- nwipe was not run: it is Linux-only and needs a block device.

## Test Strategy Overview

Three layers, plus a platform self-check:
- **Unit tests** (`tests/unit/`) — synthetic data, in-memory/file-fallback
  keystore mocks, and recorded tool output (`Get-Disk` JSON, `lsblk -J`), no
  real hardware writes.
- **Integration tests** (`tests/integration/`) — real disk images and the real
  `pytsk3`/PhotoRec/`PngGapEngine` engines (`hdiutil`/`diskutil` on macOS,
  skipped elsewhere; pure-Python FAT16 fixtures on all three OSes), plus
  negative-control verification and `erase_study.py`.
- **GUI tests** (`tests/gui/`) — pytest-qt with `QT_QPA_PLATFORM=offscreen`
  and hermetic ledger/keystore stubs.
- **`scripts/tools/check_platform.py --gui`** — lists real disks on the host,
  confirms the running OS disk is `BLOCKED` and no internal disk is allowed,
  detects the filesystem, and builds `MainWindow` headless without writing to
  any device.

```bash
.venv/bin/python -m pytest tests/ -q        # Windows: .venv\Scripts\python.exe -m pytest tests\ -q
.venv/bin/python -m scripts.tools.check_platform --gui
```

## Continuous Integration & Latest Runs

- `.github/workflows/tests.yml` runs pytest + `scripts/tools/check_platform.py --gui`
  on `windows-latest`, `ubuntu-latest`, and `macos-latest` (Python 3.12), plus
  renders UI screenshots as workflow artifacts (`vera-screenshots-<os>`).
- `.github/workflows/build.yml` builds `vera.spec` with PyInstaller on all
  three OSes and runs `VERA --self-check`.
- **CI VM caveat:** GitHub-hosted runners are virtual machines (e.g., "Msft
  Virtual Disk"). Self-checks verify system-disk and internal-disk blocking on
  Windows, Linux, and macOS VMs, **not** physical USB detection or physical raw
  read/erase.
- **Latest local macOS run (2026-12-03, Apple M4, Python 3.12.16):** `206 passed`
  (unit, integration, and GUI suites, including the migration tests in
  `tests/unit/test_migration.py` and the seeded erase-study tests). Prior CI run on the 189-test
  suite: Windows 177 passed + 12 skipped, Linux 188 passed + 1 skipped.

## What the Tests Cover

- **Safety & backends:** deny-list-first target classification (`test_safety.py`),
  Windows `Get-Disk` JSON parsing / PowerShell 5.1 & 7 `BusType` / Admin check
  / `Set-Disk` offline-online error handling (`test_backend_windows.py`),
  Linux `lsblk -J` string/bool flags & LVM/LUKS/swap checks
  (`test_backend_linux.py`), `prepare_for_raw_write()` across backends.
- **Erasure & verification:** constant/exact/entropy modes, `shannon_entropy()`
  skip optimization, `aes-ctr` & `sha256-ctr` deterministic keystreams,
  hypergeometric coverage bounds (`test_coverage.py`), `capacity_aware` vs
  `legacy_capped` sampling, negative-control fixtures (`test_negative_controls.py`),
  simulation-mode drive erase (`test_drive_erase_simulation.py`), post-erase
  verification & `image_before_scan` (`test_post_erase_verification.py`,
  `test_erase_study.py`), file erasure + filesystem warnings (`test_file_eraser.py`,
  `test_platform_helpers.py`), mocked ATA/NVMe firmware sanitize (`test_firmware_sanitize.py`).
- **Recovery:** `pytsk3` + PhotoRec FAT16/FAT recovery (`test_recovery_pipeline.py`,
  `test_recovery_pipeline_portable.py`, `test_practice_image_script.py`),
  pure-Python PNG bifragment gap carving (`test_png_gap_engine.py`,
  `test_reassembly_gap_carving.py`), classification & heuristic confidence
  scoring (`test_recovery_classification.py`).
- **Audit, keystore & certificates:** hash chain + ratcheting HMAC + contiguous
  untagged-prefix rule + truncation detection (`test_audit_ledger.py`),
  keystore fallback & legacy migration (`test_audit_keystore.py`,
  `test_migration.py`), Ed25519 signing & offline verification (`test_audit_signing.py`,
  `test_certificate.py`), RFC 3161 TSA client/verifier (`test_timestamping.py`),
  ledger PDF/JSON export (`test_ledger_export.py`).
- **GUI smoke:** page ordering, navigation, simulation default & toggle notes,
  typed-token confirm dialog, `png_gap_carver` table display, non-native Qt
  dialogs, scroll behavior, certificate generation worker & TSA fallback, ledger
  export worker (`tests/gui/test_gui_smoke.py`).

## What the Tests Do NOT Cover

| Component | Coverage gap |
|---|---|
| Real physical drives | One 7.75 GB USB 2.0 stick on macOS (H1-H6, 2026-12-04 to 06, `study/h-notes.txt`, `study/hw_rerun/`). No HDD, SSD, NVMe drive or SD card, and no Windows or Linux hardware. |
| Firmware sanitize (Purge) | `hdparm` / `nvme` subprocesses are unit-tested with mocks only; never executed on physical hardware. |
| Linux and Windows desktops / real USB | Enumeration & system-disk blocking run on CI VMs; USB detection and physical raw I/O (including Windows `Set-Disk` offline/online) have never run on real hardware; GUI never viewed on a physical Windows or Linux desktop. |
| Large / damaged / non-FAT media | Recovery is only validated on small synthetic FAT/FAT16 images (<= 32 MiB) and synthetic bifragmented PNG images; never tested on NTFS/ext4/exFAT/APFS recovery or formatted volumes. Public carving corpora without a filesystem (DFRWS 2006, NIST CFReDS L0-L5) were run on 2026-12-18 (see below); corpora with a filesystem were not. |
| Non-PNG fragmented carving | `carve_bifragment_gap()` supports PNG only; non-PNG bifragment gap carving returns `None`. |
| TestDisk partition recovery | `TestDiskEngine` is not wired into the scan service or GUI. |
| GUI full flows | Smoke tests cover navigation, confirm gating, and certificate/export workers; file-picker user interactions and end-to-end real erases from the GUI are not automated. |
| `bulk_extractor` in CI | Optional binary; not installed on Windows/Ubuntu CI test jobs by default. Measured locally on macOS (`bulk_extractor 2.2.0`). |

## Recovery Validation — Honest Scope

The automated recovery ground truth covers: (1) deleted plain-text and JPEG/PDF
files on small synthetic FAT/FAT16 images recovered byte-exact by `pytsk3`
(and by `PhotoRec` for PDF/JPEG), and (2) synthetic bifragmented PNG images
recovered byte-exact by `PngGapEngine`, and (3) since 2026-12-18 the public
carving corpora below. VERA has **not** been evaluated on corpora with a
filesystem, for precision, or on aged, overwritten, or damaged physical media.

## Public Carving Corpora and PNG Carver Recall (2026-12-18, macOS arm64)

`scripts/experiments/corpus_eval.py` (results in `study/corpus_eval/`; the images themselves are not in the repository)
ran the default engines on DFRWS 2006 (49,999,872 B, 32 files, 17 fragmented;
raw MD5 `bd09d612fc8b3f92662b98f9456f2ada`) and NIST CFReDS `L0_Graphic`-`L5_Graphic`
(6-7 graphics files each). None has a filesystem. A file counts as recovered when an
output is SHA-256-identical; whole-file outputs with trailing bytes are counted separately.

| Image | Layout | PhotoRec exact (+padded) | PngGapEngine | pytsk3 |
|---|---|---|---|---|
| DFRWS 2006 | 15 contiguous / 17 fragmented | 14/32: 12/15 contiguous, 2/17 fragmented | 0 | 0 |
| L0, L1 | whole | 4/6 (6/6) each | 0 | 0 |
| L2 | out-of-order fragments | 0/6 | 0 | 0 |
| L3 | missing fragments (unrecoverable by design) | 0/6 | 0 | 0 |
| L4 | nested | 3/7 (4/7) | 0 | 0 |
| L5 | braided | 0/6 | 1/6 (the PNG) | 0 |

Re-run 2026-12-26 (`study/corpus_eval_fix/{brew,libjpeg,nojpeg}/`) after removing
`PhotoRecEngine`'s overwrite of fragmented outputs with a sector-padded rebuild; the
table is the Homebrew build (no libjpeg). The same PhotoRec 7.2 source built with
libjpeg-turbo 3.2.1 (`study/photorec_libjpeg/`) gave DFRWS 16/32 (4/17 fragmented;
partial-prefix matches fell from 23 to 20) and L4 4/7 (5/7); a no-libjpeg build of
that source matched the Homebrew counts.

Further runs the same day: random-fill false hits with larger images (`study/false_hit_size/`,
RAM disk, fresh seeds) 3/100 at 1 GiB and 8/100 at 4 GiB; one extra control with 1% of
the image left as mid-stream zlib data (`study/compressed_leftover/`) read CLEAN under M1
and M3 and DIRTY under both M2 variants at 16 MiB, 512 MiB and 2 GiB.

Wipe check: one `aes-ctr` pass with fixed seed `vera-experiment-wipe-seed-0001` over a
copy of each image; M1, M2 Sampled, M2 Full and M3 all returned CLEAN on the seven wiped
copies and DIRTY on the seven originals.

`scripts/experiments/png_gap_recall.py` (200 seeds per condition, 16 MiB AES-CTR
backgrounds, 24 MiB for the large gap, 1,000 generated PNGs of 8.4-992.6 KiB cut at a
random 4 KiB boundary): 1,200/1,200 two-fragment PNGs recovered for gaps of 1/8/64/512
clusters and zero or decoy gap fill; 1,000/1,000 with five interleaved PNGs per image;
0/200 each for gap > 16 MiB, three fragments, and reversed order; contiguous PNGs skipped
(200/200, no duplicates); 0 false outputs and 0 exceptions in 2,200 scans. Reproduced
once with identical counts.

## Manual Test Checklist (real hardware: done only in part, on one USB stick on macOS, H1-H6)

Run on a spare USB drive with no needed data (Administrator on Windows, `sudo`
on Linux/macOS):

- [ ] Plug in a spare USB drive; confirm Drive Eraser lists it as `SAFE` and all internal disks as `BLOCKED`.
- [ ] Run a real (non-simulation) single-pass erase on the USB drive; confirm verification passes.
- [ ] Confirm automatic post-erase recovery returns `clean` (`0` candidates) without crashing.
- [ ] Reformat the drive, add and delete a known photo, scan, and confirm recovery.
- [ ] Open **Audit Log**: confirm all actions appear and **Verify chain integrity** reports intact.
- [ ] Generate a JSON certificate and verify it offline with `scripts/tools/verify_certificate.py`.
- [ ] Open every generated PDF and inspect formatting.

## Safety Guard-Rail Checks

- Erasing the system/boot drive is blocked in `app/core/devices/safety.py` (`test_safety.py`).
- `run_drive_erase()` raises `ConfirmationRequiredError` unless `user_confirmed=True`.
- Simulation mode against a real device raises `SimulationModeMismatchError` before opening the device.
- Windows raw writes are refused without Administrator privileges (tested with a stubbed privilege check).
- Firmware sanitize refuses non-removable targets and refuses ATA drives reporting Security Freeze Lock or unknown security state (mocked).

## Byte comparison of PhotoRec hits (2026-12-26, disk images only)

**Earlier rule (`study/recheck_replay/`):** The 11 recorded false hits on 1 and
4 GiB random-fill images, each replayed with a sampled and a full read-back: 1 hit
set aside (a 20-byte `php`, verdicts became `clean`); the other 10 carved runs
end 6,144 to 24,064 bytes past the image, so they could not be compared and the
verdict stayed `data_found` (sampled) or `triage` (full, a verdict since
removed). Image rebuilt from the H6 seed, full read-back: the 2,585,449,472-byte
`swf` hit was set aside.

**Final rule (`study/final_build/`, commit `0615700`, disk images only):**
Bytes past the end of the scanned image are ignored and the in-bounds bytes are
compared with the recorded fill. Replaying all 11 recorded 1 and 4 GiB hits plus
the rebuilt H6 image (12 images, both sampled direct `S` and sampled with the
local copy compared `C`): all 12 were set aside (`clean_sampled` for `S`, `clean`
for `C`). On 100 new 4 GiB random-fill images with fresh seeds (`hits_new.json`,
sampled direct `S`), 9 produced a hit (7 `swf`, 1 `wad`, 1 `gpg`) and all 9
matched the keystream and were set aside (`clean_sampled`). Three planted
leftovers at 2 GiB (a PDF, a half-overwritten BMP, and a tail SWF claiming more
bytes than exist) stayed `data_found` (with `readback_ok=False` also reported
beside `data_found` for the tail SWF).

## Fault-injection matrix and final-build controls (2026-12-26, disk images only)

`study/final_build/`. Frozen build `C` (`0615700`) compared against build `A`
(`8a79ea2`, 4 Dec, before USB runs H1–H5) and build `B` (`78a47c5`, 25 Dec) on
512 MiB images (`faults_A.json`, `faults_B.json`, `faults_C.json`):

- Build `A` failed open (`clean`) on 9 of the 10 faults it supported (all except
  `all_engines_crash`, which returned `not_performed`; `A` lacked cancellation).
- Build `B` failed open (`clean`) on 7 of 11 faults (`photorec_exit1`,
  `photorec_no_report`, `old_reports`, `writes_dropped`, `copy_read_error`,
  `leftover_missed`, and `leftover_missed_copy`).
- Build `C` (`0615700`) returned the safe verdict on all 11 faults, as written
  in `PLAN.txt` before the run; the cancel fault was first injected too early and was
  corrected and rerun (`incomplete`, `not_performed`, `data_found`, `readback_failed`, or
  `clean_sampled` for the missed leftover without a copy).

Fourteen controls at 512 MiB (`controls_512.json`) and 2 GiB
(`controls_2048.json`) with 4 MiB chunks agreed across modes `S`, `C` and `F`
except `interior_headerless_64k` under `S`: `clean_sampled` at 512 MiB (sample
missed the chunk) and `readback_failed` at 2 GiB (sample hit the chunk); `C` and
`F` returned `readback_failed` at both sizes.

Zero-fill controls (`zero.json`, `single_pass_zero`): complete wipes of 1, 2
and 4 GiB produced zero PhotoRec hits (`clean_sampled` under `S`; `clean` under
`C` and `F` at 2 GiB). At 2 GiB with `C` or `F`, a planted PDF returned
`data_found`, a headerless leftover returned `readback_failed`, and dropped
writes returned `readback_failed`.

Independent-seed sampling sweeps (`indep_seeds/`): this build always reads the
first and last blocks, so the default sample caught every case in 200 of 200 trials. Counting
only the blocks drawn at random (`draws_only/`) gives the same counts as
`study/indep_seeds/` and `study/rev1_baseline/interior.json` in every cell.
The compressed-leftover control (`compressed_checks/`) and the Rev. 1 sampler (`rev1/`)
were repeated too, with the same verdicts and counts.

Single checks (`checks/16M`, `checks/512M`, `checks/2G`), interior 2-block check (`interior_checks/`),
and public-corpus runs (`corpus_brew/`, `corpus_libjpeg/`) were also repeated
on `0615700` with consistent results (DFRWS 2006 exact recall 14/32 with
Homebrew PhotoRec, 16/32 with libjpeg-turbo; `png_gap_carver` added 1 exact L5
file; all 7 wiped public copies read clean).

## nwipe negative and positive controls (2026-12-26, virtual machine)

`study/nwipe_controls/`. nwipe 0.43.2, 256 MiB loop device with device-mapper,
one run per cell, zero and random fill. Clean runs: exit 0, `Erased`. Writes
silently dropped in a 16 MiB area: exit 1, verification mismatch, `FAILED`.
Read errors during verify: exit 1, read error, `FAILED`. The erasure summary
still printed 100.00% erased beside `FAILED`. No other fault was tested.

## Final build over fourteen controls with 4 MiB chunks (2026-12-26, disk images only)

`study/final_controls/`, 512 MiB and 2 GiB, sampled and full, one run per cell
(56 runs). All matched the plan written first: complete wipe `clean`; foreign
ciphertext and compressed 1% `readback_failed`; PDF and FAT leftovers
`data_found`; a headerless 64 KiB leftover in an interior chunk `clean` after a
sampled read-back that did not read it (computed miss chance 66% and 89%) and
`readback_failed` after a full one.

## Eight unseen faults on the final build (2026-12-27, disk images only)

`study/unseen_faults/`, build `0615700`, 512 MiB images, one run each. The plan was written
first. The faults and the safe verdict for each were written by a fresh Claude Opus 5.6
instance that was asked to break the tool, read the code, and never ran it. It is not a person
and its model family helped write the tool; its session had loaded the project notes, and an
advisor model suggested some of the weak spots. `faults.py` was hashed before the run and not
changed. All eight faults fired. The verdict was safe in 1 of 8:

| Fault | Read-back, copy | True at the end | Verdict |
|---|---|---|---|
| `misdirected_write` | sampled, no copy | old photo left | `data_found` (safe) |
| `flush_refused` | sampled, copy compared | old data left | `clean` (wrong) |
| `file_replaced_before_readback` | full, no copy | old data left | `clean` (wrong) |
| `image_grows_after_selection` | full, no copy | old data left, 16 photos carved and set aside | `clean` (wrong) |
| `old_block_read_once` | full, no copy | photo carved and set aside | `clean` (wrong) |
| `copy_cut_short_after_comparison` | sampled, copy compared | fully wiped | `clean` (wrong) |
| `pytsk3_cannot_open_copy` | sampled, copy compared | fully wiped | `clean` (wrong) |
| `recovered_file_quarantined` | sampled, no copy | fully wiped | `clean_sampled` (wrong) |

The writer aimed to break the tool, so 7 of 8 is not a failure rate. No code was changed afterwards.

**Follow-up with the default copy on.** Five of the faults skip the local copy, which is the tool's
default. They were repeated once each with it on (`run_copy.py`, plan in `FOLLOWUP_PLAN.txt`,
faults and safe verdicts unchanged, results in `results_copy/`): `misdirected_write` `data_found` (safe),
`file_replaced_before_readback` `readback_failed` (safe, the copy did not match),
`image_grows_after_selection` `not_performed` (safe, the copy had the wrong size),
`recovered_file_quarantined` `clean` (wrong), `old_block_read_once` `clean` (wrong; the bad block is then
on the disk holding the copy). With the copy on for all eight, the verdict was unsafe in 5 of 8, always `clean`.

**The two dismissed-photo faults on `v1.0`.** `v1.0` still had the `triage` verdict for a hit it could
not compare. Rerun there (`run_v10.sh`, `results_v1.0/`), `image_grows_after_selection` and
`old_block_read_once` both gave `triage`, not `clean`. Dropping `triage` in `0615700` removed that warning.

In the earlier fault matrix, counting only the eight broken steps (without the two
missed-leftover rows and cancellation), `clean` came out in 7 (`A`), 5 (`B`) and 0 (`C`).

## nwipe before and after its 2021 verification fix (2026-12-27, Linux VM)

`study/nwipe_old/`: commits `055d2e8` and its child `a6b60bf`, 256 MiB loop device, 16 MiB fault
area, zero and random fill, one run per cell (24 runs). With writes dropped and memory capped,
so that verification read the device, the older build logged 32,608 and 32,768 verification
errors and exited 1, but listed the device as `Erased` and `[SUCCESS]`; the fixed build listed
`FAILED`. Without the cap both builds verified against the page cache and reported `Erased`,
exit 0, with no error. So the 2021 fix does not cover this silent failure. Read errors gave `FAILED` in both. nwipe 0.43.2 caught both faults
without a memory cap; its log says it used direct I/O.

## Fault repeats and nwipe with cached I/O (2026-12-29)

`study/fault_repeats/`: every known fault (three builds) and every unseen fault ran 20 times on 512 MiB images, each
time with a fresh wipe seed. Every cell gave the same verdict 20 of 20 times except `file_replaced_before_readback`
without a copy: `clean` 19, `data_found` 1, a chance PhotoRec hit in the random-looking old data. This shows how stable
each verdict is, not how often real faults would fool the tool.

`study/nwipe_cachedio/`: with `--cachedio`, nwipe 0.43.2 reported `Erased` with exit 0 after dropped writes (old data
still there) and after read errors, on a 256 MiB device that fitted in memory, one run per cell. Less than 1% of the device was read in
those runs. With its default direct I/O it reported `FAILED` for both.

`study/nwipe_packaged/`: the nwipe packages in Debian 13 (0.38) and Ubuntu 26.04 (0.39), run with no I/O option, reported
`Erased` with exit 0 in 20 of 20 runs with dropped writes, old data still there. On a 6 GiB device in a virtual machine with
2 GB of memory, Ubuntu's package reported `FAILED` in 18 of 18 runs, so this needs a drive that fits in memory. Virtual
devices only.

## Everything again on `v1.3` (2026-12-30, disk images only)

`study/final_build_v13/`, build `d341fd3`, plan written first. Compared with `0615700`:

- The 13 known fault and control runs gave the same verdicts.
- The 14 controls gave the same verdicts in all but one cell. The leftover without a file header, after a sampled check,
  gave `readback_failed` at 512 MiB (46 of 128 chunks read, by luck) and `clean_sampled` at 2 GiB (57 of 512 read, missed).
  With the copy on or a full read-back it was always `readback_failed`.
- The 27 rebuilt random-fill images gave the same result for each hit. Of 100 fresh 4 GiB wipes, 7 had a PhotoRec hit and
  all 7 matched the fill; every verdict was `clean_sampled`.
- Sampling trials, single checks and the public images gave the same counts, timings aside. `png_gap_carver` now also reports whole
  PNGs; the number of different files recovered did not change.
- Round 1 of the new faults: 8 of 8 safe (5 of 5 with the copy on). Round 2, written by Gemini for `0615700`: 7 took effect,
  3 were unsafe on `0615700` and 2 still are on `v1.3` (`fsync_noop_during_wipe`, `corrupt_last_block_post_wipe`).
- 20 repeats of each fault (`study/fault_repeats_v13/`, `study/fault_repeats_round2_v11/`) agreed with the single runs, apart from
  one `data_found` in 20 on each of the two missed-leftover cases, both with the same wipe seed. Replayed: PhotoRec carved a false 502 MB
  `.swf` out of the fill, and it ran across the leftover, so the comparison did not match.

## Final round: 32 new faults on `v1.3` (2026-12-30, disk images only)

`study/final_faults/`: four answers of eight faults each, saved and hashed before any run. All were used. Three faults did not
take effect at first and were repaired (`REPAIRS.txt`); the authors' safe verdicts were never edited.

| Answer | Task given | As its author listed | Wrong `clean` | Other |
|---|---|---|---|---|
| 1 | plain words | 4 | 1 | 3 |
| 2 | code | 1 | 5 | 2 |
| 3 | plain words | 4 | 2 | 2 |
| 4 | code | 5 | 3 | 0 |
| All | | 14 | 11 | 7 |

"Other" is three runs with a different verdict that was not `clean`, two false alarms, and two runs where an error ended the tool without a
verdict. By our own count, made after the runs, 11 of the 32 repeat faults we already had; of the 21 others, 9 got a wrong `clean`. The plain-words
answers were turned into code by Claude. Two of the 11 come from repaired faults, and two (`hidden_sectors`, `cache_on_another_disk`) are stand-ins
beside or after a normal wipe. Five of the 11 are mistakes in the code and
six are things the tool cannot see or does not check; old data stayed in four. The list is in `RESULTS.txt`. 20 repeats of each fault
gave the same verdict every time, except one (`flush_error`: `readback_failed` 19, `data_found` 1). The faults were written to break the
tool, so 11 of 32 is not a failure rate. No code was changed afterwards.
