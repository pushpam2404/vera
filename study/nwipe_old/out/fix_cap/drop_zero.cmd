systemd-run --quiet --scope -p MemoryMax=96M -p MemorySwapMax=0 /tmp/nwipe_fix/src/nwipe --autonuke --nogui --method=zero --verify=last  --logfile=/tmp/nw/out/fix_cap/drop_zero.log /dev/mapper/nwtest
