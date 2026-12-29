# Forensic Corpus Evaluation Results

Date: `2026-12-30T02:58:23+05:30` | Platform: `macOS-27.3.1-arm64-arm-64bit` | Python: `3.12.16` | Keystream: `aes-ctr` | Wipe seed: `766572612d6578706572696d656e742d776970652d736565642d30303031` | Wall time: `134.23 s`

Tools: PhotoRec `/Users/pushpam/Documents/Projects/vera/study/photorec_libjpeg/build_jpeg/src/photorec`, bulk_extractor `/opt/homebrew/bin/bulk_extractor`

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
| `dfrws2006` | photorec | 16 | 0 | 4 | 16/32 (50.0%, 33.6–66.4%) | 16/32 (50.0%, 33.6–66.4%) | 4 | data_found (ran, 5.55s) |
| `dfrws2006` | png_gap_carver | 0 | 0 | 0 | 0/32 (0.0%, 0.0–10.7%) | 0/32 (0.0%, 0.0–10.7%) | 4 | data_found (ran, 0.08s) |
| `dfrws2006` | union (3 engines) | 16 | 0 | 4 | 16/32 (50.0%, 33.6–66.4%) | 16/32 (50.0%, 33.6–66.4%) | 8 | data_found (30.26s total) |
| `L0_Graphic` | pytsk3 | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.08s) |
| `L0_Graphic` | photorec | 4 | 2 | 0 | 4/6 (66.7%, 30.0–90.3%) | 6/6 (100.0%, 61.0–100.0%) | 0 | data_found (ran, 0.51s) |
| `L0_Graphic` | png_gap_carver | 1 | 0 | 0 | 1/6 (16.7%, 3.0–56.4%) | 1/6 (16.7%, 3.0–56.4%) | 0 | data_found (ran, 0.30s) |
| `L0_Graphic` | union (3 engines) | 4 | 2 | 0 | 4/6 (66.7%, 30.0–90.3%) | 6/6 (100.0%, 61.0–100.0%) | 0 | data_found (6.46s total) |
| `L1_Graphic` | pytsk3 | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.12s) |
| `L1_Graphic` | photorec | 4 | 2 | 0 | 4/6 (66.7%, 30.0–90.3%) | 6/6 (100.0%, 61.0–100.0%) | 0 | data_found (ran, 0.61s) |
| `L1_Graphic` | png_gap_carver | 1 | 0 | 0 | 1/6 (16.7%, 3.0–56.4%) | 1/6 (16.7%, 3.0–56.4%) | 0 | data_found (ran, 0.54s) |
| `L1_Graphic` | union (3 engines) | 4 | 2 | 0 | 4/6 (66.7%, 30.0–90.3%) | 6/6 (100.0%, 61.0–100.0%) | 0 | data_found (8.25s total) |
| `L2_Graphic` | pytsk3 | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.09s) |
| `L2_Graphic` | photorec | 0 | 0 | 2 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.76s) |
| `L2_Graphic` | png_gap_carver | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.09s) |
| `L2_Graphic` | union (3 engines) | 0 | 0 | 2 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (6.78s total) |
| `L3_Graphic` | pytsk3 | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.07s) |
| `L3_Graphic` | photorec | 0 | 0 | 1 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 1 | data_found (ran, 0.28s) |
| `L3_Graphic` | png_gap_carver | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.04s) |
| `L3_Graphic` | union (3 engines) | 0 | 0 | 1 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 1 | data_found (2.98s total) |
| `L4_Graphic` | pytsk3 | 0 | 0 | 0 | 0/7 (0.0%, 0.0–35.4%) | 0/7 (0.0%, 0.0–35.4%) | 0 | data_found (ran, 0.09s) |
| `L4_Graphic` | photorec | 4 | 1 | 1 | 4/7 (57.1%, 25.1–84.2%) | 5/7 (71.4%, 35.9–91.8%) | 0 | data_found (ran, 0.28s) |
| `L4_Graphic` | png_gap_carver | 1 | 0 | 0 | 1/7 (14.3%, 2.6–51.3%) | 1/7 (14.3%, 2.6–51.3%) | 0 | data_found (ran, 0.24s) |
| `L4_Graphic` | union (3 engines) | 4 | 1 | 1 | 4/7 (57.1%, 25.1–84.2%) | 5/7 (71.4%, 35.9–91.8%) | 0 | data_found (7.03s total) |
| `L5_Graphic` | pytsk3 | 0 | 0 | 0 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.04s) |
| `L5_Graphic` | photorec | 0 | 0 | 2 | 0/6 (0.0%, 0.0–39.0%) | 0/6 (0.0%, 0.0–39.0%) | 0 | data_found (ran, 0.40s) |
| `L5_Graphic` | png_gap_carver | 1 | 0 | 0 | 1/6 (16.7%, 3.0–56.4%) | 1/6 (16.7%, 3.0–56.4%) | 0 | data_found (ran, 0.42s) |
| `L5_Graphic` | union (3 engines) | 1 | 0 | 2 | 1/6 (16.7%, 3.0–56.4%) | 1/6 (16.7%, 3.0–56.4%) | 0 | data_found (5.02s total) |

