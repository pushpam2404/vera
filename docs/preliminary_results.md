# Preliminary Verification Comparison Results

> **Scope and hardware caveat:** Every timing and detection measurement in this document was collected on **16 MiB, 512 MiB, and 2 GiB raw disk images on macOS** (OS page-cache/APFS SSD), not on physical HDDs, SSDs, or USB flash drives. No hardware media, host bus, `/dev/rdiskN` cache bypass, or firmware sanitize path was exercised. Blocks not addressable through the host interface (remapped, wear-levelled, or over-provisioned flash blocks) were not examined. Values shown for `256 GiB` and `1 TB` are exact `coverage.py` sampling-plan counts and bounds, not measured I/O runs.

## Measured Environment

- **OS / Architecture / CPU:** `macOS-27.2.1-arm64-arm-64bit` (`Apple M4`, 10 cores, 16 GiB RAM)
- **Python:** `3.12.16`
- **Harness:** `scripts/compare_verification.py --sizes 16M,512M,2G --trials 200` (`rng_seed=0` for single-run comparison; `--trials 200` with seeds `0..199` for detection curves)
- **Figure generator:** `scripts/plot_detection_threshold.py` → `docs/figures/detection_threshold.svg` ([PNG](figures/detection_threshold.png))
- **Block size:** `4,096` bytes (`4,096` blocks at 16 MiB; `131,072` blocks at 512 MiB; `524,288` blocks at 2 GiB)
- **Keystream algorithm:** `aes-ctr` (via `cryptography`)
- **Recovery engine availability:**
  - `pytsk3`: **available (`status="ran"`)** — structure-aware FAT16 metadata & deleted-entry scan.
  - `photorec`: **available (`status="ran"`)** — signature-based carving scan.
  - `bulk_extractor`: **unavailable (`status="unavailable"`) in the baseline run below** (Sections 3, 4a–4c, 5); **subsequently installed (`bulk_extractor 2.2.0` at `/opt/homebrew/bin/bulk_extractor`) and measured (`status="ran"`)** across all 11 fixtures at `16 MiB`, `512 MiB`, and `2 GiB` in Section 5a.

### Where Sparseness Was Used (and Why It Never Fakes a Wipe)

- **Fully populated (non-sparse) bytes:** `clean_control_wiped` (100% `aes-ctr` wipe keystream), `encrypted_residue` (100% foreign `aes-ctr` ciphertext), all wiped prefixes of `partial_wipe_*` and `tail_only_survivor`, and all wiped data clusters (`data_offset .. size_bytes`) of `metadata_only_survivor` were streamed to disk as real bytes in 4 MiB chunks.
- **Sparse `0x00` extents (`f.truncate(size_bytes)`):** Used only for legitimately unwiped zero-filled sectors: the unallocated clusters of `positive_control_fat16_plaintext` and `positive_control_unwiped`, and the unwiped zero padding following the planted `469`-byte PDF in the surviving tail of `partial_wipe_*` and `tail_only_survivor`. Reading a sparse hole returns `0x00`, which fails both `shannon_entropy() >= 7.5` (`0.0` bits/byte) and exact keystream comparison (`0x00 != keystream`) and therefore never fakes a clean wipe.

---

## 1. Capacity-Aware Sampling Policy vs. Legacy 512-Block Cap

Previously, `verify_pass()` used `VERIFY_SAMPLE_MAX_BLOCKS = 512` (`legacy_capped`), so the sampled fraction collapsed as capacity grew (`0.977%` at 16 MiB → `0.391%` at 512 MiB → `0.098%` at 2 GiB → `0.0002%` at 1 TB) and the 95% upper bound stagnated around `~0.583%` (reaching `1,424,304` possibly-dirty blocks at 1 TB).

The new default **`capacity_aware`** policy (`app/core/erasure/verifier.py`, `resolve_sampling_plan()`) combines:
1. **A statistical bound floor via `coverage.required_samples_for_bound()`:** By default `target_upper_bound = 0.05` (`5%` at `95%` confidence; callers may request any tighter bound, and `0.0` maps to full verification). This eliminates the `7.18%` bound at 16 MiB (`4 KiB`) and the `15.6–16.8%` bounds when using `block_size = CHUNK_SIZE (4 MiB)`.
2. **Linear `1%` scaling up to a knee at `VERIFY_SAMPLE_KNEE_BLOCKS = 131,072` blocks (`512 MiB` at `4 KiB`)**, followed by **square-root scaling** `ceil(k_knee * sqrt(n / N_knee))` above the knee so `k` strictly grows with capacity without forcing millions of random `4 KiB` seeks at multi-terabyte sizes.
3. **Full verification (`verify_fraction=1.0`, `sampling_policy="full"`, or `target_upper_bound=0.0`)** remains available and is the **only** path that produces `coverage_upper_bound == 0.0`.
4. **Explicit audit visibility:** Every pass in `VerificationResult`, the `drive_erase` audit ledger payload, `build_drive_erase_report()`, and the JSON certificate records `sampling_policy`, `target_upper_bound`, `sampled_fraction`, and `coverage_upper_bound`. `VERIFY_SAMPLE_MAX_BLOCKS = 512` remains reachable via `sampling_policy="legacy_capped"`.

