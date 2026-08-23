#!/usr/bin/env python3
"""Decode, encode and verify 6-byte frames of the Midea display-board protocol.

Reference implementation for the protocol documented in docs/protocol.md
(Lennox MWMB012S4, Midea OEM — the demodulated-IR link on connector CN301).

Frame layout (MSB-first bytes, as captured on the wire):

    [prefix] [b1] [b2] [b3] [b4] [checksum]

    prefix 0xA1  full-state frame     b1 = power/sleep/fan/mode, b2 = setpoint
                                      (bit 5 = degF scale), b3/b4 = off/on timers
    prefix 0xA2  toggle command       b1 = command id, rest 0xFF
    prefix 0xA4  Follow Me           b1/b2 = state, b3 = status, b4 = temp

Checksum: two's-complement sum computed over the bit-reversed bytes:

    s        = sum(bit_reverse(b) for b in frame[0:5]) & 0xFF
    checksum = bit_reverse((0x100 - s) & 0xFF)

ESPHome's `remote_transmitter.transmit_midea` computes the same checksum
automatically — pass it only the first 5 bytes.

Usage:
    decode_frame.py A1.A0.44.FF.FF.6A            # decode + verify
    decode_frame.py --checksum A1.A0.44.FF.FF    # complete a 5-byte body
    decode_frame.py --encode --power on --mode cool --fan auto --temp 21
    decode_frame.py --selftest                   # run the captured-frame corpus

Stdlib only. Importable as a module.
"""

import argparse
import re
import sys

MODES = {0x0: "cool", 0x1: "dry", 0x2: "auto", 0x3: "heat", 0x4: "fan_only"}
MODE_CODES = {v: k for k, v in MODES.items()}

# Fan field: 0 is NOT a speed. It marks "not applicable": dry and auto mode
# lock the fan to auto and the remote refuses fan changes there (see
# docs/protocol.md). 4 = auto explicitly chosen by the user.
FANS = {0x0: "auto (locked by mode)", 0x1: "low", 0x2: "medium", 0x3: "high", 0x4: "auto"}
FAN_CODES = {"auto": 0x4, "low": 0x1, "medium": 0x2, "high": 0x3}

# Modes where the firmware locks the fan; the remote emits fan bits = 0.
FAN_LOCKED_MODES = ("dry", "auto")

A2_COMMANDS = {
    0x01: "louver direction",
    0x02: "swing",
    0x08: "display LED",
    0x09: "turbo",
    0x12: "quiet / FP",
}

FAN_ONLY_DUMMY_B2 = 0x5E  # byte 2 carries no setpoint in fan-only mode

# Follow Me (A4) byte 3 — status of the Follow Me function.
FM_STATUS = {0xFF: "activation press", 0x7F: "periodic re-send", 0x3F: "deactivation press"}


def bit_reverse(b: int) -> int:
    """Reverse the bit order of one byte (0b10000101 -> 0b10100001)."""
    return int(f"{b:08b}"[::-1], 2)


def checksum(body) -> int:
    """Checksum byte for a 5-byte body."""
    s = sum(bit_reverse(b) for b in body) & 0xFF
    return bit_reverse((0x100 - s) & 0xFF)


def verify(frame) -> bool:
    """True if frame[5] is the valid checksum of frame[0:5]."""
    return len(frame) == 6 and checksum(frame[:5]) == frame[5]


def parse_frame(text: str):
    """Parse 'A1.A0.44.FF.FF.6A' (dots, spaces, colons, commas, 0x ok) to bytes."""
    cleaned = re.sub(r"0[xX]", "", text)
    tokens = [t for t in re.split(r"[^0-9A-Fa-f]+", cleaned) if t]
    if not all(len(t) == 2 for t in tokens):
        raise ValueError(f"expected two-digit hex bytes, got: {tokens}")
    frame = [int(t, 16) for t in tokens]
    if len(frame) not in (5, 6):
        raise ValueError(f"expected 5 or 6 bytes, got {len(frame)}")
    return frame


