# Forensic Corpus Evaluation Results

Date: `2026-12-26T01:08:05+05:30` | Platform: `macOS-27.3-arm64-arm-64bit` | Python: `3.12.16` | Keystream: `aes-ctr` | Wipe seed: `766572612d6578706572696d656e742d776970652d736565642d30303031` | Wall time: `55.46 s`

Tools: PhotoRec `/Users/pushpam/Documents/Projects/vera/study/photorec_libjpeg/build_nojpeg/src/photorec`, bulk_extractor `/opt/homebrew/bin/bulk_extractor`

## 1. Corpus Provenance

| Image | Corpus | Size (bytes) | Image SHA-256 | URL | GT (Contig / Frag) | Download Date |
|---|---|---:|---|---|---:|---|
| `dfrws2006` | DFRWS 2006 | 49,999,872 | `9d24547c9d8a1760...` | https://www.dropbox.com/s/genp058scvl8hbp/dfrws-2006-challenge.zip?dl=1 | 32 (15 / 17) | `2026-12-18T14:55:38+05:30` |
| `L0_Graphic` | NIST CFReDS | 64,769,536 | `4d63d314f34a7349...` | https://cfreds-archive.nist.gov/FileCarving/Images/L0_Graphic.dd.bz2 | 6 (6 / 0) | `2026-12-18T14:55:58+05:30` |
| `L1_Graphic` | NIST CFReDS | 64,769,536 | `af5466ba970cb6a3...` | https://cfreds-archive.nist.gov/FileCarving/Images/L1_Graphic.dd.bz2 | 6 (6 / 0) | `2026-12-18T14:56:06+05:30` |
| `L2_Graphic` | NIST CFReDS | 64,769,536 | `28f55a4740cba6bf...` | https://cfreds-archive.nist.gov/FileCarving/Images/L2_Graphic.dd.bz2 | 6 (0 / 6) | `2026-12-18T14:56:12+05:30` |
| `L3_Graphic` | NIST CFReDS | 48,236,032 | `710cd009de4c319a...` | https://cfreds-archive.nist.gov/FileCarving/Images/L3_Graphic.dd.bz2 | 6 (0 / 6) | `2026-12-18T14:56:16+05:30` |
| `L4_Graphic` | NIST CFReDS | 49,470,976 | `84ef089b045ee3a4...` | https://cfreds-archive.nist.gov/FileCarving/Images/L4_Graphic.dd.bz2 | 7 (3 / 4) | `2026-12-18T14:56:23+05:30` |
| `L5_Graphic` | NIST CFReDS | 50,216,448 | `e30468ff23e794b8...` | https://cfreds-archive.nist.gov/FileCarving/Images/L5_Graphic.dd.bz2 | 6 (0 / 6) | `2026-12-18T14:56:30+05:30` |

## 2. Positive Control: Recovery Recall by Image & Engine

