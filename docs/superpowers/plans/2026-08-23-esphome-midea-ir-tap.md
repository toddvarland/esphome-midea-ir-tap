# esphome-midea-ir-tap Repository Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **Adaptation note:** this plan builds a documentation-and-config repository, not an application.
> The deliverable of most tasks is authored content whose factual source is the project brief and
> the spec (both in session context). For prose tasks, this plan pins structure, must-have facts,
> and verification; it does not duplicate the full prose. Executor: this session, inline.

**Goal:** Build and publish the complete `esphome-midea-ir-tap` public repository per the approved spec.

**Architecture:** Three push milestones — (1) scaffolding + Python tools + YAML-independent docs, (2) ESPHome configs validated with the exact ESPHome version the author runs + wiring doc/diagram, (3) READMEs + GitHub metadata (topics, labels, open-question issues) + final sweep.

**Tech Stack:** Markdown, ESPHome YAML (validated via `uv` venv, Python 3.12, `esphome==2026.6.2`, `esphome config`), Python 3 stdlib tools, `gh` CLI, hand-authored SVG.

**Spec:** `docs/superpowers/specs/2026-08-23-esphome-midea-ir-tap-design.md`

## Global Constraints

- All repo content in English; `README.fr.md` is the only French file.
- Frames, timings, and measurements copied **exactly** from the brief's verified tables; new facts mined from HA history (2026-08-13→23) labeled as such.
- Honesty wording: "likely compatible" and "untested" must appear verbatim where the spec says; never "supported"/"compatible" for untested hardware.
- No real secrets, no personal entity ids, no private hostnames anywhere (final sweep greps for them).
- Voice: first person (David). Short sentences. No filler, no hype, no emojis in prose (⚠️ allowed in the banner/warnings as specified).
- Git: commits directly on `main`; push at end of each milestone; announce each push.
- Safety warning (115 V, breaker off, warranty void, at your own risk) at top of README and wiring.md.
- Commit messages end with `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`.

---

## Milestone 1 — scaffolding, tools, core docs

### Task 1: Scaffolding

**Files:** Create `.gitignore`, `.github/ISSUE_TEMPLATE/report-your-unit.yml`, `.github/ISSUE_TEMPLATE/config.yml`

- [x] **Step 1:** `.gitignore` with exactly:
  ```
  # ESPHome
  esphome/secrets.yaml
  .esphome/
  # Build artifacts
  *.bin
  # OS noise
  .DS_Store
  ```
- [x] **Step 2:** Issue form `report-your-unit.yml`: name "Report your unit", description "Tried this on your own unit? Report success or failure — both are useful.", labels `[unit-report]`, body fields:
  1. input `brand_model` "Brand and model (indoor + outdoor)" (required)
  2. dropdown `unit_type` [Wall-mounted, Ducted / air handler, Cassette, Console/floor, Other] (required)
  3. dropdown `result` [CN301-style IR tap works, XYE/CN403 bus works, USB dongle port works, Nothing worked yet, Still investigating] (required)
  4. textarea `boards` "Board silkscreens and dates (photos welcome)"
  5. textarea `connectors` "Connectors found (labels, pin counts, silkscreen)"
  6. textarea `measurements` "Multimeter readings (idle voltages per line)"
  7. textarea `frames` "Captured frames / raw timings, if any"
  8. textarea `notes` "Anything else"
- [x] **Step 3:** `config.yml`: `blank_issues_enabled: true` only.
- [x] **Step 4:** Commit `chore: add gitignore and unit-report issue form`.

### Task 2: tools/decode_frame.py

**Files:** Create `tools/decode_frame.py` (stdlib only, python3, executable, ~200 lines)

**Interfaces (Produces):** `bit_reverse(b:int)->int`, `checksum(body:list[int])->int` (returns 6th byte), `verify(frame:list[int])->bool`, `decode(frame:list[int])->dict`, `encode(power:bool,mode:str,fan:str,temp:int)->list[int]`, `parse_frame(s:str)->list[int]` (accepts `A1.A0.44.FF.FF.6A`, spaces, colons, commas, `0x` prefixes).