def decode(frame) -> dict:
    """Decode a 6-byte frame into a dict of fields."""
    if len(frame) != 6:
        raise ValueError("decode() needs a 6-byte frame")
    out = {"frame": fmt(frame), "checksum_ok": verify(frame), "prefix": frame[0]}

    if frame[0] == 0xA2:
        out["type"] = "toggle command"
        out["command"] = A2_COMMANDS.get(frame[1], f"unknown (0x{frame[1]:02X})")
        return out

    if frame[0] == 0xA4:
        b1 = frame[1]
        out["type"] = "follow me"
        out["power"] = bool(b1 & 0x80)
        out["mode"] = MODES.get(b1 & 0x07, f"unknown ({b1 & 0x07})")
        out["fan"] = FANS.get((b1 >> 3) & 0x07, f"unknown ({(b1 >> 3) & 0x07})")
        out["setpoint_c"] = 17 + (frame[2] & 0x0F)
        out["fm_status"] = FM_STATUS.get(frame[3], f"unknown (0x{frame[3]:02X})")
        out["remote_temp_wire"] = frame[4]
        out["remote_temp_displayed"] = frame[4] - 1  # wire runs displayed + 1
        return out

    if frame[0] != 0xA1:
        out["type"] = f"unknown prefix 0x{frame[0]:02X}"
        return out

    b1, b2 = frame[1], frame[2]
    mode_code = b1 & 0x07
    fan_code = (b1 >> 3) & 0x07
    out["type"] = "state"
    out["power"] = bool(b1 & 0x80)
    out["sleep"] = bool(b1 & 0x40)
    out["mode"] = MODES.get(mode_code, f"unknown ({mode_code})")
    out["fan"] = FANS.get(fan_code, f"unknown ({fan_code})")
    if mode_code == MODE_CODES["fan_only"]:
        out["setpoint_c"] = None  # byte 2 carries a dummy value (0x5E observed)
    elif b2 & 0x20:  # bit 5 = Fahrenheit scale (5 value bits)
        out["scale"] = "F"
        out["setpoint_f"] = 62 + (b2 & 0x1F)
    else:  # Celsius (4 value bits)
        out["scale"] = "C"
        out["setpoint_c"] = 17 + (b2 & 0x0F)
    out["off_timer_h"] = None if frame[3] == 0xFF else ((frame[3] & 0x7F) + 1) / 4
    out["on_timer_h"] = None if frame[4] == 0xFF else ((frame[4] & 0x7F) + 1) / 4
    return out


def _timer_byte(hours):
    """Encode a timer: None -> 0xFF, else 0x80 | (quarter-hours - 1)."""
    if hours is None:
        return 0xFF
    quarters = int(round(hours * 4))
    if not 1 <= quarters <= 96:
        raise ValueError("timer must be 0.25..24 hours")
    return 0x80 | (quarters - 1)


def encode(power: bool, mode: str, fan: str, temp, sleep: bool = False,
           fahrenheit: bool = False, off_timer_h=None, on_timer_h=None) -> list:
    """Build a 6-byte state frame. temp is ignored in fan_only mode."""
    if mode not in MODE_CODES:
        raise ValueError(f"mode must be one of {sorted(MODE_CODES)}")
    if fan not in FAN_CODES:
        raise ValueError(f"fan must be one of {sorted(FAN_CODES)}")

    # Dry and auto lock the fan: the remote always emits 0 there.
    fan_code = 0x0 if mode in FAN_LOCKED_MODES else FAN_CODES[fan]
    b1 = ((0x80 if power else 0x00) | (0x40 if sleep else 0x00)
          | (fan_code << 3) | MODE_CODES[mode])

    if mode == "fan_only":
        b2 = FAN_ONLY_DUMMY_B2
    elif fahrenheit:
        if temp is None or not 62 <= int(temp) <= 86:
            raise ValueError("temp must be 62..86 degF")
        b2 = 0x60 | (int(temp) - 62)
    else:
        if temp is None or not 17 <= int(temp) <= 32:
            raise ValueError("temp must be 17..32 degC")
        if int(temp) > 30:
            print("warning: the remote never emits >30 degC (its range ends "
                  "at 30); unit acceptance untested", file=sys.stderr)
        b2 = 0x40 | ((int(temp) - 17) & 0x0F)

    body = [0xA1, b1, b2, _timer_byte(off_timer_h), _timer_byte(on_timer_h)]
    return body + [checksum(body)]


