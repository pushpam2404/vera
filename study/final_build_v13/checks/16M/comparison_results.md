# Verification Timing & Comparison Results

Date: `2026-12-30T02:05:37+05:30` | Platform: `macOS-27.3.1-arm64-arm-64bit` | Python: `3.12.16` | Warmup: `0` | Repeats: `1` | Total wall time: `64.26 s` | All repeats consistent: `True`

## 16 MiB (4 KiB blocks, n=4,096, warmup=0, repeats=1)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 60 (1.465%) | 0.030646 | 0.030421 | 0.020126 | 0.008600–0.101530 | 15.61 |
| M2 Exact Sampled (4 KiB) | 60 (1.465%) | 0.006648 | 0.014298 | 0.001620 | 0.000749–0.048563 | 167.35 |
| M2 Exact Full (100%) | 4,096 (100.000%) | 0.089342 | 0.050787 | 0.097168 | 0.028527–0.166462 | 269.87 |
| M3 Recovery Scan | full stream | 1.547972 | 0.489815 | 1.587684 | 0.723999–2.242304 | 12.28 |

### Per-Fixture Timing Cells (16 MiB, warmup=0, repeats=1)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.024769 | 0.000000 | 0.024769 | 0.024769 | 0.024769 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.012417 | 0.000000 | 0.012417 | 0.012417 | 0.012417 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 0.047108 | 0.000000 | 0.047108 | 0.047108 | 0.047108 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 1.587684 | 0.000000 | 1.587684 | 1.587684 | 1.587684 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.024853 | 0.000000 | 0.024853 | 0.024853 | 0.024853 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.001723 | 0.000000 | 0.001723 | 0.001723 | 0.001723 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 0.048384 | 0.000000 | 0.048384 | 0.048384 | 0.048384 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 1.586003 | 0.000000 | 1.586003 | 1.586003 | 1.586003 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 0.020126 | 0.000000 | 0.020126 | 0.020126 | 0.020126 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.001712 | 0.000000 | 0.001712 | 0.001712 | 0.001712 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 0.097168 | 0.000000 | 0.097168 | 0.097168 | 0.097168 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 1.235032 | 0.000000 | 1.235032 | 1.235032 | 1.235032 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 0.046699 | 0.000000 | 0.046699 | 0.046699 | 0.046699 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.001620 | 0.000000 | 0.001620 | 0.001620 | 0.001620 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 0.102630 | 0.000000 | 0.102630 | 0.102630 | 0.102630 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 2.242304 | 0.000000 | 2.242304 | 2.242304 | 2.242304 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.011582 | 0.000000 | 0.011582 | 0.011582 | 0.011582 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.001898 | 0.000000 | 0.001898 | 0.001898 | 0.001898 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 0.058177 | 0.000000 | 0.058177 | 0.058177 | 0.058177 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 2.189389 | 0.000000 | 2.189389 | 2.189389 | 2.189389 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.008946 | 0.000000 | 0.008946 | 0.008946 | 0.008946 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.001201 | 0.000000 | 0.001201 | 0.001201 | 0.001201 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 0.161426 | 0.000000 | 0.161426 | 0.161426 | 0.161426 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 1.885766 | 0.000000 | 1.885766 | 1.885766 | 1.885766 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.008612 | 0.000000 | 0.008612 | 0.008612 | 0.008612 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 0.001111 | 0.000000 | 0.001111 | 0.001111 | 0.001111 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 0.139359 | 0.000000 | 0.139359 | 0.139359 | 0.139359 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 1.599389 | 0.000000 | 1.599389 | 1.599389 | 1.599389 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.008600 | 0.000000 | 0.008600 | 0.008600 | 0.008600 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | DIRTY | yes | 0.048563 | 0.000000 | 0.048563 | 0.048563 | 0.048563 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 0.166462 | 0.000000 | 0.166462 | 0.166462 | 0.166462 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 1.644799 | 0.000000 | 1.644799 | 1.644799 | 1.644799 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | DIRTY | yes | 0.070573 | 0.000000 | 0.070573 | 0.070573 | 0.070573 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | DIRTY | yes | 0.000788 | 0.000000 | 0.000788 | 0.000788 | 0.000788 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 0.029614 | 0.000000 | 0.029614 | 0.029614 | 0.029614 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 0.773677 | 0.000000 | 0.773677 | 0.773677 | 0.773677 |
| `tail_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.101530 | 0.000000 | 0.101530 | 0.101530 | 0.101530 |
| `tail_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.000749 | 0.000000 | 0.000749 | 0.000749 | 0.000749 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.028527 | 0.000000 | 0.028527 | 0.028527 | 0.028527 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 0.723999 | 0.000000 | 0.723999 | 0.723999 | 0.723999 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.010814 | 0.000000 | 0.010814 | 0.010814 | 0.010814 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.001345 | 0.000000 | 0.001345 | 0.001345 | 0.001345 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.103906 | 0.000000 | 0.103906 | 0.103906 | 0.103906 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 1.559652 | 0.000000 | 1.559652 | 1.559652 | 1.559652 |

### Verification Method Comparison (16 MiB, 4 KiB blocks, n=4,096)

| Case | Surviving | M1 Entropy (1.465%) | M2 Exact (1.465%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (24.8 ms) | DIRTY (12.4 ms) | DIRTY (47.1 ms, 356.1 MB/s) | DIRTY (1 / 0, 1588 ms, 10.6 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (24.9 ms) | DIRTY (1.7 ms) | DIRTY (48.4 ms, 346.8 MB/s) | DIRTY (1 / 1, 1586 ms, 10.6 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (20.1 ms) | CLEAN (1.7 ms) | CLEAN (97.2 ms, 172.7 MB/s) | CLEAN (0 / 0, 1235 ms, 13.6 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (46.7 ms) | DIRTY (1.6 ms) | DIRTY (102.6 ms, 163.5 MB/s) | CLEAN (0 / 0, 2242 ms, 7.5 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (11.6 ms) | DIRTY (1.9 ms) | DIRTY (58.2 ms, 288.4 MB/s) | DIRTY (0 / 1, 2189 ms, 7.7 MB/s) | no |
| `partial_wipe_10pct` | 10.0098% | DIRTY (8.9 ms) | DIRTY (1.2 ms) | DIRTY (161.4 ms, 103.9 MB/s) | DIRTY (0 / 1, 1886 ms, 8.9 MB/s) | no |
| `partial_wipe_1pct` | 1.0010% | DIRTY (8.6 ms) | DIRTY (1.1 ms) | DIRTY (139.4 ms, 120.4 MB/s) | DIRTY (0 / 1, 1599 ms, 10.5 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0977% | DIRTY (8.6 ms) | DIRTY (48.6 ms) | DIRTY (166.5 ms, 100.8 MB/s) | DIRTY (0 / 1, 1645 ms, 10.2 MB/s) | no |
| `partial_wipe_0_05pct` | 0.0488% | DIRTY (70.6 ms) | DIRTY (0.8 ms) | DIRTY (29.6 ms, 566.5 MB/s) | DIRTY (0 / 1, 774 ms, 21.7 MB/s) | no |
| `tail_only_survivor` | 0.0488% | DIRTY (101.5 ms) | DIRTY (0.8 ms) | DIRTY (28.5 ms, 588.1 MB/s) | DIRTY (0 / 1, 724 ms, 23.2 MB/s) | no |
| `metadata_only_survivor` | 0.3174% | DIRTY (10.8 ms) | DIRTY (1.4 ms) | DIRTY (103.9 ms, 161.5 MB/s) | DIRTY (1 / 0, 1560 ms, 10.8 MB/s) | no |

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

