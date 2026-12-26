# Installation

Connect the Yún with USB and Ethernet.

## 1. Bootloader

Needed once. If the Yún starts with `autoboot in 4 seconds (stop with 'ard')`,
it already has the right one.

**This can brick the Yún. Without a working bootloader you need an external
programmer.** Make a
[backup](https://github.com/cowboydaniel/arduino-yun-2026/blob/main/docs/recovery.md)
first.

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

## 2. OpenWrt

Build an image that already contains Python. If you install Python later, the
flash is almost full.

1. Open the [Firmware Selector](https://firmware-selector.openwrt.org/?version=25.12.7&target=ath79%2Fgeneric&id=arduino_yun)
   and click *Customize installed packages and/or first boot script*.
2. Add to the packages:

   ```
   python3-light python3-openssl ca-certificates coreutils-stty uhttpd-mod-ucode ucode-mod-socket
   ```

3. By default OpenWrt acts as a router with its own DHCP server. Use this first
   boot script to get a normal network device instead:

   ```sh
   uci set network.lan.proto=dhcp
   uci set dhcp.lan.ignore=1
   uci -q delete dhcp.lan.ra
   uci -q delete dhcp.lan.dhcpv6
   uci commit
   ```

4. Build it, download the *sysupgrade* image and install it. This deletes all
   settings on the Yún.

   ```sh
   scp -O openwrt-*-sysupgrade.bin root@<address>:/tmp/openwrt.bin
   ssh root@<address> sysupgrade -n /tmp/openwrt.bin
   ```

5. Wait three minutes, look up the new address in your router, open it in the
   browser and set a password.

Wi-Fi is off by default.

If you don't need Wi-Fi, you can save space and memory. Remove
`dnsmasq odhcpd-ipv6only ppp ppp-mod-pppoe kmod-ath9k wpad-basic-mbedtls` from
the packages and replace `luci` with
`luci-light luci-app-firewall luci-app-package-manager`.

## 3. Bridge

Download the package from the
[releases](https://github.com/Stephan84/YunBridge/releases):

```sh
scp -O yunbridge-*.apk root@<address>:/tmp/yunbridge.apk
ssh root@<address> apk add --allow-untrusted /tmp/yunbridge.apk
```

`--allow-untrusted` is needed because the package is not signed by OpenWrt.

Upload a sketch that uses the bridge. The blue LED turns on when it is connected.
The first start takes about 30 seconds. After power on it takes about 100 seconds
until Linux is ready.

Repeat this step after every OpenWrt update.