def fmt(frame) -> str:
    return ".".join(f"{b:02X}" for b in frame)


# --- self-test corpus ------------------------------------------------------

# Frames captured from the remote and verified by hand (project brief, 2026).
BRIEF_FRAMES = [
    ("A1.A0.44.FF.FF.6A", {"power": True, "mode": "cool", "fan": "auto", "setpoint_c": 21}),
    ("A1.88.44.FF.FF.52", {"mode": "cool", "fan": "low"}),
    ("A1.90.44.FF.FF.4A", {"mode": "cool", "fan": "medium"}),
    ("A1.98.44.FF.FF.42", {"mode": "cool", "fan": "high"}),
    ("A1.81.44.FF.FF.5B", {"mode": "dry", "fan": "auto (locked by mode)"}),
    ("A1.82.44.FF.FF.58", {"mode": "auto", "fan": "auto (locked by mode)"}),
    ("A1.A3.44.FF.FF.69", {"mode": "heat", "fan": "auto", "setpoint_c": 21}),
    ("A1.A4.5E.FF.FF.7B", {"mode": "fan_only", "setpoint_c": None}),
    # The original capture note read "A1.A0.40.FF.FF.5F" but that checksum is
    # invalid; 0x5F is the checksum of dry@17degC. Both valid forms kept:
    ("A1.A0.40.FF.FF.6E", {"setpoint_c": 17}),   # cool@17, reconstructed
    ("A1.81.40.FF.FF.5F", {"mode": "dry", "setpoint_c": 17}),
    ("A1.A0.46.FF.FF.68", {"setpoint_c": 23}),
    ("A1.20.46.FF.FF.E8", {"power": False, "setpoint_c": 23}),
    ("A2.01.FF.FF.FF.7C", {"command": "louver direction"}),
    ("A2.02.FF.FF.FF.7E", {"command": "swing"}),
    ("A2.08.FF.FF.FF.75", {"command": "display LED"}),
    ("A2.09.FF.FF.FF.74", {"command": "turbo"}),
    ("A2.12.FF.FF.FF.6E", {"command": "quiet / FP"}),
    ("A4.A0.44.FF.1D.BF", {"remote_temp_wire": 29, "fm_status": "activation press"}),
]

# Frames mined from the live decoder's Home Assistant history (2026-08-13..23).
# The A1.1A.* frames are power-off commands transmitted by ESPHome's midea_ir
# component and re-captured on the same wire; the unit accepts them.
HISTORY_FRAMES = [
    ("A1.1A.45.FF.FF.C1", {"power": False}),
    ("A1.1A.44.FF.FF.C0", {"power": False}),
    ("A1.1A.42.FF.FF.C7", {"power": False}),
    ("A1.98.42.FF.FF.44", {"setpoint_c": 19}),
    ("A1.98.43.FF.FF.45", {"setpoint_c": 20}),
    ("A1.98.45.FF.FF.43", {"setpoint_c": 22}),
    ("A1.98.46.FF.FF.40", {"setpoint_c": 23}),
    ("A1.98.47.FF.FF.41", {"setpoint_c": 24}),
    ("A1.98.48.FF.FF.4A", {"setpoint_c": 25}),
    ("A1.98.4A.FF.FF.48", {"setpoint_c": 27}),
    ("A1.98.4D.FF.FF.4D", {"setpoint_c": 30}),  # remote maximum (test A6)
    ("A1.9A.45.FF.FF.41", {"mode": "auto"}),
    ("A1.81.45.FF.FF.5A", {"mode": "dry", "fan": "auto (locked by mode)"}),
    ("A1.8C.5E.FF.FF.4B", {"mode": "fan_only", "fan": "low"}),
    ("A1.94.5E.FF.FF.5B", {"mode": "fan_only", "fan": "medium"}),
    ("A1.9C.5E.FF.FF.53", {"mode": "fan_only", "fan": "high"}),
]


