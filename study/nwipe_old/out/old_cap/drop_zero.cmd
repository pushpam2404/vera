systemd-run --quiet --scope -p MemoryMax=96M -p MemorySwapMax=0 /tmp/nwipe_old/src/nwipe --autonuke --nogui --method=zero --verify=last  --logfile=/tmp/nw/out/old_cap/drop_zero.log /dev/mapper/nwtest
