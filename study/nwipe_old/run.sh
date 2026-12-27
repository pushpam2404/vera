#!/bin/bash
# Runs as root INSIDE the throwaway VM only. Every device below is made from a file in /tmp/nw.
# usage: run.sh old|fix ram|cap
V=$1; MODE=$2; NW=/tmp/nwipe_$V/src/nwipe
OUT=/tmp/nw/out/${V}_$MODE; mkdir -p $OUT; cd /tmp/nw; CAP=""; [ $MODE = cap ] && CAP="systemd-run --quiet --scope -p MemoryMax=96M -p MemorySwapMax=0"
S=524288; A=262144; L=32768   # 256 MiB device; a 16 MiB bad area at 128 MiB
for case in control drop readerr; do
  for method in zero random; do
    n=${case}_${method}
    truncate -s 0 disk.bin; truncate -s $((S*512)) disk.bin
    dd if=/dev/urandom of=disk.bin bs=1M count=256 conv=notrunc status=none; sync
    loop=$(losetup --find --show --direct-io=on disk.bin)
    case $case in
      control) table="0 $S linear $loop 0" ;;
      drop)    table="0 $A linear $loop 0
$A $L flakey $loop $A 0 1 1 drop_writes
$((A+L)) $((S-A-L)) linear $loop $((A+L))" ;;
      readerr) table="0 $A linear $loop 0
$A $L flakey $loop $A 0 1 1 error_reads
$((A+L)) $((S-A-L)) linear $loop $((A+L))" ;;
    esac
    echo "$table" | dmsetup create nwtest; udevadm settle
    sha256sum <(dd if=$loop bs=512 skip=$A count=$L status=none) | cut -d' ' -f1 > $OUT/$n.area_before
    extra=""; [ $method = random ] && extra=--noblank
    dm=$(basename $(readlink -f /dev/mapper/nwtest))
    sync; echo 3 > /proc/sys/vm/drop_caches
    r0=$(awk '{print $3}' /sys/block/$dm/stat); w0=$(awk '{print $7}' /sys/block/$dm/stat)
    cmd="$CAP $NW --autonuke --nogui --method=$method --verify=last $extra --logfile=$OUT/$n.log /dev/mapper/nwtest"
    echo "$cmd" > $OUT/$n.cmd
    timeout 600 $cmd > $OUT/$n.stdout 2>&1; rc=$?
    r1=$(awk '{print $3}' /sys/block/$dm/stat); w1=$(awk '{print $7}' /sys/block/$dm/stat)
    echo 3 > /proc/sys/vm/drop_caches
    after=$(dd if=$loop bs=512 skip=$A count=$L status=none | sha256sum | cut -d' ' -f1)
    changed=yes; [ "$after" = "$(cat $OUT/$n.area_before)" ] && changed=no
    echo "$n exit=$rc sectors_read=$((r1-r0)) sectors_written=$((w1-w0)) device_sectors=$S bad_area_changed=$changed" | tee -a $OUT/summary.txt
    dmsetup remove --retry nwtest; losetup -d $loop
  done
done
$NW --version > $OUT/version.txt 2>&1; uname -r >> $OUT/version.txt
