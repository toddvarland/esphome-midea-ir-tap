# Wiring

Everything needed to reproduce the tap without asking me anything: parts, pin
identification, schematic, resistor values (and why they matter), install procedure,
verification. Total cost ~15 $ CAD.

## Safety first

⚠️ **The indoor unit's enclosure contains 115 V.** Cut the breaker before opening
anything. This modification voids your warranty. You are working inches from a live
heat exchanger's electronics — at your own risk. If any of this sentence worries you,
stop here.

## Bill of materials

| Qty | Item | Search term | ~Price |
|---|---|---|---|
| 1 | ESP32 DevKit v1 (30-pin, ESP-WROOM-32) | `ESP32 DevKit v1 30 pin` | 10 $ |
| 1 | Resistor **10 kΩ** ¼ W | `resistor kit 1/4W assorted` | 0.10 $ |
| 1 | Resistor **220 Ω** ¼ W | idem | 0.10 $ |
| 1 | **JST PH 2.0 · 5-pin · male-female extension** | `JST PH 2.0 5 pin male female extension cable` | 3 $ |
| — | Dupont wires, heat shrink, zip tie | | 10 $ |
| opt. | Screw-terminal expansion board for ESP32 | `ESP32 expansion board screw terminal` | 8 $ |
| opt. | 3D-printed case | Printables: `ESP32 DevKit v1 case` | — |
| opt. | **WAGO 221-413** connectors | `WAGO 221-413` | 1 $/pc |

Tools: multimeter, Phillips screwdriver, calipers, soldering iron (optional but
recommended).

**Measure the connector pitch before buying the extension**: first pin to last pin, on
a 5-pin connector — ~8 mm = **PH 2.0**, ~10 mm = **XH 2.54**. Mine is PH 2.0.

## Identifying the REC pin on CN301

**This is the step nobody can guess for you.** On my display board the silkscreen labels
each pin:

```
  CN301  (seen from above, component side)
  ┌───┬───┬───┬───┬───┐
  │ 1 │ 2 │ 3 │ 4 │ 5 │
  └─┬─┴─┬─┴─┬─┴─┬─┴─┬─┘
    │   │   │   │   └── GND
    │   │   │   └────── 5V
    │   │   └────────── XT    (display → control)
    │   └────────────── REC   (control ← display)   <<< PROBE GOES HERE
    └────────────────── 5V
```

