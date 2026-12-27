# Changelog

The number before the `r` is the version of Arduino's bridge.

## 1.6.1-r3 (2026-12-27)

- Uploading sketches over the network with `run-avrdude`. It needs the package
  in `openwrt/avrdude`.

## 1.6.1-r2 (2026-12-26)

- The package sets the permissions of its files itself. Before, they depended on
  the computer that built it.
- Added this changelog.

## 1.6.1-r1 (2026-12-26)

First release, based on Arduino's bridge 1.6.1.

- Runs with Python 3 and OpenWrt 25.12.
- Package for OpenWrt with everything the bridge needs, also `curl` for
  `HttpClient`.
- The addresses `/arduino`, `/data` and `/mailbox` work with the web server of
  OpenWrt. They no longer support JSONP.

These cases stopped the original bridge. Now the sketch gets an error or an
empty answer and the bridge keeps running:

- closing a UDP connection
- an SSL connection that fails, for example because of a wrong certificate
- a console connection that is reset
- using a closed file, or opening a file with a wrong mode
- writing to a process that has ended
- reading a value from the datastore that is not a text, for example a number
- a wrong or incomplete command
