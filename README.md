# esphome-midea-ir-tap

Local control of a Midea-built wall-mounted heat pump with an ESP32 and ESPHome — by
tapping the **demodulated IR signal** on the internal link between the display board and
the control board. No cloud, no Wi-Fi dongle port needed, ~15 $ of parts. Full protocol
reverse-engineering included, plus the methodology to redo it on your own unit.

*Version française : [README.fr.md](README.fr.md)*

> **Tested on:** Lennox MWMB012S4 / MPB012S4S (Midea OEM, 2014/2017 boards)
>
> **Likely compatible:** other Midea-built wall-mounted units — Carrier, Pioneer,
> Senville, Comfee, Mr. Cool, Bosch, Danby, Klimaire, ACiQ, Della, Cooper&Hunter,
> Midea-branded units.
>
> ⚠️ *"Likely" means untested. If you try this on another unit, please
> [open an issue](../../issues) and report your results — success or failure.*

## ⚠️ Safety

The indoor unit's enclosure contains **115 V**. Cut the breaker before opening anything.
This modification voids your warranty. Everything here worked on **my** unit; yours may
differ. At your own risk.

## What this is

- **100 % local control** in Home Assistant: mode, setpoint, fan, swing, turbo, LED,
  quiet — plus state sync when someone uses the physical remote.
- **No special hardware**: an ESP32 DevKit, two resistors, an extension cable.
  This unit has no USB dongle port and its wired-controller bus is dead
  ([documented](docs/what-does-not-work.md)) — this tap is the path that works.
