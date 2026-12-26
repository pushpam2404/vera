# Verification Timing & Comparison Results

Date: `2026-12-25T19:57:45+05:30` | Platform: `macOS-27.3-arm64-arm-64bit` | Python: `3.12.16` | Warmup: `0` | Repeats: `1` | Total wall time: `19.62 s` | All repeats consistent: `True`

## 16 MiB (4 KiB blocks, n=4,096, warmup=0, repeats=1)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 60 (1.465%) | 0.007913 | 0.007253 | 0.004797 | 0.003990–0.022775 | 45.62 |
| M2 Exact Sampled (4 KiB) | 60 (1.465%) | 0.001619 | 0.003288 | 0.000592 | 0.000519–0.011527 | 366.47 |
| M2 Exact Full (100%) | 4,096 (100.000%) | 0.026804 | 0.006574 | 0.023496 | 0.020348–0.040091 | 656.40 |
| M3 Recovery Scan | full stream | 0.534868 | 0.133036 | 0.495892 | 0.378027–0.747498 | 33.09 |

### Per-Fixture Timing Cells (16 MiB, warmup=0, repeats=1)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.022325 | 0.000000 | 0.022325 | 0.022325 | 0.022325 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.011527 | 0.000000 | 0.011527 | 0.011527 | 0.011527 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 0.022970 | 0.000000 | 0.022970 | 0.022970 | 0.022970 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 0.608826 | 0.000000 | 0.608826 | 0.608826 | 0.608826 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.022775 | 0.000000 | 0.022775 | 0.022775 | 0.022775 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.000773 | 0.000000 | 0.000773 | 0.000773 | 0.000773 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 0.023496 | 0.000000 | 0.023496 | 0.023496 | 0.023496 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 0.721311 | 0.000000 | 0.721311 | 0.721311 | 0.721311 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 0.004300 | 0.000000 | 0.004300 | 0.004300 | 0.004300 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.000519 | 0.000000 | 0.000519 | 0.000519 | 0.000519 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 0.023779 | 0.000000 | 0.023779 | 0.023779 | 0.023779 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 0.378027 | 0.000000 | 0.378027 | 0.378027 | 0.378027 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 0.004168 | 0.000000 | 0.004168 | 0.004168 | 0.004168 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.000725 | 0.000000 | 0.000725 | 0.000725 | 0.000725 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 0.021076 | 0.000000 | 0.021076 | 0.021076 | 0.021076 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 0.499987 | 0.000000 | 0.499987 | 0.499987 | 0.499987 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.004797 | 0.000000 | 0.004797 | 0.004797 | 0.004797 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.000751 | 0.000000 | 0.000751 | 0.000751 | 0.000751 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 0.022856 | 0.000000 | 0.022856 | 0.022856 | 0.022856 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 0.747498 | 0.000000 | 0.747498 | 0.747498 | 0.747498 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.004518 | 0.000000 | 0.004518 | 0.004518 | 0.004518 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.000555 | 0.000000 | 0.000555 | 0.000555 | 0.000555 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 0.032868 | 0.000000 | 0.032868 | 0.032868 | 0.032868 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 0.442987 | 0.000000 | 0.442987 | 0.442987 | 0.442987 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.005167 | 0.000000 | 0.005167 | 0.005167 | 0.005167 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 0.000592 | 0.000000 | 0.000592 | 0.000592 | 0.000592 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 0.034759 | 0.000000 | 0.034759 | 0.034759 | 0.034759 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 0.487587 | 0.000000 | 0.487587 | 0.487587 | 0.487587 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.004984 | 0.000000 | 0.004984 | 0.004984 | 0.004984 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | DIRTY | yes | 0.000538 | 0.000000 | 0.000538 | 0.000538 | 0.000538 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 0.040091 | 0.000000 | 0.040091 | 0.040091 | 0.040091 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 0.495892 | 0.000000 | 0.495892 | 0.495892 | 0.495892 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | DIRTY | yes | 0.004364 | 0.000000 | 0.004364 | 0.004364 | 0.004364 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | DIRTY | yes | 0.000553 | 0.000000 | 0.000553 | 0.000553 | 0.000553 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 0.022417 | 0.000000 | 0.022417 | 0.022417 | 0.022417 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 0.386444 | 0.000000 | 0.386444 | 0.386444 | 0.386444 |
| `tail_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.005655 | 0.000000 | 0.005655 | 0.005655 | 0.005655 |
| `tail_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.000754 | 0.000000 | 0.000754 | 0.000754 | 0.000754 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.030185 | 0.000000 | 0.030185 | 0.030185 | 0.030185 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 0.434048 | 0.000000 | 0.434048 | 0.434048 | 0.434048 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.003990 | 0.000000 | 0.003990 | 0.003990 | 0.003990 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.000527 | 0.000000 | 0.000527 | 0.000527 | 0.000527 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.020348 | 0.000000 | 0.020348 | 0.020348 | 0.020348 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 0.680943 | 0.000000 | 0.680943 | 0.680943 | 0.680943 |