- [x] **Step 1:** Implement checksum exactly: `s = sum(bit_reverse(b) for b in body) & 0xFF; return bit_reverse((0x100 - s) & 0xFF)`. Decode per protocol: prefix A1 (power bit7, fan bits3-5 with 0="locked auto"/4="user auto", mode bits0-2 [cool,dry,auto,heat,fan_only], temp `17+(b2&0x0F)` — reported as "n/a (dummy)" when mode is fan_only; byte2 high nibble reported raw with "meaning unknown" note), prefix A2 (toggle table 01 louver/02 swing/08 LED/09 turbo/12 quiet-FP), prefix A4 (Follow Me, byte4 as candidate °C, marked hypothesis).
- [x] **Step 2:** CLI: positional frame → decode+verify; `--encode --power on|off --mode cool|dry|auto|heat|fan_only --fan auto|low|medium|high --temp N` → 6-byte frame (fan written as 0 for dry/auto modes, temp nibble-high=4, byte2=0x5E for fan_only); `--checksum A1.A0.44.FF.FF` → completed frame; `--selftest`.
- [x] **Step 3:** `--selftest` embeds and verifies checksum on ALL of: the 11 brief A1 frames (`A1.A0.44.FF.FF.6A`, `A1.88.44.FF.FF.52`, `A1.90.44.FF.FF.4A`, `A1.98.44.FF.FF.42`, `A1.81.44.FF.FF.5B`, `A1.82.44.FF.FF.58`, `A1.A3.44.FF.FF.69`, `A1.A4.5E.FF.FF.7B`, `A1.A0.40.FF.FF.5F`, `A1.A0.46.FF.FF.68`, `A1.20.46.FF.FF.E8`), the 5 A2 frames (`A2.01.FF.FF.FF.7C`, `A2.02.FF.FF.FF.7E`, `A2.08.FF.FF.FF.75`, `A2.09.FF.FF.FF.74`, `A2.12.FF.FF.FF.6E`), `A4.A0.44.FF.1D.BF`, and the history-mined frames (`A1.1A.45.FF.FF.C1`, `A1.1A.44.FF.FF.C0`, `A1.1A.42.FF.FF.C7`, `A1.98.42.FF.FF.44`, `A1.98.43.FF.FF.45`, `A1.98.45.FF.FF.43`, `A1.98.46.FF.FF.40`, `A1.98.47.FF.FF.41`, `A1.98.48.FF.FF.4A`, `A1.98.4A.FF.FF.48`, `A1.9A.45.FF.FF.41`, `A1.81.45.FF.FF.5A`, `A1.8C.5E.FF.FF.4B`, `A1.94.5E.FF.FF.5B`, `A1.9C.5E.FF.FF.53`). Semantic assertions: `A1.A0.44` → on/cool/fan auto/21; `A1.20.46` → off; `A1.A4.5E` → fan_only; `A1.81.44` → dry + fan locked-auto; encode round-trips: `encode(True,'cool','auto',21) == parse('A1.A0.44.FF.FF.6A')`, `encode(True,'heat','auto',21) == parse('A1.A3.44.FF.FF.69')`, `encode(True,'fan_only','auto',None)` → byte2 0x5E.
- [x] **Step 4:** Run `python3 tools/decode_frame.py --selftest` → all pass; run one manual decode → sane output.
- [x] **Step 5:** Commit `feat: add frame decoder/encoder reference tool`.

### Task 3: tools/analyze_captures.py

**Files:** Create `tools/analyze_captures.py` (stdlib only, ~300 lines)

**Interfaces (Produces):** `parse_capture(text:str)->list[int]` (signed µs; accepts `H1831 L331` tokens → sign from H/L with H=+ , ESPHome `Received Raw: 4470, -603, …` lines, `d0=-4470 d1=4352` debug lines, bare signed ints; joins multi-line), `cluster(durations)->list[Cluster]` (1D agglomerative, 25% relative tolerance), `analyze(frames:list[list[int]])->report`.

