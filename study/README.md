# Raw results

Results and logs of the recorded runs, with the scripts that made them. Not in the
repository: disk images, carved files, SQLite ledgers, and the DFRWS and NIST images,
which have their own download pages. Run scripts from the repository root, for example
`PYTHONPATH=. .venv/bin/python study/interior_control/run.py`. Some read local files
that are not published.

| Folder or file | What it holds |
|---|---|
| `h-notes.txt`, `run-01.*`, `run-02.*`, `h4/` | USB stick runs H1-H5. `run-01` was the first H5 attempt and is invalid: its files were deleted before macOS had written them to the stick |
| `hw_rerun/` | USB stick run H6 |
| `f7_replay/`, `f7_wipe4g/`, `f7_image_t1/`, `f7_image_t600/` | Forced PhotoRec timeout |
| `readback_failed/` | Failed read-back injected on an unwiped image |
| `final_controls/` | Fourteen controls through the whole tool, 4 MiB chunks |
| `ends_fix/`, `indep_seeds/`, `interior_control/`, `rev1_baseline/` | Sampling sweeps |
| `compressed_leftover/` | Control with a compressed leftover |
| `false_hit_size/`, `swf_cause/` | PhotoRec on 1 and 4 GiB random images |
| `recheck_replay/` | Byte comparison replayed on the 11 false hits (earlier rule, see below) |
| `final_build/` | Frozen build (`0615700`, `v1.1`): fault-injection matrix (`A/B/C`), 14 controls at 512 MiB and 2 GiB, 12 rebuilt false hits + 100 fresh 4 GiB wipes, zero-fill controls, and repeated checks/sweeps/corpus runs |
| `bulk_random_hits/`, `bulk_pii_control/` | `bulk_extractor` on random fill and on planted text |
| `corpus_eval/`, `corpus_eval_fix/`, `photorec_bruteforce/` | DFRWS 2006 and NIST CFReDS L0-L5 |
| `png_gap_recall/` | Two-fragment PNG carver |
| `nwipe_controls/` | nwipe 0.43.2 in a virtual machine, with injected faults |
| `nwipe_old/` | nwipe just before and after its 2021 verification fix, same faults |
| `unseen_faults/` | Eight faults `v1.1` had not seen, plus the five no-copy ones repeated with the copy on |
| `fault_repeats/` | Every known and unseen fault run 20 times with fresh wipe seeds |
| `final_build_v13/` | The same runs as `final_build/` on the build after the second repair (`d341fd3`, `v1.3`) |
| `unseen_faults_2/` | Second round of eight new faults, on `v1.1` and `v1.3` |
| `fault_repeats_round2_v11/`, `fault_repeats_v13/` | 20 repeats of the second round on `v1.1`, and of every earlier fault on `v1.3` |
| `final_faults/` | Final round: 32 new faults written for `v1.3`, first runs and 20 repeats |
| `nwipe_cachedio/` | nwipe 0.43.2 with cached I/O against the same two device faults |
| `nwipe_packaged/` | nwipe as Debian 13 and Ubuntu 26.04 package it, and 0.43.2, against the same faults; small and large devices |
| `dc3dd_baseline/`, `timing_repeats/` | Timing |

`recheck_replay/` was made before the comparison learned to ignore bytes past the end
of the image, so running its script today gives other counts. The completed test of
the final rule lives in `final_build/`.
