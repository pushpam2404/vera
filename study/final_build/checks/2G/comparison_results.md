# Verification Timing & Comparison Results

Date: `2026-12-26T09:28:49+05:30` | Platform: `macOS-27.3-arm64-arm-64bit` | Python: `3.12.16` | Warmup: `0` | Repeats: `1` | Total wall time: `859.66 s` | All repeats consistent: `True`

## 2 GiB (4 KiB blocks, n=524,288, warmup=0, repeats=1)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 2,624 (0.500%) | 0.467521 | 0.380643 | 0.199442 | 0.161480–1.101442 | 40.55 |
| M2 Exact Sampled (4 KiB) | 2,624 (0.500%) | 0.051554 | 0.054051 | 0.028095 | 0.013786–0.153699 | 439.64 |
| M2 Exact Full (100%) | 524,288 (100.000%) | 6.689363 | 4.847938 | 5.044134 | 2.532894–14.501943 | 506.45 |
| M3 Recovery Scan | full stream | 34.158426 | 14.198027 | 30.372183 | 14.723398–65.349362 | 72.18 |

### Per-Fixture Timing Cells (2 GiB, warmup=0, repeats=1)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.569160 | 0.000000 | 0.569160 | 0.569160 | 0.569160 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.153699 | 0.000000 | 0.153699 | 0.153699 | 0.153699 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 12.661256 | 0.000000 | 12.661256 | 12.661256 | 12.661256 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 14.723398 | 0.000000 | 14.723398 | 14.723398 | 14.723398 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.942090 | 0.000000 | 0.942090 | 0.942090 | 0.942090 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.152721 | 0.000000 | 0.152721 | 0.152721 | 0.152721 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 13.995171 | 0.000000 | 13.995171 | 13.995171 | 13.995171 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 33.649407 | 0.000000 | 33.649407 | 33.649407 | 33.649407 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 1.101442 | 0.000000 | 1.101442 | 1.101442 | 1.101442 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.081084 | 0.000000 | 0.081084 | 0.081084 | 0.081084 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 14.501943 | 0.000000 | 14.501943 | 14.501943 | 14.501943 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 65.349362 | 0.000000 | 65.349362 | 65.349362 | 65.349362 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 1.009422 | 0.000000 | 1.009422 | 1.009422 | 1.009422 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.028095 | 0.000000 | 0.028095 | 0.028095 | 0.028095 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 6.633595 | 0.000000 | 6.633595 | 6.633595 | 6.633595 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 56.118808 | 0.000000 | 56.118808 | 56.118808 | 56.118808 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.199442 | 0.000000 | 0.199442 | 0.199442 | 0.199442 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.031631 | 0.000000 | 0.031631 | 0.031631 | 0.031631 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 5.044134 | 0.000000 | 5.044134 | 5.044134 | 5.044134 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 30.372183 | 0.000000 | 30.372183 | 30.372183 | 30.372183 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.475988 | 0.000000 | 0.475988 | 0.475988 | 0.475988 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.044773 | 0.000000 | 0.044773 | 0.044773 | 0.044773 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 7.481786 | 0.000000 | 7.481786 | 7.481786 | 7.481786 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 32.652011 | 0.000000 | 32.652011 | 32.652011 | 32.652011 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.185096 | 0.000000 | 0.185096 | 0.185096 | 0.185096 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 0.017131 | 0.000000 | 0.017131 | 0.017131 | 0.017131 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 2.996723 | 0.000000 | 2.996723 | 2.996723 | 2.996723 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 31.286371 | 0.000000 | 31.286371 | 31.286371 | 31.286371 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.161480 | 0.000000 | 0.161480 | 0.161480 | 0.161480 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | DIRTY | yes | 0.014323 | 0.000000 | 0.014323 | 0.014323 | 0.014323 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 2.546203 | 0.000000 | 2.546203 | 2.546203 | 2.546203 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 28.700936 | 0.000000 | 28.700936 | 28.700936 | 28.700936 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | DIRTY | yes | 0.162680 | 0.000000 | 0.162680 | 0.162680 | 0.162680 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | DIRTY | yes | 0.014235 | 0.000000 | 0.014235 | 0.014235 | 0.014235 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 2.567912 | 0.000000 | 2.567912 | 2.567912 | 2.567912 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 27.836416 | 0.000000 | 27.836416 | 27.836416 | 27.836416 |
| `tail_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.161989 | 0.000000 | 0.161989 | 0.161989 | 0.161989 |
| `tail_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.013786 | 0.000000 | 0.013786 | 0.013786 | 0.013786 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 2.532894 | 0.000000 | 2.532894 | 2.532894 | 2.532894 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 27.816194 | 0.000000 | 27.816194 | 27.816194 | 27.816194 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.173942 | 0.000000 | 0.173942 | 0.173942 | 0.173942 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.015613 | 0.000000 | 0.015613 | 0.015613 | 0.015613 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 2.621372 | 0.000000 | 2.621372 | 2.621372 | 2.621372 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 27.237599 | 0.000000 | 27.237599 | 27.237599 | 27.237599 |

