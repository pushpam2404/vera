#!/bin/bash
# Inside the VM, as the normal user: builds the parent of the fix and the fix itself.
set -e
sudo apt-get update -qq >/dev/null; sudo apt-get install -y -qq build-essential automake autoconf pkg-config libncurses-dev libparted-dev libconfig-dev dmsetup hdparm smartmontools dmidecode git >/dev/null 2>&1
sudo modprobe dm-flakey
git clone -q https://github.com/martijnvanbrummelen/nwipe /tmp/src
for v in old:055d2e8 fix:a6b60bf; do
  d=/tmp/nwipe_${v%%:*}; git -C /tmp/src worktree add -q $d ${v##*:}
  (cd $d && ./autogen.sh && ./configure CFLAGS="-O2 -fcommon -std=gnu17" && make -j4) >$d.build 2>&1 &
done; wait
for v in old fix; do echo "$v $(git -C /tmp/nwipe_$v rev-parse HEAD) $(sudo /tmp/nwipe_$v/src/nwipe --version)"; done