# Field-discovery session, 2026-08-23 evening: Sleep bit, both timer fields,
# and the Fahrenheit scale swept across its full range.
FIELD_FRAMES = [
    ("A1.E0.44.FF.FF.2A", {"sleep": True, "mode": "cool", "fan": "auto", "setpoint_c": 21}),
    ("A1.A0.44.81.FF.2B", {"off_timer_h": 0.5}),
    ("A1.A0.44.83.FF.29", {"off_timer_h": 1.0}),
    ("A1.A0.44.85.FF.2D", {"off_timer_h": 1.5}),
    ("A1.A0.44.CF.FF.46", {"off_timer_h": 20.0}),
    ("A1.90.45.FF.81.0A", {"on_timer_h": 0.5, "setpoint_c": 22}),
    ("A1.90.45.FF.83.08", {"on_timer_h": 1.0}),
    ("A1.90.45.FF.85.0C", {"on_timer_h": 1.5}),
    ("A1.90.45.FF.CF.7B", {"on_timer_h": 20.0}),
    ("A1.90.78.FF.FF.6A", {"scale": "F", "setpoint_f": 86}),
    ("A1.90.70.FF.FF.66", {"scale": "F", "setpoint_f": 78}),
    ("A1.90.6B.FF.FF.79", {"scale": "F", "setpoint_f": 73}),
    ("A1.90.60.FF.FF.76", {"scale": "F", "setpoint_f": 62}),
    ("A1.90.40.FF.FF.4E", {"scale": "C", "setpoint_c": 17, "fan": "medium"}),
    ("A1.90.44.FF.FF.4A", {"setpoint_c": 21}),
    ("A1.14.5E.FF.FF.DB", {"power": False, "mode": "fan_only", "setpoint_c": None}),
    ("A1.82.45.FF.FF.59", {"mode": "auto", "fan": "auto (locked by mode)"}),
    ("A1.10.45.FF.FF.CB", {"power": False, "setpoint_c": 22}),
]

# Follow Me warm-up session, 2026-08-23: remote chilled in the fridge, frames
# paired with the remote's displayed value while warming up in front of the unit.
# Byte 4 ran displayed+1 on every synchronized pair; byte 3 = FM status.
FOLLOWME_FRAMES = [
    ("A4.98.44.FF.18.91", {"remote_temp_wire": 24, "fm_status": "activation press"}),
    ("A4.98.44.3F.0D.2F", {"remote_temp_wire": 13, "fm_status": "deactivation press"}),
    ("A4.98.44.FF.0D.8F", {"remote_temp_wire": 13, "fm_status": "activation press"}),
    ("A4.98.44.7F.14.5E", {"remote_temp_wire": 20, "remote_temp_displayed": 19, "fm_status": "periodic re-send"}),
    ("A4.98.44.7F.15.5F", {"remote_temp_wire": 21, "fm_status": "periodic re-send"}),
    ("A4.98.44.3F.0B.2B", {"remote_temp_wire": 11, "remote_temp_displayed": 10, "fm_status": "deactivation press"}),
    ("A4.98.44.FF.0B.8B", {"remote_temp_wire": 11, "remote_temp_displayed": 10, "fm_status": "activation press"}),
    ("A4.98.44.7F.0E.4C", {"remote_temp_wire": 14, "remote_temp_displayed": 13, "fm_status": "periodic re-send"}),
    ("A4.98.44.7F.11.58", {"remote_temp_wire": 17, "remote_temp_displayed": 16, "fm_status": "periodic re-send"}),
    ("A4.98.44.7F.13.5B", {"remote_temp_wire": 19, "remote_temp_displayed": 18, "fm_status": "periodic re-send"}),
]