### Before vs. After Across Capacities (`clean_control_wiped`, `block_size = 4,096`)

| Capacity | Total Blocks (`n`) | Legacy `k` (`frac`, 95% bound, wall-clock*) | `capacity_aware` `k` (`frac`, 95% bound, wall-clock) | Uncapped `1%` `proportional` `k` (`frac`, 95% bound, wall-clock) |
|---|---:|---|---|---|
| **16 MiB** (measured) | 4,096 | `40` (`0.977%`, `7.178%`, `0.27 ms`) | **`58`** (`1.416%`, **`4.980%`**, `0.44 ms`) | `41` (`1.001%`, `7.007%`, `0.21 ms`) |
| **512 MiB** (measured) | 131,072 | `512` (`0.391%`, `0.582%`, `2.72 ms`) | **`1,311`** (`1.000%`, **`0.227%`**, `7.10 ms`) | `1,311` (`1.000%`, `0.227%`, `6.55 ms`) |
| **2 GiB** (measured) | 524,288 | `512` (`0.098%`, `0.583%`, `3.53 ms`) | **`2,622`** (`0.500%`, **`0.114%`**, `18.08 ms`) | `5,243` (`1.000%`, `0.057%`, `35.82 ms`) |
| **256 GiB** (computed) | 67,108,864 | `512` (`0.0008%`, `0.583%`, *n/m*) | **`29,659`** (`0.044%`, **`0.010%`**, *n/m*) | `671,089` (`1.000%`, `0.0004%`, *n/m*) |
| **1 TB** (computed) | 244,140,625 | `512` (`0.0002%`, `0.583%`, *n/m*) | **`56,569`** (`0.023%`, **`0.005%`**, *n/m*) | `2,441,407` (`1.000%`, `0.0001%`, *n/m*) |

*\*Wall-clock timings in this table were measured after the Finding 2 `shannon_entropy` fix. Before that fix, `legacy_capped` on `clean_control_wiped` took `2.83 ms` (16 MiB), `33.20 ms` (512 MiB), and `35.67 ms` (2 GiB).*

**Where the knee is (`capacity_aware` vs. uncapped `1%`):**
On this M4 SSD/page-cache setup, even uncapped `1%` at `2 GiB` (`5,243` blocks = `20.5 MiB`) completes in **`35.82 ms`**, and `capacity_aware` (`2,622` blocks = `10.2 MiB`) completes in **`18.08 ms`** — neither is slow at `2 GiB` in page cache. The operational knee appears when moving to **uncached physical media at `256 GiB–1 TB`**: uncapped `1%` at `1 TB` (`4 KiB` blocks) issues **2.44 million random 4 KiB reads (`9.3 GiB`)**, which at ~150 random IOPS on a spinning HDD takes ~4.5 hours (longer than a sequential 100% read). Transitioning from `1%` to `sqrt(n)` at `131,072` blocks (`512 MiB` at `4 KiB`) caps a `1 TB` sample to `56,569` seeks (~43× fewer seeks than `1%`) while still tightening the 95% bound to `0.005%`.

**Default `CHUNK_SIZE` (`4 MiB`) behavior (`drive_eraser.py`):**
At `block_size = 4 MiB`, `capacity_aware` checks `4/4` (`100%`, bound `0.000%`, `4.19 ms`) at `16 MiB`; `44/128` (`34.375%`, bound `4.688%`, `37.15 ms`) at `512 MiB` (vs. `16/128` / `15.625%` previously); and `55/512` (`10.742%`, bound `4.883%`, `64.26 ms`) at `2 GiB` (vs. `16/512` / `16.797%` previously).

---

## 2. Finding 2: Removing Unconditional `shannon_entropy()` in `exact` and `constant` Modes

Previously, `verify_pass()` called pure-Python `shannon_entropy(data)` (`collections.Counter`) unconditionally on every block, even in `constant` and `exact` modes (and called it twice per block in `entropy` mode). `verify_pass()` now skips `shannon_entropy()` in `constant`/`exact` modes unless `compute_entropy=True` is passed as an opt-in diagnostic, and computes it once per block in `entropy` mode.