## 3. Contiguous vs Fragmented Ground-Truth Split

| Image | Engine | Contiguous (Exact / +Extra / Partial) | Fragmented (Exact / +Extra / Partial) |
|---|---|---|---|
| `dfrws2006` | photorec | 12/15 (80.0%, CI 54.8–93.0%) [partial=0] | 4/17 (23.5%, CI 9.6–47.3%) [partial=4] |
| `dfrws2006` | png_gap_carver | 0/15 (0.0%, CI 0.0–20.4%) [partial=0] | 0/17 (0.0%, CI 0.0–18.4%) [partial=0] |
| `dfrws2006` | union | 12/15 (80.0%, CI 54.8–93.0%) [partial=0] | 4/17 (23.5%, CI 9.6–47.3%) [partial=4] |
| `L0_Graphic` | photorec | exact 4/6 (66.7%, CI 30.0–90.3%); exact+extra 6/6 (100.0%, CI 61.0–100.0%) [partial=0] | n/a (0) |
| `L0_Graphic` | png_gap_carver | 1/6 (16.7%, CI 3.0–56.4%) [partial=0] | n/a (0) |
| `L0_Graphic` | union | exact 4/6 (66.7%, CI 30.0–90.3%); exact+extra 6/6 (100.0%, CI 61.0–100.0%) [partial=0] | n/a (0) |
| `L1_Graphic` | photorec | exact 4/6 (66.7%, CI 30.0–90.3%); exact+extra 6/6 (100.0%, CI 61.0–100.0%) [partial=0] | n/a (0) |
| `L1_Graphic` | png_gap_carver | 1/6 (16.7%, CI 3.0–56.4%) [partial=0] | n/a (0) |
| `L1_Graphic` | union | exact 4/6 (66.7%, CI 30.0–90.3%); exact+extra 6/6 (100.0%, CI 61.0–100.0%) [partial=0] | n/a (0) |
| `L2_Graphic` | photorec | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=2] |
| `L2_Graphic` | png_gap_carver | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=0] |
| `L2_Graphic` | union | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=2] |
| `L3_Graphic` | photorec | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=1] |
| `L3_Graphic` | png_gap_carver | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=0] |
| `L3_Graphic` | union | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=1] |
| `L4_Graphic` | photorec | exact 2/3 (66.7%, CI 20.8–93.8%); exact+extra 3/3 (100.0%, CI 43.9–100.0%) [partial=0] | 2/4 (50.0%, CI 15.0–85.0%) [partial=1] |
| `L4_Graphic` | png_gap_carver | 1/3 (33.3%, CI 6.2–79.2%) [partial=0] | 0/4 (0.0%, CI 0.0–49.0%) [partial=0] |
| `L4_Graphic` | union | exact 2/3 (66.7%, CI 20.8–93.8%); exact+extra 3/3 (100.0%, CI 43.9–100.0%) [partial=0] | 2/4 (50.0%, CI 15.0–85.0%) [partial=1] |
| `L5_Graphic` | photorec | n/a (0) | 0/6 (0.0%, CI 0.0–39.0%) [partial=2] |
| `L5_Graphic` | png_gap_carver | n/a (0) | 1/6 (16.7%, CI 3.0–56.4%) [partial=0] |
| `L5_Graphic` | union | n/a (0) | 1/6 (16.7%, CI 3.0–56.4%) [partial=2] |

## 4. Per-Category (File Type) Recall (Union of File Engines)