- [x] **Step 1:** Implement parse + clustering + reporting: cluster table (count/mean/spread, sign-split), header detection (leading pair whose |durations| ≥ 2× any other cluster), UART hypothesis (all clusters ≈ integer multiples of smallest base → print `baud ≈ 1e6/base`), PWM hypothesis (two info clusters on one polarity, constant cluster on the other → threshold = geometric mean of the two info means).
- [x] **Step 2:** Bit extraction after detected header, both orders (MSB-first and LSB-first), print both hex readings, flag known preambles (A1/A2/A4/AA/55/23/B2/C3) in either reading.
- [x] **Step 3:** With ≥2 complete frames: checksum battery on last byte — plain sum, two's-complement sum, XOR, CRC-8 (poly 0x07, 0x31, 0x8D), each variant also on bit-reversed bytes; print which hypotheses hold for every frame.
- [x] **Step 4:** `--selftest`: synthesize captures for `A1.A0.44.FF.FF.6A` and `A1.20.46.FF.FF.E8` using the measured display-board signal model (header −4470/+4400; bit0 −600/+470; bit1 −600/+1550 — space first, info in positive mark) with ±8% deterministic jitter (seeded); assert: header found, PWM detected with threshold between 700 and 1300 µs, MSB reading equals the source frames, checksum battery uniquely reports "two's-complement sum over bit-reversed bytes".
- [x] **Step 5:** Run `python3 tools/analyze_captures.py --selftest` → pass. Commit `feat: add capture analysis tool for protocol discovery`.

### Task 4: docs/protocol.md

**Files:** Create `docs/protocol.md`

- [x] **Step 1:** Sections, in order: Frame format (6 bytes, prefix routes, repeated 2–3× per press ~5.2 ms apart); Signal characteristics (idle-high, timings table from brief §7, boxed warning: information is in the MARK length — inverse of NEC/Midea-OTA convention); Byte 1 (bit table + formulas + the fan 0-vs-4 distinction table from §9 with the mode lock explanation — resolved zone D); Byte 2 (formula `17 + (b2 & 0x0F)`, verified 17–27 °C, fan-only dummy `0x5E`, high nibble = 4 in every running/off frame and 5 in fan-only — **Open question A** callout incl. max-setpoint unknown); Checksum (algorithm, the two hand-verified examples from §9, note that `remote_transmitter.transmit_midea` computes it — pass only 5 bytes); Special commands A2 (toggle table); Follow Me A4 (example frame, byte-4-as-°C **hypothesis**, **Open question B** callout); Captured frames (brief table of 11 + "additional frames captured via the live decoder's HA history, 2026-08-13→23" table: the mined frames with their meaning and context, incl. midea_ir off frames `A1.1A.xx` — mode bits 2 + fan preserved, accepted by the unit → at power-off only bit 7 matters much); Two transmitters, one wire (loopback finding: the ESP's own `midea_ir` standard-timing transmissions are captured and decoded by the same lambda; display-board signal appears to be standard Midea with inverted polarity — **Open question C** callout with the MAX485 anecdote pointer); Absolute state observation (remote resends full state; missed frame → next value jumps); Open questions summary table (A/B/C/D′ + resolved D) with links to the issue tracker (`../../issues` until Task 12 backfills numbers).
- [x] **Step 2:** Cross-check every frame byte against `tools/decode_frame.py --selftest` corpus (they must be the same set). Commit `docs: add full protocol specification`.

### Task 5: docs/methodology.md

**Files:** Create `docs/methodology.md`

- [x] **Step 1:** Content = brief §16 in English, structured: intro (why the method is the point); Step 1 connector inventory (clue table); Step 2 electrical checks BEFORE code (voltage table, AC-mode tip, "the step I skipped that cost 24 h"); Step 3 passive UART sweep (config block, how-to-read table, the `FF/E0/C0/F8/7F` misalignment signature warning); Step 4 the transition analyzer (full YAML lambda code from the brief — Arduino APIs, two buttons, why capture and display are separate; pointer to `esphome/01-transition-analyzer.yaml`; how-to-read: repeating durations, encoding table, glitch warning, finger test); Step 5 identify encoding (UART → back to step 3 with computed baud; PWM → `remote_receiver` with `dump: all` first, then raw; false-positive decoders to silence); Step 6 write the decoder (`on_raw` debug line, polarity reading, decoder skeleton code, MSB/LSB determination trick incl. the `bit_reverse(0x85)=0xA1` example); Step 7 correlate fields (the 4 golden rules + wait-5-8 s, correlation table example 17→20 °C, the HA text_sensor history trick — add one line: "this trick later mined 10 days of history and resolved half of open question C"); Step 8 find the checksum (hypothesis table incl. bit-reversed variants, the Python snippet, pointer to `tools/analyze_captures.py` which automates steps 4–8); Step 9 validate by transmitting (reaction table, `##` = good sign, `carrier_duty_percent: 100%` + open-drain warnings); closing section "Five mistakes I made" (the 5 errors, each with its lesson in italics).
- [x] **Step 2:** Commit `docs: add the reverse-engineering methodology`.

### Task 6: docs/finding-the-bus.md

**Files:** Create `docs/finding-the-bus.md`

- [x] **Step 1:** Content: opening ("the right connector is the whole game"); this unit's connector inventory (table from brief §5: CN403, CN301, CN203/202, ENC2, S1 — with what each turned out to be); "no USB dongle port on this unit" warning paragraph (guides that assume SLWF-01pro/OSK102/HP6000ZB ports don't apply); generic clue table (silkscreen → likely bus, from §16 step 1); the 10-minute multimeter test (from §6: ~2.5 V symmetric → live RS-485 try `midea_xye`; ~5 V steady → TTL UART try dongle/`midea` component; 0 V + frozen intermediate → dead port, go CN301 route); CN301 pin identification (silkscreen diagram from §8.2 + multimeter fallback table + REC vs XT disambiguation — both carry traffic, take the one that decodes; never probe 5 V/GND as data); link out to wiring.md and what-does-not-work.md.
- [x] **Step 2:** Commit `docs: add bus-finding guide`.

