# Installation

Connect the Yún with USB and Ethernet.

## 1. Bootloader

Needed once. If the Yún starts with `autoboot in 4 seconds (stop with 'ard')`,
it already has the right one.

The old firmware needs old SSH algorithms. Put this into `~/.ssh/config`:

```
Host yun-old
    HostName <address>
    User root
    HostKeyAlgorithms +ssh-rsa
    KexAlgorithms +diffie-hellman-group14-sha1,diffie-hellman-group1-sha1
```

**The next step can brick the Yún. Without a working bootloader you need an
external programmer.** Make a backup first:

```sh
for n in 0 1 2 3 4 5 6; do ssh yun-old "cat /dev/mtd$n" > mtd$n.bin; done
```

Now follow Arduino's guide
[Yún Firmware Updater](https://docs.arduino.cc/tutorials/yun-rev2/yun-updater).
It installs the new bootloader and LEDE 17.11, Arduino's last firmware. If the
updater gets stuck, you can do it [by hand](bootloader.md).

## 2. OpenWrt

Build an image that already contains Python. If you install Python later, the
flash is almost full.

1. Open the [Firmware Selector](https://firmware-selector.openwrt.org/?version=25.12.7&target=ath79%2Fgeneric&id=arduino_yun)
   and click *Customize installed packages and/or first boot script*.
2. Add to the packages:

   ```
   python3-light python3-openssl ca-certificates curl coreutils-stty uhttpd-mod-ucode ucode-mod-socket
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
   scp -O openwrt-*-sysupgrade.bin yun-old:/tmp/openwrt.bin
   ssh yun-old sysupgrade -n /tmp/openwrt.bin
   ```

5. Wait three minutes, look up the new address in your router, open it in the
   browser and set a password.

Wi-Fi is off by default. When you join a network in the web interface, choose the
firewall zone `lan`. Otherwise the firewall blocks the web addresses.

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

Upload a sketch that uses the bridge. The blue LED turns on when the bridge is
connected. It does not show Wi-Fi.
The first start takes about 30 seconds. After power on it takes about 100 seconds
until Linux is ready.

Repeat this step after every OpenWrt update.

## 4. Upload over the network

Optional. Linux can write the sketch into the ATmega32U4 with `avrdude`. The
version in OpenWrt 25.12 does not work on the Yún. A version with a fix is in
[openwrt/avrdude](../openwrt/avrdude). Build it yourself or download it from the
[releases](https://github.com/Stephan84/YunBridge/releases), then install it:

```sh
scp -O avrdude-*.apk root@<address>:/tmp/avrdude.apk
ssh root@<address> apk add --allow-untrusted /tmp/avrdude.apk
```

Upload a sketch:

```sh
arduino-cli compile -b arduino:avr:yun --output-dir build MySketch
scp -O build/MySketch.ino.with_bootloader.hex root@<address>:/tmp/sketch.hex
ssh root@<address> run-avrdude /tmp/sketch.hex
```

This erases the whole chip, also the EEPROM. If an upload was interrupted, just
repeat it.

This works on the command line only. The Arduino IDE uploads over USB.
