# Finding the right bus

The right connector is the whole game. Pick the wrong one and you can lose a day on a
port that will never answer (I did — [the full story](what-does-not-work.md)). This page
is how to pick, and how to verify your pick in ten minutes.

## What this unit exposes

Lennox MWMB012S4 indoor unit, two boards linked by an 18-inch cable:

| Board | Silkscreen | Role |
|---|---|---|
| Green | `CE-KFR266/DR-AB.D.01.XP1-1`, dated `2014-08-22` | Control board (receiving side) |
| Blue | `EU-KFR25G/…`, dated 2017, marked `11201806001225 / 20170302-21` | 7-segment display + IR receiver + buttons |

| Connector | Board | Pins | Silkscreen | What it really is |
|---|---|---|---|---|
| **CN403** | Green | 4 | `5V \| E \| Y \| X` | Wired-controller bus — **inert on this model** ([evidence](what-does-not-work.md)) |
| **CN301** | Blue | 5 | `5V \| REC \| XT \| 5V \| GND` | **Demodulated IR signal** ✅ tap here |
| CN203 / CN202 | Blue | ribbon | — | Internal to the display board. Don't touch |
| ENC2 | Green | rotary hex 0–F | `NET ADDRESS CODE` | Address selector (confirmed on `0`) |
| S1 | Green | 2 DIP | — | Address range (00 = 0–15, …) |

**There is NO USB-A port and no Wi-Fi dongle port on this unit.** I looked everywhere.
Many guides assume a dongle port exists (SLWF-01pro, OSK102, Sinopé HP6000ZB…). On this
one, it doesn't. If yours has one — try that first, it's the easy path.

## Reading an unfamiliar board

| Clue on the silkscreen | Likely meaning |
|---|---|
| `5V / REC / XT / GND` | Wi-Fi dongle UART port, or an inter-board link |
| `X / Y / E` | XYE bus (RS-485) — **verify it is alive before believing it** |
| `A / B / GND` | Generic RS-485 |
| Soldered USB-A port | Standard Midea dongle port — try it first |
| Flat ribbon or small cable between boards | Internal link — candidate for the IR tap |

## The ten-minute test

Multimeter in DC mode, unit powered, nothing connected to the port. Measure between
ground (`E` or `GND`) and each data line:

| Reading | Diagnosis | Next move |
|---|---|---|
| ~2.5 V symmetric on both lines | Live RS-485 bus | Try [`midea_xye`](https://github.com/HomeOps/ESPHome-Midea-XYE) |
| ~5 V steady on one line | TTL UART idle | Try a dongle or ESPHome's `midea` UART component |
| 0 V on one line and a frozen intermediate value on the other | **Port inert** — firmware doesn't drive it | Skip it. Go find the inter-board link (CN301 method) |
| A value that moves when you press the remote | Live line | 🔥 That's your wire |

For reference, my CN403 measured `5V→E: 5.0 V`, `E→Y: 0.0 V`, `E→X: 1.6 V frozen` —
the third row exactly. Twenty-four hours of protocol guessing, refuted by three
measurements that take ten minutes.

## Identifying the pins on the inter-board link

On my display board the silkscreen labels each CN301 pin:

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

**If the silkscreen is missing or unreadable on your unit**, identify with the
multimeter, unit powered:

| Measurement | Interpretation |
|---|---|
| ~5 V constant vs chassis | Power line |
| ~0 V constant | Ground |
| Idle ~5 V, dips when you press the remote | 🔥 **One of the two data lines** |

Then tell `REC` from `XT`: probe each one in listen mode
([methodology step 4](methodology.md#step-4--the-transition-analyzer-the-key-tool)) and
press the remote. **Both carry traffic** — take the one that yields decodable frames. On
my unit that's `REC`. If frames come out garbled on one line, try the other.

⚠️ Never clip the probe onto a 5 V or GND pin assuming it's data — check with the
multimeter first. The wiring details (resistors, extension cable, install procedure) are
in [wiring.md](wiring.md).
