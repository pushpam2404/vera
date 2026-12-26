# PngGapEngine Synthetic Recall & False-Output Study

Date: `2026-12-18T14:57:26+05:30` | Platform: `macOS-27.3-arm64-arm-64bit` (`arm64`) | CPU: `Apple M4` (10 logical) | RAM: `16.0 GiB` | Python: `3.12.16` | Total wall time: `62.78 s`

Engine: `png_gap_carver` (`cluster_sizes=[4096, 512]`, `max_gap_bytes=16 MiB`, `max_span_bytes=32 MiB`, `max_pairs=2000`, `max_candidates=100000`, `chunk_size=4 MiB`).

PNG corpus (1000 unique PNGs across seeds `0..199`: 601 noisy, 399 smooth): min `8,638` B (8.4 KiB), p10 `15,789` B (15.4 KiB), median `102,143` B (99.7 KiB), p90 `639,125` B (624.1 KiB), max `1,016,377` B (992.6 KiB).

| Condition | Trials (Planted) | Recall % [95% Wilson CI] | False outputs (total / imgs>=1) | Median / Max runtime (ms) |
|---|---:|---:|---:|---:|
| 1a. Bifragmented, random gap (g=1 cluster / 4 KiB) | 200 (200) | 200/200 (100.00% [98.12–100.00%]) | 0 (0.000/img, 0/200 imgs) | 10.37 / 13.80 |
| 1b. Bifragmented, random gap (g=8 clusters / 32 KiB) | 200 (200) | 200/200 (100.00% [98.12–100.00%]) | 0 (0.000/img, 0/200 imgs) | 10.34 / 13.63 |
| 1c. Bifragmented, random gap (g=64 clusters / 256 KiB) | 200 (200) | 200/200 (100.00% [98.12–100.00%]) | 0 (0.000/img, 0/200 imgs) | 10.40 / 25.75 |
| 1d. Bifragmented, random gap (g=512 clusters / 2 MiB) | 200 (200) | 200/200 (100.00% [98.12–100.00%]) | 0 (0.000/img, 0/200 imgs) | 10.73 / 84.11 |
| 2. Bifragmented, zero gap (g=8 clusters / 32 KiB) | 200 (200) | 200/200 (100.00% [98.12–100.00%]) | 0 (0.000/img, 0/200 imgs) | 10.39 / 95.90 |
| 3. Bifragmented, decoy PNG interior gap (g=8 clusters / 32 KiB) | 200 (200) | 200/200 (100.00% [98.12–100.00%]) | 0 (0.000/img, 0/200 imgs) | 10.44 / 292.36 |
| 4. Five interleaved bifragmented PNGs (g=8 clusters) | 200 (1000) | 1000/1000 (100.00% [99.62–100.00%]) | 0 (0.000/img, 0/200 imgs) | 16.34 / 39.05 |
| 5a. Expected failure: gap > 16 MiB (g=4160 clusters / 16.25 MiB) | 200 (200) | 0/200 (0.00% [0.00–1.88%]) | 0 (0.000/img, 0/200 imgs) | 32.75 / 56.45 |
| 5b. Expected failure: three fragments (g=8 clusters each) | 200 (200) | 0/200 (0.00% [0.00–1.88%]) | 0 (0.000/img, 0/200 imgs) | 10.44 / 63.45 |
| 5c. Expected failure: frag2 before frag1 (g=8 clusters) | 200 (200) | 0/200 (0.00% [0.00–1.88%]) | 0 (0.000/img, 0/200 imgs) | 10.03 / 20.55 |
| 6. Contiguous PNG control (expected skip, no duplicate) | 200 (200) | Skipped 200/200 (100.0% [98.1–100.0%]); 0 dup | 0 (0.000/img, 0/200 imgs) | 10.13 / 40.06 |

Engine exceptions across all 2200 image scans: `0`.
