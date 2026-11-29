# hello-sense-ha

A Home Assistant integration for the **Hello Sense**, the sleep tracker whose cloud
shut down in 2017. The integration *is* the Sense's backend: the Sense talks to
Home Assistant directly, the way it once talked to Hello's servers.

It is for the original Sense (TI CC3200, firmware build 4513), not the Sense with
Voice or the Sense 1.5.

## What you get

| Entity | What it is |
|---|---|
| Temperature, humidity, illuminance, particulates, sound level | The room, once a minute, converted the way Hello did |
| Gesture event | `wave` or `hold` at the Sense, about five seconds later |
| Alarm event | `ringing`, `dismissed` (by a gesture), `finished` (rang until its time was up) |
| Per alarm | Its own device: on/off, time, sound, ring duration, repeat (once, every day, weekdays, weekends, or custom weekdays) |
| Next alarm | When the Sense will ring next, and which alarm |
| Sleep sounds | A media player with Hello's eleven sleep sounds, volume, and a sleep timer |
| Color on gesture in bright / dark conditions | Green, yellow, red or blue, shown when you wave at the Sense; it picks by whether the room is lit |
| Per Sleep Pill | Moving (it moved in the last minute), last movement, battery |

Pills appear by themselves as discovered devices named "Pill" and the last digits
of their id; confirm them and rename them after the person who sleeps with them.

## Before you start: take over the Sense

The Sense signs everything with a per-device key and only trusts a certificate
authority stored on it. Taking it over is done once, over its serial port, and is
documented in the [hello-sense](https://github.com/nlochschmidt/hello-sense) project
(`sense/SENSE_SETUP.md`):

- back up the device and read its **AES key**,
- generate a CA and a **server certificate** for `*.hello.is` (dated from 1950, because
  the Sense's clock starts decades behind), and install the CA on the Sense.

You need the key and the server certificate with its private key for setup.

## Network

The Sense calls three hard-coded names: `time.hello.is` (clock sync, plain HTTP on
port 80), `sense-in.hello.is` and `messeji.hello.is` (HTTPS on port 443).

1. **DNS:** make your router or DNS filter resolve those names to your Home Assistant
   host (local DNS records or rewrites). `hello.is` is still a registered domain, so
   keep the records permanent.
2. **Ports 443 and 80:** the Sense connects to 443 and 80, while the integration
   listens on its own TLS and clock ports (9443 and 9080 by default). The Sense's TLS
   handshake is too old for a normal reverse proxy and carries no hostname. Pick one:
   - **Router redirect**, if your router can do destination NAT: give the Sense a
     fixed address and add two rules that match only that address, TCP to the Home
     Assistant host's port 443 → the TLS port, and port 80 → the clock port. The rules
     must apply to traffic from the Sense's own network, not only from the internet.
     Nothing on the host changes, and your reverse proxy keeps 443 and 80.
   - **Ports straight to the integration**, if nothing else on the host uses 443 and
     80: set the integration's ports to 443 and 80.
   - **Splitter and reverse proxy**, if a reverse proxy holds 443 and your router
     cannot redirect: install the **Hello Sense splitter** add-on from this
     repository. It recognises the Sense's handshake exactly and passes every other
     connection to your proxy, moved to another port; read its known limitations
     first. Then add `time.hello.is` to the proxy as an ordinary HTTP host that
     forwards to the clock port (plain HTTP carries the Host header).
3. If the Sense is on a separate network, allow it to reach the integration's ports
   (after a router redirect, the ports it is redirected to).

## Install

This repository is both a HACS integration and a Home Assistant add-on repository.

- **Integration:** on Home Assistant 2026.11 or later, Settings → Marketplace → *Add
  from link*, enter this repository, install *Hello Sense*, restart Home Assistant.
  Before 2026.11, add it to HACS as a custom repository (category Integration). Or
  copy `custom_components/hello_sense` into your configuration's `custom_components`.
- **Splitter add-on (only if you need it, see Network):** in the add-on store's
  repositories dialog, add this repository's URL, then install *Hello Sense splitter*.

Then add the integration (Settings → Devices & services → Add integration → Hello
Sense) and enter the AES key, the server certificate, its private key, and the two
ports. Add alarms from the integration's page with *Add alarm*, then set each one on
its device.

## Good to know

- A wave or hold at the Sense always stops whatever it is playing, alarm or sleep
  sound. That is the firmware's behaviour.
- The Sense only learns about alarm and colour changes when it uploads, so changes
  reach it within a minute.
- Alarm volume is fixed by the firmware. Sleep-sound volume is set when a sound starts;
  changing it while playing restarts the sound with a short fade.
- How strongly a pill moved is encrypted with a key only the pill knows, so the
  integration only knows *that* it moved in a given minute, not how much.
- If the Sense is powered from a computer's USB port it waits at its debug console
  (spinning yellow). Use a plain USB wall charger.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install pytest cryptography protobuf tlslite-ng grpcio-tools pytest-homeassistant-custom-component
make test                              # unit and integration tests
make wire                              # regenerate the protobuf code from proto/sense.proto
make brand                             # render the icons from brand/icon.svg (macOS)
.venv/bin/python scripts/smoke_test.py # the integration in a real Home Assistant container (Docker)
```

Design decisions and their reasons are in [DESIGN.md](DESIGN.md).

## Credits

The device protocol is ported from orb in
[hello-sense](https://github.com/josephspurrier/hello-sense) by Joseph Spurrier
(MIT), with Hello's firmware ([hello/kitsune](https://github.com/hello/kitsune)) as
the ground truth.
