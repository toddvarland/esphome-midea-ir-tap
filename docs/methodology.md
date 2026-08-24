# Reverse-engineering methodology

This is the part of the repo most likely to be useful to you. If you have a Carrier, a
Pioneer, a Senville, a Comfee — you won't have my frames. But the process that produced
them applies to any unit. This page is that process, as a recipe, with the tools to run
it and the mistakes I made so you can skip them.

The short version: **find a live wire, measure what it does before believing anything,
identify the encoding from raw timings, then change one thing at a time and write
everything down.**

Tools referenced below, all in this repo:

| Tool | Purpose |
|---|---|
| [`esphome/01-transition-analyzer.yaml`](../esphome/01-transition-analyzer.yaml) | Turn the ESP32 into a mini logic analyzer (step 4) |
| [`esphome/02-raw-dump.yaml`](../esphome/02-raw-dump.yaml) | `remote_receiver` raw dumps (steps 5–6) |
| [`esphome/03-decoder-template.yaml`](../esphome/03-decoder-template.yaml) | Parameterized decoder to adapt to your timings (steps 6–7) |
| [`esphome/04-protocol-lab.yaml`](../esphome/04-protocol-lab.yaml) | Transmit arbitrary frames, hear them decoded back (step 9) |
| [`tools/analyze_captures.py`](../tools/analyze_captures.py) | Automates steps 4–8 on pasted captures |
| [`tools/decode_frame.py`](../tools/decode_frame.py) | Checksum reference, once you reach step 8 |

## Step 1 — Inventory the candidate connectors

