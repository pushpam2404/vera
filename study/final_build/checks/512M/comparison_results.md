# Verification Timing & Comparison Results

Date: `2026-12-26T09:28:49+05:30` | Platform: `macOS-27.3-arm64-arm-64bit` | Python: `3.12.16` | Warmup: `0` | Repeats: `1` | Total wall time: `485.30 s` | All repeats consistent: `True`

## 512 MiB (4 KiB blocks, n=131,072, warmup=0, repeats=1)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 1,313 (1.002%) | 0.400173 | 0.726209 | 0.174917 | 0.086868–2.572089 | 34.79 |
| M2 Exact Sampled (4 KiB) | 1,313 (1.002%) | 0.087222 | 0.217256 | 0.025206 | 0.007605–0.740773 | 352.79 |
| M2 Exact Full (100%) | 131,072 (100.000%) | 2.046105 | 1.297001 | 2.275764 | 0.688339–3.989799 | 412.84 |
| M3 Recovery Scan | full stream | 12.557404 | 6.967928 | 10.218894 | 3.371169–25.284522 | 59.48 |

### Per-Fixture Timing Cells (512 MiB, warmup=0, repeats=1)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.174917 | 0.000000 | 0.174917 | 0.174917 | 0.174917 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.031822 | 0.000000 | 0.031822 | 0.031822 | 0.031822 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 2.673670 | 0.000000 | 2.673670 | 2.673670 | 2.673670 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 3.371169 | 0.000000 | 3.371169 | 3.371169 | 3.371169 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.287047 | 0.000000 | 0.287047 | 0.287047 | 0.287047 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.040053 | 0.000000 | 0.040053 | 0.040053 | 0.040053 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 3.989799 | 0.000000 | 3.989799 | 3.989799 | 3.989799 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 5.011134 | 0.000000 | 5.011134 | 5.011134 | 5.011134 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 0.306898 | 0.000000 | 0.306898 | 0.306898 | 0.306898 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.025206 | 0.000000 | 0.025206 | 0.025206 | 0.025206 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 3.363392 | 0.000000 | 3.363392 | 3.363392 | 3.363392 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 22.043121 | 0.000000 | 22.043121 | 22.043121 | 22.043121 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 2.572089 | 0.000000 | 2.572089 | 2.572089 | 2.572089 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.740773 | 0.000000 | 0.740773 | 0.740773 | 0.740773 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 3.618141 | 0.000000 | 3.618141 | 3.618141 | 3.618141 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 25.284522 | 0.000000 | 25.284522 | 25.284522 | 25.284522 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.311603 | 0.000000 | 0.311603 | 0.311603 | 0.311603 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.051245 | 0.000000 | 0.051245 | 0.051245 | 0.051245 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 2.668427 | 0.000000 | 2.668427 | 2.668427 | 2.668427 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 14.673931 | 0.000000 | 14.673931 | 14.673931 | 14.673931 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.258979 | 0.000000 | 0.258979 | 0.258979 | 0.258979 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.025745 | 0.000000 | 0.025745 | 0.025745 | 0.025745 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 2.275764 | 0.000000 | 2.275764 | 2.275764 | 2.275764 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 19.276659 | 0.000000 | 19.276659 | 19.276659 | 19.276659 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.086868 | 0.000000 | 0.086868 | 0.086868 | 0.086868 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 0.007605 | 0.000000 | 0.007605 | 0.007605 | 0.007605 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 0.688339 | 0.000000 | 0.688339 | 0.688339 | 0.688339 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 10.472637 | 0.000000 | 10.472637 | 10.472637 | 10.472637 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.108474 | 0.000000 | 0.108474 | 0.108474 | 0.108474 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | DIRTY | yes | 0.010304 | 0.000000 | 0.010304 | 0.010304 | 0.010304 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 0.937784 | 0.000000 | 0.937784 | 0.937784 | 0.937784 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 10.218894 | 0.000000 | 10.218894 | 10.218894 | 10.218894 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | DIRTY | yes | 0.100254 | 0.000000 | 0.100254 | 0.100254 | 0.100254 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | DIRTY | yes | 0.008886 | 0.000000 | 0.008886 | 0.008886 | 0.008886 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 0.770289 | 0.000000 | 0.770289 | 0.770289 | 0.770289 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 9.340600 | 0.000000 | 9.340600 | 9.340600 | 9.340600 |
| `tail_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.097374 | 0.000000 | 0.097374 | 0.097374 | 0.097374 |
| `tail_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.008934 | 0.000000 | 0.008934 | 0.008934 | 0.008934 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.758915 | 0.000000 | 0.758915 | 0.758915 | 0.758915 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 8.942598 | 0.000000 | 8.942598 | 8.942598 | 8.942598 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.097402 | 0.000000 | 0.097402 | 0.097402 | 0.097402 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.008865 | 0.000000 | 0.008865 | 0.008865 | 0.008865 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.762638 | 0.000000 | 0.762638 | 0.762638 | 0.762638 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 9.496179 | 0.000000 | 9.496179 | 9.496179 | 9.496179 |