If your silkscreen is absent or unreadable: identification procedure in
[finding-the-bus.md](finding-the-bus.md#identifying-the-pins-on-the-inter-board-link).
Short version: find the line that idles at ~5 V and dips when you press the remote;
both `REC` and `XT` carry traffic — take the one that yields decodable frames.

⚠️ Never clip the probe onto a 5 V or GND line assuming it's data. Multimeter first.

## ESP32 pin locations (DevKit v1)

The pins used are on the **left row**, USB connector up:

```
  left row             right row
  ────────             ─────────
  3V3                  VIN     <- 5 V, if powering from the unit
  GND                  GND     <- common ground
  D15                  D13
  D2                   D12
  D4                   D14
  D16   <<< RX         D27
  D17   <<< TX         D26
  D5                   D25
  D18                  D33
  D19                  D32
  D21                  D35
  RX0   (do not        D34
  TX0    use)          VN
  D22                  VP
  D23                  EN
```

⚠️ **`RX0`/`TX0` are NOT the right pins** — that's the USB programming UART. Use `D16`
and `D17`.

⚠️ **On another board** (ESP8266, ESP32-C3/C6/S3…) the numbers differ. Pick two free
GPIOs avoiding: GPIO 0/2/12/15 (boot straps), GPIO 6–11 (flash), GPIO 34–39 (input-only,
no TX possible). Adjust `rx_pin`/`tx_pin` in the YAML accordingly.

## Schematic

**Before** — factory state:

```
   ┌──────────────┐                               ┌──────────────┐
   │ GREEN board  │◄════ ~18 in cable (5 wires) ══►│ BLUE board   │
   │  (control)   │                               │  (display)   │
   └──────────────┘                          CN301└──────────────┘
```

**After** — probe in parallel, nothing cut:

```
   ┌──────────────┐                               ┌──────────────┐
   │ GREEN board  │◄══ original cable ══╗   ╔═════►│ BLUE board   │
   │  (control)   │                     ║   ║      │  (display)   │
   └──────────────┘                     ▼   ▲      └──────────────┘
                                   ┌────────────┐            CN301
                                   │ EXTENSION  │
                                   │ JST PH 2.0 │
                                   │  5 pins    │
                                   └─┬────────┬─┘
                                 REC │        │ GND
                                     │        │
                       ┌─────────────┤        │
                       │             │        │
                  [10 kΩ]        [220 Ω]      │
                       │             │        │
                       ▼             ▼        ▼
                    GPIO16        GPIO17     GND
                  ┌──────────────────────────────┐
                  │      ESP32 DevKit v1         │
                  │     powered over USB 5 V     │
                  └──────────────────────────────┘
```

![Wiring diagram](images/wiring.svg)

**Three wires total.** Both resistors leave from the **same point** on `REC`.

| From | To | Via |
|---|---|---|
| CN301 `REC` | ESP32 **GPIO16** (D16) | **10 kΩ** resistor |
| CN301 `REC` | ESP32 **GPIO17** (D17) | **220 Ω** resistor |
| CN301 `GND` | ESP32 **GND** | direct |

CN301's `5V` and `XT` pins are **not** used — the extension simply relays them through.

## Where to physically put the resistors

**Not in the cable.** Resistors with long dangling legs mid-harness are fragile and ugly.

| Option | Detail |
|---|---|
| ⭐ **On the screw-terminal expansion board** | Legs cut short, soldered between terminal and pin |
| Perfboard | 2×2 cm, both resistors soldered, tucked into the ESP32 case |
| SMD 0805 | Tiny, soldered directly — needs a fine iron |
| Cut legs + heat shrink | Quick and acceptable |

The `REC` wire runs **directly** from the extension to the ESP32 enclosure, and the
resistors live inside it. Nothing dangles.

## Why these resistor values

| Resistor | Line | Role |
|---|---|---|
| **10 kΩ** | REC → GPIO16 | Protects the pin (5 V line, GPIO is not 5 V-tolerant) **and** avoids loading the line |
| **220 Ω** | REC → GPIO17 | Low enough for the ESP32 to pull the line down and be heard |

⚠️ **The 10 kΩ is critical.** With **1 kΩ** the line is loaded too hard and **the heat
pump stops receiving the physical remote**. Verified empirically. Do not go below 10 kΩ
on the read side.

The **220 Ω** on the transmit side is a compromise: low enough to pull the line, high
enough to limit current if the ESP32 and the display board ever drive simultaneously.
Combined with `open_drain: true`, the ESP32 can only pull low — it can never force the
line high against the display board.

## Install procedure

1. **Cut the breaker** feeding the indoor unit. The enclosure contains 115 V.
2. Open the unit; remove the display-board compartment cover.
3. **Photograph CN301 and its silkscreen** before unplugging anything.
4. Measure the connector pitch with calipers.
5. Unplug the original cable from CN301, plug the **extension** in its place, then the
   original cable into the other end of the extension.
6. Tap `REC` and `GND` mid-extension (WAGO, solder, or IDC taps).
7. Route the two wires to the ESP32, away from the heat exchanger (condensation).
8. **Zip-tie** ~5 cm from the connector — strain relief.
9. Restore the breaker.
10. **Immediately verify the remote still works.**

## Post-install verification

In order, before concluding anything:

| # | Test | Expected result |
|---|---|---|
| 1 | Press the remote | ✅ Unit responds normally — otherwise **disconnect the probe immediately**, the line is loaded too hard |
| 2 | ESP32 powered, visible in ESPHome | Wi-Fi connected, logs reachable |
| 3 | **Touch the probe wire with a finger** | Stray bytes appear in the logs → contact is good |
| 4 | Press the remote, logs open | Decoded frames appear |
| 5 | Change the setpoint | The frame changes coherently |

⚠️ **Test #3 is the most important one.** It distinguishes "the line is silent" from "my
contact is dead". Neglecting it cost me more time than anything else
([troubleshooting](troubleshooting.md#before-anything-else-the-finger-test)).

## Mistakes I made — traps to avoid

| Mistake | Observed symptom |
|---|---|
| Going through an RS-485 transceiver (MAX485) as a comparator | Pulses clipped (550 µs → 210 µs). **Instructive curiosity**: the deformation *accidentally* pushed the signal into the built-in `midea` decoder's window — it decoded, but erratically. **Removing the module "broke" what seemed to work** — in reality I was seeing the real signal for the first time. |
| 1 kΩ read resistor | Physical remote dead |
| No resistor at all | GPIO16 at risk (5 V line) |
| Dupont wires slid into the JST 2.0 mm connector | Intermittent contacts. **Cause #1 of false diagnoses** — 2.0 mm pitch is too tight for Dupont housings (2.54 mm) |
| Cutting the original cable | What I did first. Works, but irreversible without re-crimping. **Use an extension.** |

## The sacrificial-component principle

> **Always insert a sacrificial part between you and the original equipment.** An
> extension, an adapter, a splitter. Anything you cut or modify should be replaceable
> for 5 $. This principle applies well beyond this project.

I learned it by doing it wrong: I cut the original cable and spliced WAGOs into it. It
works, but the unit is no longer in factory state without a re-crimp.

## Hardware compatibility (ESP boards)

I tested **one** board. Everything else below is analysis, not experience — treated as
such, and I invite you to confirm or refute via
[an issue](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/new/choose).

| Board | Status | Notes |
|---|---|---|
| **ESP32 DevKit v1** (ESP-WROOM-32) | ✅ **Tested, works** | The reference configuration |
| ESP32-S2 / S3 | 🟡 Should work | RMT present · `esp-idf` framework · reassign GPIOs |
| **ESP32-C6** | 🟡 Should work | See the three adjustments below |
| ESP32-C3 | 🟡 Should work | RMT present but few channels — see note |
| **ESP32-C2 / C61** | ❌ **Not recommended** | No hardware RMT — software implementation, timing too unreliable for this protocol |
| ESP8266 | ❌ No | No RMT; too tight for simultaneous RX + TX |

What the project requires from the hardware:

1. **Hardware RMT** with at least one RX **and** one TX channel (both used permanently)
2. Wi-Fi and the ESPHome API
3. Two free GPIOs, one of them capable of **open-drain** output

### ESP32-C6 details

It should work, and the C6 even has a structural advantage: per Espressif documentation
it has several RMT channels, each independently configurable as TX or RX — and per
ESPHome documentation, RMT memory is **shared** between RX and TX on ESP32/S2 while
other variants give RX and TX **dedicated** memory. That favors the C6 for permanent
RX+TX use.

Three adjustments:

1. **ESP-IDF framework required** — the C6 is not supported under `type: arduino`:

   ```yaml
   esp32:
     board: esp32-c6-devkitc-1
     framework:
       type: esp-idf
   ```

2. **The transition analyzer needs its IDF variant.** The discovery lambda uses Arduino
   APIs (`pinMode`, `digitalRead`) that don't exist under ESP-IDF. Use
   [`01-transition-analyzer-idf.yaml`](../esphome/01-transition-analyzer-idf.yaml) —
   ported, **untested on hardware**. The production decoder itself is plain C++ on
   ESPHome APIs and is portable as-is.

3. **Reassign the GPIOs** — GPIO16/17 don't suit the C6:

   | | Pins |
   |---|---|
   | ✅ Safe | 2, 3, 6, 7, 10, 11, 18, 19, 20, 21, 22, 23 |
   | ❌ Avoid | 4–5, 8–9, 15 (strapping) · 12–13 (USB-JTAG) · 24–30 (flash) |

What does **not** change: the C6 is **not 5 V-tolerant** either. The 10 kΩ resistor
stays, for exactly the same reason.

### ESP32-C3 note

The C3 has RMT but few channels, and a historical ESPHome bug required the receiver to
sit on channel 3 or 4 (see `github.com/kloodhu/remote_receiver` and
`esphome/issues#2934`). Probably fixed in recent versions — **verify before relying on
it**; I haven't.

### Summary for your README-reading self

> **Hardware:** Developed and tested on an **ESP32 DevKit v1** (ESP-WROOM-32).
>
> Should also work on ESP32-S2/S3/C6 with `framework: esp-idf` and reassigned GPIOs —
> **untested**. The discovery tool (`01-transition-analyzer.yaml`) uses Arduino APIs and
> needs the IDF variant for IDF-only targets.
>
> **Not recommended:** ESP32-C2 and ESP32-C61 (no hardware RMT), ESP8266.
>
> Tried it on another board? [Open an issue](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/new/choose) — success or
> failure, both are useful.
