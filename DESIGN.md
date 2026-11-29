# Design

Why the integration is shaped the way it is. The device facts come from Hello's
firmware (hello/kitsune 1.9.2, build 4513) and from orb in hello-sense, which ran
the Sense against a self-hosted backend first.

## Home Assistant is the backend

There is no server between the Sense and Home Assistant. The integration answers
the Sense's uploads, clock sync and command long-poll itself, so the Hello app no
longer works: rebuilding its API was out of scope, and everything it did lives
better in Home Assistant. Sleep tracking is out too; presence from the pill is in.

## Layers

- `protocol/`: pure functions over the Sense's wire format. Signing and verifying,
  clock sync, decoding uploads into readings, pill sightings and events, building the
  reply instructions and commands, and the alarm schedule. No Home Assistant imports.
- `edge/`: the HTTP(S) server the Sense talks to, in its own threads, behind a small
  backend interface.
- `hub.py` and the platforms: the backend for one Sense, its settings (kept in Home
  Assistant's storage) and its entities.
- `hello_sense_splitter/`: an add-on that shares port 443 with a reverse proxy.

## Device facts the design rests on

- **Signing.** Requests are `[payload][iv][AES-CBC(SHA1(payload) + 12 unset bytes)]`;
  replies mirror it with the signature first. Only the 20 hash bytes are compared,
  because the device never zeroes the rest.
- **TLS.** The Sense offers exactly one cipher suite (`0xC014`) and one extension
  (`signature_algorithms`): no SNI, no `supported_groups`. OpenSSL 3, LibreSSL and Go
  refuse to choose a curve without `supported_groups`, so TLS is terminated with
  tlslite-ng. The server certificate must be dated before the Sense's unsynced clock
  (about 1956).
- **One write per reply.** The Sense reads a reply with a single `recv()`, and it keeps
  one connection per host alive (HTTP/1.1).
- **Uploads are chunked.** Every request body comes with `Transfer-Encoding: chunked`
  and no `Content-Length`, each piece in its own TLS record, so a chunk can span
  several records.
- **The Sense only knows the next alarm.** Every reply to an upload carries it; the
  acknowledgement must change with any change, or the Sense keeps the alarm it has.
  A cancel does not clear the Sense's stored acknowledgement, so the acknowledgement
  includes a revision counter. Alarms are compared against the exact time, so a ring
  is never served twice in its minute.
- **The pill only transmits when it moved.** Its motion is encrypted with a key burned
  into its chip that only Hello's factory recorded. The arrival of a motion packet
  alone says "moved in this minute"; the hourly heartbeat carries the battery.
- **Gestures and alarm moments** reach the server only in the Sense's log uploads, about
  five seconds later. A ring that runs out reports silence naming the ringtone; one
  dismissed by a gesture reports silence without a file.
- **Sleep sounds** arrive only through the command long-poll. Without a duration a
  sound plays once, so "until stopped" sends a week. Volume below 2 percent underflows
  into near full volume in the firmware's fade, so it is never sent.
- **Ring colours** are an enum (green, yellow, red, blue): one shown on a wave in a lit
  room, one in a dark room. The Sense picks between them with its light sensor.

## Choices

- **Setup asks for the server certificate and its key as well as the AES key,**
  because TLS cannot work without a certificate the Sense's installed CA vouches for.
  The setup page outlines how to get all three and links the hello-sense guide.
- **Alarms are subentries, scheduled in Home Assistant.** The Sense holds no alarm
  slots, only the next ring, so any number of alarms can be added, each with its own
  device connected via the Sense. Each has on/off, time, sound, ring duration and
  repeat weekdays; the integration sends the Sense whichever rings next. Home
  Assistant has no multi-select entity, so the weekdays are seven switches, with a
  *Repeat* select for the usual patterns (once, every day, weekdays, weekends) on
  top. An alarm without weekdays rings once and switches itself off. Its settings
  live in the integration's storage, not in the subentry, so changing a time never
  reloads the integration.
- **Ring colours are Home Assistant's to set**; there is no built-in room-condition
  logic, since an automation can recreate it from the room sensors.
- **Pills are confirmed, not added silently,** so a neighbour's pill never appears.
- **Port 443 is split by an add-on, not by the integration,** because the reverse proxy
  behind it serves other services, which must not depend on Home Assistant running.
  The match is exact (ciphers, extensions, signature algorithms), and anything else
  goes to the proxy byte for byte.
- **The wire format is described from scratch** in `proto/sense.proto`: only the fields
  used, with our names. Hello's own `.proto` files carry no licence.
- **Only the newest sleep-sound command waits** for a Sense that is not listening.

## Open questions

- An "in bed" sensor, once real nights of pill data show how still sleep looks.
- Live gestures and proximity would need custom firmware.