### Task 7: docs/what-does-not-work.md

**Files:** Create `docs/what-does-not-work.md`

- [x] **Step 1:** Content = brief §6 in full, English: why this doc exists (CN403 X/Y/E looks like the answer; it is a dead end on this model; here is the proof so you spend 10 minutes, not 24 h); what Lennox documentation says (507545-06 Fig. 26 quote, M0STAT64Q 507644-02/-03 quotes, 5 VDC spec, F0 error code — "official docs say this port works; it does not"); every test performed (the full negative-test table: polarity, 0x00–0x3F scan, bauds, parity, S1 combos, ENC2, passive listen, direct-line listen, running/stopped); the TX-frame example (`AA C0 … 3F 01 55`, echo-only, final log line quoted); multimeter readings table (5.0 / 0.0 / 1.6 V) + what live RS-485/UART would read instead; conclusion (PCB shared across MWMA/MWMB range, firmware of this mono-zone wall variant does not implement the slave role); the two corroborations (HA XYE thread: all successes are ducted/AHU, none wall-mounted — one multi-zone user drives wall heads by dongle and reserves XYE for the AHU; Sinopé HP6000ZB-MA list covers MWCB/MWHB/MWMC, MWMB absent); the 10-minute test box (same as finding-the-bus, cross-link).
- [x] **Step 2:** Commit `docs: document the CN403/XYE dead end with evidence`.

### Task 8: docs/troubleshooting.md

**Files:** Create `docs/troubleshooting.md`

- [x] **Step 1:** Content: the §12 symptom/cause/fix table expanded to short entries, each with detection test: no frames at all (Dupont contact → finger test first: touching the probe wire MUST spray noise bytes into logs; if not, the contact is dead — fix that before touching software); chopped frames `FF/E0/C0/7F` (it is not UART — use remote_receiver); LG/Samsung/beo4/drayton phantom decodes (`dump: []`); physical remote stops working (probe loads the line — read resistor ≥ 10 kΩ, disconnect immediately); `##` on the unit display (frame received but rejected — the channel works, fix checksum/fields: good sign); empty `current_temperature` in HA (restart ESP32 after flashing); worked-then-stopped after a config change (a wire moved — verify contacts before suspecting software); glitch storm `L1/H2` values (wire acts as antenna — shorten, twist with ground, check contact).
- [x] **Step 2:** Commit `docs: add troubleshooting guide`. Push milestone 1 (`git push origin main`), announce.

---

## Milestone 2 — ESPHome configs + wiring

### Task 9: Validation harness (scratchpad only, not committed)

