# Verification Timing & Comparison Results

Date: `2026-12-30T02:05:37+05:30` | Platform: `macOS-27.3.1-arm64-arm-64bit` | Python: `3.12.16` | Warmup: `0` | Repeats: `1` | Total wall time: `907.52 s` | All repeats consistent: `True`

## 512 MiB (4 KiB blocks, n=131,072, warmup=0, repeats=1)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 1,313 (1.002%) | 0.381081 | 0.160534 | 0.303816 | 0.193272–0.622937 | 16.59 |
| M2 Exact Sampled (4 KiB) | 1,313 (1.002%) | 0.055592 | 0.055063 | 0.041153 | 0.008691–0.191840 | 196.73 |
| M2 Exact Full (100%) | 131,072 (100.000%) | 3.071381 | 1.283264 | 3.328659 | 0.868786–4.627133 | 224.83 |
| M3 Recovery Scan | full stream | 19.001704 | 8.342718 | 19.968714 | 2.991153–30.096177 | 44.18 |

### Per-Fixture Timing Cells (512 MiB, warmup=0, repeats=1)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.237405 | 0.000000 | 0.237405 | 0.237405 | 0.237405 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.047037 | 0.000000 | 0.047037 | 0.047037 | 0.047037 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 2.563955 | 0.000000 | 2.563955 | 2.563955 | 2.563955 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 2.991153 | 0.000000 | 2.991153 | 2.991153 | 2.991153 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.573484 | 0.000000 | 0.573484 | 0.573484 | 0.573484 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.032284 | 0.000000 | 0.032284 | 0.032284 | 0.032284 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 3.468226 | 0.000000 | 3.468226 | 3.468226 | 3.468226 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 6.940853 | 0.000000 | 6.940853 | 6.940853 | 6.940853 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 0.234130 | 0.000000 | 0.234130 | 0.234130 | 0.234130 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.018567 | 0.000000 | 0.018567 | 0.018567 | 0.018567 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 2.323212 | 0.000000 | 2.323212 | 2.323212 | 2.323212 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 23.580683 | 0.000000 | 23.580683 | 23.580683 | 23.580683 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 0.303816 | 0.000000 | 0.303816 | 0.303816 | 0.303816 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.191840 | 0.000000 | 0.191840 | 0.191840 | 0.191840 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 4.002599 | 0.000000 | 4.002599 | 4.002599 | 4.002599 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 30.096177 | 0.000000 | 30.096177 | 30.096177 | 30.096177 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.464291 | 0.000000 | 0.464291 | 0.464291 | 0.464291 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.121557 | 0.000000 | 0.121557 | 0.121557 | 0.121557 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 4.627133 | 0.000000 | 4.627133 | 4.627133 | 4.627133 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 19.968714 | 0.000000 | 19.968714 | 19.968714 | 19.968714 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.622937 | 0.000000 | 0.622937 | 0.622937 | 0.622937 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.041994 | 0.000000 | 0.041994 | 0.041994 | 0.041994 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 4.513954 | 0.000000 | 4.513954 | 4.513954 | 4.513954 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 25.313682 | 0.000000 | 25.313682 | 25.313682 | 25.313682 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.445208 | 0.000000 | 0.445208 | 0.445208 | 0.445208 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 0.069498 | 0.000000 | 0.069498 | 0.069498 | 0.069498 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 4.441215 | 0.000000 | 4.441215 | 4.441215 | 4.441215 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 18.276665 | 0.000000 | 18.276665 | 18.276665 | 18.276665 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.247418 | 0.000000 | 0.247418 | 0.247418 | 0.247418 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | DIRTY | yes | 0.022416 | 0.000000 | 0.022416 | 0.022416 | 0.022416 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 1.494295 | 0.000000 | 1.494295 | 1.494295 | 1.494295 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 16.808422 | 0.000000 | 16.808422 | 16.808422 | 16.808422 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | DIRTY | yes | 0.286624 | 0.000000 | 0.286624 | 0.286624 | 0.286624 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | DIRTY | yes | 0.008691 | 0.000000 | 0.008691 | 0.008691 | 0.008691 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 0.868786 | 0.000000 | 0.868786 | 0.868786 | 0.868786 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 21.717605 | 0.000000 | 21.717605 | 21.717605 | 21.717605 |
| `tail_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.583304 | 0.000000 | 0.583304 | 0.583304 | 0.583304 |
| `tail_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.041153 | 0.000000 | 0.041153 | 0.041153 | 0.041153 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 3.328659 | 0.000000 | 3.328659 | 3.328659 | 3.328659 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 28.085250 | 0.000000 | 28.085250 | 28.085250 | 28.085250 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.193272 | 0.000000 | 0.193272 | 0.193272 | 0.193272 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.016480 | 0.000000 | 0.016480 | 0.016480 | 0.016480 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 2.153158 | 0.000000 | 2.153158 | 2.153158 | 2.153158 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 15.239538 | 0.000000 | 15.239538 | 15.239538 | 15.239538 |