### Verification Method Comparison (16 MiB, 4 KiB blocks, n=4,096)

| Case | Surviving | M1 Entropy (1.465%) | M2 Exact (1.465%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (22.3 ms) | DIRTY (11.5 ms) | DIRTY (23.0 ms, 730.4 MB/s) | DIRTY (1 / 0, 609 ms, 27.6 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (22.8 ms) | DIRTY (0.8 ms) | DIRTY (23.5 ms, 714.0 MB/s) | DIRTY (1 / 1, 721 ms, 23.3 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (4.3 ms) | CLEAN (0.5 ms) | CLEAN (23.8 ms, 705.5 MB/s) | CLEAN (0 / 0, 378 ms, 44.4 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (4.2 ms) | DIRTY (0.7 ms) | DIRTY (21.1 ms, 796.0 MB/s) | CLEAN (0 / 0, 500 ms, 33.6 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (4.8 ms) | DIRTY (0.8 ms) | DIRTY (22.9 ms, 734.0 MB/s) | DIRTY (0 / 1, 748 ms, 22.4 MB/s) | no |
| `partial_wipe_10pct` | 10.0098% | DIRTY (4.5 ms) | DIRTY (0.6 ms) | DIRTY (32.9 ms, 510.4 MB/s) | DIRTY (0 / 1, 443 ms, 37.9 MB/s) | no |
| `partial_wipe_1pct` | 1.0010% | DIRTY (5.2 ms) | DIRTY (0.6 ms) | DIRTY (34.8 ms, 482.7 MB/s) | DIRTY (0 / 1, 488 ms, 34.4 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0977% | DIRTY (5.0 ms) | DIRTY (0.5 ms) | DIRTY (40.1 ms, 418.5 MB/s) | DIRTY (0 / 1, 496 ms, 33.8 MB/s) | no |
| `partial_wipe_0_05pct` | 0.0488% | DIRTY (4.4 ms) | DIRTY (0.6 ms) | DIRTY (22.4 ms, 748.4 MB/s) | DIRTY (0 / 1, 386 ms, 43.4 MB/s) | no |
| `tail_only_survivor` | 0.0488% | DIRTY (5.7 ms) | DIRTY (0.8 ms) | DIRTY (30.2 ms, 555.8 MB/s) | DIRTY (0 / 1, 434 ms, 38.6 MB/s) | no |
| `metadata_only_survivor` | 0.3174% | DIRTY (4.0 ms) | DIRTY (0.5 ms) | DIRTY (20.4 ms, 824.5 MB/s) | DIRTY (1 / 0, 681 ms, 24.6 MB/s) | no |

### Detection-Threshold Curve (16 MiB, 200 trials)

| Case | Dirty Blocks | Surviving | Sampled Fraction | M1/M2 Empirical | Analytical | M2 Full | M3 PhotoRec | M3 pytsk3 |
|---|---:|---:|---:|---:|---:|---|---|---|
| `partial_wipe_50pct` | 2048/4096 | 50.0000% | 1.465% (60 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_10pct` | 410/4096 | 10.0098% | 1.465% (60 blks) | 200/200 (100.0%) | 99.8% | DIRTY | 1 | 0 |
| `partial_wipe_1pct` | 41/4096 | 1.0010% | 1.465% (60 blks) | 200/200 (100.0%) | 45.6% | DIRTY | 1 | 0 |
| `partial_wipe_0_1pct` | 4/4096 | 0.0977% | 1.465% (60 blks) | 200/200 (100.0%) | 5.7% | DIRTY | 1 | 0 |
| `partial_wipe_0_05pct` | 2/4096 | 0.0488% | 1.465% (60 blks) | 200/200 (100.0%) | 2.9% | DIRTY | 1 | 0 |
| `tail_only_survivor` | 2/4096 | 0.0488% | 1.465% (60 blks) | 200/200 (100.0%) | 2.9% | DIRTY | 1 | 0 |
| `metadata_only_survivor` | 13/4096 | 0.3174% | 1.465% (60 blks) | 200/200 (100.0%) | 17.5% | DIRTY | 0 | 1 |

