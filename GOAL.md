# Goal: version 1 of the Hello Sense integration

A Home Assistant custom integration, `hello_sense`, that **is** the Sense's backend:
the Sense talks to it directly, with no orb in between. Built and tested on a
development machine first; the live Sense stays on its current backend until a
supervised cut-over.

## Done means (in priority order; each item is useful on its own)

- [x] **1. Device protocol** in Python, ported from orb (`hello-sense/infrastructure/orb`,
      Go) with the firmware (hello/kitsune 1.9.2) as ground truth. Test-driven, one
      behaviour at a time:
  - [x] request verification and response signing (AES-128-CBC over SHA1, per-device key)
  - [x] clock sync (plain HTTP on port 80, NTP 1900 epoch)
  - [x] sensor batch upload, including the reply that carries the next alarm,
        `batch_size`, `pill_batch_size` and the ring colours
  - [x] pill batch upload: per-pill "moved this minute" from the arrival of an
        encrypted motion packet (no key needed), battery from the hourly heartbeat
  - [x] sense state and file manifest reports
  - [x] messeji long-poll: play and stop sleep sounds
  - [x] device log uploads: gesture (wave, hold) and alarm (ring, dismissed) events
- [x] **2. TLS endpoint** (tlslite-ng) on a configurable high port, tested with a client
      that reproduces the Sense's handshake (single cipher 0xC014, no SNI, no
      supported_groups, TLS <= 1.2).
- [x] **3. Entities and setup**
  - [x] config flow: asks only for the AES key; the Sense is recognised from its first
        signed request
  - [x] room sensors: temperature, humidity, light, air quality, sound
  - [x] per pill: "moving" binary sensor, "last movement" timestamp, battery; pills are
        discovered as "Pill <last digits of id>" and can be renamed
  - [x] events: gesture (wave, hold) and alarm (ringing, dismissed, finished)
  - [x] two alarm slots: time, on/off, sound (one of the ringtones), repeat weekdays
        (none = once), ring duration (default 2 min); plus a "next alarm" sensor
  - [x] sleep sounds: media player (sleep sounds as sources, play/stop, volume) plus a
        sleep timer in minutes (0 = until stopped)
  - [x] two ring-colour selects (lights on / lights off): green, yellow, red, blue
- [x] **4. Port-443 splitter**: a small Home Assistant add-on that owns port 443. A
      connection whose ClientHello exactly matches the Sense's fingerprint goes to the
      integration; everything else is passed to the existing reverse proxy byte for
      byte. Tested both ways.
- [x] **5. Smoke test**: Home Assistant in a container on the development machine loads
      the integration, the config flow completes, and a replayed Sense session produces
      entity states.
- [x] **6. README and design record** (DESIGN.md): what was decided below and why.

## Settled design decisions

- No Hello app: orb's app API is not rebuilt. Home Assistant is the only interface.
- No sleep tracking; presence is "in bed", from the pill. Version 1 exposes raw pill
  signals ("moving", "last movement"); an "in bed" sensor comes after real data.
- Scope in: room sensors, pill movement and battery (including a partner pill), gesture
  and alarm events, alarm slots, sleep sounds, ring colours. Out: firmware updates,
  decrypting pill motion (needs the pill's key), smart alarm, alarm volume (fixed in
  firmware).
- The Sense only ever knows the next alarm; the integration computes it from the two
  slots and sends it in the upload reply. `ring_time_ack` must change whenever any alarm
  parameter changes, or the Sense ignores the update.
- Ring colours are set by Home Assistant; no built-in room-condition logic.
- One integration (HACS) is the Sense's server. Port 443 belongs to the splitter add-on,
  not to Home Assistant, because the reverse proxy behind it serves other services too.
- Clock sync on port 80 goes through the existing reverse proxy as a normal virtual
  host (`time.hello.is`), since plain HTTP carries the Host header.
- Pill uploads: set `pill_batch_size` so each packet is uploaded immediately (latency
  about one minute; the pill sends once a minute at most).
- License: MIT, crediting the hello-sense project the protocol is ported from.

## Firmware facts to respect (hello/kitsune 1.9.2)

- Sleep sounds arrive only via the messeji long-poll (`PlayAudio`/`StopAudio`), never in
  the sync response. Without `duration_seconds` a sound plays once; send a large duration
  for "until stopped". Volume is set per `PlayAudio` only; keep `volume_percent >= 2`.