Open the unit (breaker off — see the [safety warning](wiring.md#safety-first)),
photograph every board, and write down **all** the silkscreen labels.

| Clue on the silkscreen | Likely meaning |
|---|---|
| `5V / REC / XT / GND` | Wi-Fi dongle UART port, or an inter-board link |
| `X / Y / E` | XYE bus (RS-485) — verify it is alive before believing it |
| `A / B / GND` | Generic RS-485 |
| Soldered USB-A port | Standard Midea dongle port — **try that first** |
| Flat ribbon between two boards | Internal link — a candidate for this repo's method |

More detail on reading a specific board: [finding-the-bus.md](finding-the-bus.md).

## Step 2 — Check electrically BEFORE writing any code

**This is the step I skipped, and it cost me 24 hours** on a port that was electrically
dead the whole time ([the CN403/XYE story](what-does-not-work.md)). Multimeter in DC
mode, unit powered, nothing else connected.

| Reading between ground and the line | Diagnosis |
|---|---|
| ~2.5 V symmetric on two lines | Active RS-485 |
| ~5 V steady | TTL UART, idle high |
| ~0 V steady | Inverted TTL UART, or inactive line |
| A frozen intermediate value (1–2 V) | ⚠️ **Suspect** — probably an undriven line |
| A value that **moves** when you press the remote | 🔥 **Live line** |

The AC mode helps too: a few tens of mV AC means the line is toggling.

*Always verify the line is alive before writing a line of YAML.*

## Step 3 — Passive UART listen (quick to rule out)

Minimal config, swept over 2400 / 4800 / 9600 / 19200 baud:

```yaml
logger:
  baud_rate: 0
  level: DEBUG

uart:
  rx_pin: GPIO16
  baud_rate: 4800          # sweep this
  rx_buffer_size: 1024
  debug:
    direction: RX
    dummy_receiver: true
    after:
      timeout: 100ms
    sequence:
      - lambda: UARTDebug::log_hex(direction, bytes, ',');
```

How to read the result:

| What you see | Conclusion |
|---|---|
| **Constant-length** frames, varied bytes | ✅ It's UART at the right speed |
| Variable lengths, mostly `FF`/`E0`/`C0`/`F8`/`7F` | ❌ Misalignment — wrong speed, **or not UART at all** |
| Isolated bytes seconds apart | Floating-line noise — bad contact or dead line |
| Nothing | Dead line, or the device only speaks when polled |

> ⚠️ **Major trap:** bytes made of identical runs of bits (`FF` = 1111 1111, `E0` =
> 1110 0000, `C0`, `F8`, `7F`) are the signature of a **non-UART signal being sliced
> arbitrarily**. If that's all you see, stop hunting for a baud rate and go to step 4.
> I lost hours to this exact mistake.

## Step 4 — The transition analyzer (the key tool)

When no baud rate produces clean frames, **measure the raw signal**. This tool turns the
ESP32 into a small logic analyzer: it records the duration of every level transition.

The full ready-to-flash config is
[`esphome/01-transition-analyzer.yaml`](../esphome/01-transition-analyzer.yaml). The
core of it:

```yaml
globals:
  - id: durations
    type: uint32_t[400]
  - id: levels
    type: uint8_t[400]
  - id: count
    type: int
    initial_value: '0'

button:
  - platform: template
    name: "Capture signal"
    on_press:
      - lambda: |-
          ESP_LOGI("cap", "=== ARMED - PRESS A REMOTE BUTTON ===");
          pinMode(16, INPUT);
          id(count) = 0;
          // Wait for the first transition (20 s timeout)
          uint8_t state = digitalRead(16);
          uint32_t t0 = millis();
          while (digitalRead(16) == state) {
            if (millis() - t0 > 20000) {
              ESP_LOGI("cap", "No signal detected");
              return;
            }
          }
          // Record transitions for 300 ms
          uint32_t t_prev = micros();
          state = digitalRead(16);
          uint32_t t_end = millis() + 300;
          while (id(count) < 400 && millis() < t_end) {
            uint8_t now = digitalRead(16);
            if (now != state) {
              uint32_t t = micros();
              id(durations)[id(count)] = t - t_prev;
              id(levels)[id(count)]    = state;
              id(count)++;
              t_prev = t;
              state = now;
            }
          }
          ESP_LOGI("cap", "Captured %d transitions", id(count));

  - platform: template
    name: "Show capture"
    on_press:
      - lambda: |-
          ESP_LOGI("cap", "--- DURATIONS IN MICROSECONDS ---");
          char line[200];
          for (int i = 0; i < id(count); i += 10) {
            int p = 0;
            p += sprintf(line + p, "[%03d] ", i);
            for (int j = i; j < i + 10 && j < id(count); j++) {
              p += sprintf(line + p, "%c%-6u ", id(levels)[j] ? 'H' : 'L', id(durations)[j]);
            }
            ESP_LOGI("cap", "%s", line);
            delay(30);
          }
          ESP_LOGI("cap", "--- END (%d transitions) ---", id(count));
```

**Why two buttons:** the capture loop blocks the CPU, so logs cannot be flushed during
it. Capture first, display after.

**How to read the output** — look for durations that **repeat**:

```
H1831 L331  H1819 L281  H1878 L259  H1898 L264  H1867 L255  ...
```

Here: two recurring durations (~1870 µs and ~270 µs) = a two-symbol encoding. Also look
for one abnormally long pair at the start: that's a header.

| Observed pattern | Likely encoding |
|---|---|
| Every duration a multiple of one base value | UART — the base is the bit time, `baud = 1e6 / base` |
| Two distinct durations alternating | Pulse-width coding (like IR) |
| Arbitrary durations, no structure | Noise, or bad contact |
| One long pair first, then a regular pattern | Header + data — **the favorable case** |

⚠️ Tiny values (`L1`, `H2`, `L5`) are glitches — ignore them. If they dominate, the
wire is acting as an antenna: shorten it, twist it with ground, or check the contact.

⚠️ **Validity check for the whole rig:** touching the probe wire with a finger must
produce a burst of noise. If it doesn't, the contact is dead — nothing else you observe
means anything. This test distinguishes "the line is silent" from "my probe is not
connected", and skipping it cost me more time than any other single mistake.

You can paste the raw output straight into
[`tools/analyze_captures.py`](../tools/analyze_captures.py) — it clusters the durations
and proposes the encoding, threshold and header for you.

## Step 5 — Identify the encoding

**If it's UART** → `baud = 1 000 000 / base_duration_µs`, go back to step 3 with the
right speed.

**If it's pulse-width** → switch to `remote_receiver`
([`esphome/02-raw-dump.yaml`](../esphome/02-raw-dump.yaml)):

```yaml
remote_receiver:
  pin:
    number: GPIO16
    mode:
      input: true
    # inverted: true      # try this if nothing comes out
  dump: all               # first pass: try every known decoder
  tolerance: 45%
  filter: 150us
  idle: 20ms
  buffer_size: 16kb
```

If a built-in decoder locks on (`Received Midea:`, `Received Coolix:` …) → **you're
done**, use the matching ESPHome component.

Otherwise → switch to `dump: raw` and write your own decoder (step 6).

⚠️ **False positives:** `beo4`, `pronto`, `drayton`, `rc_switch` latch onto almost
anything and flood the logs. Silence them:

```yaml
logger:
  logs:
    remote.beo4: NONE
    remote.pronto: NONE
    remote.drayton: NONE
    remote.rc_switch: NONE
```

## Step 6 — Write the decoder

With `dump: raw`, the `x` array in `on_raw` contains signed durations: **positive =
mark**, **negative = space**. Start with just this debug line:

```yaml
  on_raw:
    then:
      - lambda: |-
          const auto &d = x;
          int n = d.size();
          ESP_LOGI("dbg", "n=%d | d0=%d d1=%d d2=%d d3=%d d4=%d d5=%d d6=%d d7=%d",
                   n, d[0], d[1], d[2], d[3], d[4], d[5], d[6], d[7]);
```

It immediately gives you the polarity and the real durations. In my case:

```
n=200 | d0=-4470 d1=4352 d2=-603 d3=1550 d4=-609 d5=468 d6=-611 d7=1542
```

Reading: `d0` negative = **space first** (idle-high line). `d3=1550` and `d5=468`
alternate against constant ~605 µs spaces → **the information is in the mark**.

Decoder skeleton (adapt the thresholds to your measured durations, or use
[`esphome/03-decoder-template.yaml`](../esphome/03-decoder-template.yaml) where they are
substitutions):

```cpp
// 1. Find the header (thresholds from your measurements)
int start = -1;
for (int i = 0; i + 1 < n; i++) {
  if (d[i] < -3800 && d[i] > -5400 && d[i+1] > 3800 && d[i+1] < 5400) {
    start = i + 2; break;
  }
}
if (start < 0) return;

// 2. Extract the bits
uint8_t o[8] = {0};
int nb = 0;
for (int i = start; i + 1 < n && nb < 48; i += 2) {
  if (d[i] >= 0) break;              // expecting a space
  int32_t mark = d[i+1];             // the mark carries the info
  if (mark < 100) break;
  uint8_t bit = (mark > 1000) ? 1 : 0;   // threshold = midpoint of 470 and 1550
  o[nb / 8] |= (bit << (7 - (nb % 8)));  // MSB first
  nb++;
}
```

### Finding the bit order (MSB vs LSB)

Empirical method: also try `(bit << (nb % 8))` (LSB first). If the resulting bytes are
the **bit-reversed** versions of plausible values, the signal is MSB first.

In my case, LSB first gave `85.81.42…` — and `bit_reverse(0x85) = 0xA1`, a known Midea
preamble. Switching to MSB first gave `A1.81.42…`, directly readable.

**Hint:** look for a known preamble (`0xA1`, `0xAA`, `0x55`, `0x23`…) in either of the
two readings. `analyze_captures.py` prints both readings and flags known preambles.

## Step 7 — Correlate the fields

This is where bytes become meaning. **The rigor of the method is everything.**

### Golden rules

1. **One variable at a time.** Change the setpoint without touching the mode.
2. **A → B → A pattern.** Do the action, its inverse, then the action again. If both "A"
   captures are identical, your reading is reliable. If not, you still have
   misalignment — or the protocol has a sequence counter.
3. **Sweep a full range.** Not 20→21, but 17→18→19→20→21→22. A byte that increments
   regularly across 6 values is proof; across 2 values it could be coincidence.
4. **Write down the action AND the time.** On paper. Correlate afterwards, calmly.
5. **Wait 5–8 seconds between presses**, otherwise frames overlap and you lose some.

### Typical correlation table

| Action | Frame | Byte that changed |
|---|---|---|
| 17 °C | `A1.A0.40.FF.FF.6E` | — |
| 18 °C | `A1.A0.41.FF.FF.6F` | b2: 40 → 41 |
| 19 °C | `A1.A0.42.FF.FF.6C` | 41 → 42 |
| 20 °C | `A1.A0.43.FF.FF.6D` | 42 → 43 |

→ regular progression = field identified: `temp = 17 + (b2 & 0x0F)`.

### The trick that pays for itself

Publish the frame into a Home Assistant `text_sensor` instead of reading logs:

```yaml
text_sensor:
  - platform: template
    name: "Last frame"
    id: frame_hex
```

**Home Assistant archives the sensor's history.** You can do a 20-minute session of
methodical presses while noting actions on paper, then read the history back calmly and
correlate. Much more comfortable than watching live logs.

It keeps paying later: on my unit, ten days of accumulated history off this one sensor
produced a free 15-frame corpus — and resolved half of
[open question C](protocol.md#open-questions) without touching the hardware.

## Step 8 — Find the checksum

Take 4–5 complete frames and test the classic hypotheses:

| Hypothesis | Test |
|---|---|
| Plain sum | `Σ bytes[0..n-1] & 0xFF == last`? |
| Two's complement | `(0x100 − Σ) & 0xFF == last`? |
| XOR | `b[0] ^ b[1] ^ … == last`? |
| CRC-8 | Try the common polynomials (0x07, 0x31, 0x8D) |
| **On bit-reversed bytes** | Re-run all of the above after `bit_reverse` of every byte |

⚠️ **Don't skip the bit-reversed variants** — that was the answer here, and it is common
whenever a protocol was designed LSB-first but you read it MSB-first.

Quick test script:

```python
def rev(b):
    return int(f"{b:08b}"[::-1], 2)

frames = [
    (0xA1, 0xA0, 0x44, 0xFF, 0xFF, 0x6A),
    (0xA1, 0x20, 0x46, 0xFF, 0xFF, 0xE8),
]
for f in frames:
    body, cs = f[:5], f[5]
    s_direct = sum(body) & 0xFF
    s_rev    = sum(rev(b) for b in body) & 0xFF
    print(f"{f}")
    print(f"  direct sum          : {s_direct:02X}  compl: {(0x100-s_direct)&0xFF:02X}")
    print(f"  bit-reversed sum    : {s_rev:02X}  compl: {(0x100-s_rev)&0xFF:02X}"
          f"  -> rev(compl) = {rev((0x100-s_rev)&0xFF):02X}   expected = {cs:02X}")
```

[`tools/analyze_captures.py`](../tools/analyze_captures.py) runs this whole battery
automatically across every frame you feed it.

## Step 9 — Validate by transmitting

Wire a GPIO output onto the same line (through a low resistor, ~220 Ω, open-drain) and
transmit a known frame. [`esphome/04-protocol-lab.yaml`](../esphome/04-protocol-lab.yaml)
does exactly this: an HA action to transmit any 5-byte frame, with the decoder still
running so you hear your own transmission decoded back.

| Unit reaction | Interpretation |
|---|---|
| It executes the command | ✅ Protocol and checksum correct |
| It beeps and shows an error (`##`) | Frame **received but rejected** — the channel works, the checksum or a field is wrong. **Good sign.** |
| No reaction | Wrong timings, polarity or carrier |

⚠️ For an already-demodulated signal: `carrier_duty_percent: 100%` (no 38 kHz carrier)
and `open_drain: true` so you can never fight the original transmitter head-on. Details
in [wiring.md](wiring.md).

## Five mistakes I made

They teach as much as the successes.

1. **Not measuring with a multimeter before coding.** 24 hours lost on an electrically
   dead port. *Always verify the line is alive before writing a line of YAML.*
2. **Believing an unstable rig "worked".** An RS-485 transceiver I had inline was
   deforming the pulses (550 µs → 210 µs) in a way that *accidentally* pushed the signal
   into the built-in Midea decoder's acceptance window — it decoded correctly, but
   erratically. Removing the module "broke" what seemed to work — when in reality I was
   seeing the real signal for the first time. *A result you cannot explain is not a
   result you own.* (Postscript: that accident was also the key clue — the transceiver was
   inverting the signal, and the inverted-polarity explanation was later
   [measured and confirmed](protocol.md#two-transmitters-one-wire).)
3. **Blaming a signal change when a wire had moved.** Several cycles lost. *Before
   suspecting the software, validate mechanically: touching the probe wire must produce
   noise in the logs.*
4. **Hunting for the right UART speed for hours** while the `FF`/`E0`/`C0` bytes were
   saying "not UART" from the start. *Learn the misalignment signatures and move to the
   transition analyzer sooner.*
5. **Concluding too early that there was nothing left to test.** The direct probe, the
   raw capture and the multimeter pass were all still on the table. *"I have no
   hypothesis left" is not "there is nothing left to test."*