| Measurement (2 GiB, `block_size = 4,096`, `524,288` blocks) | Before (`shannon_entropy` unconditional) | After (`shannon_entropy` skipped in `exact`) | Speedup |
|---|---:|---:|---:|
| **Isolated 2 GiB full read-back** (`clean` keystream file) | `36.12 s` (**`59.46 MB/s`**) | `2.70 s` (**`796.53 MB/s`**) | **13.4×** |
| **11-fixture 2 GiB mean** (`M2 Exact Full`, `compare_verification.py`) | `43.06 s` (**`50.36 MB/s`**) | `3.59 s` (**`603.08 MB/s`**) | **12.0×** |
| **`clean_control_wiped` 2 GiB** (`M2 Exact Full`) | `50.07 s` (`42.90 MB/s`) | `3.60 s` (**`597.30 MB/s`**) | **13.9×** |
| **`M2 Exact Sampled` vs. `M1 Sampled Entropy` at 2 GiB** (`k = 2,622`) | `42.39 ms` vs `78.48 ms` (`0.54×`, `k = 512`) | `27.47 ms` vs `266.84 ms` (**`0.10×`**, `k = 2,622`) | **9.7× faster than M1** |

Because `M2 Exact Sampled` no longer invokes Python `shannon_entropy()`, checking **`2,622` blocks** under `capacity_aware` at `2 GiB` (`27.47 ms` mean, `18.83 ms` on `clean_control_wiped`) is **faster in wall-clock time** than checking `512` blocks was previously (`42.39 ms` mean, `35.67 ms` on `clean_control_wiped`).

---

## 3. Throughput Summary & Correction on `M3 Recovery` Early-Exit Cost

Throughput is reported in decimal **MB/s** (`bytes_processed / 10^6 / elapsed_s`): `bytes_read = k * 4,096` for sampled methods (`M1`, `M2 Sampled`), and full image `size_bytes` for `M2 Full`.

