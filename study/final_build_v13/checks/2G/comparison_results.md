# Verification Timing & Comparison Results

Date: `2026-12-30T02:05:37+05:30` | Platform: `macOS-27.3.1-arm64-arm-64bit` | Python: `3.12.16` | Warmup: `0` | Repeats: `1` | Total wall time: `3164.09 s` | All repeats consistent: `True`

## 2 GiB (4 KiB blocks, n=524,288, warmup=0, repeats=1)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 2,624 (0.500%) | 1.291226 | 0.731527 | 1.133298 | 0.432243–2.708440 | 11.52 |
| M2 Exact Sampled (4 KiB) | 2,624 (0.500%) | 0.221809 | 0.322394 | 0.126488 | 0.037534–1.163230 | 122.53 |
| M2 Exact Full (100%) | 524,288 (100.000%) | 17.761250 | 9.767805 | 20.481358 | 4.417925–31.692145 | 183.75 |
| M3 Recovery Scan | full stream | 104.408631 | 60.423895 | 93.661497 | 9.790506–182.194819 | 42.88 |

### Per-Fixture Timing Cells (2 GiB, warmup=0, repeats=1)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.734845 | 0.000000 | 0.734845 | 0.734845 | 0.734845 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.126488 | 0.000000 | 0.126488 | 0.126488 | 0.126488 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 11.392606 | 0.000000 | 11.392606 | 11.392606 | 11.392606 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 9.790506 | 0.000000 | 9.790506 | 9.790506 | 9.790506 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.432243 | 0.000000 | 0.432243 | 0.432243 | 0.432243 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.051917 | 0.000000 | 0.051917 | 0.051917 | 0.051917 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 20.559202 | 0.000000 | 20.559202 | 20.559202 | 20.559202 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 33.395225 | 0.000000 | 33.395225 | 33.395225 | 33.395225 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 1.555041 | 0.000000 | 1.555041 | 1.555041 | 1.555041 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.173350 | 0.000000 | 0.173350 | 0.173350 | 0.173350 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 20.481358 | 0.000000 | 20.481358 | 20.481358 | 20.481358 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 93.661497 | 0.000000 | 93.661497 | 93.661497 | 93.661497 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 0.880616 | 0.000000 | 0.880616 | 0.880616 | 0.880616 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.048879 | 0.000000 | 0.048879 | 0.048879 | 0.048879 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 4.417925 | 0.000000 | 4.417925 | 4.417925 | 4.417925 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 81.883608 | 0.000000 | 81.883608 | 81.883608 | 81.883608 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.582748 | 0.000000 | 0.582748 | 0.582748 | 0.582748 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.037534 | 0.000000 | 0.037534 | 0.037534 | 0.037534 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 9.356082 | 0.000000 | 9.356082 | 9.356082 | 9.356082 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 49.465662 | 0.000000 | 49.465662 | 49.465662 | 49.465662 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 1.883742 | 0.000000 | 1.883742 | 1.883742 | 1.883742 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.089700 | 0.000000 | 0.089700 | 0.089700 | 0.089700 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 12.484117 | 0.000000 | 12.484117 | 12.484117 | 12.484117 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 81.707037 | 0.000000 | 81.707037 | 81.707037 | 81.707037 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 1.837018 | 0.000000 | 1.837018 | 1.837018 | 1.837018 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 1.163230 | 0.000000 | 1.163230 | 1.163230 | 1.163230 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 24.332535 | 0.000000 | 24.332535 | 24.332535 | 24.332535 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 155.504692 | 0.000000 | 155.504692 | 155.504692 | 155.504692 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.566953 | 0.000000 | 0.566953 | 0.566953 | 0.566953 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | DIRTY | yes | 0.049012 | 0.000000 | 0.049012 | 0.049012 | 0.049012 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 5.077225 | 0.000000 | 5.077225 | 5.077225 | 5.077225 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 113.795725 | 0.000000 | 113.795725 | 113.795725 | 113.795725 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | DIRTY | yes | 2.708440 | 0.000000 | 2.708440 | 2.708440 | 2.708440 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | DIRTY | yes | 0.260331 | 0.000000 | 0.260331 | 0.260331 | 0.260331 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 31.142489 | 0.000000 | 31.142489 | 31.142489 | 31.142489 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 178.440072 | 0.000000 | 178.440072 | 178.440072 | 178.440072 |
| `tail_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 1.133298 | 0.000000 | 1.133298 | 1.133298 | 1.133298 |
| `tail_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.228155 | 0.000000 | 0.228155 | 0.228155 | 0.228155 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 31.692145 | 0.000000 | 31.692145 | 31.692145 | 31.692145 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 182.194819 | 0.000000 | 182.194819 | 182.194819 | 182.194819 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 1.888544 | 0.000000 | 1.888544 | 1.888544 | 1.888544 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.211304 | 0.000000 | 0.211304 | 0.211304 | 0.211304 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 24.438070 | 0.000000 | 24.438070 | 24.438070 | 24.438070 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 168.656101 | 0.000000 | 168.656101 | 168.656101 | 168.656101 |

