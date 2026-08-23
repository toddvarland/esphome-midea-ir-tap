# esphome-midea-ir-tap — repository design

**Date:** 2026-08-23 · **Status:** design approved in chat, pre-implementation · **Author:** David Lacroix, drafted with Claude

## 1. Goal

Public, English-language repository documenting local (cloud-free) Home Assistant control of a
Lennox MWMB012S4 / MPB012S4S wall-mounted heat pump (Midea OEM), via an ESP32 running ESPHome
tapped into the demodulated-IR link (CN301) between the display board and the control board.

Three pillars, by long-term value:

1. A reproducible reverse-engineering methodology — generic, applies to any brand.
2. The fully decoded protocol for this unit: bit-level, checksum, real captured frames.
3. The documented dead end (CN403 / XYE) with all the evidence, so nobody repeats the lost 24 h.

Audience: the ESPHome / Home Assistant community, English-first. All repo content in English;
`README.fr.md` is a courtesy translation and may lag.

## 2. Repository identity (fixed, applied as-is)

- Name `esphome-midea-ir-tap`; GitHub description already set (matches brief §3).
- 13 topics to apply via `gh repo edit`: esphome, home-assistant, midea, heat-pump, hvac,
  mini-split, lennox, reverse-engineering, infrared, esp32, iot, local-control, smart-home.
- License MIT, `Copyright (c) 2026 David Lacroix` — already committed.
- Compatibility banner at the very top of the README with the exact "Tested on / Likely
  compatible / untested" wording. "Likely" and "untested" are deliberate honesty markers and
  must never be strengthened into "compatible" or "supported".

## 3. Decisions log (2026-08-23)

| Decision | Choice |
|---|---|
| Published YAML | Cleaned template: secrets via `secrets.yaml`, generic entity ids, English names/comments. Decoder logic, timings, GPIO assignments byte-identical to the tested running config. |
| Copyright | "David Lacroix", as already committed |
| Git flow | Single-branch repo: commits directly on `main`, pushed in coherent milestones, each push announced |
| Extras | `README.fr.md`; ESP-IDF variant of the transition analyzer (marked UNTESTED); SVG wiring diagram |
| Issue tracking | Structured "Report your unit" issue form; one GitHub issue per open protocol question |

## 4. Structure

```
esphome-midea-ir-tap/
├── README.md                           # banner, safety, TL;DR, quick start, hardware compat, map
├── README.fr.md                        # translation, marked as possibly lagging
├── LICENSE                             # in place
├── .gitignore                          # secrets.yaml, .esphome/, build artifacts, .DS_Store
├── .github/ISSUE_TEMPLATE/
│   ├── report-your-unit.yml            # structured form (see §8)
│   └── config.yml
├── docs/
│   ├── protocol.md                     # brief §9 + resolved zone D + open-question callouts
│   ├── methodology.md                  # brief §16: the 9 steps + the 5 methodological errors
│   ├── wiring.md                       # brief §8 + §8bis hardware-compatibility matrix
│   ├── finding-the-bus.md              # brief §16 steps 1–2 + connector table §5 + 10-minute test
│   ├── what-does-not-work.md           # brief §6 in full: CN403/XYE evidence
│   ├── troubleshooting.md              # brief §12 + the finger test
│   ├── images/                         # photos (pending) + wiring.svg
│   └── superpowers/specs/              # this design doc
├── esphome/
│   ├── heat-pump.yaml                  # templated production config
│   ├── 01-transition-analyzer.yaml     # discovery tool, Arduino APIs — tested
│   ├── 01-transition-analyzer-idf.yaml # same logic ported to ESP-IDF — UNTESTED
│   ├── 02-raw-dump.yaml                # remote_receiver raw dump + decoder silencing
│   ├── 03-decoder-template.yaml        # parameterized decoder (prints MSB and LSB readings)
│   └── secrets.yaml.example
└── tools/
    ├── decode_frame.py                 # decode / encode / checksum reference implementation
    └── analyze_captures.py             # duration clustering + encoding/checksum hypothesis testing
```

## 5. Source-of-truth rules

David's running YAML (received in chat, 2026-08-23) governs all code: decoder lambda,
receiver/transmitter settings, entity set. The brief governs protocol facts and narrative; every
frame quoted in the docs comes from its verified tables.

Divergences found while cross-checking the YAML against the brief, and their resolutions:

