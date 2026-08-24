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
| Setpoint in HA suddenly wrong by several degrees | The remote got switched to °F and your decoder ignores the scale bit | See [the °C/°F trap](#the-cf-trap) |
| Build fails with `undefined reference to esphome::api::get_execute_arg_value` | You added (or removed) an `api: actions:` block on top of an existing build | Clean the build files, then install again — see [stale build artifacts](#stale-build-artifacts) |

## Stale build artifacts

Adding or removing an `api: actions:` block — for example when you add the
`transmit_frame` action — makes the link step fail on an existing build tree:

```
undefined reference to `esphome::api::get_execute_arg_value<long>'
undefined reference to `esphome::api::to_service_arg_type<long>'
*** [.pioenvs/…/firmware.elf] Error 1
```

Nothing is wrong with your YAML. The API service template instantiations were generated
before the action existed, and the incremental build reuses them. Hit it three times on
ESPHome 2026.6.2 (once on a laptop, twice on a dashboard), and the fix is the same every
time:

- **Dashboard:** device menu → *Clean build files*, then *Install* again.
- **CLI:** `esphome clean your-config.yaml && esphome run your-config.yaml`

Budget for it: the next build is a full rebuild, ~5 minutes instead of ~1.

## The °C/°F trap

Midea remotes switch between Celsius and Fahrenheit by **holding both temperature
arrows for 3 seconds** — an easy accidental keypress, and one you may well trigger
yourself while probing buttons.

When that happens, byte 2 changes meaning: bit 5 becomes 1 and the low bits count from
62 °F instead of 17 °C ([protocol.md](protocol.md#byte-2--setpoint-and-temperature-scale)).
A decoder that just does `17 + (b2 & 0x0F)` then reports a setpoint that is silently
wrong — measured on my unit: a 73 °F frame decoded as **28 °C instead of 22.8 °C**.

Why it is worse than a display glitch: if you feed that value back into Home Assistant
automations that capture and later restore the setpoint, the bad number is stored and
replayed to the unit. I shipped that bug for a while without noticing, precisely because
everything looks normal until someone touches the toggle.

Fix: branch on bit 5, as the published config does.

```cpp
if (o[2] & 0x20) {                                   // Fahrenheit
  c->target_temperature = ((62 + (o[2] & 0x1F)) - 32.0f) / 1.8f;
} else {                                             // Celsius
  c->target_temperature = 17 + (o[2] & 0x0F);
}
```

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