> **Important correction on `M3 Recovery` throughput:** In earlier results, `M3 Recovery` (`1,769 MB/s` at 2 GiB) was compared directly alongside `M2 Full`. That comparison overstated `M3` because **on wiped or headerless images `pytsk3` immediately exits in `_open_filesystem()` when no filesystem is found, and `PhotoRec` scans sector headers sequentially in C without extracting files or running SHA-256 / `ppdeep` hashing**. Even adding a single `469`-byte carved PDF (`positive_control_unwiped` at `2 GiB`) slowed `M3` from `1,231 ms` (`1,744.8 MB/s`) to `4,284 ms` (`501.3 MB/s`, slower than `M2 Exact Full`'s `3,752 ms` / `572.4 MB/s`). **M3's cost on a populated disk image where substantial data *is* present (many directories, carved fragments, reassembly, SHA-256 + `ppdeep`) is a different and unmeasured number.**

| Image Size | Method | `samples_checked` (`sampled_fraction`) | Wall-Clock Mean (Min–Max) | Throughput Mean (`MB/s`) | Notes |
|---|---|---:|---:|---:|---|
| **16 MiB** | M1 Sampled Entropy | 58 (`1.416%`) | 6.99 ms (3.77–20.83 ms) | 50.51 MB/s | Single `shannon_entropy()` pass per block |
| **16 MiB** | M2 Exact (`capacity_aware`) | 58 (`1.416%`) | 1.15 ms (0.45–7.37 ms) | 416.35 MB/s | `<= 5%` 95% bound (`4.980%`) |
| **16 MiB** | M2 Exact (`100%`) | 4,096 (`100.000%`) | 19.52 ms (18.52–21.26 ms) | 860.76 MB/s | Full read-back + AES-CTR |
| **16 MiB** | M3 Recovery* (`pytsk3` + `PhotoRec`) | early-exit / sparse scan* | 24.17 ms (18.50–38.47 ms) | *728.39 MB/s\** | *Subprocess startup dominates; early-exit on clean images* |
| **512 MiB** | M1 Sampled Entropy | 1,311 (`1.000%`) | 95.16 ms (82.25–113.27 ms) | 57.11 MB/s | CPU-bound by Python `Counter` |
| **512 MiB** | M2 Exact (`capacity_aware`) | 1,311 (`1.000%`) | 9.52 ms (6.84–11.85 ms) | 586.90 MB/s | **~10×** faster than M1 (`0.227%` bound) |
| **512 MiB** | M2 Exact (`100%`) | 131,072 (`100.000%`) | 664.12 ms (598.80–837.89 ms) | 818.95 MB/s | Full read-back + AES-CTR |
| **512 MiB** | M3 Recovery* (`pytsk3` + `PhotoRec`) | early-exit / sparse scan* | 346.41 ms (218.30–871.45 ms) | *1,821.97 MB/s\** | *Early-exit on clean/headerless images; `871 ms` on `pos_pdf`* |
| **2 GiB** | M1 Sampled Entropy | 2,622 (`0.500%`) | 266.84 ms (211.14–472.34 ms) | 42.28 MB/s | CPU-bound by Python `Counter` |
| **2 GiB** | M2 Exact (`capacity_aware`) | 2,622 (`0.500%`) | 27.47 ms (18.83–38.70 ms) | 418.34 MB/s | **9.7×** faster than M1 (`0.114%` bound) |
| **2 GiB** | M2 Exact (`100%`) | 524,288 (`100.000%`) | **3.59 s** (3.16–4.22 s) | **603.08 MB/s** | **12×** faster than pre-fix (`50.36 MB/s`) |
| **2 GiB** | M3 Recovery* (`pytsk3` + `PhotoRec`) | early-exit / sparse scan* | 1.63 s (1.14–4.28 s) | *1,530.44 MB/s\** | *`1.23 s` on clean (early exit) vs. `4.28 s` with 1 PDF; populated images unmeasured* |

---

## 4. Side-by-Side Comparison by Size (`capacity_aware` Default)

- **M1 Sampled Entropy:** `verify_pass(..., fill="random", block_size=4096, seed=None)` — `shannon_entropy() >= 7.5` bits/byte.
- **M2 Exact (`capacity_aware`):** `verify_pass(..., fill="random", block_size=4096, seed=wipe_seed)`.
- **M2 Exact (`100%`):** `verify_pass(..., block_size=4096, seed=wipe_seed, verify_fraction=1.0)`.
- **M3 Recovery:** `run_recovery_scan()` across `pytsk3` (`ran`) and `PhotoRec` (`ran`) in the baseline tables below (`bulk_extractor` was `unavailable` when Sections 4a–4c were collected; see Section 5a for the measured `bulk_extractor 2.2.0` run).

### 4a. 512 MiB Run (`131,072` blocks of 4 KiB; `k = 1,311` = `1.000%` sampled)

| Case | Surviving (Dirty Blocks) | M1 Entropy (`1.000%`) | M2 Exact (`1.000%`) | M2 Exact (`100%`) | M3 Recovery (`pytsk3` / `PhotoRec`) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.00% (131,072) | DIRTY (99.4 ms) | DIRTY (11.7 ms) | DIRTY (634.5 ms, 846.1 MB/s) | DIRTY (`1` / `0`, 314 ms) | no |
| `positive_control_unwiped` | 100.00% (131,072) | DIRTY (102.5 ms) | DIRTY (11.2 ms) | DIRTY (620.8 ms, 864.8 MB/s) | DIRTY (`1` / `1`, 871 ms) | no |
| `clean_control_wiped` | 0.00% (0) | CLEAN (85.7 ms) | CLEAN (6.8 ms) | CLEAN (598.8 ms, 896.6 MB/s) | CLEAN (`0` / `0`, 222 ms) | no |
| **`encrypted_residue`** (Case 1) | 100.00% (131,072) | **CLEAN** (82.2 ms) | **DIRTY** (11.4 ms) | **DIRTY** (625.1 ms, 858.9 MB/s) | **CLEAN** (`0` / `0`, 222 ms) | **YES (M1/M3 vs M2)** |
| `partial_wipe_50pct` | 50.00% (65,536) | DIRTY (95.6 ms) | DIRTY (11.8 ms) | DIRTY (611.6 ms, 877.8 MB/s) | DIRTY (`0` / `1`, 511 ms) | no |
| `partial_wipe_10pct` | 10.00% (13,107) | DIRTY (86.5 ms) | DIRTY (7.9 ms) | DIRTY (624.0 ms, 860.3 MB/s) | DIRTY (`0` / `1`, 284 ms) | no |
| `partial_wipe_1pct` | 1.00% (1,311) | DIRTY (86.7 ms) | DIRTY (7.7 ms) | DIRTY (616.4 ms, 871.0 MB/s) | DIRTY (`0` / `1`, 234 ms) | no |
| **`partial_wipe_0_1pct`** | 0.10% (131) | **CLEAN** (82.6 ms) | **CLEAN** (7.0 ms) | **DIRTY** (601.3 ms, 892.9 MB/s) | **DIRTY** (`0` / `1`, 218 ms) | **YES (Sampled vs Full/M3)** |
| **`partial_wipe_0_05pct`** | 0.05% (66) | **CLEAN** (104.2 ms) | **CLEAN** (9.6 ms) | **DIRTY** (757.1 ms, 709.1 MB/s) | **DIRTY** (`0` / `1`, 328 ms) | **YES (Sampled vs Full/M3)** |
| **`tail_only_survivor`** (8 KiB) | 0.0015% (2) | **CLEAN** (108.0 ms) | **CLEAN** (9.5 ms) | **DIRTY** (777.8 ms, 690.2 MB/s) | **DIRTY** (`0` / `1`, 293 ms) | **YES (Sampled vs Full/M3)** |
| `metadata_only_survivor` | 0.0282% (37) | DIRTY* (113.3 ms) | DIRTY* (10.0 ms) | DIRTY (837.9 ms, 640.7 MB/s) | DIRTY (`1` / `0`, 311 ms) | no* (missed in 64.5% of 200 draws) |

### 4b. 2 GiB Run (`524,288` blocks of 4 KiB; `k = 2,622` = `0.500%` sampled)

| Case | Surviving (Dirty Blocks) | M1 Entropy (`0.500%`) | M2 Exact (`0.500%`) | M2 Exact (`100%`) | M3 Recovery (`pytsk3` / `PhotoRec`) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.00% (524,288) | DIRTY (293.9 ms) | DIRTY (32.5 ms) | DIRTY (3,777.8 ms, 568.4 MB/s) | DIRTY (`1` / `0`, 1,671 ms) | no |
| `positive_control_unwiped` | 100.00% (524,288) | DIRTY (257.7 ms) | DIRTY (31.1 ms) | DIRTY (3,751.9 ms, 572.4 MB/s) | DIRTY (`1` / `1`, 4,284 ms) | no |
| `clean_control_wiped` | 0.00% (0) | CLEAN (214.1 ms) | CLEAN (18.8 ms) | CLEAN (3,595.4 ms, 597.3 MB/s) | CLEAN (`0` / `0`, 1,231 ms) | no |
| **`encrypted_residue`** (Case 1) | 100.00% (524,288) | **CLEAN** (233.3 ms) | **DIRTY** (37.1 ms) | **DIRTY** (3,660.0 ms, 586.8 MB/s) | **CLEAN** (`0` / `0`, 1,205 ms) | **YES (M1/M3 vs M2)** |
| `partial_wipe_50pct` | 50.00% (262,144) | DIRTY (245.9 ms) | DIRTY (35.3 ms) | DIRTY (3,391.7 ms, 633.1 MB/s) | DIRTY (`0` / `1`, 2,185 ms) | no |
| `partial_wipe_10pct` | 10.00% (52,429) | DIRTY (219.4 ms) | DIRTY (22.1 ms) | DIRTY (3,162.3 ms, 679.1 MB/s) | DIRTY (`0` / `1`, 1,425 ms) | no |
| `partial_wipe_1pct` | 1.00% (5,243) | DIRTY (251.7 ms) | DIRTY (21.9 ms) | DIRTY (3,261.1 ms, 658.5 MB/s) | DIRTY (`0` / `1`, 1,192 ms) | no |
| `partial_wipe_0_1pct` | 0.10% (524) | DIRTY (472.3 ms) | DIRTY (38.7 ms) | DIRTY (4,224.2 ms, 508.4 MB/s) | DIRTY (`0` / `1`, 1,137 ms) | no |
| `partial_wipe_0_05pct` | 0.05% (262) | DIRTY (305.0 ms) | DIRTY (24.7 ms) | DIRTY (4,098.8 ms, 523.9 MB/s) | DIRTY (`0` / `1`, 1,279 ms) | no |
| **`tail_only_survivor`** (8 KiB) | 0.0004% (2) | **CLEAN** (230.6 ms) | **CLEAN** (20.2 ms) | **DIRTY** (3,302.2 ms, 650.3 MB/s) | **DIRTY** (`0` / `1`, 1,180 ms) | **YES (Sampled vs Full/M3)** |
| `metadata_only_survivor` | 0.0177% (93) | DIRTY* (211.1 ms) | DIRTY* (19.8 ms) | DIRTY (3,275.4 ms, 655.6 MB/s) | DIRTY (`1` / `0`, 1,166 ms) | no* (missed in 58.0% of 200 draws) |

### 4c. 16 MiB Baseline (`4,096` blocks of 4 KiB; `k = 58` = `1.416%` sampled)

| Case | Surviving (Dirty Blocks) | M1 Entropy (`1.416%`) | M2 Exact (`1.416%`) | M2 Exact (`100%`) | M3 Recovery (`pytsk3` / `PhotoRec`) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.00% (4,096) | DIRTY (19.8 ms) | DIRTY (7.4 ms) | DIRTY (20.5 ms, 819.5 MB/s) | DIRTY (`1` / `0`, 31 ms) | no |
| `positive_control_unwiped` | 100.00% (4,096) | DIRTY (20.8 ms) | DIRTY (0.7 ms) | DIRTY (21.3 ms, 789.2 MB/s) | DIRTY (`1` / `1`, 38 ms) | no |
| `clean_control_wiped` | 0.00% (0) | CLEAN (4.3 ms) | CLEAN (0.6 ms) | CLEAN (19.0 ms, 884.9 MB/s) | CLEAN (`0` / `0`, 19 ms) | no |
| **`encrypted_residue`** (Case 1) | 100.00% (4,096) | **CLEAN** (3.9 ms) | **DIRTY** (0.6 ms) | **DIRTY** (19.6 ms, 855.0 MB/s) | **CLEAN** (`0` / `0`, 18 ms) | **YES (M1/M3 vs M2)** |
| `partial_wipe_50pct` | 50.00% (2,048) | DIRTY (4.3 ms) | DIRTY (0.6 ms) | DIRTY (19.5 ms, 861.8 MB/s) | DIRTY (`0` / `1`, 28 ms) | no |
| `partial_wipe_10pct` | 10.01% (410) | DIRTY (4.0 ms) | DIRTY (0.5 ms) | DIRTY (20.2 ms, 830.0 MB/s) | DIRTY (`0` / `1`, 24 ms) | no |
| **`partial_wipe_1pct`** | 1.00% (41) | **CLEAN** (3.8 ms) | **CLEAN** (0.5 ms) | **DIRTY** (19.3 ms, 870.6 MB/s) | **DIRTY** (`0` / `1`, 22 ms) | **YES (Sampled vs Full/M3)** |
| **`partial_wipe_0_1pct`** | 0.10% (4) | **CLEAN** (4.1 ms) | **CLEAN** (0.5 ms) | **DIRTY** (19.0 ms, 882.3 MB/s) | **DIRTY** (`0` / `1`, 23 ms) | **YES (Sampled vs Full/M3)** |
| **`partial_wipe_0_05pct`** | 0.05% (2) | **CLEAN** (4.0 ms) | **CLEAN** (0.5 ms) | **DIRTY** (18.7 ms, 896.5 MB/s) | **DIRTY** (`0` / `1`, 21 ms) | **YES (Sampled vs Full/M3)** |
| **`tail_only_survivor`** (8 KiB) | 0.05% (2) | **CLEAN** (4.0 ms) | **CLEAN** (0.5 ms) | **DIRTY** (19.2 ms, 872.8 MB/s) | **DIRTY** (`0` / `1`, 23 ms) | **YES (Sampled vs Full/M3)** |
| `metadata_only_survivor` | 0.32% (13) | DIRTY* (3.8 ms) | DIRTY* (0.5 ms) | DIRTY (18.5 ms, 905.7 MB/s) | DIRTY (`1` / `0`, 19 ms) | no* (missed in 85.0% of 200 draws) |

*\*Note on `metadata_only_survivor` (`rng_seed=0`):* Draw `0` happened to hit the intact FAT16 header; across 200 independent draws under `capacity_aware`, sampled verification missed the header `85.0%` (16 MiB), `64.5%` (512 MiB), and `58.0%` (2 GiB) of the time.

---

## 5. Detection-Threshold Curve Across 16 MiB, 512 MiB, and 2 GiB (Old vs. New Policy)

![Detection probability vs. surviving unwiped fraction](figures/detection_threshold.svg)

*Figure: Reproducible SVG ([`detection_threshold.svg`](figures/detection_threshold.svg), [PNG](figures/detection_threshold.png)) generated by [`scripts/plot_detection_threshold.py`](../scripts/plot_detection_threshold.py). Across `50%` to `0.05%` partial wipes (`200` Monte Carlo trials per point, `4 KiB` blocks), replacing `legacy_capped` (`k=512` at 2 GiB) with `capacity_aware` (`k=58` at 16 MiB, `k=1,311` at 512 MiB, `k=2,622` at 2 GiB) raises `2 GiB` detection from `45.0%` → **`93.5%`** at `0.1%` dirty and from `26.5%` → **`74.5%`** at `0.05%` dirty.*

| Case | 16 MiB `capacity_aware` (`k=58`, `1.416%`) Emp. / Anal. | 512 MiB `capacity_aware` (`k=1,311`, `1.000%`) Emp. / Anal. | 2 GiB `legacy_capped` (`k=512`, `0.098%`) Emp. / Anal. | 2 GiB `capacity_aware` (`k=2,622`, `0.500%`) Emp. / Anal. | M2 Full (`100%`) | M3 `PhotoRec` / `pytsk3` |
|---|---:|---:|---:|---:|---|---|
| `partial_wipe_50pct` | **200/200 (100.0%)** / 100.0% | **200/200 (100.0%)** / 100.0% | 200/200 (100.0%) / 100.0% | **200/200 (100.0%)** / 100.0% | DIRTY | `1` / `0` |
| `partial_wipe_10pct` | **199/200 (99.5%)** / 99.8% | **200/200 (100.0%)** / 100.0% | 200/200 (100.0%) / 100.0% | **200/200 (100.0%)** / 100.0% | DIRTY | `1` / `0` |
| `partial_wipe_1pct` | **85/200 (42.5%)** / 44.4% | **200/200 (100.0%)** / 100.0% | 198/200 (99.0%) / 99.4% | **200/200 (100.0%)** / 100.0% | DIRTY | `1` / `0` |
| `partial_wipe_0_1pct` | **12/200 (6.0%)** / 5.5% | **151/200 (75.5%)** / 73.2% | 90/200 (45.0%) / 40.1% | **187/200 (93.5%)** / 92.8% | DIRTY | `1` / `0` |
| `partial_wipe_0_05pct` | **8/200 (4.0%)** / 2.8% | **105/200 (52.5%)** / 48.5% | 53/200 (26.5%) / 22.6% | **149/200 (74.5%)** / 73.1% | DIRTY | `1` / `0` |
| `tail_only_survivor` (8 KiB) | **8/200 (4.0%)** / 2.8% | **4/200 (2.0%)** / 2.0% | 1/200 (0.5%) / 0.2% | **3/200 (1.5%)** / 1.0% | DIRTY (`2` blks) | `1` / `0` |
| `metadata_only_survivor` | **30/200 (15.0%)** / 17.0% | **71/200 (35.5%)** / 31.1% | 23/200 (11.5%) / 8.7% | **84/200 (42.0%)** / 37.3% | DIRTY (`13/37/93` blks) | `0` / `1` |

**Observed limitations of Method 3 (`pytsk3` + `PhotoRec`) and sampling:**
- **Signature dependence:** On `partial_wipe_*` and `tail_only_survivor`, the FAT16 header is wiped so `pytsk3` returns `0`; `PhotoRec` carves the `469`-byte `%PDF-1.4` fixture down to `0.0004%` (`8 KiB` on `2 GiB`). On `positive_control_fat16_plaintext`, `PhotoRec` returns `0` (does not carve plain text) while `pytsk3` returns `1`. Unindexed, non-signatured residual blocks are only reliably caught by **M2 Full (`verify_fraction=1.0`)**.
- **Fixed-size residue scaling:** Under sublinear `sqrt(n)` growth above `512 MiB`, a fixed-size `8 KiB` residue (`2` blocks) still shrinks as a fraction of the drive (`2/131,072` → `2/524,288`), so sampled detection of fixed-byte tails (`1.5%` at `2 GiB`) remains low without `M3` carving or `M2 Full`.
- **PII / feature extraction (`bulk_extractor 2.2.0`, measured in Section 5a):** Where `pytsk3`/`PhotoRec` find `0` on `clean_control_wiped` and `encrypted_residue`, `bulk_extractor` also found `0` across all 11 fixtures at `16 MiB` (none embed PII strings), and `0` on `encrypted_residue` at `512 MiB` — **but** at `512 MiB` and `2 GiB` it produced false-positive `email`/`domain` regex matches on random `aes-ctr` ciphertext and `duplicates.txt` hits on repeated `16 MiB` zero pages.

### 5a. Measured `bulk_extractor 2.2.0` Comparison (Complementary Blind Spots)

Follow-up `compare_verification.py --sizes 16M,512M,2G --trials 200` run with `bulk_extractor 2.2.0` (`BulkExtractorEngine` with `-Z`; `status="ran"` on all `33/33` fixture scans). When PII *is* present (a 16 MiB FAT16 control containing deleted/kept emails, URLs, domains, and phone numbers), `BulkExtractorEngine` recovered `10` non-empty feature/histogram files (`email.txt`, `domain.txt`, `telephone.txt`, `url.txt`, and histograms). Across the 11 standard negative-control fixtures (which contain FAT16 text/PDFs/ciphertext/zeros, not PII):

| Case | 16 MiB `be` (`files`, wall-clock) | 512 MiB `be` (`files`, wall-clock) | 2 GiB `be` (`files`, wall-clock) | Notes on Complementary Blind Spots |
|---|---:|---:|---:|---|
| `positive_control_fat16_plaintext` | `0` (`493 ms`) | `1` (`518 ms`) | `1` (`1,635 ms`) | `pytsk3=1`, `PhotoRec=0`; `512M`/`2G` hit is `duplicates.txt` on zero-filled unallocated pages, not PII |
| `positive_control_unwiped` | `0` (`437 ms`) | `1` (`495 ms`) | `1` (`1,576 ms`) | `pytsk3=1`, `PhotoRec=1`; `512M`/`2G` hit is `duplicates.txt` on zero-filled unallocated pages |
| `clean_control_wiped` | `0` (`311 ms`) | **`5`** (`5,776 ms`) | **`5`** (`37,401 ms`) | `pytsk3=0`, `PhotoRec=0`; `512M`/`2G` hits are random-byte `aes-ctr` email/domain regex collisions (`LEJ@8h.7w`, `cuA@cT.9K`, etc.) causing false `DIRTY` |
| `encrypted_residue` | `0` (`306 ms`) | `0` (`5,911 ms`) | **`5`** (`36,336 ms`) | `pytsk3=0`, `PhotoRec=0`; `2G` hits are random-byte regex collisions (`7xR@xe.ja`, `h76@nwYS.0k`) |
| `partial_wipe_50pct` | `0` (`387 ms`) | `1` (`3,587 ms`) | `6` (`18,669 ms`) | `PhotoRec=1`; `512M`=`duplicates.txt`; `2G`=`duplicates.txt` + `5` email/domain random-byte hits |
| `partial_wipe_10pct` | `0` (`311 ms`) | `6` (`5,789 ms`) | `6` (`33,134 ms`) | `PhotoRec=1`; `duplicates.txt` + `5` email/domain random-byte hits |
| `partial_wipe_1pct` | `0` (`348 ms`) | `5` (`5,770 ms`) | `5` (`37,301 ms`) | `PhotoRec=1`; `5` email/domain random-byte hits in wiped prefix |
| `partial_wipe_0_1pct` | `0` (`302 ms`) | `5` (`6,927 ms`) | `5` (`35,609 ms`) | `PhotoRec=1`; `5` email/domain random-byte hits in wiped prefix |
| `partial_wipe_0_05pct` | `0` (`308 ms`) | `5` (`7,350 ms`) | `5` (`34,159 ms`) | `PhotoRec=1`; `5` email/domain random-byte hits in wiped prefix |
| `tail_only_survivor` | `0` (`314 ms`) | `5` (`7,579 ms`) | `5` (`31,164 ms`) | `PhotoRec=1`; `5` email/domain random-byte hits in wiped prefix |
| `metadata_only_survivor` | `0` (`301 ms`) | `5` (`8,494 ms`) | `5` (`29,397 ms`) | `pytsk3=1`, `PhotoRec=0`; `5` email/domain random-byte hits in wiped data area |

- **Two false-positive mechanisms in `bulk_extractor 2.2.0`:** (1) Uniform random ciphertext at `>= 512 MiB` produces accidental ASCII matches against `email`/`domain` regexes (e.g., `LEJ@8h.7w` at offset `416,615,149`), emitting `email.txt`, `email_histogram.txt`, `email_domain_histogram.txt`, `domain.txt`, `domain_histogram.txt`; (2) the default `duplicates` scanner flags repeated `16 MiB` all-zero pages (`SHA-1 9674344c90c2f0646f0b78026e127c9b86e3ad77`) in `duplicates.txt`. Because `run_recovery_scan()` / `compare_verification.py` marks any non-empty candidate list as `DIRTY`, `bulk_extractor` causes `M3` to misclassify `clean_control_wiped` as `DIRTY` at `512 MiB` and `2 GiB`.
- **Fix and re-check (2026-12-03, commits `499d0f5` + this one):** the app's post-erase verdict and `compare_verification.py`'s `M3` verdict now use one rule, `ScanSummary.erase_verdict`: only file-recovery engines (`pytsk3`, `PhotoRec`) decide `CLEAN`/`DIRTY`; `bulk_extractor` hits are still logged (`pii_artifacts_found`) but no longer flip the verdict. The old any-engine rule is still emitted as `verdict_including_bulk_extractor` so the table above stays reproducible. Re-run at `512 MiB` (`--trials 10`, `1 min 14 s`): `clean_control_wiped` is now `CLEAN` (was `DIRTY`); every case with real residue is still `DIRTY` (all 9); `encrypted_residue` stays `CLEAN`, which is the known blind spot only exact keystream comparison catches.
- **Full-stream scan cost:** Unlike `pytsk3`/`PhotoRec`, `bulk_extractor` scans the entire image (`M3` mean wall-clock rises to `369.8 ms` at `16 MiB`, `5.60 s` at `512 MiB`, and `28.11 s` / `169.6 MB/s` mean, `~57 MB/s` on full-entropy `2 GiB` images).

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
