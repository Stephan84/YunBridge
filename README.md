# YunBridge for Python 3

The Arduino Yún is from 2013. The hardware is still fine, but the last firmware
is from 2018. Current OpenWrt runs on the Yún, only the bridge is missing: it
was dropped in 2020 together with Python 2. Without it a sketch can't talk to
Linux or the network.

This is [Arduino's bridge](https://github.com/arduino/YunBridge), ported to
Python 3 and packaged for OpenWrt 25.12. Sketches and the Bridge library work
without changes. No need to throw the board away.

**[Installation](docs/install.md)**

## Web addresses

| Address | |
| --- | --- |
| `/arduino/<text>` | send text to the `BridgeServer` in the sketch, returns its answer |
| `/data/get`, `/data/get/<key>` | read values stored with `Bridge.put()` |
| `/data/put/<key>/<value>` | store a value |
| `/data/delete/<key>` | delete a value |
| `/mailbox/<text>` | send text to the `Mailbox` in the sketch |

Login is `root` with the password of the web interface. To switch it off:

```sh
uci set yunbridge.config.secure_rest_api=false
uci commit yunbridge
```

## Home Assistant

Works with Arduino's example sketch *Bridge*. For the sensor the sketch has to
call `Bridge.put("temperature", ...)`.

```yaml
rest_command:
  yun_led_on:
    url: http://<address>/arduino/digital/13/1
    username: root
    password: !secret yun_password

sensor:
  - platform: rest
    name: Yun temperature
    resource: http://<address>/data/get/temperature
    username: root
    password: !secret yun_password
    value_template: "{{ value_json.value }}"
```

## What is missing

- Arduino's web panel. OpenWrt has its own web interface.
- The open Wi-Fi for the first setup.
- Uploading sketches over the network. Use USB.
- `HttpClient` needs `apk add curl`.

The bridge still crashes where the original does, for example when a sketch
closes a UDP connection or an SSL connection fails.

Tested on one Yún over Ethernet. Wi-Fi is not tested yet.

## Development

`tests/original.json` contains the answers of the original bridge, recorded on a
Yún. The test compares the port with them:

```sh
python3 tests/conformance.py check tests/original.json
```

Build the package with the OpenWrt SDK for `ath79/generic`:

```sh
echo "src-link yunbridge /path/to/YunBridge/openwrt" > feeds.conf
./scripts/feeds update yunbridge
./scripts/feeds install yunbridge
make defconfig
make package/yunbridge/compile
```

## Credits

The bridge was written by Arduino LLC and contributors. License: GPL 2.0 or
later.

[arduino-yun-2026](https://github.com/cowboydaniel/arduino-yun-2026) by
cowboydaniel is a complete firmware for the Yún with its own Python 3 port. I
used it for comparison.

The port was written with an AI (Claude Code) and tested on real hardware.
