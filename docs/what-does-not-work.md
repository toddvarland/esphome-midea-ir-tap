# What does not work: CN403 and the XYE bus

If your board has a connector labeled `X Y E`, you will naturally think "XYE bus,
RS-485, there's an ESPHome component for that". The official documentation will even
tell you it works. On this unit, it does not — the port is electrically dead. This page
exists so you spend **ten minutes** checking, instead of the 24 hours I spent.

## What the manufacturer's documentation says

Lennox installation manual **507545-06**, Figure 26 (MWMA/MWMB wiring diagram):

```
CN403   X  Y  E
        To LVM Comm. Bus
        Programmable Wired Controller OPTIONAL
Note: The programmable wired controller and LVM use the same port CN403.
```

Lennox wired-controller manual **M0STAT64Q — 507644-02 / 507644-03**:

> "Figure 8. MWMA/B Receiver Board — CN 403, Connect to controller"
> "NOTE - CN 403 is used to connect either the M0STAT64Q local controller OR a
> centralized control"

M0STAT64Q specs: **5 VDC**, shielded cable, ~50 m max. Error code **F0** =
"Communication error between wired controller and indoor unit".

**So the official documentation says this port works. It does not.**

## Every test performed — all negative

Hardware: ESP32 + TTL↔RS-485 module (MAX485, auto flow control) + the
[`midea_xye`](https://github.com/HomeOps/ESPHome-Midea-XYE) external component.

| Variable tested | Coverage |
|---|---|
| A+/B− polarity | Both ways (X→A/Y→B and X→B/Y→A) |
| XYE addresses | Full sweep `0x00` → `0x3F` via `auto_discover: true` |
| Baud rates | 1200, 2400, 4800, 9600 — 8N1 |
| Parity | EVEN and ODD tried at 4800 |
| S1 DIP switches | All 4 combinations (OFF/OFF, ON/OFF, OFF/ON, ON/ON) |
| ENC2 rotary switch | Visually confirmed on `0` |
| Passive listen (`dummy_receiver`) | No bytes at any speed |
| Direct listen on X, then on Y (no transceiver) | No bytes at 1200/2400/4800/9600 |
| Heat pump running / stopped | No difference |

**Systematic result**: the TX frames left perfectly formed
(`AA C0 00 00 00 00 00 00 00 00 00 00 00 3F 01 55` — preamble 0xAA, QUERY command,
complement 0x3F, CRC, prologue 0x55). The only thing ever received was **their own echo**
(normal in half-duplex) — never the 32-byte response an XYE slave must send. Final log:

```
Address scan found no unit in 0x00-0x3F; resuming polls at 0x00
```

## Multimeter readings (module fully disconnected, unit powered)

| Measurement | Value |
|---|---|
| `5V` → `E` | **5.0 V** (the port is powered) |
| `E` → `Y` | **0.0 V** |
| `E` → `X` | **1.6 V** (static, never moves) |

An idle RS-485 bus sits at ~2.5 V symmetric on A and B. An idle TTL UART holds its TX
line at 5 V. This is neither. The data lines are simply not driven.

## Conclusion, and why it's plausible

CN403 is **physically present** — the PCB is shared across the whole MWMA/MWMB range —
but the **firmware of this mono-zone wall-mounted variant does not implement the slave
role** on the bus. The connector is a vestige of the platform, not a feature of the
product.

Two external observations corroborate:

1. In the Home Assistant thread
   ["Midea A/C via local XYE"](https://community.home-assistant.io/t/midea-a-c-via-local-xye/857679)
   (~12 pages), **every** documented success is a **ducted unit / air handler**
   (Cooper&Hunter CH-36AHU, Mr Cool AHU, Midea EVOX ducted, Actron Air, Panasonic-Midea
   ducted, ACiQ concealed-duct…). **Not one residential wall head.** One multi-zone user
   even writes that he drives his wall heads with USB dongles and reserves the XYE bus
   for his ducted AHU.
2. The compatibility list of the **Sinopé HP6000ZB-MA** interface cites, for Lennox, the
   **MWCB / MWHB / MWMC** series — the **MWMB is absent**.

## The ten-minute check (do this before anything else)

> Multimeter in DC, unit powered, nothing connected to the port.
> Measure between ground (`E`) and each data line.
>
> - ~2.5 V symmetric on both → live RS-485 bus, try `midea_xye`
> - ~5 V steady on one line → TTL UART, try a dongle or the `midea` component
> - 0 V and a frozen intermediate value → **port inert — switch to the
>   [CN301 method](finding-the-bus.md)**

That check is the whole lesson of this page. The rest of the repo is what happens after
you stop knocking on a dead door: [finding-the-bus.md](finding-the-bus.md).
