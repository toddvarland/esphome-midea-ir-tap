# Troubleshooting

Every entry below is a failure I actually hit, in the order you're likely to meet them.

## Before anything else: the finger test

Touch the probe wire with your finger. Stray bytes / raw noise MUST appear in the logs.

- **Noise appears** → the contact is good; whatever is wrong is elsewhere.
- **Nothing appears** → the contact is dead. Stop debugging software. Nothing you
  observe means anything until this works.

This one test separates "the line is silent" from "my probe is not connected". Skipping
it cost me more time than any other mistake.

## Symptoms

| Symptom | Cause | Fix |
|---|---|---|
| No frames received at all | Dupont wire loose in the connector | Reseat firmly. Verify with the finger test. See also [the Dupont trap](#the-dupont-trap) |
| Chopped frames, repeated `FF`/`E0`/`C0`/`7F` | You're UART-decoding a pulse-width signal (or wrong baud) | It's not UART — use `remote_receiver` ([methodology step 4](methodology.md#step-4--the-transition-analyzer-the-key-tool)) |
| Phantom LG / Samsung / beo4 / drayton decodes flooding the logs | Built-in decoders latching onto the signal | `dump: []` in `remote_receiver` (and silence `remote.beo4/pronto/drayton/rc_switch` in `logger`) |
| Physical remote stops working when the probe is connected | Read line loaded too hard | Read resistor must be **≥ 10 kΩ**. Disconnect the probe immediately, then fix the resistor. Verified: 1 kΩ kills remote reception |
| `##` on the unit's display after you transmit | Frame received but **rejected** | **Good sign** — the channel works. Fix the checksum or a field value ([protocol.md](protocol.md#checksum)) |
| No reaction at all when you transmit | Wrong timings, polarity, or a 38 kHz carrier sneaked in | `carrier_duty_percent: 100%`, `inverted: true`, `open_drain: true` ([wiring.md](wiring.md)) |
| `current_temperature` empty in HA | HA subscription not established after flashing | Restart the ESP32 once after the first flash |
| It worked, then stopped after a config change | A wire moved — it was never the software | Finger test first, then check contacts. See [the Dupont trap](#the-dupont-trap) |
| Log storm of tiny durations (`L1`, `H2`, `L5`) | Probe wire acting as an antenna, or dying contact | Shorten the wire, twist it with ground, reseat the contact |

## The Dupont trap

Dupont female housings are built for 2.54 mm pitch. A JST PH connector is 2.0 mm. A
Dupont wire *slid into* a PH-pitch connector sort of holds — and produces intermittent
contact that mimics protocol changes. This was my **number one source of false
diagnoses**: several cycles lost believing the signal had changed when a wire had moved.

Fix: crimp or solder proper contacts, or use an inline extension cable with real
connectors ([wiring.md](wiring.md#the-sacrificial-component-principle)). If you must
prototype with Dupont wires, tape them under tension and re-run the finger test after
every manipulation.

## Still stuck?

Open an issue with the [Report your unit](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/new/choose) template — including
negative results. Frames, raw captures and multimeter readings welcome;
[`tools/analyze_captures.py`](../tools/analyze_captures.py) output even more so.