### Verification Method Comparison (2 GiB, 4 KiB blocks, n=524,288)

| Case | Surviving | M1 Entropy (0.500%) | M2 Exact (0.500%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (569.2 ms) | DIRTY (153.7 ms) | DIRTY (12661.3 ms, 169.6 MB/s) | DIRTY (1 / 0, 14723 ms, 145.9 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (942.1 ms) | DIRTY (152.7 ms) | DIRTY (13995.2 ms, 153.4 MB/s) | DIRTY (1 / 1, 33649 ms, 63.8 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (1101.4 ms) | CLEAN (81.1 ms) | CLEAN (14501.9 ms, 148.1 MB/s) | CLEAN (0 / 0, 65349 ms, 32.9 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (1009.4 ms) | DIRTY (28.1 ms) | DIRTY (6633.6 ms, 323.7 MB/s) | CLEAN (0 / 0, 56119 ms, 38.3 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (199.4 ms) | DIRTY (31.6 ms) | DIRTY (5044.1 ms, 425.7 MB/s) | DIRTY (0 / 1, 30372 ms, 70.7 MB/s) | no |
| `partial_wipe_10pct` | 10.0000% | DIRTY (476.0 ms) | DIRTY (44.8 ms) | DIRTY (7481.8 ms, 287.0 MB/s) | DIRTY (0 / 1, 32652 ms, 65.8 MB/s) | no |
| `partial_wipe_1pct` | 1.0000% | DIRTY (185.1 ms) | DIRTY (17.1 ms) | DIRTY (2996.7 ms, 716.6 MB/s) | DIRTY (0 / 1, 31286 ms, 68.6 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0999% | DIRTY (161.5 ms) | DIRTY (14.3 ms) | DIRTY (2546.2 ms, 843.4 MB/s) | DIRTY (0 / 1, 28701 ms, 74.8 MB/s) | no |
| `partial_wipe_0_05pct` | 0.0500% | DIRTY (162.7 ms) | DIRTY (14.2 ms) | DIRTY (2567.9 ms, 836.3 MB/s) | DIRTY (0 / 1, 27836 ms, 77.2 MB/s) | no |
| `tail_only_survivor` | 0.0004% | DIRTY (162.0 ms) | DIRTY (13.8 ms) | DIRTY (2532.9 ms, 847.8 MB/s) | DIRTY (0 / 1, 27816 ms, 77.2 MB/s) | no |
| `metadata_only_survivor` | 0.0177% | DIRTY (173.9 ms) | DIRTY (15.6 ms) | DIRTY (2621.4 ms, 819.2 MB/s) | DIRTY (1 / 0, 27238 ms, 78.8 MB/s) | no |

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