- [x] **Step 1:** `uv venv --python 3.12 <scratchpad>/esphome-venv && uv pip install --python <scratchpad>/esphome-venv esphome==2026.6.2` (fallback: latest esphome if 2026.6.2 unavailable; last resort: PyYAML tag-tolerant syntax check only — then note in final report that David should run `esphome config`).
- [x] **Step 2:** Write `<scratchpad>/secrets.yaml` with dummy values for `wifi_ssid`, `wifi_password`, `api_encryption_key` (valid 32-byte base64: `MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=`), `ota_password`. Validation command per file: copy YAML + secrets into a scratch dir, run `esphome config <file>` → exit 0.

### Task 10: esphome/secrets.yaml.example + esphome/heat-pump.yaml

**Files:** Create `esphome/secrets.yaml.example`, `esphome/heat-pump.yaml`

- [x] **Step 1:** `secrets.yaml.example`: the four keys with placeholder values and one-line comments (api key: "32-byte base64 — generate at esphome.io/components/api or `openssl rand -base64 32`").
- [x] **Step 2:** `heat-pump.yaml` = David's running config transformed per spec §6, structure preserved, plus:
  ```yaml
  substitutions:
    name: heat-pump
    friendly_name: Heat Pump
    # Any HA entity reporting the room temperature (fed to the climate entity)
    room_temp_entity: sensor.living_room_temperature
  ```
  `esphome: name: ${name}` / `friendly_name: ${friendly_name}`; api/ota/wifi via `!secret`; homeassistant sensor uses `entity_id: ${room_temp_entity}` with commented `# attribute: current_temperature` variant; English entity names per spec §6 map; decoder lambda logic and all receiver/transmitter parameters byte-identical (translate comments, keep the fan `0x0` "mode-locked auto" comment, mark the Follow Me °C publish as hypothesis with pointer to open question B); add the Quiet button:
  ```yaml
  - platform: template
    name: "Quiet"
    icon: "mdi:volume-off"
    on_press:
      - remote_transmitter.transmit_midea:
          transmitter_id: tx_ir
          code: [0xA2, 0x12, 0xFF, 0xFF, 0xFF]
  ```
  Header comment block: what this is, tested unit + ESPHome 2026.6.2, pointer to wiring.md and protocol.md, setpoint clamp 17–30 note referencing open question A.
- [x] **Step 3:** Validate with `esphome config` → exit 0. Commit `feat: add production ESPHome config template`.

### Task 11: Discovery YAMLs (analyzer ×2)

**Files:** Create `esphome/01-transition-analyzer.yaml`, `esphome/01-transition-analyzer-idf.yaml`

- [x] **Step 1:** Arduino variant: brief §16 step-4 globals + two template buttons verbatim (English strings), plus scaffold (`esphome`, `esp32: board: esp32dev, framework: arduino`, wifi/api/logger from secrets, `substitutions: probe_pin: "16"` used as `pinMode(${probe_pin}, INPUT)` etc.). Header comment: what it does, two-button workflow, finger test.
- [x] **Step 2:** IDF variant: same logic; `board: esp32-c6-devkitc-1`, `framework: type: esp-idf`; `pinMode/digitalRead` → `gpio_set_direction((gpio_num_t)${probe_pin}, GPIO_MODE_INPUT)` / `gpio_get_level((gpio_num_t)${probe_pin})`; timing keeps ESPHome portable `millis()/micros()/delay()`. Banner comment: `UNTESTED — ported for IDF-only targets (C6/S2/S3); schema-validated only; please report compile/run results in an issue`.
- [x] **Step 3:** Validate both with `esphome config`. Commit `feat: add transition-analyzer discovery tool (arduino + untested idf port)`.

### Task 12: Discovery YAMLs (raw dump + decoder template)

**Files:** Create `esphome/02-raw-dump.yaml`, `esphome/03-decoder-template.yaml`

