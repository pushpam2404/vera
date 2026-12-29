29 December 2026. nwipe as Debian 13 (0.38-1.1) and Ubuntu 26.04 LTS (0.39-1build1, which calls itself 0.38.1) install it, run with no
I/O option, and nwipe 0.43.2 (ae5e02f, --with-libnvme) with and without --cachedio. Throwaway lima VMs, deleted afterwards.
Plan and the two changes made after the smoke runs: PLAN.txt. Every counted run is in out/.
256 MiB device, 16 MiB fault area, VM with 4 GB, five runs each with zero and random fill:
                      control        writes dropped                     read errors
  Debian 0.38         Erased 10/10   Erased, exit 0, old data left 10/10  Erased, exit 0 10/10
  Ubuntu 0.39         Erased 10/10   Erased, exit 0, old data left 10/10  FAILED 10/10
  0.43.2 --cachedio   Erased 10/10   Erased, exit 0, old data left 10/10  Erased, exit 0 10/10
  0.43.2 no option    Erased 10/10   FAILED 10/10                         FAILED 10/10
6 GiB device, VM with 2 GB, Ubuntu 0.39, writes dropped at the start, middle or end, zero and random, three each: FAILED 18/18.
Not as planned: we expected Ubuntu to pass read errors, and the area at the end of the large device to pass. Neither did.
So the failure needs a drive that fits in memory. nwipe has used direct I/O by default since 0.40 (its CHANGELOG gives speed as the
reason). Its automatic fallback to cached I/O needs open() to refuse O_DIRECT; Linux 5.15, 6.1, 6.6 and 7.0 accept it for block devices.
Not explained: Ubuntu's package aborts on /dev/mapper/nwtest ("buffer overflow detected"); /dev/dm-0 works.
Sectors read (summary.txt; the small device has 524,288). Debian read 2,608 and --cachedio 5,216, so nothing was verified from the
device. Ubuntu read 529,504, about the whole device once, but while writing: its build reads each page before writing it, as in
study/nwipe_old, and its read errors stopped the write pass ("write: Input/output error") before any verification. After dropped
writes its verification logged SUCCESS over old data, so it can only have matched the cache. On the large device it read about once
more per run than there were write passes: the extra read is a real verification from the device.