### Verification Method Comparison (512 MiB, 4 KiB blocks, n=131,072)

| Case | Surviving | M1 Entropy (1.002%) | M2 Exact (1.002%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (237.4 ms) | DIRTY (47.0 ms) | DIRTY (2563.9 ms, 209.4 MB/s) | DIRTY (1 / 0, 2991 ms, 179.5 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (573.5 ms) | DIRTY (32.3 ms) | DIRTY (3468.2 ms, 154.8 MB/s) | DIRTY (1 / 1, 6941 ms, 77.3 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (234.1 ms) | CLEAN (18.6 ms) | CLEAN (2323.2 ms, 231.1 MB/s) | CLEAN (0 / 0, 23581 ms, 22.8 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (303.8 ms) | DIRTY (191.8 ms) | DIRTY (4002.6 ms, 134.1 MB/s) | CLEAN (0 / 0, 30096 ms, 17.8 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (464.3 ms) | DIRTY (121.6 ms) | DIRTY (4627.1 ms, 116.0 MB/s) | DIRTY (0 / 1, 19969 ms, 26.9 MB/s) | no |
| `partial_wipe_10pct` | 9.9998% | DIRTY (622.9 ms) | DIRTY (42.0 ms) | DIRTY (4513.9 ms, 118.9 MB/s) | DIRTY (0 / 1, 25314 ms, 21.2 MB/s) | no |
| `partial_wipe_1pct` | 1.0002% | DIRTY (445.2 ms) | DIRTY (69.5 ms) | DIRTY (4441.2 ms, 120.9 MB/s) | DIRTY (0 / 1, 18277 ms, 29.4 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0999% | DIRTY (247.4 ms) | DIRTY (22.4 ms) | DIRTY (1494.3 ms, 359.3 MB/s) | DIRTY (0 / 1, 16808 ms, 31.9 MB/s) | no |
| `partial_wipe_0_05pct` | 0.0504% | DIRTY (286.6 ms) | DIRTY (8.7 ms) | DIRTY (868.8 ms, 618.0 MB/s) | DIRTY (0 / 1, 21718 ms, 24.7 MB/s) | no |
| `tail_only_survivor` | 0.0015% | DIRTY (583.3 ms) | DIRTY (41.1 ms) | DIRTY (3328.7 ms, 161.3 MB/s) | DIRTY (0 / 1, 28085 ms, 19.1 MB/s) | no |
| `metadata_only_survivor` | 0.0282% | DIRTY (193.3 ms) | DIRTY (16.5 ms) | DIRTY (2153.2 ms, 249.3 MB/s) | DIRTY (1 / 0, 15240 ms, 35.2 MB/s) | no |

### Detection-Threshold Curve (512 MiB, 200 trials)

| Case | Dirty Blocks | Surviving | Sampled Fraction | M1/M2 Empirical | Analytical | M2 Full | M3 PhotoRec | M3 pytsk3 |
|---|---:|---:|---:|---:|---:|---|---|---|
| `partial_wipe_50pct` | 65536/131072 | 50.0000% | 1.002% (1313 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_10pct` | 13107/131072 | 9.9998% | 1.002% (1313 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_1pct` | 1311/131072 | 1.0002% | 1.002% (1313 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_0_1pct` | 131/131072 | 0.0999% | 1.002% (1313 blks) | 200/200 (100.0%) | 73.3% | DIRTY | 1 | 0 |
| `partial_wipe_0_05pct` | 66/131072 | 0.0504% | 1.002% (1313 blks) | 200/200 (100.0%) | 48.6% | DIRTY | 1 | 0 |
| `tail_only_survivor` | 2/131072 | 0.0015% | 1.002% (1313 blks) | 200/200 (100.0%) | 2.0% | DIRTY | 1 | 0 |
| `metadata_only_survivor` | 37/131072 | 0.0282% | 1.002% (1313 blks) | 200/200 (100.0%) | 31.1% | DIRTY | 0 | 1 |