- A wave or hold always stops playback and dismisses a ringing alarm.
- Ring duration is not capped; the ringtone loops, then fades out over 30 s.
- Gesture and alarm events reach the server only in `/logs` uploads, about 5 s after the
  event, as `{gesture: wave}`, `{gesture: hold}`, `{alarm: ring}`, `{alarm: dismissed}`.
- `batch_size` (default 1) and `pill_batch_size` (default 0) are not persisted, and their
  defaults already upload every minute and every pill packet at once, so they are not sent. The ring colour is an enum (green, yellow, red, blue), shown briefly on
  a wave or when the room lights go out.

- The Sense's ClientHello (observed on build 4513): record and client version TLS 1.2,
  empty session id, cipher suites exactly `[0xC014]`, null compression, and exactly one
  extension, `signature_algorithms` (`0x000d`) listing `0201 0202 0203 0401 0403`. No SNI,
  no `supported_groups`, no `ec_point_formats`. This is the splitter's fingerprint.
- Replies must be written in a single write: the Sense reads one `recv()`, so headers and
  body in separate TLS records fail signature validation. HTTP/1.1 keep-alive is required.

## Constraints

- Never touch the live path: the current backend, the Sense, DNS, the router, the
  reverse proxy, the Home Assistant host.
- Test-driven; tests at the highest level that pins the behaviour; no mocking libraries.
- This repository will become public: no home details (addresses, domains, device ids,
  keys, time zone, network gear) in code, tests, docs or commit messages. Use generated
  fixtures; recorded traffic stays outside the repository.
- Commit straight to `main`, unsigned. Do not push.

## Progress log

- Repository created; design settled.
- Item 1 done: `protocol/` (signing, clock, uploads, alarm, instructions, commands,
  catalog, readings) with 59 tests. The wire format is described from scratch in
  `proto/sense.proto` (only the fields used, our names) rather than copying Hello's
  unlicensed `.proto` files. **Decision for Niklas:** keep it that way, or vendor
  Hello's files with a NOTICE as hello-sense does.
  **Decided (2026-11-29):** keep ours; Hello's files carry no licence.
- Ring acknowledgement includes a revision number, because a cancel leaves the
  Sense's stored acknowledgement in place: re-enabling the same alarm would
  otherwise be ignored.
- Item 2 done: `edge/` (HTTP routing, TLS with tlslite-ng, backend interface) with
  tests over real sockets, including the Sense's exact ClientHello. Found and fixed: a
  reading without humidity crashed the dew-point maths and dropped the connection.
- **Design gap for Niklas:** TLS needs the server certificate and key signed by the CA
  installed on the Sense, so setup must ask for those as well as the AES key (Q15 said
  the key only). Setup will ask for all three until decided otherwise.
  **Decided (2026-11-29):** keep all three; the setup page explains in broad strokes
  how to get them.
- Item 3 done: config flow (Sense and pill discovery), hub (edge servers, settings in
  Home Assistant's storage, next-ring timer), and platforms: sensor, binary_sensor,
  event, time, switch, select, number, media_player. Tested end to end by a fake
  Sense talking to the running integration over its real port (31 integration tests).
- Choices made unattended, easy to change: alarm repeat days are 7 switches per slot
  (Home Assistant has no multi-select entity); a one-off slot switches itself off
  after ringing; only the newest sleep-sound command waits for a Sense that is not
  listening; pill state (battery, last movement) starts empty after a restart until
  the pill next reports.
- Item 4 done: `hello_sense_splitter/` (add-on; the repository doubles as an add-on
  repository via `repository.yaml`). Exact match on the Sense's ClientHello, including
  its signature algorithms; checked against both real handshakes in the overnight
  capture (kept outside the repository). Image builds and starts; not yet run on the
  Home Assistant host.
- Item 5 done: `scripts/smoke_test.py` runs Home Assistant 2026.10.4 in Docker with the
  integration, onboards and sets it up through Home Assistant's API, then plays a
  Sense session (clock over HTTP, readings, pill and gesture over TLS with the Sense's
  cipher) and checks the states. Passes. Home Assistant's image already ships
  protobuf 7.36 (the generated code needs 7.35.1 or later) and installs tlslite-ng
  from the manifest.
- Item 6 done: README (what you get, taking over the Sense, network, install), DESIGN.md
  (facts, choices, open questions), MIT LICENSE including hello-sense's notice for the
  ported protocol, hacs.json. All items checked.
