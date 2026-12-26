26 December 2026. nwipe 0.43.2 built from the v0.43.2 tag (commit ae5e02f, --with libnvme), Ubuntu kernel 7.0.0-44 in a
throwaway lima VM (--plain --mount-none, deleted afterwards). Devices: 256 MiB file -> loop -> dm, 16 MiB fault area at
128 MiB (run.sh). One run per cell. nwipe used O_DIRECT, so its verify read the device.
  control, zero and random: exit 0, status Erased.
  dm-flakey drop_writes, zero and random: exit 1, "Verification mismatch" at the area, status FAILED.
  dm-flakey error_reads, zero and random: exit 1, three read attempts, "Read error", verification errors 1, FAILED.
  The erasure summary still printed "100.00%" erased beside FAILED.
Zero used nwipe's default final blanking; random used --noblank. Commands, logs, exit codes: out/.