| Image | Type | Count | Exact | Complete+Extra | Partial | Exact+Complete Recall (95% CI) |
|---|---|---:|---:|---:|---:|---|
| `dfrws2006` | `doc` | 5 | 3 | 0 | 0 | 3/5 (60.0%, 23.1–88.2%) |
| `dfrws2006` | `html` | 6 | 2 | 0 | 4 | 2/6 (33.3%, 9.7–70.0%) |
| `dfrws2006` | `jpg` | 14 | 9 | 0 | 0 | 9/14 (64.3%, 38.8–83.7%) |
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
| `L2_Graphic` | `jpg` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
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
| `L4_Graphic` | `jpg` | 2 | 2 | 0 | 0 | 2/2 (100.0%, 34.2–100.0%) |
| `L4_Graphic` | `pcx` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L4_Graphic` | `png` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L4_Graphic` | `tif` | 1 | 0 | 1 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L5_Graphic` | `bmp` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L5_Graphic` | `gif` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L5_Graphic` | `jpg` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |
| `L5_Graphic` | `pcx` | 1 | 0 | 0 | 1 | 0/1 (0.0%, 0.0–79.3%) |
| `L5_Graphic` | `png` | 1 | 1 | 0 | 0 | 1/1 (100.0%, 20.6–100.0%) |
| `L5_Graphic` | `tif` | 1 | 0 | 0 | 0 | 0/1 (0.0%, 0.0–79.3%) |

## 5. Negative Control: Wipe & Four-Path Verification

| Image | State | M1 Entropy | M2 Sampled Exact | M2 Full Exact | M3 Recovery (Post-Erase Verdict) |
|---|---|---|---|---|---|
| `dfrws2006` | unwiped | DIRTY (100.5 ms) | DIRTY (4.9 ms) | DIRTY (1052.3 ms) | DIRTY (28 file, 42 total, 30.26s) |
| `dfrws2006` | wiped | CLEAN (78.5 ms) | CLEAN (61.5 ms) | CLEAN (893.2 ms) | CLEAN (0 file, 0 total, 4.63s) |
| `L0_Graphic` | unwiped | DIRTY (95.3 ms) | DIRTY (58.1 ms) | DIRTY (665.3 ms) | DIRTY (7 file, 16 total, 6.47s) |
| `L0_Graphic` | wiped | CLEAN (117.4 ms) | CLEAN (17.7 ms) | CLEAN (887.3 ms) | CLEAN (0 file, 0 total, 5.18s) |
| `L1_Graphic` | unwiped | DIRTY (160.2 ms) | DIRTY (4.8 ms) | DIRTY (1072.1 ms) | DIRTY (7 file, 16 total, 8.25s) |
| `L1_Graphic` | wiped | CLEAN (128.7 ms) | CLEAN (2.0 ms) | CLEAN (1021.2 ms) | CLEAN (0 file, 0 total, 5.56s) |
| `L2_Graphic` | unwiped | DIRTY (147.0 ms) | DIRTY (23.9 ms) | DIRTY (1079.1 ms) | DIRTY (2 file, 11 total, 6.78s) |
| `L2_Graphic` | wiped | CLEAN (103.1 ms) | CLEAN (3.1 ms) | CLEAN (990.1 ms) | CLEAN (0 file, 0 total, 5.48s) |
| `L3_Graphic` | unwiped | DIRTY (17.7 ms) | DIRTY (2.3 ms) | DIRTY (238.2 ms) | DIRTY (2 file, 7 total, 2.98s) |
| `L3_Graphic` | wiped | CLEAN (20.2 ms) | CLEAN (7.9 ms) | CLEAN (413.8 ms) | CLEAN (0 file, 0 total, 3.24s) |
| `L4_Graphic` | unwiped | DIRTY (67.7 ms) | DIRTY (3.8 ms) | DIRTY (695.8 ms) | DIRTY (7 file, 16 total, 7.03s) |
| `L4_Graphic` | wiped | CLEAN (83.9 ms) | CLEAN (117.6 ms) | CLEAN (661.7 ms) | CLEAN (0 file, 0 total, 4.37s) |
| `L5_Graphic` | unwiped | DIRTY (104.0 ms) | DIRTY (2.5 ms) | DIRTY (691.9 ms) | DIRTY (4 file, 13 total, 5.02s) |
| `L5_Graphic` | wiped | CLEAN (69.0 ms) | CLEAN (2.5 ms) | CLEAN (820.9 ms) | CLEAN (0 file, 0 total, 4.78s) |

