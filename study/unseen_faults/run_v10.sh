#!/bin/bash
# In a checkout of v1.0: the two faults in which PhotoRec recovers real photos. Usage: run_v10.sh PYTHON STUDY_DIR
for n in old_block_read_once image_grows_after_selection; do
  "$1" - "$2" "$n" <<'P' &
import sys; sys.path.insert(0, sys.argv[1])
import run
run.one(sys.argv[2], "results_v1.0")
P
done; wait
