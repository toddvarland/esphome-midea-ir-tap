#!/usr/bin/env python3
"""Analyze raw signal captures: cluster durations, guess the encoding, decode.

Automates steps 4-8 of docs/methodology.md for someone reverse-engineering
their own unit. Feed it captures, it answers:

  - which distinct pulse durations exist (clusters),
  - whether the signal looks like UART or pulse-width (PWM/IR-style) coding,
  - where the header is and what bit threshold to use,
  - the decoded bytes in BOTH bit orders (spot a known preamble in either),
  - with 2+ frames: which classic checksum formula fits the last byte.

Accepted input formats (mix freely, one or more files or stdin):
  - transition-analyzer dumps:   H1831 L331 H1819 L281 ...
  - ESPHome raw dumps:           Received Raw: 4470, -603, 1550, -609, ...
  - on_raw debug lines:          d0=-4470 d1=4352 d2=-603 ...
  - bare signed integers:        -4470 4352 -603 1550 ...

Frames separated by blank lines (or use one file per frame).

Usage:
    analyze_captures.py capture1.txt capture2.txt
    pbpaste | analyze_captures.py -
    analyze_captures.py --selftest

Stdlib only.
"""

import argparse
import math
import random
import re
import sys

CLUSTER_TOLERANCE = 0.25   # merge durations within 25% of a cluster mean
HEADER_RATIO = 2.0         # header durations are >= 2x any data cluster
KNOWN_PREAMBLES = {0xA1, 0xA2, 0xA4, 0xAA, 0x55, 0x23, 0xB2, 0xC3}


# --- parsing ---------------------------------------------------------------

def parse_capture(text: str):
    """Parse one capture block into a list of signed microsecond durations."""
    durations = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        # H1831 / L331 tokens (transition analyzer): H = line high, L = low.
        hl = re.findall(r"\b([HL])(\d+)\b", line)
        if hl:
            durations.extend(int(v) if lvl == "H" else -int(v) for lvl, v in hl)
            continue
        # dN=value debug lines
        dn = re.findall(r"\bd\d+=(-?\d+)", line)
        if dn:
            durations.extend(int(v) for v in dn)
            continue
        # "Received Raw:" or bare signed integer lists
        if "Raw" in line:
            line = line.split(":", 1)[-1]
        nums = re.findall(r"-?\d+", line)
        durations.extend(int(v) for v in nums)
    # Drop glitches (the methodology's L1/H2 noise) — anything under 50 us.
    return [d for d in durations if abs(d) >= 50]


def parse_frames(text: str):
    """Split input on blank lines into per-frame duration lists."""
    frames = []
    for block in re.split(r"\n\s*\n", text):
        durs = parse_capture(block)
        if durs:
            frames.append(durs)
    return frames


# --- clustering ------------------------------------------------------------

def cluster(durations):
    """1D agglomerative clustering of |durations|, split by sign.

    Returns a list of dicts {sign, mean, n, lo, hi} sorted by mean.
    """
    clusters = []
    for sign in (1, -1):
        values = sorted(abs(d) for d in durations if (d > 0) == (sign > 0))
        if not values:
            continue
        group = [values[0]]
        for v in values[1:]:
            mean = sum(group) / len(group)
            if v <= mean * (1 + CLUSTER_TOLERANCE):
                group.append(v)
            else:
                clusters.append(_cluster_dict(sign, group))
                group = [v]
        clusters.append(_cluster_dict(sign, group))
    return sorted(clusters, key=lambda c: c["mean"])


def _cluster_dict(sign, group):
    return {"sign": sign, "mean": sum(group) / len(group), "n": len(group),
            "lo": min(group), "hi": max(group)}


def data_clusters(clusters):
    """Clusters that are not header material (mean < HEADER_RATIO x smallest)."""
    if not clusters:
        return []
    smallest = clusters[0]["mean"]
    return [c for c in clusters if c["mean"] < smallest * HEADER_RATIO * 2]


# --- hypotheses ------------------------------------------------------------

def uart_hypothesis(clusters):
    """If all cluster means are near-integer multiples of the smallest, report baud."""
    if len(clusters) < 2:
        return None
    base = clusters[0]["mean"]
    for c in clusters:
        k = c["mean"] / base
        if abs(k - round(k)) > 0.2 or round(k) > 12:
            return None
    return int(round(1_000_000 / base))


