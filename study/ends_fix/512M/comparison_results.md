# Verification Timing & Comparison Results

Date: `2026-12-25T19:57:45+05:30` | Platform: `macOS-27.3-arm64-arm-64bit` | Python: `3.12.16` | Warmup: `0` | Repeats: `1` | Total wall time: `298.75 s` | All repeats consistent: `True`

## 512 MiB (4 KiB blocks, n=131,072, warmup=0, repeats=1)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 1,313 (1.002%) | 0.117467 | 0.036850 | 0.105279 | 0.090876–0.201083 | 48.81 |
| M2 Exact Sampled (4 KiB) | 1,313 (1.002%) | 0.011666 | 0.003116 | 0.011278 | 0.008351–0.017695 | 489.84 |
| M2 Exact Full (100%) | 131,072 (100.000%) | 0.972261 | 0.311217 | 0.864061 | 0.742640–1.686157 | 590.93 |
| M3 Recovery Scan | full stream | 7.396616 | 3.767035 | 7.752571 | 0.941196–13.592130 | 134.30 |

### Per-Fixture Timing Cells (512 MiB, warmup=0, repeats=1)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.102468 | 0.000000 | 0.102468 | 0.102468 | 0.102468 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.017695 | 0.000000 | 0.017695 | 0.017695 | 0.017695 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 0.871156 | 0.000000 | 0.871156 | 0.871156 | 0.871156 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 0.941196 | 0.000000 | 0.941196 | 0.941196 | 0.941196 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.106066 | 0.000000 | 0.106066 | 0.106066 | 0.106066 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.012461 | 0.000000 | 0.012461 | 0.012461 | 0.012461 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 0.774519 | 0.000000 | 0.774519 | 0.774519 | 0.774519 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 1.729803 | 0.000000 | 1.729803 | 1.729803 | 1.729803 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 0.090876 | 0.000000 | 0.090876 | 0.090876 | 0.090876 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.008351 | 0.000000 | 0.008351 | 0.008351 | 0.008351 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 0.864061 | 0.000000 | 0.864061 | 0.864061 | 0.864061 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 7.752571 | 0.000000 | 7.752571 | 7.752571 | 7.752571 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 0.091919 | 0.000000 | 0.091919 | 0.091919 | 0.091919 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.013751 | 0.000000 | 0.013751 | 0.013751 | 0.013751 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 0.865899 | 0.000000 | 0.865899 | 0.865899 | 0.865899 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 7.494203 | 0.000000 | 7.494203 | 7.494203 | 7.494203 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.114593 | 0.000000 | 0.114593 | 0.114593 | 0.114593 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.015358 | 0.000000 | 0.015358 | 0.015358 | 0.015358 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 0.742640 | 0.000000 | 0.742640 | 0.742640 | 0.742640 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 4.789257 | 0.000000 | 4.789257 | 4.789257 | 4.789257 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.105279 | 0.000000 | 0.105279 | 0.105279 | 0.105279 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.008978 | 0.000000 | 0.008978 | 0.008978 | 0.008978 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 1.057683 | 0.000000 | 1.057683 | 1.057683 | 1.057683 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 11.687354 | 0.000000 | 11.687354 | 11.687354 | 11.687354 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.178754 | 0.000000 | 0.178754 | 0.178754 | 0.178754 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 0.011278 | 0.000000 | 0.011278 | 0.011278 | 0.011278 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 1.451270 | 0.000000 | 1.451270 | 1.451270 | 1.451270 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 8.676131 | 0.000000 | 8.676131 | 8.676131 | 8.676131 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.107498 | 0.000000 | 0.107498 | 0.107498 | 0.107498 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | DIRTY | yes | 0.009768 | 0.000000 | 0.009768 | 0.009768 | 0.009768 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 0.826334 | 0.000000 | 0.826334 | 0.826334 | 0.826334 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 8.791403 | 0.000000 | 8.791403 | 8.791403 | 8.791403 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | DIRTY | yes | 0.095051 | 0.000000 | 0.095051 | 0.095051 | 0.095051 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | DIRTY | yes | 0.008890 | 0.000000 | 0.008890 | 0.008890 | 0.008890 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 0.778210 | 0.000000 | 0.778210 | 0.778210 | 0.778210 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 7.649250 | 0.000000 | 7.649250 | 7.649250 | 7.649250 |
| `tail_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.201083 | 0.000000 | 0.201083 | 0.201083 | 0.201083 |
| `tail_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.013274 | 0.000000 | 0.013274 | 0.013274 | 0.013274 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 1.686157 | 0.000000 | 1.686157 | 1.686157 | 1.686157 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 13.592130 | 0.000000 | 13.592130 | 13.592130 | 13.592130 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.098552 | 0.000000 | 0.098552 | 0.098552 | 0.098552 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.008526 | 0.000000 | 0.008526 | 0.008526 | 0.008526 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.776945 | 0.000000 | 0.776945 | 0.776945 | 0.776945 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 8.259473 | 0.000000 | 8.259473 | 8.259473 | 8.259473 |

### Verification Method Comparison (512 MiB, 4 KiB blocks, n=131,072)

| Case | Surviving | M1 Entropy (1.002%) | M2 Exact (1.002%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (102.5 ms) | DIRTY (17.7 ms) | DIRTY (871.2 ms, 616.3 MB/s) | DIRTY (1 / 0, 941 ms, 570.4 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (106.1 ms) | DIRTY (12.5 ms) | DIRTY (774.5 ms, 693.2 MB/s) | DIRTY (1 / 1, 1730 ms, 310.4 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (90.9 ms) | CLEAN (8.3 ms) | CLEAN (864.1 ms, 621.3 MB/s) | CLEAN (0 / 0, 7753 ms, 69.2 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (91.9 ms) | DIRTY (13.8 ms) | DIRTY (865.9 ms, 620.0 MB/s) | CLEAN (0 / 0, 7494 ms, 71.6 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (114.6 ms) | DIRTY (15.4 ms) | DIRTY (742.6 ms, 722.9 MB/s) | DIRTY (0 / 1, 4789 ms, 112.1 MB/s) | no |
| `partial_wipe_10pct` | 9.9998% | DIRTY (105.3 ms) | DIRTY (9.0 ms) | DIRTY (1057.7 ms, 507.6 MB/s) | DIRTY (0 / 1, 11687 ms, 45.9 MB/s) | no |
| `partial_wipe_1pct` | 1.0002% | DIRTY (178.8 ms) | DIRTY (11.3 ms) | DIRTY (1451.3 ms, 369.9 MB/s) | DIRTY (0 / 1, 8676 ms, 61.9 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0999% | DIRTY (107.5 ms) | DIRTY (9.8 ms) | DIRTY (826.3 ms, 649.7 MB/s) | DIRTY (0 / 1, 8791 ms, 61.1 MB/s) | no |
| `partial_wipe_0_05pct` | 0.0504% | DIRTY (95.0 ms) | DIRTY (8.9 ms) | DIRTY (778.2 ms, 689.9 MB/s) | DIRTY (0 / 1, 7649 ms, 70.2 MB/s) | no |
| `tail_only_survivor` | 0.0015% | DIRTY (201.1 ms) | DIRTY (13.3 ms) | DIRTY (1686.2 ms, 318.4 MB/s) | DIRTY (0 / 1, 13592 ms, 39.5 MB/s) | no |
| `metadata_only_survivor` | 0.0282% | DIRTY (98.5 ms) | DIRTY (8.5 ms) | DIRTY (777.0 ms, 691.0 MB/s) | DIRTY (1 / 0, 8259 ms, 65.0 MB/s) | no |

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

