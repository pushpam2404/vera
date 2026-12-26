# Verification Timing & Comparison Results

Date: `2026-12-25T19:57:45+05:30` | Platform: `macOS-27.3-arm64-arm-64bit` | Python: `3.12.16` | Warmup: `0` | Repeats: `1` | Total wall time: `706.36 s` | All repeats consistent: `True`

## 2 GiB (4 KiB blocks, n=524,288, warmup=0, repeats=1)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 2,624 (0.500%) | 0.208839 | 0.040218 | 0.206377 | 0.167048–0.283906 | 53.13 |
| M2 Exact Sampled (4 KiB) | 2,624 (0.500%) | 0.023895 | 0.009212 | 0.020021 | 0.014417–0.035783 | 515.45 |
| M2 Exact Full (100%) | 524,288 (100.000%) | 3.284382 | 1.056734 | 3.144117 | 2.542585–6.208698 | 696.24 |
| M3 Recovery Scan | full stream | 26.498285 | 11.489211 | 32.117514 | 3.590511–35.467796 | 141.12 |

### Per-Fixture Timing Cells (2 GiB, warmup=0, repeats=1)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.244091 | 0.000000 | 0.244091 | 0.244091 | 0.244091 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.035154 | 0.000000 | 0.035154 | 0.035154 | 0.035154 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 3.291826 | 0.000000 | 3.291826 | 3.291826 | 3.291826 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 3.590511 | 0.000000 | 3.590511 | 3.590511 | 3.590511 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.234008 | 0.000000 | 0.234008 | 0.234008 | 0.234008 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.035783 | 0.000000 | 0.035783 | 0.035783 | 0.035783 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 6.208698 | 0.000000 | 6.208698 | 6.208698 | 6.208698 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 6.878755 | 0.000000 | 6.878755 | 6.878755 | 6.878755 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 0.283906 | 0.000000 | 0.283906 | 0.283906 | 0.283906 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.034580 | 0.000000 | 0.034580 | 0.034580 | 0.034580 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 3.839668 | 0.000000 | 3.839668 | 3.839668 | 3.839668 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 32.127312 | 0.000000 | 32.127312 | 32.127312 | 32.127312 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 0.207783 | 0.000000 | 0.207783 | 0.207783 | 0.207783 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.028969 | 0.000000 | 0.028969 | 0.028969 | 0.028969 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 3.144117 | 0.000000 | 3.144117 | 3.144117 | 3.144117 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 35.467796 | 0.000000 | 35.467796 | 35.467796 | 35.467796 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.254800 | 0.000000 | 0.254800 | 0.254800 | 0.254800 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.031586 | 0.000000 | 0.031586 | 0.031586 | 0.031586 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 3.348616 | 0.000000 | 3.348616 | 3.348616 | 3.348616 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 18.202034 | 0.000000 | 18.202034 | 18.202034 | 18.202034 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.206377 | 0.000000 | 0.206377 | 0.206377 | 0.206377 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.020021 | 0.000000 | 0.020021 | 0.020021 | 0.020021 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 3.241594 | 0.000000 | 3.241594 | 3.241594 | 3.241594 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 33.801835 | 0.000000 | 33.801835 | 33.801835 | 33.801835 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.173647 | 0.000000 | 0.173647 | 0.173647 | 0.173647 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 0.015306 | 0.000000 | 0.015306 | 0.015306 | 0.015306 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 2.635487 | 0.000000 | 2.635487 | 2.635487 | 2.635487 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 31.716298 | 0.000000 | 31.716298 | 31.716298 | 31.716298 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.170877 | 0.000000 | 0.170877 | 0.170877 | 0.170877 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | DIRTY | yes | 0.015689 | 0.000000 | 0.015689 | 0.015689 | 0.015689 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 2.643962 | 0.000000 | 2.643962 | 2.643962 | 2.643962 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 34.360942 | 0.000000 | 34.360942 | 34.360942 | 34.360942 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | DIRTY | yes | 0.167048 | 0.000000 | 0.167048 | 0.167048 | 0.167048 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | DIRTY | yes | 0.015347 | 0.000000 | 0.015347 | 0.015347 | 0.015347 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 2.561917 | 0.000000 | 2.561917 | 2.561917 | 2.561917 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 32.117514 | 0.000000 | 32.117514 | 32.117514 | 32.117514 |
| `tail_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.169136 | 0.000000 | 0.169136 | 0.169136 | 0.169136 |
| `tail_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.014417 | 0.000000 | 0.014417 | 0.014417 | 0.014417 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 2.542585 | 0.000000 | 2.542585 | 2.542585 | 2.542585 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 30.353117 | 0.000000 | 30.353117 | 30.353117 | 30.353117 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.185561 | 0.000000 | 0.185561 | 0.185561 | 0.185561 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.015997 | 0.000000 | 0.015997 | 0.015997 | 0.015997 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 2.669733 | 0.000000 | 2.669733 | 2.669733 | 2.669733 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 32.865021 | 0.000000 | 32.865021 | 32.865021 | 32.865021 |

