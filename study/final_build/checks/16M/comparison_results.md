# Verification Timing & Comparison Results

Date: `2026-12-26T09:28:49+05:30` | Platform: `macOS-27.3-arm64-arm-64bit` | Python: `3.12.16` | Warmup: `0` | Repeats: `1` | Total wall time: `62.15 s` | All repeats consistent: `True`

## 16 MiB (4 KiB blocks, n=4,096, warmup=0, repeats=1)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 60 (1.465%) | 0.024448 | 0.015224 | 0.021749 | 0.009296–0.053665 | 14.32 |
| M2 Exact Sampled (4 KiB) | 60 (1.465%) | 0.007926 | 0.015917 | 0.001736 | 0.001099–0.054272 | 125.98 |
| M2 Exact Full (100%) | 4,096 (100.000%) | 0.083265 | 0.034030 | 0.065863 | 0.042157–0.131567 | 236.73 |
| M3 Recovery Scan | full stream | 1.467550 | 0.526199 | 1.374472 | 0.857309–2.808835 | 12.55 |

### Per-Fixture Timing Cells (16 MiB, warmup=0, repeats=1)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.010061 | 0.000000 | 0.010061 | 0.010061 | 0.010061 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.054272 | 0.000000 | 0.054272 | 0.054272 | 0.054272 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 0.043828 | 0.000000 | 0.043828 | 0.043828 | 0.043828 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 1.682012 | 0.000000 | 1.682012 | 1.682012 | 1.682012 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.021749 | 0.000000 | 0.021749 | 0.021749 | 0.021749 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.002019 | 0.000000 | 0.002019 | 0.002019 | 0.002019 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 0.063023 | 0.000000 | 0.063023 | 0.063023 | 0.063023 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 1.790760 | 0.000000 | 1.790760 | 1.790760 | 1.790760 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 0.024798 | 0.000000 | 0.024798 | 0.024798 | 0.024798 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.001736 | 0.000000 | 0.001736 | 0.001736 | 0.001736 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 0.103888 | 0.000000 | 0.103888 | 0.103888 | 0.103888 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 1.374472 | 0.000000 | 1.374472 | 1.374472 | 1.374472 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 0.044726 | 0.000000 | 0.044726 | 0.044726 | 0.044726 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.015249 | 0.000000 | 0.015249 | 0.015249 | 0.015249 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 0.131567 | 0.000000 | 0.131567 | 0.131567 | 0.131567 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 1.465418 | 0.000000 | 1.465418 | 1.465418 | 1.465418 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.028796 | 0.000000 | 0.028796 | 0.028796 | 0.028796 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.005058 | 0.000000 | 0.005058 | 0.005058 | 0.005058 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 0.106040 | 0.000000 | 0.106040 | 0.106040 | 0.106040 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 2.808835 | 0.000000 | 2.808835 | 2.808835 | 2.808835 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.037100 | 0.000000 | 0.037100 | 0.037100 | 0.037100 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.001275 | 0.000000 | 0.001275 | 0.001275 | 0.001275 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 0.060642 | 0.000000 | 0.060642 | 0.060642 | 0.060642 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 1.518566 | 0.000000 | 1.518566 | 1.518566 | 1.518566 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.010860 | 0.000000 | 0.010860 | 0.010860 | 0.010860 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 0.001381 | 0.000000 | 0.001381 | 0.001381 | 0.001381 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 0.113545 | 0.000000 | 0.113545 | 0.113545 | 0.113545 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 1.088004 | 0.000000 | 1.088004 | 1.088004 | 1.088004 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.010446 | 0.000000 | 0.010446 | 0.010446 | 0.010446 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | DIRTY | yes | 0.001391 | 0.000000 | 0.001391 | 0.001391 | 0.001391 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 0.129695 | 0.000000 | 0.129695 | 0.129695 | 0.129695 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 1.292234 | 0.000000 | 1.292234 | 1.292234 | 1.292234 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | DIRTY | yes | 0.009296 | 0.000000 | 0.009296 | 0.009296 | 0.009296 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | DIRTY | yes | 0.002315 | 0.000000 | 0.002315 | 0.002315 | 0.002315 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 0.055672 | 0.000000 | 0.055672 | 0.055672 | 0.055672 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 0.857309 | 0.000000 | 0.857309 | 0.857309 | 0.857309 |
| `tail_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.053665 | 0.000000 | 0.053665 | 0.053665 | 0.053665 |
| `tail_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.001099 | 0.000000 | 0.001099 | 0.001099 | 0.001099 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.042157 | 0.000000 | 0.042157 | 0.042157 | 0.042157 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 0.997302 | 0.000000 | 0.997302 | 0.997302 | 0.997302 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.017433 | 0.000000 | 0.017433 | 0.017433 | 0.017433 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.001395 | 0.000000 | 0.001395 | 0.001395 | 0.001395 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.065863 | 0.000000 | 0.065863 | 0.065863 | 0.065863 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 1.268139 | 0.000000 | 1.268139 | 1.268139 | 1.268139 |

### Verification Method Comparison (16 MiB, 4 KiB blocks, n=4,096)

| Case | Surviving | M1 Entropy (1.465%) | M2 Exact (1.465%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (10.1 ms) | DIRTY (54.3 ms) | DIRTY (43.8 ms, 382.8 MB/s) | DIRTY (1 / 0, 1682 ms, 10.0 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (21.8 ms) | DIRTY (2.0 ms) | DIRTY (63.0 ms, 266.2 MB/s) | DIRTY (1 / 1, 1791 ms, 9.4 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (24.8 ms) | CLEAN (1.7 ms) | CLEAN (103.9 ms, 161.5 MB/s) | CLEAN (0 / 0, 1374 ms, 12.2 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (44.7 ms) | DIRTY (15.2 ms) | DIRTY (131.6 ms, 127.5 MB/s) | CLEAN (0 / 0, 1465 ms, 11.4 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (28.8 ms) | DIRTY (5.1 ms) | DIRTY (106.0 ms, 158.2 MB/s) | DIRTY (0 / 1, 2809 ms, 6.0 MB/s) | no |
| `partial_wipe_10pct` | 10.0098% | DIRTY (37.1 ms) | DIRTY (1.3 ms) | DIRTY (60.6 ms, 276.7 MB/s) | DIRTY (0 / 1, 1519 ms, 11.1 MB/s) | no |
| `partial_wipe_1pct` | 1.0010% | DIRTY (10.9 ms) | DIRTY (1.4 ms) | DIRTY (113.5 ms, 147.8 MB/s) | DIRTY (0 / 1, 1088 ms, 15.4 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0977% | DIRTY (10.4 ms) | DIRTY (1.4 ms) | DIRTY (129.7 ms, 129.4 MB/s) | DIRTY (0 / 1, 1292 ms, 13.0 MB/s) | no |
| `partial_wipe_0_05pct` | 0.0488% | DIRTY (9.3 ms) | DIRTY (2.3 ms) | DIRTY (55.7 ms, 301.4 MB/s) | DIRTY (0 / 1, 857 ms, 19.6 MB/s) | no |
| `tail_only_survivor` | 0.0488% | DIRTY (53.7 ms) | DIRTY (1.1 ms) | DIRTY (42.2 ms, 398.0 MB/s) | DIRTY (0 / 1, 997 ms, 16.8 MB/s) | no |
| `metadata_only_survivor` | 0.3174% | DIRTY (17.4 ms) | DIRTY (1.4 ms) | DIRTY (65.9 ms, 254.7 MB/s) | DIRTY (1 / 0, 1268 ms, 13.2 MB/s) | no |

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