def pwm_hypothesis(clusters):
    """Two data clusters on one polarity + one on the other -> pulse-width coding.

    Returns (info_sign, threshold_us, separator_mean) or None.
    """
    small = data_clusters(clusters)
    for sign in (1, -1):
        same = [c for c in small if c["sign"] == sign]
        other = [c for c in small if c["sign"] == -sign]
        if len(same) == 2 and len(other) == 1:
            threshold = math.sqrt(same[0]["mean"] * same[1]["mean"])
            return sign, threshold, other[0]["mean"]
    return None


def find_headers(durations, clusters):
    """Indexes where a header pair starts (two consecutive long durations)."""
    small = data_clusters(clusters)
    if not small:
        return []
    longest_data = max(c["hi"] for c in small)
    idx = []
    i = 0
    while i + 1 < len(durations):
        if abs(durations[i]) > longest_data * 1.5 and abs(durations[i + 1]) > longest_data * 1.5:
            idx.append(i)
            i += 2
        else:
            i += 1
    return idx


def extract_bits(durations, start, info_sign, threshold):
    """Read (separator, info) pairs after a header; info duration carries the bit."""
    bits = []
    i = start
    while i + 1 < len(durations):
        a, b = durations[i], durations[i + 1]
        # Stop at the next header-sized duration.
        if abs(a) > threshold * 2.5 or abs(b) > threshold * 2.5:
            break
        info = b if (b > 0) == (info_sign > 0) else a
        bits.append(1 if abs(info) > threshold else 0)
        i += 2
    return bits


def bits_to_bytes(bits, msb_first=True):
    out = []
    for i in range(0, len(bits) - len(bits) % 8, 8):
        chunk = bits[i:i + 8]
        if not msb_first:
            chunk = chunk[::-1]
        out.append(int("".join(map(str, chunk)), 2))
    return out


# --- checksum battery ------------------------------------------------------

def crc8(data, poly, init=0x00):
    crc = init
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ poly if crc & 0x80 else crc << 1) & 0xFF
    return crc


def bit_reverse(b):
    return int(f"{b:08b}"[::-1], 2)


CHECKSUM_FORMULAS = {
    "plain sum": lambda body: sum(body) & 0xFF,
    "two's-complement sum": lambda body: (0x100 - sum(body)) & 0xFF,
    "XOR": lambda body: __import__("functools").reduce(lambda a, b: a ^ b, body, 0),
    "CRC-8 poly 0x07": lambda body: crc8(body, 0x07),
    "CRC-8 poly 0x31": lambda body: crc8(body, 0x31),
    "CRC-8 poly 0x8D": lambda body: crc8(body, 0x8D),
}


def checksum_battery(frames_bytes):
    """Test every formula on plain and bit-reversed bytes across all frames.

    frames_bytes: list of byte lists (same length, >= 3 bytes).
    Returns list of matching hypothesis names.
    """
    hits = []
    for variant, transform in (("", lambda b: b), (" over bit-reversed bytes",
                                                   lambda b: [bit_reverse(x) for x in b])):
        for name, formula in CHECKSUM_FORMULAS.items():
            ok = True
            for frame in frames_bytes:
                t = transform(frame)
                if formula(t[:-1]) != t[-1]:
                    ok = False
                    break
            if ok:
                hits.append(name + variant)
    return hits


# --- reporting -------------------------------------------------------------

