# Protocol specification

The protocol spoken on the wire between the display board and the control board of a
Lennox MWMB012S4 (Midea OEM) wall unit — connector CN301, line `REC`. Everything below
was captured on one unit and verified bit by bit. Where something is a guess, it says so.

A reference implementation (decode, encode, checksum) lives in
[`tools/decode_frame.py`](../tools/decode_frame.py). Run `--selftest` to check the whole
frame corpus on this page.

## Signal characteristics

This is infrared on a wire: the display board decodes the remote's IR burst and forwards
the **demodulated** frame to the control board. No 38 kHz carrier.

| Property | Value |
|---|---|
| Idle level | HIGH (active pulses are LOW) |
| Header | ~4500 µs space + ~4400 µs mark |
| Bit 0 | mark ~470 µs + space ~600 µs |
| Bit 1 | mark ~1550 µs + space ~600 µs |
| Frame length | 48 bits = 6 bytes |
| Bit order | MSB first |
| Repetition | frame repeated 2–3 times per key press, ~5.2 ms apart |

> ⚠️ **The information is carried by the MARK length, not the space.** This is the
> inverse of the usual IR convention (NEC, Midea over-the-air). It is probably why
> ESPHome's built-in `midea` receiver decoder does not lock onto this signal — see
> [open question C](#open-questions).

## Frame format

Six bytes. The first byte selects the frame type, the last is a checksum.

| Prefix | Type | Layout |
|---|---|---|
| `0xA1` | Full state | `A1 [b1] [b2] FF FF [checksum]` |
| `0xA2` | Toggle command | `A2 [cmd] FF FF FF [checksum]` |
| `0xA4` | Follow Me | `A4 [b1] [b2] [status] [temp] [checksum]` |

## State frames — prefix `0xA1`

### Byte 1 — power, fan, mode

| Bits | Field | Values |
|---|---|---|
| 7 (`0x80`) | Power | `1` = on · `0` = off |
| 3–5 | Fan | `0` **not applicable** · `1` low · `2` medium · `3` high · `4` auto |
| 0–2 | Mode | `0` cool · `1` dry · `2` auto · `3` heat · `4` fan only |

```
mode  =  b1 & 0x07
fan   = (b1 >> 3) & 0x07
power = (b1 & 0x80) != 0
```

**Fan value `0` is not a speed — it means "the mode locks the fan".** Verified by trying
to change the fan speed from the remote in every mode:

| Mode | Fan control from the remote | Fan bits observed |
|---|---|---|
| Cool | free | 1 · 2 · 3 · 4 |
| Heat | free | 1 · 2 · 3 · 4 |
| Fan only | free | 1 · 2 · 3 · 4 |
| **Dry** | **refused — forced to auto** | **0** |
| **Auto** | **refused — forced to auto** | **0** |

`0` = "the mode imposes auto, the user cannot choose". `4` = "the user explicitly chose
auto". Both display as AUTO on the remote, but they are distinct protocol states. A
decoder should handle `0` as its own case, even if it maps both to the same UI value.

### Byte 2 — setpoint

```
temperature (°C) = 17 + (b2 & 0x0F)
```

Verified linear from 17 to 30 °C against real captures — the remote's full range.

- **High nibble**: `4` in every frame seen so far — cool, heat, dry, auto, even power-off
  frames. The one exception: fan-only mode sends `b2 = 0x5E` (high nibble `5`, low nibble
  a dummy — there is no setpoint in fan-only). What the nibble encodes is unknown.
  **Open question A** ([#1](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/1)).
- **Maximum setpoint — resolved (2026-08-23)**: the remote stops at **30 °C** and emits
  `A1.98.4D.FF.FF.4D` there (`0x4D` = 17+13). The wire format could carry `0x4E`/`0x4F`
  (31/32 °C) but the remote never emits them; whether the unit would accept them is
  untested. Practical range: **17–30 °C**. The high nibble stayed `4` across the whole
  sweep, maximum included.

In fan-only mode the setpoint field is meaningless; a decoder must not sync a temperature
from it.

### Power-off frames

Clearing bit 7 turns the unit off; the rest of the state rides along. The remote
preserves the current mode/fan/setpoint bits (e.g. `A1.20.46.FF.FF.E8` = off, cool,
fan auto, 23 °C kept). ESPHome's `midea_ir` transmitter instead always writes mode
bits `2` in its off frames (e.g. `A1.1A.45.FF.FF.C1` = off, fan high preserved, mode
bits 2) — **and the unit accepts both**. Practical reading: at power-off, only bit 7
really matters to the control board.

## Toggle commands — prefix `0xA2`

Stateless toggles. The remote sends these for buttons that don't belong to the main
state.

| Frame | Remote button |
|---|---|
| `A2.01.FF.FF.FF.7C` | Louver direction |
| `A2.02.FF.FF.FF.7E` | Swing |
| `A2.08.FF.FF.FF.75` | Display LED |
| `A2.09.FF.FF.FF.74` | Turbo |
| `A2.12.FF.FF.FF.6E` | Quiet / FP |

## Follow Me — prefix `0xA4`

```
A4 [b1] [b2] [status] [temp] [checksum]
```

Decoded on 2026-08-23 with two fridge runs: chill the remote, let it warm up in front
of the unit, and pair every received frame with the value shown on the remote's display
at that instant.

- **Bytes 1–2 are the regular state fields** (same layout as `A1`): the remote ships
  its whole current state with every Follow Me frame.
- **Byte 3 is a Follow Me status byte**, not a constant:

  | Value | Meaning |
  |---|---|
  | `0xFF` | Follow Me activated (button press) |
  | `0x7F` | Periodic automatic re-send (Follow Me active) |
  | `0x3F` | Follow Me deactivated (button press) |

- **Byte 4 is the remote's measured temperature in °C, running one above the integer
  the remote displays.** Five tightly synchronized pairs between 10 and 19 °C, plus two
  looser early readings, all read `displayed + 1` (a rounding coincidence surviving all
  seven is ≈ 1 %). Display-equivalent value: `temp = b4 − 1`.
- **Automatic re-sends every ~197 s** (3 min 17 s, stable to the second) while Follow
  Me is active. It is line-of-sight IR: badly aimed, re-sends simply miss the unit.

The warm-up session, all checksums valid:

| Time | Frame | Status | b4 (wire) | Remote display |
|---|---|---|---|---|
| 15:34:54 | `A4.98.44.FF.18.91` | activation | 24 | — (room ≈ 23) |
| 16:17:15 | `A4.98.44.3F.0B.2B` | deactivation | 11 | 10 |
| 16:17:48 | `A4.98.44.FF.0B.8B` | activation | 11 | 10 |
| 16:21:05 | `A4.98.44.7F.0E.4C` | periodic | 14 | 13 |
| 16:24:22 | `A4.98.44.7F.11.58` | periodic | 17 | 16 |
| 16:27:39 | `A4.98.44.7F.13.5B` | periodic | 19 | 18 |
| 16:30:56 | `A4.98.44.7F.14.5E` | periodic | 20 | 19 |

What remains open in [#2](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/2): how the unit *consumes* the value — does it
regulate on `b4` raw, `b4 − 1`, something else. That needs transmitting chosen values
and watching the unit react, and it is the door to feeding the unit an external room
sensor instead of its own drifting intake probe.

## Checksum

Computed over the first 5 bytes, on their **bit-reversed** (LSB-first) representation:

```
s        = Σ bit_reverse(byte[0..4])
checksum = bit_reverse((0x100 - s) & 0xFF)
```

Worked examples, verified by hand:

```
A1.A0.44.FF.FF  →  85+05+22+FF+FF = 0x2AA  →  &0xFF = 0xAA
                →  0x100−0xAA = 0x56  →  bit_reverse = 0x6A ✓

A1.20.46.FF.FF  →  85+04+62+FF+FF = 0x2E9  →  &0xFF = 0xE9
                →  0x100−0xE9 = 0x17  →  bit_reverse = 0xE8 ✓
```

Good news for transmitting: this is the standard Midea checksum.
`remote_transmitter.transmit_midea` computes it automatically — pass it only the first
**5** bytes.

> **Data-quality note.** My original capture notes had `A1.A0.40.FF.FF.5F` for
> "cool, 17 °C". That checksum is invalid — the correct checksum for `A1.A0.40.FF.FF`
> is `0x6E`, and `0x5F` is exactly the checksum of `A1.81.40.FF.FF` (dry, 17 °C). The
> note almost certainly mixed two lines from the same session. Every other frame in the
> corpus verifies. Caught by `decode_frame.py --selftest`.

## Captured frames

### Bench captures (remote presses)

| Frame | Meaning |
|---|---|
| `A1.A0.44.FF.FF.6A` | On · cool · fan auto · 21 °C |
| `A1.88.44.FF.FF.52` | On · cool · fan **low** · 21 °C |
| `A1.90.44.FF.FF.4A` | On · cool · fan **medium** · 21 °C |
| `A1.98.44.FF.FF.42` | On · cool · fan **high** · 21 °C |
| `A1.81.44.FF.FF.5B` | On · **dry** (fan locked) · 21 °C |
| `A1.82.44.FF.FF.58` | On · **auto** (fan locked) · 21 °C |
| `A1.A3.44.FF.FF.69` | On · **heat** · fan auto · 21 °C |
| `A1.A4.5E.FF.FF.7B` | On · **fan only** (b2 = dummy) |
| `A1.A0.40.FF.FF.6E` | On · cool · **17 °C** (reconstructed — see data-quality note) |
| `A1.81.40.FF.FF.5F` | On · dry · 17 °C (likely the real 17 °C capture) |
| `A1.A0.46.FF.FF.68` | On · cool · 23 °C |
| `A1.20.46.FF.FF.E8` | **Off** — bit 7 cleared, rest of state kept |
| `A4.A0.44.FF.1D.BF` | Follow Me activation · wire temp 29 (remote showed 28) |

### Frames mined from the live decoder's history (2026-08-13 → 08-23)

Once the decoder ran in production, its `Last frame` text sensor accumulated ten days of
history in Home Assistant — a free capture corpus. All checksums verify.

| Frame | Meaning | Context |
|---|---|---|
| `A1.98.42.FF.FF.44` … `A1.98.48.FF.FF.4A` | Cool · high · 19→25 °C | HA setpoint steps, one frame per degree — formula confirmed linear |
| `A1.98.4A.FF.FF.48` | Cool · high · 27 °C | Away-mode setpoint |
| `A1.98.4D.FF.FF.4D` | Cool · high · **30 °C** | The remote's maximum (test A6, 2026-08-23) |
| `A1.9A.45.FF.FF.41` | On · **auto mode** · 22 °C | Commanded from HA |
| `A1.81.45.FF.FF.5A` | On · dry (fan locked) · 22 °C | |
| `A1.8C.5E.FF.FF.4B` | Fan only · **low** | Fan-only carries all four speeds — |
| `A1.94.5E.FF.FF.5B` | Fan only · **medium** | fan lock applies to dry/auto only |
| `A1.9C.5E.FF.FF.53` | Fan only · **high** | |
| `A1.1A.45.FF.FF.C1` | **Off** (midea_ir flavor: mode bits 2, fan kept) | Transmitted by ESPHome, accepted by the unit |

### One observation worth keeping

The remote transmits the **complete absolute state** on every key press, not an
increment. That is why, when the unit misses a frame, the next press appears to jump two
steps on the remote side: the remote's internal state had already advanced.

## Two transmitters, one wire

The production setup has the ESP32's transmitter (`midea_ir`, standard Midea timings) and
the display board (the timings above) sharing the same line. The receiver GPIO sees both.
Ten days of history show the decoder cleanly recapturing the ESP's own transmissions
(every HA-commanded change shows up as a decoded frame ~300 ms later).

So the control board accepts **two dialects**, and my 60-line decoder reads both — while
ESPHome's built-in `midea` receiver decoder reads neither of these captures. Current
hypothesis: the display-board signal is standard Midea **with inverted polarity**, and my
decoder is immune to the difference because it reads the info-carrying duration in both
polarities. The full story, including the RS-485-transceiver accident that first hinted
at this, is in [open question C](#open-questions) and
[methodology](methodology.md#five-mistakes-i-made).

## Open questions

Tracked as GitHub issues — updated as tests land.

| # | Question | Status |
|---|---|---|
| A | Byte 2 high nibble (`4`, `5` in fan-only): sleep? timer? scale flag? | **Open** (max setpoint resolved: 17–30 °C) — [#1](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/1) |
| B | Follow Me temperature encoding | **Encoding resolved** (b4 = displayed + 1 · status byte · ~197 s cadence); transmit-side validation remains — [#2](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/2) |
| C | Display-board timings vs standard Midea; why the stock decoder fails RX | **Half-solved** (loopback + both-dialects proven; polarity hypothesis) — [#3](https://github.com/lacroixdavid1/esphome-midea-ir-tap/issues/3) |
| D | Fan bits `0` vs `4` | **Resolved**: `0` = mode-locked auto (table above) |
| D′ | Does the unit accept a dry-mode frame with nonzero fan bits? | Open, minor — will be tested alongside C |
