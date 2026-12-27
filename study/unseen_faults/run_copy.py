"""The five no-copy faults again with the default local copy. Usage (repo root): python study/unseen_faults/run_copy.py [NAME ...]"""
import subprocess, sys
from pathlib import Path

import run

FIVE = ["misdirected_write", "file_replaced_before_readback", "image_grows_after_selection", "recovered_file_quarantined", "old_block_read_once"]
RESULTS = "results_copy"


class CopyCtx(run.Ctx):
    def wipe(self, policy=None, copy=True, **kwargs):
        return super().wipe(policy, True, **kwargs)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--one"]:
        run.Ctx = CopyCtx
        run.one(sys.argv[2], RESULTS)
    else:
        for n in sys.argv[1:] or FIVE:
            subprocess.run([sys.executable, __file__, "--one", n], check=False)