### Verification Method Comparison (2 GiB, 4 KiB blocks, n=524,288)

| Case | Surviving | M1 Entropy (0.500%) | M2 Exact (0.500%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (734.8 ms) | DIRTY (126.5 ms) | DIRTY (11392.6 ms, 188.5 MB/s) | DIRTY (1 / 0, 9791 ms, 219.3 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (432.2 ms) | DIRTY (51.9 ms) | DIRTY (20559.2 ms, 104.5 MB/s) | DIRTY (1 / 1, 33395 ms, 64.3 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (1555.0 ms) | CLEAN (173.3 ms) | CLEAN (20481.4 ms, 104.8 MB/s) | CLEAN (0 / 0, 93662 ms, 22.9 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (880.6 ms) | DIRTY (48.9 ms) | DIRTY (4417.9 ms, 486.1 MB/s) | CLEAN (0 / 0, 81884 ms, 26.2 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (582.8 ms) | DIRTY (37.5 ms) | DIRTY (9356.1 ms, 229.5 MB/s) | DIRTY (0 / 1, 49466 ms, 43.4 MB/s) | no |
| `partial_wipe_10pct` | 10.0000% | DIRTY (1883.7 ms) | DIRTY (89.7 ms) | DIRTY (12484.1 ms, 172.0 MB/s) | DIRTY (0 / 1, 81707 ms, 26.3 MB/s) | no |
| `partial_wipe_1pct` | 1.0000% | DIRTY (1837.0 ms) | DIRTY (1163.2 ms) | DIRTY (24332.5 ms, 88.3 MB/s) | DIRTY (0 / 1, 155505 ms, 13.8 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0999% | DIRTY (567.0 ms) | DIRTY (49.0 ms) | DIRTY (5077.2 ms, 423.0 MB/s) | DIRTY (0 / 1, 113796 ms, 18.9 MB/s) | no |
| `partial_wipe_0_05pct` | 0.0500% | DIRTY (2708.4 ms) | DIRTY (260.3 ms) | DIRTY (31142.5 ms, 69.0 MB/s) | DIRTY (0 / 1, 178440 ms, 12.0 MB/s) | no |
| `tail_only_survivor` | 0.0004% | DIRTY (1133.3 ms) | DIRTY (228.2 ms) | DIRTY (31692.1 ms, 67.8 MB/s) | DIRTY (0 / 1, 182195 ms, 11.8 MB/s) | no |
| `metadata_only_survivor` | 0.0177% | DIRTY (1888.5 ms) | DIRTY (211.3 ms) | DIRTY (24438.1 ms, 87.9 MB/s) | DIRTY (1 / 0, 168656 ms, 12.7 MB/s) | no |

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