| Image | Scope | Exact | Complete+Extra | Partial (>=512B) | Exact Recall (95% CI) | Exact+Complete Recall (95% CI) | Unmatched | Verdict / Runtime |
|---|---|---:|---:|---:|---|---|---:|---|
| `dfrws2006` | pytsk3 | 0 | 0 | 0 | 0/32 (0.0%, 0.0–10.7%) | 0/32 (0.0%, 0.0–10.7%) | 0 | data_found (ran, 0.01s) |
| `dfrws2006` | photorec | 14 | 0 | 9 | 14/32 (43.8%, 28.2–60.7%) | 14/32 (43.8%, 28.2–60.7%) | 4 | data_found (ran, 0.33s) |
| `dfrws2006` | png_gap_carver | 0 | 0 | 0 | 0/32 (0.0%, 0.0–10.7%) | 0/32 (0.0%, 0.0–10.7%) | 0 | data_found (ran, 0.08s) |
| `dfrws2006` | union (3 engines) | 14 | 0 | 9 | 14/32 (43.8%, 28.2–60.7%) | 14/32 (43.8%, 28.2–60.7%) | 4 | data_found (9.78s total) |
| `L0_Graphic` | pytsk3 | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.02s) |
| `L0_Graphic` | photorec | 4 | 2 | 0 | 4/6 (66.7%, 30.0–90.3%) | 6/6 (100.0%, 61.0–100.0%) | 0 | data_found (ran, 0.22s) |
| `L0_Graphic` | png_gap_carver | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.14s) |
| `L0_Graphic` | union (3 engines) | 4 | 2 | 0 | 4/6 (66.7%, 30.0–90.3%) | 6/6 (100.0%, 61.0–100.0%) | 0 | data_found (3.81s total) |
| `L1_Graphic` | pytsk3 | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.02s) |
| `L1_Graphic` | photorec | 4 | 2 | 0 | 4/6 (66.7%, 30.0–90.3%) | 6/6 (100.0%, 61.0–100.0%) | 0 | data_found (ran, 0.22s) |
| `L1_Graphic` | png_gap_carver | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.16s) |
| `L1_Graphic` | union (3 engines) | 4 | 2 | 0 | 4/6 (66.7%, 30.0–90.3%) | 6/6 (100.0%, 61.0–100.0%) | 0 | data_found (3.55s total) |
| `L2_Graphic` | pytsk3 | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.02s) |
| `L2_Graphic` | photorec | 0 | 0 | 3 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.41s) |
| `L2_Graphic` | png_gap_carver | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.08s) |
| `L2_Graphic` | union (3 engines) | 0 | 0 | 3 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (3.02s total) |
| `L3_Graphic` | pytsk3 | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.02s) |
| `L3_Graphic` | photorec | 0 | 0 | 1 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 1 | data_found (ran, 0.13s) |
| `L3_Graphic` | png_gap_carver | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.03s) |
| `L3_Graphic` | union (3 engines) | 0 | 0 | 1 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 1 | data_found (1.33s total) |
| `L4_Graphic` | pytsk3 | 0 | 0 | 0 | 0/7 (0.0%, 0.0–35.4%) | 0/7 (0.0%, 0.0–35.4%) | 0 | data_found (ran, 0.02s) |
| `L4_Graphic` | photorec | 3 | 1 | 2 | 3/7 (42.9%, 15.8–75.0%) | 4/7 (57.1%, 25.1–84.2%) | 0 | data_found (ran, 0.18s) |
| `L4_Graphic` | png_gap_carver | 0 | 0 | 0 | 0/7 (0.0%, 0.0–35.4%) | 0/7 (0.0%, 0.0–35.4%) | 0 | data_found (ran, 0.12s) |
| `L4_Graphic` | union (3 engines) | 3 | 1 | 2 | 3/7 (42.9%, 15.8–75.0%) | 4/7 (57.1%, 25.1–84.2%) | 0 | data_found (2.43s total) |
| `L5_Graphic` | pytsk3 | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.02s) |
| `L5_Graphic` | photorec | 0 | 0 | 3 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.27s) |
| `L5_Graphic` | png_gap_carver | 1 | 0 | 0 | 1/6 (16.7%, 3.0–56.4%) | 1/6 (16.7%, 3.0–56.4%) | 0 | data_found (ran, 0.22s) |
| `L5_Graphic` | union (3 engines) | 1 | 0 | 3 | 1/6 (16.7%, 3.0–56.4%) | 1/6 (16.7%, 3.0–56.4%) | 0 | data_found (3.56s total) |

## 3. Contiguous vs Fragmented Ground-Truth Split

