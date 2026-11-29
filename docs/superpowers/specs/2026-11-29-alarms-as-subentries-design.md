# Alarms as subentries, and a logo

## Why

The Sense's device page lists every alarm control flat: two fixed alarm slots,
each with on/off, time, sound and ring duration, and 14 weekday switches hidden
under Configuration. It does not group by alarm, the number of alarms is fixed
at two, and the integration has no logo.

The Sense itself has no alarm slots: it only ever holds the next ring, and Home
Assistant decides which alarm that is. So the number of alarms is ours to
choose.

## Alarms

```
Hello Sense (config entry)        device "Hello Sense": room, sleep sounds, ring colours, events
 ├─ alarm subentry "Weekdays"  ── device "Weekdays", connected via Hello Sense
 └─ alarm subentry "Weekend"   ── device "Weekend", connected via Hello Sense
```

- **An alarm is a config subentry** of the Sense's entry, type `alarm`. The
  integration page offers *Add alarm*; its form asks only for a name (default
  "Alarm"). Deleting the subentry deletes the alarm and its device. There is no
  reconfigure step: the device can be renamed like any other.
- **Each alarm has its own device**, linked to the Sense device as its via
  device, holding:
  - on/off (the device's main switch, named after the alarm)
  - time
  - sound
  - ring duration
  - repeat: *Once*, *Every day*, *Weekdays*, *Weekends*, *Custom*
  - Monday … Sunday switches, under Configuration
- **Repeat** shows the preset that matches the weekday switches, or *Custom*
  when none does. Choosing a preset sets the weekday switches; choosing
  *Custom* changes nothing, the days are then toggled one by one. No weekdays
  means the alarm rings once and then switches itself off, as before.
- **A new alarm** starts off, at 07:00, ringing once, with Dusk for 2 minutes.
- **Settings stay in the integration's storage**, keyed by the alarm's
  subentry, not in the subentry's data: changing a time must not reload the
  integration. Stored alarms without a subentry are dropped at start-up; a
  subentry without stored settings gets the defaults.
- **The integration reloads only when alarms are added or removed**, not on its
  other entry updates (it stores the Sense's id on the first upload).
- **The next ring** is still the soonest across all enabled alarms, and the
  *Next alarm* sensor names the alarm instead of a slot number.
- **Upgrading** removes the two old alarm slots and their entities. They are
  not converted: the only installation had both off at their defaults.

## Logo

Our own drawing, not Hello's artwork (Hello's images are all rights reserved):
a dark orb with a few curved mesh lines and a softly glowing light ring at its
base. Shipped in the integration's `brand/` folder, which Home Assistant reads
since 2026.3: `icon.png` (256 px), `icon@2x.png` (512 px), and dark-theme
variants of both. No separate wide logo, unless Home Assistant leaves a gap where
it shows one; then the icons double as `logo.png` and `dark_logo.png`.

## Tests

- Adding an alarm through the subentry flow creates its device, linked to the
  Sense, with its controls.
- The next upload rings the soonest of several alarms, with that alarm's sound.
- Repeat presets set and reflect the weekday switches, *Custom* included
  (table-driven).
- Deleting an alarm stops it from ringing.
- A one-off alarm switches itself off after ringing.
- Alarm settings survive a restart.
- Upgrading removes the old slot entities.

The existing alarm tests move to the new model; no test checks wiring alone.

## Docs

DESIGN.md's "Two alarm slots" choice and the README's entity table describe
alarms as subentries. The README's setup section mentions *Add alarm*.
