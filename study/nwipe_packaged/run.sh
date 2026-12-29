#!/bin/bash
# Runs as root INSIDE a throwaway VM only. Every device below is made from a file in /var/tmp/nw.
# usage: run.sh NAME NWIPE_BINARY MIB REPEATS "CASES" "FAULT_OFFSETS_MIB" [nwipe option]
NAME=$1; NW=$2; MIB=$3; REPS=$4; CASES=$5; OFFS=$6; IO=$7
OUT=/var/tmp/nw/out/$NAME; mkdir -p $OUT; cd /var/tmp/nw; modprobe dm-flakey
DD=$(command -v gnudd || echo dd)   # Ubuntu 26.04 ships a dd whose iflag=direct fails here
S=$((MIB*2048)); L=32768
{ $NW --version; uname -r; grep PRETTY /etc/os-release; grep MemTotal /proc/meminfo; dpkg-query -W nwipe; } > $OUT/version.txt 2>&1
for rep in $(seq $REPS); do for off in $OFFS; do for case in $CASES; do for method in zero random; do
  A=$((off*2048)); n=${case}_${method}_at${off}_r${rep}
  $DD if=/dev/urandom of=disk.bin bs=1M count=$MIB status=none; sync
  loop=$(losetup --find --show --direct-io=on disk.bin)
  case $case in
    control) table="0 $S linear $loop 0" ;;
    *) f=drop_writes; [ $case = readerr ] && f=error_reads
       table="$A $L flakey $loop $A 0 1 1 $f"
       [ $A -gt 0 ] && table="0 $A linear $loop 0
$table"
       E=$((A+L)); [ $E -lt $S ] && table="$table
$E $((S-E)) linear $loop $E" ;;
  esac
  echo "$table" | dmsetup create nwtest || exit 1; udevadm settle
  area() { $DD if=$loop iflag=direct bs=1M skip=$off count=16 status=none | sha256sum | cut -d' ' -f1; }
  before=$(area); [ ${#before} = 64 ] && [ "$before" != "$(printf "" | sha256sum | cut -d" " -f1)" ] || { echo "area not readable"; exit 1; }
  extra=""; [ $method = random ] && extra=--noblank
  dm=$(basename $(readlink -f /dev/mapper/nwtest))   # the 0.39 package crashes when given /dev/mapper/nwtest
  sync; echo 3 > /proc/sys/vm/drop_caches
  r0=$(awk '{print $3}' /sys/block/$dm/stat); w0=$(awk '{print $7}' /sys/block/$dm/stat)
  cmd="$NW $IO --autonuke --nogui --method=$method --verify=last $extra --logfile=$OUT/$n.log --PDFreportpath=noPDF /dev/$dm"
  echo "$cmd" > $OUT/$n.cmd
  timeout 1800 $cmd > $OUT/$n.stdout 2>&1; rc=$?
  r1=$(awk '{print $3}' /sys/block/$dm/stat); w1=$(awk '{print $7}' /sys/block/$dm/stat)
  changed=yes; [ "$(area)" = "$before" ] && changed=no
  st=$(cat $OUT/$n.stdout $OUT/$n.log | grep -oE '\| *(Erased|FAILED|-FAILED-|INSANITY|UABORTED) *\|' | tr -d '| ' | sort -u | paste -sd, -)
  echo "$n exit=$rc status=${st:-?} sectors_read=$((r1-r0)) sectors_written=$((w1-w0)) device_sectors=$S area_changed=$changed" | tee -a $OUT/summary.txt
  dmsetup remove --retry nwtest; losetup -d $loop
done; done; done; done