1. **Mode 2 (auto) maps to `CLIMATE_MODE_HEAT_COOL`** in the lambda, while the protocol calls
   field value 2 "auto". protocol.md documents the wire value as auto; a code comment explains
   the HA-side mapping choice.
2. **Setpoint buttons clamp to 17–30 °C**; the protocol formula would allow up to 32
   (open question A / test A6). The template keeps 30 until A6 resolves, then is updated.
3. **Follow Me byte 4 is published as °C directly** (`temp_remote`) — still an unvalidated
   hypothesis (open question B). Kept, with a comment marking it as hypothesis.
4. **No "Quiet" transmit button exists** although the decoder recognizes `A2 12` (Silence/FP).
   The template adds it for symmetry with the other A2 buttons. David may veto.
5. **Setpoint is not synced from frames in fan-only mode** (byte 2 carries a dummy value there,
   e.g. `0x5E`) — consistent with the brief; documented in protocol.md.

## 6. Template transformation (esphome/heat-pump.yaml)

- `substitutions:` block for device name, friendly name, and the room-temperature source
  entity (default: a plain `sensor.*`; a commented variant shows the climate-attribute form).
- No real secrets anywhere: `wifi`, `api.encryption.key`, `ota.password` all via `!secret`;
  `secrets.yaml.example` lists all four keys with generation hints.
- Entity names in English: Last command, Last frame, Remote temperature (Follow Me),
  Room temperature, WiFi signal, Status, Setpoint +/−, Swing, Turbo, Display LED,
  Louver direction, Quiet, Restart.
- Comments translated to English and cross-referenced to docs/protocol.md sections.
- Everything else identical to the tested config: GPIO16 RX / GPIO17 TX, inverted open-drain
  TX at `carrier_duty_percent: 100%`, receiver `tolerance: 45% / filter: 150us / idle: 20ms /
  buffer_size: 16kb / dump: []`, `logger.baud_rate: 0`, `wifi.power_save_mode: NONE`,
  the full decoder lambda including the explicit fan `0x0` case ("mode-locked auto" marker).

## 7. Discovery toolkit specs

- **01-transition-analyzer.yaml** — the brief §16 step-4 tool exactly (two buttons: capture,
  display), plus minimal wifi/api/logger scaffold and a pin substitution. Tested logic — do not
  rewrite it.
- **01-transition-analyzer-idf.yaml** — same logic with `pinMode`/`digitalRead` replaced by
  `gpio_set_direction`/`gpio_get_level`, and timing via ESPHome's portable `millis()`/`micros()`
  /`delay()` HAL. Header banner: UNTESTED on hardware; to be validated at least with
  `esphome compile` on `esp32-c6-devkitc-1` (esp-idf framework).
- **02-raw-dump.yaml** — `remote_receiver` with `dump: raw` (a commented `dump: all` first-pass
  variant), logger silencing for the beo4/pronto/drayton/rc_switch false positives, and the
  first-8-durations debug line from §16 step 6.
- **03-decoder-template.yaml** — decoder parameterized through substitutions (rx pin, header
  space/mark windows, bit threshold, frame bit count); prints BOTH MSB-first and LSB-first hex
  readings of every frame so the user can spot a known preamble in either.
- **tools/decode_frame.py** — stdlib-only CLI + importable module: `decode`, `encode`,
  `checksum` (complete a 5-byte body), `--selftest` running the brief's verified frame corpus.
  Reference implementation of the bit-reversed-sum checksum.
- **tools/analyze_captures.py** — stdlib-only CLI implementing methodology steps 4–8 on pasted
  captures: parses both the analyzer's `H…/L…` dump and ESPHome `Received Raw:` lines, clusters
  durations, flags the header pair, proposes a bit threshold, decodes both bit orders, checks
  known preambles, and tests the classic checksum hypotheses (sum, two's complement, XOR,
  common CRC-8 polynomials — each also on bit-reversed bytes) across all supplied frames.

## 8. Documentation specs

Per-file must-haves (source: the brief; frames and numbers copied exactly):

- **protocol.md** — frame structure, byte 1 bit fields with the 0-vs-4 fan distinction table,
  setpoint formula, checksum algorithm with the two hand-verified examples, A2 command table,
  A4 Follow Me, the full captured-frames table, the absolute-state observation, signal
  signature (mark-carries-data warning), open-question callouts.