| Image | Engine | Contiguous (Exact / +Extra / Partial) | Fragmented (Exact / +Extra / Partial) |
|---|---|---|---|
| `dfrws2006` | photorec | 12/15 (80.0%, CI 54.8–93.0%) [partial=0] | 2/17 (11.8%, CI 3.3–34.3%) [partial=9] |
| `dfrws2006` | png_gap_carver | 0/15 (0.0%, CI 0.0–20.4%) [partial=0] | 0/17 (0.0%, CI 0.0–18.4%) [partial=0] |
| `dfrws2006` | union | 12/15 (80.0%, CI 54.8–93.0%) [partial=0] | 2/17 (11.8%, CI 3.3–34.3%) [partial=9] |
| `L0_Graphic` | photorec | exact 4/6 (66.7%, CI 30.0–90.3%); exact+extra 6/6 (100.0%, CI 61.0–100.0%) [partial=0] | n/a (0) |
| `L0_Graphic` | png_gap_carver | 0/6 (0.0%, CI 0.0–39.0%) [partial=0] | n/a (0) |
| `L0_Graphic` | union | exact 4/6 (66.7%, CI 30.0–90.3%); exact+extra 6/6 (100.0%, CI 61.0–100.0%) [partial=0] | n/a (0) |
| `L1_Graphic` | photorec | exact 4/6 (66.7%, CI 30.0–90.3%); exact+extra 6/6 (100.0%, CI 61.0–100.0%) [partial=0] | n/a (0) |
| `L1_Graphic` | png_gap_carver | 0/6 (0.0%, CI 0.0–39.0%) [partial=0] | n/a (0) |
| `L1_Graphic` | union | exact 4/6 (66.7%, CI 30.0–90.3%); exact+extra 6/6 (100.0%, CI 61.0–100.0%) [partial=0] | n/a (0) |
| `L2_Graphic` | photorec | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=3] |
| `L2_Graphic` | png_gap_carver | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=0] |
| `L2_Graphic` | union | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=3] |
| `L3_Graphic` | photorec | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=1] |
| `L3_Graphic` | png_gap_carver | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=0] |
| `L3_Graphic` | union | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=1] |
| `L4_Graphic` | photorec | exact 2/3 (66.7%, CI 20.8–93.8%); exact+extra 3/3 (100.0%, CI 43.9–100.0%) [partial=0] | 1/4 (25.0%, CI 4.6–69.9%) [partial=2] |
| `L4_Graphic` | png_gap_carver | 0/3 (0.0%, CI 0.0–56.1%) [partial=0] | 0/4 (0.0%, CI 0.0–49.0%) [partial=0] |
| `L4_Graphic` | union | exact 2/3 (66.7%, CI 20.8–93.8%); exact+extra 3/3 (100.0%, CI 43.9–100.0%) [partial=0] | 1/4 (25.0%, CI 4.6–69.9%) [partial=2] |
| `L5_Graphic` | photorec | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=3] |
| `L5_Graphic` | png_gap_carver | n/a (0) | 1/6 (16.7%, CI 3.0–56.4%) [partial=0] |
| `L5_Graphic` | union | n/a (0) | 1/6 (16.7%, CI 3.0–56.4%) [partial=3] |

## 4. Per-Category (File Type) Recall (Union of File Engines)

| Image | Type | Count | Exact | Complete+Extra | Partial | Exact+Complete Recall (95% CI) |
|---|---|---:|---:|---:|---:|---|
| `dfrws2006` | `doc` | 5 | 3 | 0 | 0 | 3/5 (60.0%, 23.1–88.2%) |
| `dfrws2006` | `html` | 6 | 2 | 0 | 4 | 2/6 (33.3%, 9.7–70.0%) |
| `dfrws2006` | `jpg` | 14 | 7 | 0 | 5 | 7/14 (50.0%, 26.8–73.2%) |
| `dfrws2006` | `txt` | 3 | 0 | 0 | 0 | 0/3 (0.0%, 0.0–56.1%) |
| `dfrws2006` | `xls` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `dfrws2006` | `zip` | 3 | 2 | 0 | 0 | 2/3 (66.7%, 20.8–93.8%) |
| `L0_Graphic` | `bmp` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L0_Graphic` | `gif` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L0_Graphic` | `jpg` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L0_Graphic` | `pcx` | 1 | 0 | 1 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L0_Graphic` | `png` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L0_Graphic` | `tif` | 1 | 0 | 1 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L1_Graphic` | `bmp` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L1_Graphic` | `gif` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L1_Graphic` | `jpg` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L1_Graphic` | `pcx` | 1 | 0 | 1 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L1_Graphic` | `png` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L1_Graphic` | `tif` | 1 | 0 | 1 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L2_Graphic` | `bmp` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L2_Graphic` | `gif` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L2_Graphic` | `jpg` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L2_Graphic` | `pcx` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L2_Graphic` | `png` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L2_Graphic` | `tif` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L3_Graphic` | `bmp` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L3_Graphic` | `gif` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L3_Graphic` | `jpg` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L3_Graphic` | `pcx` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L3_Graphic` | `png` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L3_Graphic` | `tif` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L4_Graphic` | `bmp` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L4_Graphic` | `gif` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L4_Graphic` | `jpg` | 2 | 1 | 0 | 1 | 1/2 (50.0%, 9.4–90.5%) |
| `L4_Graphic` | `pcx` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L4_Graphic` | `png` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L4_Graphic` | `tif` | 1 | 0 | 1 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L5_Graphic` | `bmp` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L5_Graphic` | `gif` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L5_Graphic` | `jpg` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L5_Graphic` | `pcx` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L5_Graphic` | `png` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L5_Graphic` | `tif` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |

## 5. Negative Control: Wipe & Four-Path Verification

| Image | State | M1 Entropy | M2 Sampled Exact | M2 Full Exact | M3 Recovery (Post-Erase Verdict) |
|---|---|---|---|---|---|
| `dfrws2006` | unwiped | DIRTY (42.5 ms) | DIRTY (4.1 ms) | DIRTY (207.7 ms) | DIRTY (27 file, 41 total, 9.78s) |
| `dfrws2006` | wiped | CLEAN (29.8 ms) | CLEAN (7.1 ms) | CLEAN (192.8 ms) | CLEAN (0 file, 0 total, 2.26s) |
| `L0_Graphic` | unwiped | DIRTY (51.0 ms) | DIRTY (3.5 ms) | DIRTY (253.2 ms) | DIRTY (6 file, 15 total, 3.81s) |
| `L0_Graphic` | wiped | CLEAN (31.4 ms) | CLEAN (3.6 ms) | CLEAN (261.6 ms) | CLEAN (0 file, 0 total, 2.58s) |
| `L1_Graphic` | unwiped | DIRTY (58.6 ms) | DIRTY (4.1 ms) | DIRTY (578.4 ms) | DIRTY (6 file, 15 total, 3.55s) |
| `L1_Graphic` | wiped | CLEAN (43.6 ms) | CLEAN (2.8 ms) | CLEAN (317.5 ms) | CLEAN (0 file, 0 total, 3.07s) |
| `L2_Graphic` | unwiped | DIRTY (45.8 ms) | DIRTY (4.3 ms) | DIRTY (213.1 ms) | DIRTY (3 file, 12 total, 3.02s) |
| `L2_Graphic` | wiped | CLEAN (18.8 ms) | CLEAN (2.6 ms) | CLEAN (145.7 ms) | CLEAN (0 file, 0 total, 1.56s) |
| `L3_Graphic` | unwiped | DIRTY (34.1 ms) | DIRTY (3.3 ms) | DIRTY (148.3 ms) | DIRTY (2 file, 7 total, 1.33s) |
| `L3_Graphic` | wiped | CLEAN (14.1 ms) | CLEAN (1.7 ms) | CLEAN (117.8 ms) | CLEAN (0 file, 0 total, 1.24s) |
| `L4_Graphic` | unwiped | DIRTY (47.1 ms) | DIRTY (5.1 ms) | DIRTY (240.6 ms) | DIRTY (6 file, 15 total, 2.43s) |
| `L4_Graphic` | wiped | CLEAN (22.0 ms) | CLEAN (3.4 ms) | CLEAN (205.4 ms) | CLEAN (0 file, 0 total, 1.57s) |
| `L5_Graphic` | unwiped | DIRTY (41.9 ms) | DIRTY (3.0 ms) | DIRTY (457.3 ms) | DIRTY (5 file, 14 total, 3.56s) |
| `L5_Graphic` | wiped | CLEAN (23.9 ms) | CLEAN (2.9 ms) | CLEAN (228.9 ms) | CLEAN (0 file, 0 total, 2.39s) |