def selftest() -> int:
    failures = 0

    def check(cond, label):
        nonlocal failures
        if not cond:
            failures += 1
            print(f"FAIL  {label}")

    for text, expected in BRIEF_FRAMES + HISTORY_FRAMES + FOLLOWME_FRAMES + FIELD_FRAMES:
        frame = parse_frame(text)
        check(verify(frame), f"checksum {text}")
        got = decode(frame)
        for key, val in expected.items():
            check(got.get(key) == val, f"{text}: {key}={got.get(key)!r}, expected {val!r}")

    # Encode round-trips against known captures.
    check(encode(True, "cool", "auto", 21) == parse_frame("A1.A0.44.FF.FF.6A"),
          "encode cool/auto/21")
    check(encode(True, "heat", "auto", 21) == parse_frame("A1.A3.44.FF.FF.69"),
          "encode heat/auto/21")
    check(encode(True, "fan_only", "auto", None) == parse_frame("A1.A4.5E.FF.FF.7B"),
          "encode fan_only/auto")
    check(encode(True, "dry", "auto", 21) == parse_frame("A1.81.44.FF.FF.5B"),
          "encode dry (fan forced to 0)")
    check(encode(True, "cool", "high", 22) == parse_frame("A1.98.45.FF.FF.43"),
          "encode cool/high/22")
    check(encode(True, "cool", "auto", 21, sleep=True) == parse_frame("A1.E0.44.FF.FF.2A"),
          "encode sleep")
    check(encode(True, "cool", "auto", 21, off_timer_h=1) == parse_frame("A1.A0.44.83.FF.29"),
          "encode off-timer 1h")
    check(encode(True, "cool", "medium", 22, on_timer_h=20) == parse_frame("A1.90.45.FF.CF.7B"),
          "encode on-timer 20h")
    check(encode(True, "cool", "medium", 73, fahrenheit=True) == parse_frame("A1.90.6B.FF.FF.79"),
          "encode 73 degF")
    check(encode(True, "cool", "medium", 86, fahrenheit=True) == parse_frame("A1.90.78.FF.FF.6A"),
          "encode 86 degF")

    total = (len(BRIEF_FRAMES) + len(HISTORY_FRAMES) + len(FOLLOWME_FRAMES)
             + len(FIELD_FRAMES))
    if failures:
        print(f"selftest: {failures} failure(s) over {total} frames")
        return 1
    print(f"selftest: OK — {total} frames verified, encode round-trips pass")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("frame", nargs="?", help="6-byte frame to decode, e.g. A1.A0.44.FF.FF.6A")
    ap.add_argument("--checksum", metavar="BODY", help="complete a 5-byte body with its checksum")
    ap.add_argument("--encode", action="store_true", help="build a state frame")
    ap.add_argument("--power", choices=["on", "off"], default="on")
    ap.add_argument("--mode", choices=sorted(MODE_CODES), default="cool")
    ap.add_argument("--fan", choices=sorted(FAN_CODES), default="auto")
    ap.add_argument("--temp", type=int, default=None, help="setpoint 17..32 degC (62..86 with --fahrenheit)")
    ap.add_argument("--fahrenheit", action="store_true", help="temp is degF (sets the scale bit)")
    ap.add_argument("--sleep", action="store_true", help="set the sleep bit")
    ap.add_argument("--off-timer", type=float, default=None, metavar="H", help="off-timer in hours (0.25..24)")
    ap.add_argument("--on-timer", type=float, default=None, metavar="H", help="on-timer in hours (0.25..24)")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()

    if args.checksum:
        body = parse_frame(args.checksum)[:5]
        print(fmt(body + [checksum(body)]))
        return 0

    if args.encode:
        frame = encode(args.power == "on", args.mode, args.fan, args.temp,
                       sleep=args.sleep, fahrenheit=args.fahrenheit,
                       off_timer_h=args.off_timer, on_timer_h=args.on_timer)
        print(fmt(frame))
        return 0

    if not args.frame:
        ap.print_help()
        return 2

    frame = parse_frame(args.frame)
    if len(frame) == 5:
        print(f"5 bytes given; completed: {fmt(frame + [checksum(frame)])}")
        return 0
    for key, val in decode(frame).items():
        print(f"{key:>15}: {val}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