- **methodology.md** — the 9 steps with their code and "how to read the result" tables, the
  golden rules of correlation, the HA text_sensor history trick, and the 5 methodological
  errors as first-class content.
- **wiring.md** — BOM with search terms, connector-pitch check, CN301 pin identification
  (silkscreen + multimeter fallback), ESP32 pin map with RX0/TX0 warning, before/after diagrams
  (ASCII + SVG), resistor values and the empirical 1 kΩ failure, resistor placement options,
  install procedure with breaker warning, post-install checklist including the finger test,
  §8.9 mistakes table, the "sacrificial component" principle, §8bis board-compatibility matrix
  with "untested" wording.
- **finding-the-bus.md** — connector inventory heuristics, electrical checks before coding,
  the 10-minute multimeter test distinguishing live RS-485 / TTL UART / dead port.
- **what-does-not-work.md** — Lennox manual quotes (507545-06 Fig. 26, M0STAT64Q 507644),
  the full negative-test table, multimeter readings, the firmware-doesn't-implement-slave
  conclusion, both external corroborations (HA XYE thread pattern, Sinopé compatibility list).
- **troubleshooting.md** — §12 symptom/cause/fix table, expanded with the finger test and the
  "## on display = good sign" explanation.

Authorial voice: first person (David). Honesty rules from brief §13 apply everywhere: "worked
on my unit", measured vs supposed clearly separated, safety warning (115 V, breaker off,
warranty, at your own risk) at the top of README and wiring.md. Style: short sentences, no
filler, no hype. Credits: HA "Midea A/C via local XYE" thread, HomeOps/ESPHome-Midea-XYE,
codeberg.org/xye/xye, ESPHome midea_ir (dudanov). References: Lennox 507545-06, 507644-02/-03.

## 9. Open questions tracked in the repo

| ID | Question | Status | Tracking |
|---|---|---|---|
| A | Byte 2 high nibble meaning; real max setpoint (test A6) | open | protocol.md callout + issue |
| B | Follow Me byte 4 formula (hypothesis: °C direct) | open | protocol.md callout + issue |
| C | Display-board timings vs standard Midea; why stock `midea` RX decoder fails | open | protocol.md callout + issue |
| D | Fan bits 0 vs 4 | **resolved**: 0 = mode-locked auto | protocol.md |
| D′ | Does the unit accept a dry-mode frame with nonzero fan bits? | open, minor | noted in protocol.md; tested alongside zone C session |

Docs mark open items with a consistent "**Open question** — see issue #N" callout. Agreed test
order: A6 → B → A1–A5 → C, with B4 (1 h drift) running passively during A1–A5, zone C attempted
with the single ESP32 first (RMT RX and TX are independent channels on classic ESP32), and D′
via a custom transmit button. Results update protocol.md and close the issues.

## 10. Build order / push milestones

1. This spec — committed and pushed immediately.
2. **Milestone 1**: scaffolding (`.gitignore`, `.github/`), `tools/`, and the YAML-independent
   docs: methodology, finding-the-bus, what-does-not-work, troubleshooting, protocol.
3. **Milestone 2**: `esphome/*` + wiring.md + wiring.svg; every doc snippet cross-checked
   against David's running YAML.
4. **Milestone 3**: README.md last (it links everywhere), README.fr.md, GitHub topics, labels
   (`open-question`, `unit-report`), the three open-question issues.
5. Ongoing: §17 test results folded in as they land; photos added to docs/images/ when David
   supplies them (CN301 silkscreen, final install, HA card, boards overview, CN403+ENC2).

Each push is announced in chat with its exact contents.

## 11. Out of scope (deliberate)

- No custom ESPHome external component / C++ packaging — the lambda approach is what was
  tested. Possible future work, not v1.
- No CI workflow; the IDF analyzer variant is validated by a local `esphome compile` instead.
- No Follow Me temperature-injection feature until zone B is validated — it then becomes the
  flagship enhancement.
- No compatibility claims for any board or unit not physically tested.

## 12. Secrets and privacy

- The running config's real API encryption key and OTA password must never appear in the repo;
  the template ships `!secret` references only. Repo-level guard: `.gitignore` covers
  `secrets.yaml`.
- Personal HA entity ids and device names are replaced by generic placeholders.
- Out-of-repo recommendation: rotate the API key and OTA password at some point, since they
  transited a chat session.
