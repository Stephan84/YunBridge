# Bootloader by hand

Only if Arduino's
[updater](https://docs.arduino.cc/tutorials/yun-rev2/yun-updater) gets stuck. It
runs the same commands. Make the backup from the
[installation](install.md#1-bootloader) first.

1. Download Arduino's [updater 1.2](https://github.com/arduino/yun-go-updater/releases/tag/1.2).
   Put the two files from its `tftp` folder on a TFTP server, as `uboot.bin`
   (182492 bytes) and `lede.bin` (10485764 bytes).
2. Upload the example *Bridge > YunSerialTerminal*. Open the serial monitor with
   115200 baud and *Newline*.
3. Type `reboot` and stop the bootloader with any key or with `lin`, depending on
   the version.
4. Load the new bootloader. Use your own IP addresses.

   ```
   setenv serverip 192.168.1.10
   setenv ipaddr 192.168.1.20
   tftpboot 0x80060000 uboot.bin
   ```

   Stop here if you don't see `Bytes transferred = 182492`.

   ```
   erase 0x9f000000 +0x40000
   cp.b 0x80060000 0x9f000000 0x2c8dc
   ```

   Check the start and the end. The values on the right have to be the same in
   both blocks of a pair. If not, repeat `erase` and `cp.b`. Don't restart before
   they match.

   ```
   md.l 0x80060000 40
   md.l 0x9f000000 40

   md.l 0x8008c800 37
   md.l 0x9f02c800 37
   ```

   Delete the old settings and restart:

   ```
   erase 0x9f040000 +0x10000
   reset
   ```

5. Stop the new bootloader with `ard` and load LEDE, Arduino's last firmware:

   ```
   setenv board Yun
   saveenv
   setenv serverip 192.168.1.10
   setenv ipaddr 192.168.1.20
   tftpboot 0x80060000 lede.bin
   crc32 0x80060000 0xa00004
   ```

   Stop here if the result is not `18b96199`.

   ```
   erase 0x9f050000 +0xa00004
   cp.b 0x80060000 0x9f050000 0xa00004
   cmp.b 0x80060000 0x9f050000 0xa00004
   reset
   ```