def analyze(frames, out=sys.stdout):
    """Run the full pipeline and print a report. Returns decoded MSB frames."""
    w = out.write
    all_durations = [d for f in frames for d in f]
    clusters = cluster(all_durations)

    w(f"Input: {len(frames)} frame(s), {len(all_durations)} durations total\n\n")
    w("Duration clusters (sign, mean us, count, spread):\n")
    for c in clusters:
        sign = "+" if c["sign"] > 0 else "-"
        w(f"  {sign}{c['mean']:7.0f} us   x{c['n']:<4d}  [{c['lo']}..{c['hi']}]\n")
    w("\n")

    baud = uart_hypothesis(clusters)
    pwm = pwm_hypothesis(clusters)

    if pwm:
        info_sign, threshold, sep = pwm
        sign_txt = "positive (mark)" if info_sign > 0 else "negative (space)"
        w("Encoding hypothesis: PULSE-WIDTH (IR-style)\n")
        w(f"  information carried by the {sign_txt} durations\n")
        w(f"  separator ~{sep:.0f} us, bit threshold ~{threshold:.0f} us "
          f"(short=0, long=1)\n\n")
    elif baud:
        w("Encoding hypothesis: UART\n")
        w(f"  base duration ~{clusters[0]['mean']:.0f} us -> try baud {baud} "
          f"(and 8N1) with a uart debug listener\n\n")
        return []
    else:
        w("No clear encoding structure found. Check the probe contact "
          "(finger test) and capture again.\n")
        return []

    decoded = []
    for n, durations in enumerate(frames, 1):
        headers = find_headers(durations, clusters)
        if not headers:
            w(f"Frame {n}: no header pair found\n")
            continue
        for h in headers:
            bits = extract_bits(durations, h + 2, info_sign, threshold)
            if len(bits) < 8:
                continue
            msb = bits_to_bytes(bits, msb_first=True)
            lsb = bits_to_bytes(bits, msb_first=False)
            hint = ""
            if msb and msb[0] in KNOWN_PREAMBLES:
                hint = f"   <-- known preamble 0x{msb[0]:02X} (MSB reading)"
            elif lsb and lsb[0] in KNOWN_PREAMBLES:
                hint = f"   <-- known preamble 0x{lsb[0]:02X} (LSB reading)"
            w(f"Frame {n} @ index {h}: {len(bits)} bits\n")
            w(f"  MSB-first: {'.'.join(f'{b:02X}' for b in msb)}{hint}\n")
            w(f"  LSB-first: {'.'.join(f'{b:02X}' for b in lsb)}\n")
            decoded.append(msb)
    w("\n")

    complete = [f for f in decoded if len(f) >= 3]
    if len(complete) >= 2 and len({len(f) for f in complete}) == 1:
        hits = checksum_battery(complete)
        if hits:
            w("Checksum formulas matching the last byte on ALL frames:\n")
            for hit in hits:
                w(f"  - {hit}\n")
        else:
            w("No classic checksum formula matched. Try more frames, or a "
              "rolling/keyed checksum.\n")
    else:
        w("Checksum battery needs 2+ complete frames of identical length.\n")
    return decoded


# --- selftest --------------------------------------------------------------

def synthesize(frame_bytes, rng):
    """Render bytes to display-board durations: space first, info in the mark."""
    def jitter(v):
        return int(v * (1 + rng.uniform(-0.08, 0.08)))
    durations = [-jitter(4470), jitter(4400)]
    for byte in frame_bytes:
        for bit in f"{byte:08b}":  # MSB first
            durations.append(-jitter(600))
            durations.append(jitter(1550 if bit == "1" else 470))
    return durations


def selftest():
    import io
    rng = random.Random(42)
    sources = [
        [0xA1, 0xA0, 0x44, 0xFF, 0xFF, 0x6A],
        [0xA1, 0x20, 0x46, 0xFF, 0xFF, 0xE8],
    ]
    frames = [synthesize(f, rng) for f in sources]
    buf = io.StringIO()
    decoded = analyze(frames, out=buf)
    report = buf.getvalue()

    failures = []
    if decoded != sources:
        failures.append(f"decoded {decoded} != {sources}")
    if "PULSE-WIDTH" not in report:
        failures.append("PWM not detected")
    m = re.search(r"bit threshold ~(\d+)", report)
    if not m or not 700 <= int(m.group(1)) <= 1300:
        failures.append(f"threshold out of range: {m.group(1) if m else 'none'}")
    if "known preamble 0xA1 (MSB reading)" not in report:
        failures.append("preamble hint missing")
    if "two's-complement sum over bit-reversed bytes" not in report:
        failures.append("checksum hypothesis missed")
    if "two's-complement sum\n" in report:
        failures.append("plain two's-complement sum should NOT match")

    if failures:
        print(report)
        for f in failures:
            print(f"FAIL  {f}")
        return 1
    print("selftest: OK — synthetic captures decoded, threshold and checksum "
          "hypothesis recovered")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="*", help="capture files ('-' for stdin); "
                    "blank lines separate frames")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return selftest()
    if not args.files:
        ap.print_help()
        return 2

    text = ""
    for path in args.files:
        text += (sys.stdin.read() if path == "-" else open(path).read()) + "\n\n"
    frames = parse_frames(text)
    if not frames:
        print("No durations found in input.")
        return 1
    analyze(frames)
    return 0


if __name__ == "__main__":
    sys.exit(main())
