# esphome-midea-ir-tap

Local control of a Midea-built wall-mounted heat pump with an ESP32 and ESPHome — by
tapping the **demodulated IR signal** on the internal link between the display board and
the control board. No cloud, no Wi-Fi dongle port needed, ~15 $ of parts. Full protocol
reverse-engineering included, plus the methodology to redo it on your own unit.

*Version française : [README.fr.md](README.fr.md)*

*This fork adds a [step-by-step walkthrough](#walkthrough) and a breadboard layout for the
38-pin ESP32-DevKitC. The French README still has the original quick start.*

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

## Walkthrough

Eight steps, from a bare breadboard to control from Home Assistant. Steps 1–4 happen
on the bench; the indoor unit stays closed until step 5.

### Step 1 — Wire the ESP32 and the breadboard

Three connections, two resistors. Both resistors leave from the same point, the REC
column:

| From | Through | To |
|---|---|---|
| REC column (CN301 pin 2, later) | **10 kΩ** (brown · black · orange · gold) | GPIO16 |
| REC column | **220 Ω** (red · red · brown · gold) | GPIO17 |
| ESP32 GND | jumper | − rail (CN301 pin 5, later) |

![Breadboard layout, 38-pin ESP32-DevKitC](docs/images/breadboard-devkitc-38pin.png)

**Rotatable 3D model:** [docs/3d/breadboard-devkitc-38pin.html](docs/3d/breadboard-devkitc-38pin.html).
GitHub shows that file as source, so clone or download the repo and open it in a
browser (it loads three.js from jsDelivr, so it needs an internet connection). Drag to
rotate, scroll to zoom, and use the preset views and label toggle.

Hole positions for the **38-pin ESP32-DevKitC** drawn above (half-size breadboard,
columns 1–30, the board's pins in rows a and i across columns 30–12):

| Part | Holes |
|---|---|
| 10 kΩ | `4g` → `8g` |
| 220 Ω | `4f` → `4c`, across the centre gap |
| Jumper, GPIO16 | `8i` → `23j` (IO16) |
| Jumper, GPIO17 | `4b` → `22j` (IO17) |
| Jumper, GND | `12j` → − rail |
| REC tap (step 6) | `4j` |

On a **30-pin DevKit v1** the pins are labelled D16 and D17 instead; see the schematic
in [docs/wiring.md](docs/wiring.md#schematic). Either way the GPIO numbers are the same,
so no config change is needed. Never use RX0/TX0: that is the USB programming port.

Leave the REC column empty for now. The extension cable comes in at step 6.

### Step 2 — Install ESPHome and connect the ESP32 to your computer

1. Install ESPHome: `pipx install esphome` (or `pip install esphome` in a virtual
   environment, or `brew install esphome` on macOS). Check with `esphome version`;
   this project was tested on 2026.6.2.
2. Plug the ESP32 in with a **data** USB cable. Many micro-USB cables carry power only.
3. Find the port. List ports before and after plugging in:
   - macOS: `ls /dev/cu.*` — a CP2102 board shows `/dev/cu.usbserial-…` or
     `/dev/cu.SLAB_USBtoUART`; a CH340 board shows `/dev/cu.wchusbserial…`
   - Linux: `/dev/ttyUSB0`
   - Windows: a new `COM` port in Device Manager

   No new port: try another cable before anything else.

### Step 3 — Fill in your secrets

```sh
cp esphome/secrets.yaml.example esphome/secrets.yaml
openssl rand -base64 32        # paste the output as api_encryption_key
```

Add your Wi-Fi name and password and an OTA password. `secrets.yaml` is git-ignored;
keep it that way and never paste it into an issue.

### Step 4 — Flash a bench config and check the read path

```sh
esphome run esphome/02-raw-dump.yaml      # pick the USB port when asked
```

This config keeps logging on the USB port, so the logs scroll in the same terminal.
Expected: the boot log, then Wi-Fi connected.

**Finger test on the bench:** touch the REC column (`4f`–`4j` in the layout above).
Raw durations must appear in the log. Nothing appears → check the 10 kΩ leg and the
GPIO16 jumper before going further. This is the same test as
[troubleshooting](docs/troubleshooting.md#before-anything-else-the-finger-test), done
while everything is still in reach.

*Optional, with Home Assistant — check the send path too.* Flash
[esphome/04-protocol-lab.yaml](esphome/04-protocol-lab.yaml), add a **temporary**
10 kΩ from the REC column to 3V3 (on the bench nothing else holds the line high),
then call the `transmit_frame` action. Your own frame comes back decoded in the log.
**Remove that pull-up before step 6:** the unit pulls its line up to 5 V, and a second
pull-up to 3V3 would push current into the ESP32's 3.3 V supply.

Note: [esphome/heat-pump.yaml](esphome/heat-pump.yaml) turns serial logging off
(`baud_rate: 0`). Once it is flashed, a silent USB monitor is normal; read logs over
Wi-Fi with `esphome logs esphome/heat-pump.yaml`.

### Step 5 — Open the unit and find a live line

**Breaker off** before opening anything (see [Safety first](docs/wiring.md#safety-first)).

1. Photograph the display board, CN301 and every silkscreen label
   ([methodology step 1](docs/methodology.md#step-1--inventory-the-candidate-connectors)).
2. Measure before believing anything: the
   [ten-minute test](docs/finding-the-bus.md#the-ten-minute-test) and
   [pin identification](docs/finding-the-bus.md#identifying-the-pins-on-the-inter-board-link).
   You are looking for two pins near 5 V, one ground, and a line that idles near 5 V
   and dips when you press the remote.
3. Measure the connector pitch (first pin to last on 5 pins: ~8 mm = JST PH 2.0,
   ~10 mm = XH 2.54) and get the matching 5-pin male-female extension.

### Step 6 — Install the tap

Follow the [install procedure](docs/wiring.md#install-procedure): breaker off, plug
the extension into CN301, plug the original cable into the extension, then tap
**wire 2 (REC)** into the REC column (`4j`) and **wire 5 (GND)** onto the − rail.
Nothing is cut; wires 1, 3 and 4 pass straight through.

### Step 7 — Verify in place

Restore the breaker and walk the
[post-install verification](docs/wiring.md#post-install-verification) in order:

1. **Press the remote first.** If the unit stops responding, disconnect the probe at
   once: the line is loaded too hard.
2. ESP32 visible, logs reachable.
3. Finger test on the REC tap wire.
4. Decoded frames when you press the remote; the frame changes with the setpoint.

### Step 8 — Switch to the production config

Adjust the `substitutions:` block of [esphome/heat-pump.yaml](esphome/heat-pump.yaml)
(device name, room-temperature entity), then:

```sh
esphome run esphome/heat-pump.yaml        # over Wi-Fi (OTA) once step 4 has flashed the board
```

Adopt the device in Home Assistant. If your unit's frames don't decode, the
[discovery toolkit](#if-your-unit-differs) and [methodology](docs/methodology.md)
take over from here.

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
