# Verification Timing & Comparison Results

Date: `2026-12-07T19:23:21+05:30` | Platform: `macOS-27.2.1-arm64-arm-64bit` | Python: `3.12.16` | Warmup: `1` | Repeats: `5` | Total wall time: `3723.82 s` | All repeats consistent: `True`

## 16 MiB (4 KiB blocks, n=4,096, warmup=1, repeats=5)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 58 (1.416%) | 0.004004 | 0.000260 | 0.003939 | 0.003621–0.004693 | 59.54 |
| M2 Exact Sampled (4 KiB) | 58 (1.416%) | 0.000535 | 0.000071 | 0.000513 | 0.000447–0.000641 | 451.87 |
| M2 Exact Full (100%) | 4,096 (100.000%) | 0.020544 | 0.000973 | 0.020242 | 0.019646–0.024407 | 817.79 |
| M3 Recovery Scan | full stream | 0.393550 | 0.057804 | 0.371605 | 0.335909–0.561441 | 43.35 |

### Per-Fixture Timing Cells (16 MiB, warmup=1, repeats=5)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.004455 | 0.000174 | 0.004416 | 0.004281 | 0.004693 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.000610 | 0.000009 | 0.000613 | 0.000595 | 0.000617 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 0.020500 | 0.000104 | 0.020544 | 0.020351 | 0.020594 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 0.491599 | 0.041641 | 0.484622 | 0.452959 | 0.561441 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.004339 | 0.000071 | 0.004325 | 0.004260 | 0.004455 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.000638 | 0.000003 | 0.000637 | 0.000634 | 0.000641 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 0.021029 | 0.001890 | 0.020242 | 0.020034 | 0.024407 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 0.509678 | 0.022791 | 0.504524 | 0.488444 | 0.548257 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 0.003865 | 0.000109 | 0.003852 | 0.003746 | 0.004008 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.000455 | 0.000003 | 0.000455 | 0.000451 | 0.000459 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 0.019694 | 0.000059 | 0.019674 | 0.019646 | 0.019797 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 0.342707 | 0.005720 | 0.341940 | 0.335909 | 0.351058 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 0.003678 | 0.000064 | 0.003660 | 0.003621 | 0.003784 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.000632 | 0.000005 | 0.000635 | 0.000626 | 0.000636 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 0.020562 | 0.000126 | 0.020591 | 0.020355 | 0.020674 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 0.358562 | 0.001686 | 0.358133 | 0.356620 | 0.360614 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.004102 | 0.000026 | 0.004093 | 0.004086 | 0.004147 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.000611 | 0.000002 | 0.000610 | 0.000608 | 0.000614 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 0.019964 | 0.000082 | 0.019977 | 0.019873 | 0.020063 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 0.428668 | 0.023309 | 0.430171 | 0.404744 | 0.461848 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.003963 | 0.000076 | 0.003931 | 0.003920 | 0.004099 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.000518 | 0.000017 | 0.000527 | 0.000488 | 0.000529 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 0.019966 | 0.000089 | 0.019957 | 0.019851 | 0.020085 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 0.365233 | 0.014973 | 0.367389 | 0.347016 | 0.385142 |
| `partial_wipe_1pct` | M1 Sampled Entropy | CLEAN | yes | 0.003736 | 0.000078 | 0.003730 | 0.003658 | 0.003858 |
| `partial_wipe_1pct` | M2 Sampled Exact | CLEAN | yes | 0.000480 | 0.000018 | 0.000492 | 0.000455 | 0.000496 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 0.020018 | 0.000069 | 0.019989 | 0.019944 | 0.020111 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 0.357116 | 0.015182 | 0.355901 | 0.337730 | 0.377288 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | CLEAN | yes | 0.003887 | 0.000081 | 0.003841 | 0.003830 | 0.004020 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | CLEAN | yes | 0.000467 | 0.000014 | 0.000463 | 0.000458 | 0.000491 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 0.020436 | 0.000160 | 0.020501 | 0.020178 | 0.020574 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 0.362124 | 0.011609 | 0.357170 | 0.352062 | 0.374801 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | CLEAN | yes | 0.004239 | 0.000071 | 0.004251 | 0.004135 | 0.004333 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | CLEAN | yes | 0.000517 | 0.000006 | 0.000516 | 0.000512 | 0.000528 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 0.022493 | 0.000519 | 0.022649 | 0.021849 | 0.023120 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 0.371071 | 0.007837 | 0.370766 | 0.362638 | 0.380958 |
| `tail_only_survivor` | M1 Sampled Entropy | CLEAN | yes | 0.003752 | 0.000024 | 0.003745 | 0.003729 | 0.003782 |
| `tail_only_survivor` | M2 Sampled Exact | CLEAN | yes | 0.000449 | 0.000002 | 0.000449 | 0.000447 | 0.000453 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.019936 | 0.000327 | 0.019751 | 0.019658 | 0.020369 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 0.361628 | 0.015530 | 0.366994 | 0.339389 | 0.380331 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.004030 | 0.000132 | 0.004009 | 0.003875 | 0.004185 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.000502 | 0.000004 | 0.000503 | 0.000498 | 0.000506 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.021386 | 0.000502 | 0.021294 | 0.020896 | 0.022046 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 0.380664 | 0.014060 | 0.376553 | 0.371605 | 0.405312 |

