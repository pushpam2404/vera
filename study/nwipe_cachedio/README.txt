29 December 2026. nwipe 0.43.2 (tag v0.43.2, ae5e02f, --with-libnvme), the newest tag that day, in a throwaway lima VM (Ubuntu,
4 GB RAM, deleted afterwards). Plan: PLAN.txt, written before the run. run.sh is study/nwipe_controls/run.sh plus one I/O option.
256 MiB device, 16 MiB fault area, no memory cap, one run per cell. out/cached used --cachedio, out/default no option.
  --cachedio, writes dropped (zero, random): exit 0, Erased, no verification error; the 16 MiB still held the old data.
  --cachedio, read errors (zero, random):    exit 0, Erased; the errors were never met.
  --cachedio, all six runs: 2,920 to 5,744 of 524,288 sectors were read from the device, so verification read the page cache.
  default (direct I/O): both faults exit 1, FAILED, as in study/nwipe_controls. Controls passed in both modes.
Not expected in the plan: read errors passed too.
From the source (nwipe.c, not run): in the default mode, a device that refuses O_DIRECT falls back to cached I/O with a log warning.
Limit: the whole device fitted in memory. On a drive larger than memory, the cache can hold only part of it.