- **A generic method**: the [discovery toolkit](#if-your-unit-differs) and
  [methodology](docs/methodology.md) apply to any brand, not just this one.

## How it works

The display board contains the IR receiver. When you press the remote, it decodes the
38 kHz burst and forwards the **demodulated frame** to the control board over a 5-wire
cable (connector CN301). In other words: **infrared on a wire.** ESPHome reads and
writes it with `remote_receiver` / `remote_transmitter` — no IR LED, no line of sight,
and both directions on a single tap point.

| Signal | Value |
|---|---|
| Frames | 6 bytes, MSB first, repeated 2–3× per key press |
| Header | ~4500 µs space + ~4400 µs mark |
| Bits | mark ~470 µs = 0 · mark ~1550 µs = 1 (info in the **mark**) |
| Checksum | Midea standard (two's-complement over bit-reversed bytes) |

Full spec with real captured frames: [docs/protocol.md](docs/protocol.md).

## Quick start

1. Read [docs/wiring.md](docs/wiring.md) — including the safety section.
2. Parts: ESP32 DevKit v1 · 10 kΩ resistor · 220 Ω resistor · JST PH 2.0 5-pin
   extension cable (~15 $ total).
3. Tap the display-board link through the extension — three wires:
   `REC —10 kΩ→ GPIO16`, `REC —220 Ω→ GPIO17`, `GND → GND`. Nothing is cut.

   ![Wiring diagram](docs/images/wiring.svg)

4. `cp esphome/secrets.yaml.example esphome/secrets.yaml` and fill it in.
5. Adjust the `substitutions:` block of
   [esphome/heat-pump.yaml](esphome/heat-pump.yaml) (device name, room-temperature
   entity), then `esphome run esphome/heat-pump.yaml`.
6. Walk the [post-install checklist](docs/wiring.md#post-install-verification) —
   starting with the finger test.

You get a `climate` entity (mode, setpoint, fan), toggle buttons (swing, turbo, display
LED, louver, quiet), and diagnostic sensors (last decoded frame, last command, Follow Me
temperature, Wi-Fi signal). When someone uses the physical remote, the decoder keeps HA
in sync.

## Hardware

**Developed and tested on an ESP32 DevKit v1** (ESP-WROOM-32) with **ESPHome 2026.6.2**.

Should also work on ESP32-S2/S3/C6 with `framework: esp-idf` and reassigned GPIOs —
**untested**. The discovery tool (`01-transition-analyzer.yaml`) uses Arduino APIs and
needs the [IDF variant](esphome/01-transition-analyzer-idf.yaml) for IDF-only targets
(compiles for C6, never run on hardware).

**Not recommended:** ESP32-C2 and ESP32-C61 (no hardware RMT), ESP8266.

Details and per-board notes: [docs/wiring.md](docs/wiring.md#hardware-compatibility-esp-boards).
Tried another board? [Open an issue](../../issues) — success or failure, both are useful.

## If your unit differs

You probably won't have my frames — but you can redo the work in an afternoon. The
toolkit, in the order you'll use it:

| Tool | What it does |
|---|---|
| [docs/methodology.md](docs/methodology.md) | The map: 9 steps from "unknown connector" to "validated protocol", with the 5 mistakes to skip |
| [esphome/01-transition-analyzer.yaml](esphome/01-transition-analyzer.yaml) | ESP32 as a mini logic analyzer — measures raw transitions ([IDF variant](esphome/01-transition-analyzer-idf.yaml)) |
| [esphome/02-raw-dump.yaml](esphome/02-raw-dump.yaml) | `remote_receiver` raw dumps, known-decoder first pass |
| [esphome/03-decoder-template.yaml](esphome/03-decoder-template.yaml) | Parameterized decoder — plug in your own timings |
| [esphome/04-protocol-lab.yaml](esphome/04-protocol-lab.yaml) | Transmit arbitrary frames from HA and hear them decoded back — protocol validation and probing |
| [tools/analyze_captures.py](tools/analyze_captures.py) | Paste captures → duration clusters, encoding hypothesis, bit threshold, both bit orders, checksum battery |
| [tools/decode_frame.py](tools/decode_frame.py) | Decode/encode/verify frames of this protocol (`--selftest` runs the 62-frame corpus) |

## Repository map

| Doc | Contents |
|---|---|
| [docs/protocol.md](docs/protocol.md) | The full decoded protocol: every field, checksum, 60+ verified frames |
| [docs/methodology.md](docs/methodology.md) | ⭐ How to reverse-engineer your own unit |
| [docs/wiring.md](docs/wiring.md) | Parts, pins, resistors, install procedure, board compatibility |
| [docs/finding-the-bus.md](docs/finding-the-bus.md) | Which connector to pick, and the 10-minute liveness test |
| [docs/what-does-not-work.md](docs/what-does-not-work.md) | **Read this if your board has an `X Y E` connector** — it can be a 10-minute dead-end check instead of a lost day |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Symptoms → causes → fixes, all actually encountered |

## Status & open questions

Working daily on one unit since August 2026. **Every protocol question is resolved**
— the state frame is fully mapped, both wire dialects are measured, and Follow Me
injection is validated end-to-end: the unit regulates on a temperature you transmit
(compressor stopped and restarted on command during the validation session). The
closed issues ([#1](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/1), [#2](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/2), [#3](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/3)) hold the experimental record;
details in [docs/protocol.md](docs/protocol.md#open-questions). Reports from other
units remain very welcome — that part never closes.

## Credits

- The [Midea A/C via local XYE](https://community.home-assistant.io/t/midea-a-c-via-local-xye/857679)
  Home Assistant thread — the map of what XYE can and cannot do
- [HomeOps/ESPHome-Midea-XYE](https://github.com/HomeOps/ESPHome-Midea-XYE) and
  [codeberg.org/xye/xye](https://codeberg.org/xye/xye) — XYE protocol groundwork
- ESPHome's [`midea_ir`](https://esphome.io/components/climate/climate_ir/#midea_ir) component
  (dudanov) — whose frame layout turned out to be exactly this wire's dialect

## References

- Lennox installation manual **507545-06** (MLA/MPA/MPB and MWMA/MWMB)
- Lennox wired-controller manual **M0STAT64Q** — 507644-02 / 507644-03
- ESPHome: [`remote_receiver`](https://esphome.io/components/remote_receiver/),
  [`remote_transmitter`](https://esphome.io/components/remote_transmitter/),
  [`climate/midea_ir`](https://esphome.io/components/climate/climate_ir/#midea_ir)

## License

[MIT](LICENSE) — Copyright (c) 2026 David Lacroix