### Verification Method Comparison (512 MiB, 4 KiB blocks, n=131,072)

| Case | Surviving | M1 Entropy (1.002%) | M2 Exact (1.002%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (174.9 ms) | DIRTY (31.8 ms) | DIRTY (2673.7 ms, 200.8 MB/s) | DIRTY (1 / 0, 3371 ms, 159.2 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (287.1 ms) | DIRTY (40.0 ms) | DIRTY (3989.8 ms, 134.6 MB/s) | DIRTY (1 / 1, 5011 ms, 107.1 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (306.9 ms) | CLEAN (25.2 ms) | CLEAN (3363.4 ms, 159.6 MB/s) | CLEAN (0 / 0, 22043 ms, 24.4 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (2572.1 ms) | DIRTY (740.8 ms) | DIRTY (3618.1 ms, 148.4 MB/s) | CLEAN (0 / 0, 25285 ms, 21.2 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (311.6 ms) | DIRTY (51.2 ms) | DIRTY (2668.4 ms, 201.2 MB/s) | DIRTY (0 / 1, 14674 ms, 36.6 MB/s) | no |
| `partial_wipe_10pct` | 9.9998% | DIRTY (259.0 ms) | DIRTY (25.8 ms) | DIRTY (2275.8 ms, 235.9 MB/s) | DIRTY (0 / 1, 19277 ms, 27.9 MB/s) | no |
| `partial_wipe_1pct` | 1.0002% | DIRTY (86.9 ms) | DIRTY (7.6 ms) | DIRTY (688.3 ms, 780.0 MB/s) | DIRTY (0 / 1, 10473 ms, 51.3 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0999% | DIRTY (108.5 ms) | DIRTY (10.3 ms) | DIRTY (937.8 ms, 572.5 MB/s) | DIRTY (0 / 1, 10219 ms, 52.5 MB/s) | no |
| `partial_wipe_0_05pct` | 0.0504% | DIRTY (100.2 ms) | DIRTY (8.9 ms) | DIRTY (770.3 ms, 697.0 MB/s) | DIRTY (0 / 1, 9341 ms, 57.5 MB/s) | no |
| `tail_only_survivor` | 0.0015% | DIRTY (97.4 ms) | DIRTY (8.9 ms) | DIRTY (758.9 ms, 707.4 MB/s) | DIRTY (0 / 1, 8943 ms, 60.0 MB/s) | no |
| `metadata_only_survivor` | 0.0282% | DIRTY (97.4 ms) | DIRTY (8.9 ms) | DIRTY (762.6 ms, 704.0 MB/s) | DIRTY (1 / 0, 9496 ms, 56.5 MB/s) | no |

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