- [x] **Step 1:** `02-raw-dump.yaml`: scaffold + `remote_receiver` on `${rx_pin}` with `dump: raw`, commented `dump: all` first-pass block, `tolerance: 45%`, `filter: 150us`, `idle: 20ms`, `buffer_size: 16kb`, logger silencing block (`remote.beo4/pronto/drayton/rc_switch: NONE`), `on_raw` first-8-durations debug lambda from §16 step 6. Comments explain reading polarity from the debug line.
- [x] **Step 2:** `03-decoder-template.yaml`: scaffold + substitutions `rx_pin: "16"`, `header_space_min: "-5400"`, `header_space_max: "-3800"`, `header_mark_min: "3800"`, `header_mark_max: "5400"`, `bit_threshold_us: "1000"`, `frame_bits: "48"`; generic on_raw decoder that finds the header, extracts `${frame_bits}` bits, prints BOTH MSB-first and LSB-first hex + a known-preamble hint line; two text_sensors (`Last frame (MSB)`, `Last frame (LSB)`) for the HA-history correlation trick. Comments: how to adapt each substitution from analyzer output.
- [x] **Step 3:** Validate both. Commit `feat: add raw-dump and parameterized-decoder discovery tools`.

### Task 13: docs/wiring.md + docs/images/wiring.svg

**Files:** Create `docs/wiring.md`, `docs/images/wiring.svg`

- [x] **Step 1:** wiring.md content = brief §8 + §8bis in English: safety box first; BOM table (§8.1 incl. search terms, prices, tools, connector-pitch check ~8 mm=PH2.0 / ~10 mm=XH2.54); identifying REC on CN301 (§8.2 diagram + multimeter fallback + REC/XT disambiguation + never-probe-5V warning); ESP32 DevKit v1 pin map (§8.3 ASCII, RX0/TX0 warning, other-board GPIO guidance incl. pins to avoid); full schematic before/after (§8.4 ASCII + `![Wiring diagram](images/wiring.svg)`); three wires table; resistor placement options (§8.5); install procedure (§8.6, breaker first, photograph before unplugging, tie-wrap strain relief); post-install checklist (§8.7 five tests — finger test starred); why these resistor values (§8.8, the 1 kΩ empirical failure, open-drain rationale); mistakes table (§8.9 incl. the MAX485 curiosity narrative); the sacrificial-component principle (§8.10); hardware compatibility (§8bis: status table ESP32 DevKit v1 tested → ESP8266/C2 no; what the project needs — RMT RX+TX, wifi+api, open-drain GPIO; C6 detail: esp-idf required, analyzer needs the IDF variant, GPIO tables safe/avoid, still not 5 V-tolerant; C3 channel caveat "probably fixed in recent ESPHome — verify before relying on it"; README formulation from the brief verbatim incl. "untested").
- [x] **Step 2:** wiring.svg: hand-authored, ~900×560 viewBox, self-contained (no external fonts beyond generic `font-family="system-ui, sans-serif"`), baked light background `#fafafa` with dark strokes so it reads on GitHub light AND dark; elements: display board box (CN301 with 5 labeled pins), original cable relayed through 5-pin extension (labeled "JST PH 2.0 extension — nothing is cut"), tap on REC and GND, 10 kΩ → GPIO16 and 220 Ω → GPIO17 resistor symbols, GND → GND, ESP32 DevKit box, control board box on the far side; caption note "resistors live at the ESP32 end, not mid-cable".
- [x] **Step 3:** Render-check the SVG (open locally / quick visual). Commit `docs: add wiring guide and diagram`. Push milestone 2, announce.

---

## Milestone 3 — READMEs, GitHub metadata, sweep

### Task 14: README.md

**Files:** Create `README.md`

