27 December 2026. nwipe built from source at 055d2e8 (`old`, reports 0.30.003) and its child a6b60bf (`fix`, 0.30.004), flags
-O2 -fcommon -std=gnu17, Ubuntu 7.0.0-44 in a throwaway lima VM (4 GB RAM, deleted afterwards). Plan: PLAN.txt, written before the
run. Same faults as study/nwipe_controls. One run per cell, 24 runs. summary.txt is the table; out/ has logs and commands.

All eight clean controls: exit 0, Erased, no verification errors.
Writes dropped on 16 MiB, memory capped at 96 MiB (verification reads the device):
  old: 32,608 (zero) and 32,768 (random) verification errors in the log, but "[SUCCESS]", table status Erased and
       "Nwipe successfully completed"; exit code 1.
  fix: same errors, table status FAILED, "exited with errors", exit 1.
Writes dropped, memory not capped (the 256 MiB device fits in the page cache):
  old and fix: no verification error, table status Erased, exit 0, while the 16 MiB still held the old data. Verification read
  the cache. nwipe uses direct I/O by default since 0.40; 0.43.2 caught this fault (study/nwipe_controls).
Read errors: FAILED in both builds. They surfaced in the write pass (both builds read a page before writing part of it), so they
  never reached the verification path the commit changed.