### Verification Method Comparison (16 MiB, 4 KiB blocks, n=4,096)

| Case | Surviving | M1 Entropy (1.416%) | M2 Exact (1.416%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (4.5 ms) | DIRTY (0.6 ms) | DIRTY (20.5 ms, 818.4 MB/s) | DIRTY (1 / 0, 492 ms, 34.1 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (4.3 ms) | DIRTY (0.6 ms) | DIRTY (21.0 ms, 797.8 MB/s) | DIRTY (1 / 1, 510 ms, 32.9 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (3.9 ms) | CLEAN (0.5 ms) | CLEAN (19.7 ms, 851.9 MB/s) | CLEAN (0 / 0, 343 ms, 49.0 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (3.7 ms) | DIRTY (0.6 ms) | DIRTY (20.6 ms, 816.0 MB/s) | CLEAN (0 / 0, 359 ms, 46.8 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (4.1 ms) | DIRTY (0.6 ms) | DIRTY (20.0 ms, 840.4 MB/s) | DIRTY (0 / 1, 429 ms, 39.1 MB/s) | no |
| `partial_wipe_10pct` | 10.0098% | DIRTY (4.0 ms) | DIRTY (0.5 ms) | DIRTY (20.0 ms, 840.3 MB/s) | DIRTY (0 / 1, 365 ms, 45.9 MB/s) | no |
| `partial_wipe_1pct` | 1.0010% | CLEAN (3.7 ms) | CLEAN (0.5 ms) | DIRTY (20.0 ms, 838.1 MB/s) | DIRTY (0 / 1, 357 ms, 47.0 MB/s) | YES |
| `partial_wipe_0_1pct` | 0.0977% | CLEAN (3.9 ms) | CLEAN (0.5 ms) | DIRTY (20.4 ms, 821.0 MB/s) | DIRTY (0 / 1, 362 ms, 46.3 MB/s) | YES |
| `partial_wipe_0_05pct` | 0.0488% | CLEAN (4.2 ms) | CLEAN (0.5 ms) | DIRTY (22.5 ms, 745.9 MB/s) | DIRTY (0 / 1, 371 ms, 45.2 MB/s) | YES |
| `tail_only_survivor` | 0.0488% | CLEAN (3.8 ms) | CLEAN (0.5 ms) | DIRTY (19.9 ms, 841.6 MB/s) | DIRTY (0 / 1, 362 ms, 46.4 MB/s) | YES |
| `metadata_only_survivor` | 0.3174% | DIRTY (4.0 ms) | DIRTY (0.5 ms) | DIRTY (21.4 ms, 784.5 MB/s) | DIRTY (1 / 0, 381 ms, 44.1 MB/s) | no |

### Detection-Threshold Curve (16 MiB, 200 trials)

| Case | Dirty Blocks | Surviving | Sampled Fraction | M1/M2 Empirical | Analytical | M2 Full | M3 PhotoRec | M3 pytsk3 |
|---|---:|---:|---:|---:|---:|---|---|---|
| `partial_wipe_50pct` | 2048/4096 | 50.0000% | 1.416% (58 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_10pct` | 410/4096 | 10.0098% | 1.416% (58 blks) | 199/200 (99.5%) | 99.8% | DIRTY | 1 | 0 |
| `partial_wipe_1pct` | 41/4096 | 1.0010% | 1.416% (58 blks) | 85/200 (42.5%) | 44.4% | DIRTY | 1 | 0 |
| `partial_wipe_0_1pct` | 4/4096 | 0.0977% | 1.416% (58 blks) | 12/200 (6.0%) | 5.5% | DIRTY | 1 | 0 |
| `partial_wipe_0_05pct` | 2/4096 | 0.0488% | 1.416% (58 blks) | 8/200 (4.0%) | 2.8% | DIRTY | 1 | 0 |
| `tail_only_survivor` | 2/4096 | 0.0488% | 1.416% (58 blks) | 8/200 (4.0%) | 2.8% | DIRTY | 1 | 0 |
| `metadata_only_survivor` | 13/4096 | 0.3174% | 1.416% (58 blks) | 30/200 (15.0%) | 16.9% | DIRTY | 0 | 1 |

## 512 MiB (4 KiB blocks, n=131,072, warmup=1, repeats=5)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 1,311 (1.000%) | 0.093435 | 0.011741 | 0.088896 | 0.079721–0.122757 | 58.23 |
| M2 Exact Sampled (4 KiB) | 1,311 (1.000%) | 0.008890 | 0.002748 | 0.006877 | 0.006480–0.013782 | 656.59 |
| M2 Exact Full (100%) | 131,072 (100.000%) | 0.667402 | 0.032800 | 0.656462 | 0.626842–0.749205 | 806.07 |
| M3 Recovery Scan | full stream | 6.566804 | 2.866346 | 7.946794 | 0.896372–9.544901 | 144.81 |

### Per-Fixture Timing Cells (512 MiB, warmup=1, repeats=5)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.104489 | 0.000948 | 0.104318 | 0.103256 | 0.105705 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.011182 | 0.000159 | 0.011225 | 0.010981 | 0.011364 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 0.693188 | 0.020401 | 0.692077 | 0.671861 | 0.725811 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 0.964126 | 0.043332 | 0.972030 | 0.896372 | 1.003228 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.107647 | 0.003553 | 0.107939 | 0.103112 | 0.111413 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.012227 | 0.000423 | 0.012376 | 0.011716 | 0.012759 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 0.683859 | 0.009672 | 0.682388 | 0.673166 | 0.699051 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 1.391578 | 0.036651 | 1.394907 | 1.343066 | 1.434003 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 0.088106 | 0.002668 | 0.087469 | 0.085002 | 0.092321 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.006946 | 0.000192 | 0.006877 | 0.006714 | 0.007199 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 0.651933 | 0.014140 | 0.656462 | 0.636934 | 0.667860 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 6.793859 | 0.105002 | 6.788627 | 6.644199 | 6.939023 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 0.089312 | 0.000761 | 0.088959 | 0.088766 | 0.090623 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.012357 | 0.000394 | 0.012261 | 0.011970 | 0.013006 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 0.716878 | 0.007946 | 0.712861 | 0.710231 | 0.728024 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 6.891926 | 0.063531 | 6.887114 | 6.801402 | 6.964688 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.118509 | 0.003268 | 0.119432 | 0.114246 | 0.122757 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.013667 | 0.000128 | 0.013737 | 0.013478 | 0.013782 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 0.722188 | 0.021961 | 0.721890 | 0.690786 | 0.749205 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 4.525079 | 0.304191 | 4.395051 | 4.203298 | 4.888680 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.095838 | 0.006735 | 0.093117 | 0.091434 | 0.107755 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.008317 | 0.000304 | 0.008261 | 0.007967 | 0.008687 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 0.670223 | 0.009275 | 0.674069 | 0.657842 | 0.680237 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 7.883530 | 0.344010 | 7.946794 | 7.320774 | 8.182250 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.087889 | 0.003396 | 0.087539 | 0.084057 | 0.092249 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 0.006705 | 0.000053 | 0.006695 | 0.006641 | 0.006773 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 0.647745 | 0.002659 | 0.647147 | 0.644190 | 0.651385 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 8.855205 | 0.414971 | 8.694301 | 8.543737 | 9.544901 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | CLEAN | yes | 0.085542 | 0.004367 | 0.087334 | 0.080068 | 0.089696 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | CLEAN | yes | 0.006669 | 0.000136 | 0.006590 | 0.006552 | 0.006821 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 0.643504 | 0.003751 | 0.643942 | 0.638926 | 0.648869 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 8.929671 | 0.351987 | 8.829131 | 8.463209 | 9.335595 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | CLEAN | yes | 0.083539 | 0.000464 | 0.083635 | 0.082731 | 0.083847 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | CLEAN | yes | 0.006555 | 0.000034 | 0.006551 | 0.006521 | 0.006608 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 0.636962 | 0.009722 | 0.631634 | 0.628638 | 0.649054 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 8.723815 | 0.120671 | 8.701285 | 8.590991 | 8.898225 |
| `tail_only_survivor` | M1 Sampled Entropy | CLEAN | yes | 0.082840 | 0.002591 | 0.082265 | 0.079721 | 0.086764 |
| `tail_only_survivor` | M2 Sampled Exact | CLEAN | yes | 0.006530 | 0.000074 | 0.006505 | 0.006480 | 0.006660 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.638987 | 0.010836 | 0.633234 | 0.629777 | 0.651534 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 8.580068 | 0.070847 | 8.603919 | 8.478356 | 8.651057 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.084078 | 0.001617 | 0.084404 | 0.081409 | 0.085662 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.006635 | 0.000009 | 0.006634 | 0.006625 | 0.006649 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 0.635954 | 0.007632 | 0.634252 | 0.626842 | 0.646116 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 8.695989 | 0.073779 | 8.679007 | 8.603340 | 8.791149 |

### Verification Method Comparison (512 MiB, 4 KiB blocks, n=131,072)

| Case | Surviving | M1 Entropy (1.000%) | M2 Exact (1.000%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (104.5 ms) | DIRTY (11.2 ms) | DIRTY (693.2 ms, 774.5 MB/s) | DIRTY (1 / 0, 964 ms, 556.9 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (107.7 ms) | DIRTY (12.2 ms) | DIRTY (683.9 ms, 785.1 MB/s) | DIRTY (1 / 1, 1392 ms, 385.8 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (88.1 ms) | CLEAN (7.0 ms) | CLEAN (651.9 ms, 823.5 MB/s) | CLEAN (0 / 0, 6794 ms, 79.0 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (89.3 ms) | DIRTY (12.4 ms) | DIRTY (716.9 ms, 748.9 MB/s) | CLEAN (0 / 0, 6892 ms, 77.9 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (118.5 ms) | DIRTY (13.7 ms) | DIRTY (722.2 ms, 743.4 MB/s) | DIRTY (0 / 1, 4525 ms, 118.6 MB/s) | no |
| `partial_wipe_10pct` | 9.9998% | DIRTY (95.8 ms) | DIRTY (8.3 ms) | DIRTY (670.2 ms, 801.0 MB/s) | DIRTY (0 / 1, 7884 ms, 68.1 MB/s) | no |
| `partial_wipe_1pct` | 1.0002% | DIRTY (87.9 ms) | DIRTY (6.7 ms) | DIRTY (647.8 ms, 828.8 MB/s) | DIRTY (0 / 1, 8855 ms, 60.6 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0999% | CLEAN (85.5 ms) | CLEAN (6.7 ms) | DIRTY (643.5 ms, 834.3 MB/s) | DIRTY (0 / 1, 8930 ms, 60.1 MB/s) | YES |
| `partial_wipe_0_05pct` | 0.0504% | CLEAN (83.5 ms) | CLEAN (6.6 ms) | DIRTY (637.0 ms, 842.9 MB/s) | DIRTY (0 / 1, 8724 ms, 61.5 MB/s) | YES |
| `tail_only_survivor` | 0.0015% | CLEAN (82.8 ms) | CLEAN (6.5 ms) | DIRTY (639.0 ms, 840.2 MB/s) | DIRTY (0 / 1, 8580 ms, 62.6 MB/s) | YES |
| `metadata_only_survivor` | 0.0282% | DIRTY (84.1 ms) | DIRTY (6.6 ms) | DIRTY (636.0 ms, 844.2 MB/s) | DIRTY (1 / 0, 8696 ms, 61.7 MB/s) | no |

### Detection-Threshold Curve (512 MiB, 200 trials)

| Case | Dirty Blocks | Surviving | Sampled Fraction | M1/M2 Empirical | Analytical | M2 Full | M3 PhotoRec | M3 pytsk3 |
|---|---:|---:|---:|---:|---:|---|---|---|
| `partial_wipe_50pct` | 65536/131072 | 50.0000% | 1.000% (1311 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_10pct` | 13107/131072 | 9.9998% | 1.000% (1311 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_1pct` | 1311/131072 | 1.0002% | 1.000% (1311 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_0_1pct` | 131/131072 | 0.0999% | 1.000% (1311 blks) | 151/200 (75.5%) | 73.2% | DIRTY | 1 | 0 |
| `partial_wipe_0_05pct` | 66/131072 | 0.0504% | 1.000% (1311 blks) | 105/200 (52.5%) | 48.5% | DIRTY | 1 | 0 |
| `tail_only_survivor` | 2/131072 | 0.0015% | 1.000% (1311 blks) | 4/200 (2.0%) | 2.0% | DIRTY | 1 | 0 |
| `metadata_only_survivor` | 37/131072 | 0.0282% | 1.000% (1311 blks) | 71/200 (35.5%) | 31.1% | DIRTY | 0 | 1 |

## 2 GiB (4 KiB blocks, n=524,288, warmup=1, repeats=5)

### Pooled Method Summary (across fixtures and repeats)

| Method | Samples | Mean (s) | SD (s) | Median (s) | Min–Max (s) | Mean Rate (MB/s) |
|---|---:|---:|---:|---:|---:|---:|
| M1 Sampled Entropy (4 KiB) | 2,622 (0.500%) | 0.227836 | 0.063411 | 0.212670 | 0.159129–0.394561 | 50.24 |
| M2 Exact Sampled (4 KiB) | 2,622 (0.500%) | 0.023548 | 0.008989 | 0.022814 | 0.013306–0.041004 | 525.75 |
| M2 Exact Full (100%) | 524,288 (100.000%) | 2.951719 | 0.489513 | 2.794986 | 2.540012–4.731876 | 742.03 |
| M3 Recovery Scan | full stream | 38.006797 | 27.327665 | 32.472748 | 2.781182–132.280675 | 147.99 |

### Per-Fixture Timing Cells (2 GiB, warmup=1, repeats=5)

| Case | Method | Verdict | Repeats OK | Mean (s) | SD (s) | Median (s) | Min (s) | Max (s) |
|---|---|---|---|---:|---:|---:|---:|---:|
| `positive_control_fat16_plaintext` | M1 Sampled Entropy | DIRTY | yes | 0.201398 | 0.005097 | 0.199663 | 0.196455 | 0.209717 |
| `positive_control_fat16_plaintext` | M2 Sampled Exact | DIRTY | yes | 0.025934 | 0.004078 | 0.024132 | 0.023507 | 0.033099 |
| `positive_control_fat16_plaintext` | M2 Full (M2F) | DIRTY | yes | 2.750352 | 0.048641 | 2.729785 | 2.693637 | 2.813606 |
| `positive_control_fat16_plaintext` | M3 Recovery | DIRTY | yes | 3.012533 | 0.188264 | 3.071332 | 2.781182 | 3.234651 |
| `positive_control_unwiped` | M1 Sampled Entropy | DIRTY | yes | 0.254664 | 0.028946 | 0.264916 | 0.217698 | 0.285231 |
| `positive_control_unwiped` | M2 Sampled Exact | DIRTY | yes | 0.035414 | 0.000789 | 0.035647 | 0.034345 | 0.036310 |
| `positive_control_unwiped` | M2 Full (M2F) | DIRTY | yes | 2.790353 | 0.046388 | 2.790327 | 2.725845 | 2.843058 |
| `positive_control_unwiped` | M3 Recovery | DIRTY | yes | 5.106647 | 0.196752 | 5.048103 | 4.902081 | 5.430977 |
| `clean_control_wiped` | M1 Sampled Entropy | CLEAN | yes | 0.221418 | 0.011467 | 0.213984 | 0.212670 | 0.236167 |
| `clean_control_wiped` | M2 Sampled Exact | CLEAN | yes | 0.016998 | 0.000277 | 0.016877 | 0.016700 | 0.017408 |
| `clean_control_wiped` | M2 Full (M2F) | CLEAN | yes | 2.813770 | 0.132081 | 2.792872 | 2.703859 | 3.039767 |
| `clean_control_wiped` | M3 Recovery | CLEAN | yes | 39.183749 | 2.699844 | 39.095502 | 36.453961 | 43.522787 |
| `encrypted_residue` | M1 Sampled Entropy | CLEAN | yes | 0.275111 | 0.012555 | 0.277868 | 0.254112 | 0.287678 |
| `encrypted_residue` | M2 Sampled Exact | DIRTY | yes | 0.038307 | 0.001519 | 0.037666 | 0.037397 | 0.041004 |
| `encrypted_residue` | M2 Full (M2F) | DIRTY | yes | 3.261466 | 0.073360 | 3.271044 | 3.179093 | 3.371838 |
| `encrypted_residue` | M3 Recovery | CLEAN | yes | 40.295873 | 1.627324 | 39.519092 | 38.850813 | 42.393928 |
| `partial_wipe_50pct` | M1 Sampled Entropy | DIRTY | yes | 0.214679 | 0.011133 | 0.215258 | 0.202994 | 0.230457 |
| `partial_wipe_50pct` | M2 Sampled Exact | DIRTY | yes | 0.027605 | 0.000541 | 0.027792 | 0.026901 | 0.028197 |
| `partial_wipe_50pct` | M2 Full (M2F) | DIRTY | yes | 2.916856 | 0.127031 | 2.933059 | 2.768364 | 3.101205 |
| `partial_wipe_50pct` | M3 Recovery | DIRTY | yes | 25.075558 | 0.984432 | 25.088592 | 23.650319 | 26.409368 |
| `partial_wipe_10pct` | M1 Sampled Entropy | DIRTY | yes | 0.186305 | 0.002254 | 0.186748 | 0.182515 | 0.188212 |
| `partial_wipe_10pct` | M2 Sampled Exact | DIRTY | yes | 0.017904 | 0.000142 | 0.017875 | 0.017768 | 0.018072 |
| `partial_wipe_10pct` | M2 Full (M2F) | DIRTY | yes | 2.973149 | 0.184389 | 2.941512 | 2.790913 | 3.247293 |
| `partial_wipe_10pct` | M3 Recovery | DIRTY | yes | 57.749848 | 9.992245 | 54.279101 | 46.972137 | 73.520756 |
| `partial_wipe_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.294550 | 0.011620 | 0.290736 | 0.282296 | 0.313398 |
| `partial_wipe_1pct` | M2 Sampled Exact | DIRTY | yes | 0.022747 | 0.000301 | 0.022814 | 0.022273 | 0.023093 |
| `partial_wipe_1pct` | M2 Full (M2F) | DIRTY | yes | 4.260684 | 0.421175 | 4.424317 | 3.795807 | 4.731876 |
| `partial_wipe_1pct` | M3 Recovery | DIRTY | yes | 54.076819 | 1.654895 | 54.070312 | 52.219421 | 55.895896 |
| `partial_wipe_0_1pct` | M1 Sampled Entropy | DIRTY | yes | 0.364887 | 0.041328 | 0.376480 | 0.294531 | 0.394561 |
| `partial_wipe_0_1pct` | M2 Sampled Exact | DIRTY | yes | 0.033339 | 0.002972 | 0.032813 | 0.029467 | 0.037246 |
| `partial_wipe_0_1pct` | M2 Full (M2F) | DIRTY | yes | 3.027967 | 0.143083 | 3.049395 | 2.809718 | 3.179929 |
| `partial_wipe_0_1pct` | M3 Recovery | DIRTY | yes | 33.976218 | 4.012804 | 31.945163 | 30.192893 | 39.278137 |
| `partial_wipe_0_05pct` | M1 Sampled Entropy | DIRTY | yes | 0.164095 | 0.001011 | 0.164568 | 0.162322 | 0.164749 |
| `partial_wipe_0_05pct` | M2 Sampled Exact | DIRTY | yes | 0.013400 | 0.000069 | 0.013391 | 0.013306 | 0.013498 |
| `partial_wipe_0_05pct` | M2 Full (M2F) | DIRTY | yes | 2.563285 | 0.012622 | 2.558140 | 2.553838 | 2.585346 |
| `partial_wipe_0_05pct` | M3 Recovery | DIRTY | yes | 30.329943 | 1.246544 | 30.354366 | 28.689033 | 31.977408 |
| `tail_only_survivor` | M1 Sampled Entropy | CLEAN | yes | 0.163463 | 0.003956 | 0.162238 | 0.159129 | 0.169128 |
| `tail_only_survivor` | M2 Sampled Exact | CLEAN | yes | 0.013597 | 0.000132 | 0.013638 | 0.013398 | 0.013736 |
| `tail_only_survivor` | M2 Full (M2F) | DIRTY | yes | 2.559617 | 0.014755 | 2.559853 | 2.543191 | 2.580464 |
| `tail_only_survivor` | M3 Recovery | DIRTY | yes | 31.633321 | 0.479796 | 31.438724 | 31.303461 | 32.472748 |
| `metadata_only_survivor` | M1 Sampled Entropy | DIRTY | yes | 0.165628 | 0.003547 | 0.165367 | 0.161311 | 0.169653 |
| `metadata_only_survivor` | M2 Sampled Exact | DIRTY | yes | 0.013783 | 0.000552 | 0.013471 | 0.013352 | 0.014661 |
| `metadata_only_survivor` | M2 Full (M2F) | DIRTY | yes | 2.551405 | 0.007344 | 2.554727 | 2.540012 | 2.558646 |
| `metadata_only_survivor` | M3 Recovery | DIRTY | yes | 97.634266 | 38.081538 | 112.449293 | 33.372770 | 132.280675 |

### Verification Method Comparison (2 GiB, 4 KiB blocks, n=524,288)

| Case | Surviving | M1 Entropy (0.500%) | M2 Exact (0.500%) | M2 Exact (100%) | M3 Recovery (pytsk3 / PhotoRec, early-exit on clean/headerless) | Disagreement |
|---|---:|---|---|---|---|---|
| `positive_control_fat16_plaintext` | 100.0000% | DIRTY (201.4 ms) | DIRTY (25.9 ms) | DIRTY (2750.3 ms, 780.8 MB/s) | DIRTY (1 / 0, 3013 ms, 712.9 MB/s) | no |
| `positive_control_unwiped` | 100.0000% | DIRTY (254.7 ms) | DIRTY (35.4 ms) | DIRTY (2790.3 ms, 769.6 MB/s) | DIRTY (1 / 1, 5107 ms, 420.5 MB/s) | no |
| `clean_control_wiped` | 0.0000% | CLEAN (221.4 ms) | CLEAN (17.0 ms) | CLEAN (2813.8 ms, 763.2 MB/s) | CLEAN (0 / 0, 39184 ms, 54.8 MB/s) | no |
| `encrypted_residue` | 100.0000% | CLEAN (275.1 ms) | DIRTY (38.3 ms) | DIRTY (3261.5 ms, 658.4 MB/s) | CLEAN (0 / 0, 40296 ms, 53.3 MB/s) | YES |
| `partial_wipe_50pct` | 50.0000% | DIRTY (214.7 ms) | DIRTY (27.6 ms) | DIRTY (2916.9 ms, 736.2 MB/s) | DIRTY (0 / 1, 25076 ms, 85.6 MB/s) | no |
| `partial_wipe_10pct` | 10.0000% | DIRTY (186.3 ms) | DIRTY (17.9 ms) | DIRTY (2973.2 ms, 722.3 MB/s) | DIRTY (0 / 1, 57750 ms, 37.2 MB/s) | no |
| `partial_wipe_1pct` | 1.0000% | DIRTY (294.6 ms) | DIRTY (22.8 ms) | DIRTY (4260.7 ms, 504.0 MB/s) | DIRTY (0 / 1, 54077 ms, 39.7 MB/s) | no |
| `partial_wipe_0_1pct` | 0.0999% | DIRTY (364.9 ms) | DIRTY (33.3 ms) | DIRTY (3028.0 ms, 709.2 MB/s) | DIRTY (0 / 1, 33976 ms, 63.2 MB/s) | no |
| `partial_wipe_0_05pct` | 0.0500% | DIRTY (164.1 ms) | DIRTY (13.4 ms) | DIRTY (2563.3 ms, 837.8 MB/s) | DIRTY (0 / 1, 30330 ms, 70.8 MB/s) | no |
| `tail_only_survivor` | 0.0004% | CLEAN (163.5 ms) | CLEAN (13.6 ms) | DIRTY (2559.6 ms, 839.0 MB/s) | DIRTY (0 / 1, 31633 ms, 67.9 MB/s) | YES |
| `metadata_only_survivor` | 0.0177% | DIRTY (165.6 ms) | DIRTY (13.8 ms) | DIRTY (2551.4 ms, 841.7 MB/s) | DIRTY (1 / 0, 97634 ms, 22.0 MB/s) | no |

### Detection-Threshold Curve (2 GiB, 200 trials)

| Case | Dirty Blocks | Surviving | Sampled Fraction | M1/M2 Empirical | Analytical | M2 Full | M3 PhotoRec | M3 pytsk3 |
|---|---:|---:|---:|---:|---:|---|---|---|
| `partial_wipe_50pct` | 262144/524288 | 50.0000% | 0.500% (2622 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_10pct` | 52429/524288 | 10.0000% | 0.500% (2622 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_1pct` | 5243/524288 | 1.0000% | 0.500% (2622 blks) | 200/200 (100.0%) | 100.0% | DIRTY | 1 | 0 |
| `partial_wipe_0_1pct` | 524/524288 | 0.0999% | 0.500% (2622 blks) | 187/200 (93.5%) | 92.8% | DIRTY | 1 | 0 |
| `partial_wipe_0_05pct` | 262/524288 | 0.0500% | 0.500% (2622 blks) | 149/200 (74.5%) | 73.1% | DIRTY | 1 | 0 |
| `tail_only_survivor` | 2/524288 | 0.0004% | 0.500% (2622 blks) | 3/200 (1.5%) | 1.0% | DIRTY | 1 | 0 |
| `metadata_only_survivor` | 93/524288 | 0.0177% | 0.500% (2622 blks) | 84/200 (42.0%) | 37.3% | DIRTY | 0 | 1 |