### Verification Method Comparison (2 GiB, 4 KiB blocks, n=524,288)

| Case | Surviving | M1 Entropy (0.500%) | M2 Exact (0.500%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (244.1 ms) | DIRTY (35.1 ms) | DIRTY (3291.8 ms, 652.4 MB/s) | DIRTY (1 / 0, 3591 ms, 598.1 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (234.0 ms) | DIRTY (35.8 ms) | DIRTY (6208.7 ms, 345.9 MB/s) | DIRTY (1 / 1, 6879 ms, 312.2 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (283.9 ms) | CLEAN (34.6 ms) | CLEAN (3839.7 ms, 559.3 MB/s) | CLEAN (0 / 0, 32127 ms, 66.8 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (207.8 ms) | DIRTY (29.0 ms) | DIRTY (3144.1 ms, 683.0 MB/s) | CLEAN (0 / 0, 35468 ms, 60.5 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (254.8 ms) | DIRTY (31.6 ms) | DIRTY (3348.6 ms, 641.3 MB/s) | DIRTY (0 / 1, 18202 ms, 118.0 MB/s) | no |
| `partial_wipe_10pct` | 10.0000% | DIRTY (206.4 ms) | DIRTY (20.0 ms) | DIRTY (3241.6 ms, 662.5 MB/s) | DIRTY (0 / 1, 33802 ms, 63.5 MB/s) | no |
| `partial_wipe_1pct` | 1.0000% | DIRTY (173.7 ms) | DIRTY (15.3 ms) | DIRTY (2635.5 ms, 814.8 MB/s) | DIRTY (0 / 1, 31716 ms, 67.7 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0999% | DIRTY (170.9 ms) | DIRTY (15.7 ms) | DIRTY (2644.0 ms, 812.2 MB/s) | DIRTY (0 / 1, 34361 ms, 62.5 MB/s) | no |
| `partial_wipe_0_05pct` | 0.0500% | DIRTY (167.1 ms) | DIRTY (15.3 ms) | DIRTY (2561.9 ms, 838.2 MB/s) | DIRTY (0 / 1, 32118 ms, 66.9 MB/s) | no |
| `tail_only_survivor` | 0.0004% | DIRTY (169.1 ms) | DIRTY (14.4 ms) | DIRTY (2542.6 ms, 844.6 MB/s) | DIRTY (0 / 1, 30353 ms, 70.8 MB/s) | no |
| `metadata_only_survivor` | 0.0177% | DIRTY (185.6 ms) | DIRTY (16.0 ms) | DIRTY (2669.7 ms, 804.4 MB/s) | DIRTY (1 / 0, 32865 ms, 65.3 MB/s) | no |

### Detection-Threshold Curve (2 GiB, 200 trials)

| Case | Dirty Blocks | Surviving | Sampled Fraction | M1/M2 Empirical | Analytical | M2 Full | M3 PhotoRec | M3 pytsk3 |
|---|---:|---:|---:|---:|---:|---|---|---|
| `partial_wipe_50pct` | 262144/524288 | 50.0000% | 0.500% (2624 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_10pct` | 52429/524288 | 10.0000% | 0.500% (2624 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_1pct` | 5243/524288 | 1.0000% | 0.500% (2624 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_0_1pct` | 524/524288 | 0.0999% | 0.500% (2624 blks) | 200/200 (100.0%) | 92.8% | DIRTY | 1 | 0 |
| `partial_wipe_0_05pct` | 262/524288 | 0.0500% | 0.500% (2624 blks) | 200/200 (100.0%) | 73.1% | DIRTY | 1 | 0 |
| `tail_only_survivor` | 2/524288 | 0.0004% | 0.500% (2624 blks) | 200/200 (100.0%) | 1.0% | DIRTY | 1 | 0 |
| `metadata_only_survivor` | 93/524288 | 0.0177% | 0.500% (2624 blks) | 200/200 (100.0%) | 37.3% | DIRTY | 0 | 1 |