- [x] **Step 1:** Order: H1 + one-liner; compatibility banner (brief §3 blockquote **verbatim**, `../../issues` link form); safety warning box; "What this is" (3 bullets: no cloud/no dongle port needed — this unit has none, ~$15 in parts, the method is generic); How it works (display board decodes the remote's IR and forwards the demodulated frame to the control board over CN301 — infrared over a wire; ESPHome reads and writes it with remote_receiver/remote_transmitter, no IR LED; one paragraph + signal signature mini-table + link protocol.md); Quick start (numbered: 1 read wiring.md safety, 2 BOM short table, 3 tap CN301 via extension + resistor values, 4 copy secrets.yaml.example → secrets.yaml, 5 flash esphome/heat-pump.yaml with substitutions adjusted, 6 verify checklist pointer); Hardware compatibility (the §8bis README formulation verbatim, "Tested with ESPHome 2026.6.2" line); If your unit differs (discovery toolkit table: 01/02/03 YAMLs + 2 Python tools, one line each; pointer to methodology.md as the map); Repository map (each doc one line, what-does-not-work.md called out: "read this if your board has an X Y E connector — it may be a 10-minute dead-end check instead of a lost day"); Project status & open questions (tested on one unit; open questions A/B/C table linking issues; invite unit reports via the issue form); Credits (HA XYE thread, HomeOps/ESPHome-Midea-XYE, codeberg xye/xye, dudanov midea_ir); References (Lennox 507545-06, M0STAT64Q 507644-02/-03, ESPHome docs); License (MIT, David Lacroix).
- [x] **Step 2:** Verify every relative link resolves to a file in the repo. Commit `docs: add README`.

### Task 15: README.fr.md

**Files:** Create `README.fr.md`

- [x] **Step 1:** Faithful French translation of README.md; header note: "Version française de courtoisie — la [version anglaise](README.md) fait référence et peut être plus à jour."; English README gets a mirror line "Version française : [README.fr.md](README.fr.md)" under the H1. Commit `docs: add French README`.

### Task 16: GitHub metadata + issues + link backfill

- [x] **Step 1:** `gh repo edit --add-topic` with the 13 topics from spec §2.
- [x] **Step 2:** `gh label create open-question --color 5319E7 --description "Unresolved protocol question — help welcome"`; `gh label create unit-report --color 0E8A16 --description "Compatibility report for a specific unit"`.
- [x] **Step 3:** Create issues in this order (fresh repo → #1/#2/#3): A "Open question: byte 2 high nibble (and the real max setpoint)" — evidence: 4 everywhere incl. off frames, 5 in fan-only, formula verified 17–27 °C, hypotheses (sleep/timer/°F/scale), test protocol A1–A6; B "Open question: Follow Me temperature encoding (byte 4)" — `A4.A0.44.FF.1D.BF`, byte4=29 hypothesis °C direct, fridge/hand protocol, payoff = external-sensor regulation; C "Open question: display-board timings vs standard Midea — why the stock decoder fails RX" — loopback finding from HA history (decoder recaptures own midea_ir TX), inverted-polarity hypothesis, MAX485 anecdote, remaining C1 raw-dump comparison. Each labeled `open-question`, each ends inviting readers with the same unit family to contribute.
- [x] **Step 4:** Backfill protocol.md open-question callouts with real issue URLs; commit `docs: link open questions to tracker`; push; announce.

### Task 17: Final sweep

- [x] **Step 1:** Secret/PII grep (must return nothing): search the tree for the leading characters of the real API key and OTA password, personal HA entity ids, the private hostname, and the author email local-part (patterns held outside the repo — listing them here would defeat the point). Plus manual scan of esphome/ for any personal entity id.
- [x] **Step 2:** Wording check: `git grep -c 'likely'` in README ≥1, `git grep -ci 'untested'` ≥3 (README, wiring, idf yaml); no "supported"/"guaranteed" near hardware claims.
- [x] **Step 3:** All selftests re-run (`decode_frame.py --selftest`, `analyze_captures.py --selftest`, `esphome config` ×5). Relative-link sweep across all .md.
- [x] **Step 4:** Update this plan's checkboxes, final commit + push, announce full contents. Report to David: what shipped, what's validated vs untested, what still needs him (photos, A6, B, C1 session).

## Self-Review (done at write time)

- Spec coverage: §2 topics→T16; §4 tree→T1–T15 (superpowers/ already present); §5 divergences→T10 (template) + T4 (protocol notes); §6→T10; §7→T2/T3/T11/T12; §8 docs→T4–T8, T13–T15; §9→T4+T16; §10 milestones→push steps; §11 respected (no CI, no external component); §12→T1 gitignore + T17 sweep. Gap check: none found.
- No placeholders: content contracts reference the brief/spec (in context) instead of TBDs; all code-bearing steps carry exact code or exact parameter lists.
- Type consistency: tool interfaces defined once (T2/T3) and only referenced afterward.
