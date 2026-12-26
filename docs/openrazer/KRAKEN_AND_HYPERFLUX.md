# Kraken V4 Pro and HyperFlux V2: what we can add

Protocol notes for OpenRazer developers, from USB captures of Synapse 4 and tests on Linux with one unit of each device.

**Others came first, and this document completes their work:**

- Kraken V4 Pro: [openrazer#2965](https://github.com/openrazer/openrazer/issues/2965) and [RGBLizard/razer-kraken-v4-pro-linux](https://github.com/RGBLizard/razer-kraken-v4-pro-linux) already cover framing, equalizer, haptics, sidetone, balance, lighting and image upload.
- HyperFlux V2: [HyperFlux Next V2](https://github.com/hyperflux-next/hyperflux-next-v2) already connects paired devices to OpenRazer.

Each item has a status:

| Status | Meaning |
| --- | --- |
| **SEEN** | We saw the effect on the device, from Linux |
| **CAPTURE** | Read from a capture of Synapse; effect not confirmed from Linux |
| **GUESS** | Deduced, never observed |

Bytes are in hexadecimal. `NN` is a variable value.

## 1. Kraken V4 Pro (`1532:0568`)

All reports are 64 bytes, on interface 4. Report ID `02` carries commands and `0A` carries images.

### 1.1 What is new here

| Feature | Status |
| --- | --- |
| Screen language upload | SEEN |
| Emote upload, still image | SEEN |
| Emote upload, animated | CAPTURE |
| Audio meter options | SEEN |
| LED lighting from Linux | SEEN |
| Position of the nine LED zones | CAPTURE, matched with a video |
| Banner text and options | CAPTURE |
| System information screen: layout, images and live values | CAPTURE, does not appear on Linux |
| Track title on the audio meter | CAPTURE, does not appear on Linux |
| Screensaver values | CAPTURE, one value is a GUESS |

### 1.2 Lighting

**Frame.** `02 00 60 00 00 00 21 0F 03 80 00 00 00 00 08`, then nine RGB triples, with the XOR of bytes 0 to 61 in byte 62.

**Zones.** Zone *n* drives LED *n* on the left earcup and its mirror image on the right one. On the left earcup, going clockwise: 0 top, 1 top right, 2 right (upper), 3 right (lower), 4 bottom right, 5 bottom left, 6 left (lower), 7 left, 8 top left. RGBLizard describes eight distinct triples with the ninth repeating the second. We placed nine LEDs from our video, so this point needs a second check.

**Status: SEEN.** The LEDs light up from Linux on our unit since 26 December 2026.

**Why they stayed dark before.** The hub acknowledged our frames but nothing lit up. RGBLizard's captures pointed to two mistakes on our side:

1. We never entered driver mode. Synapse sends this once at start-up, before the frames:

   ```
   02 00 60 00 00 00 02 0F 10 80 01        take control of the lighting   [62] = FE
   02 00 60 00 00 00 02 00 04 00 03        device mode 3 (driver)         [62] = 67
   02 00 60 00 00 00 05 00 00 80 C0 00 01 08   effect 8 (host frames)     [62] = 2E
   ```

2. Our profiles sent `C3 00`, which we had read as "turn off with the screen". It is the main LED switch: `C3 00 01 01` turns the LEDs on.

With both corrected, `tools/kraken_light_test.py` lights the LEDs. We fixed them together, so we do not know whether each one is enough to keep the LEDs dark. The `--no-mode` option of the tool leaves out driver mode, for comparison.

**Take control only once (SEEN).** Sending these three commands while already in control makes the LEDs go dark and blink twice, for about 4 seconds. Read the mode first (`00 84`) and send them again only when control was lost. On our unit the effect (`40`) still reads `0C` after we set `08`, although our frames are shown, so it is not a reliable sign.

### 1.3 Haptics checksum

RGBLizard's notes place the haptics checksum in byte 62. In our captures **and in theirs**, it is in **byte 45**, and byte 62 is zero:

```
02 00 60 00 00 00 25 16 5F 80 8C 24 01 00 ... [45] = 4F ... [62] = 00
```

Its value is minus the sum of bytes 10 to 44, modulo 256.

### 1.4 Home screen modes

`17 02 MODE options`, then `17 0D MODE`. These commands have no checksum. Byte 6 is the number of bytes after the command number.

| Mode | Screen | Options |
| --- | --- | --- |
| 0 | Animation | Model number |
| 1 | Image | Model number |
| 2 | Banner | `IMAGE_ON POSITION SCROLL PICTURE` |
| 3 | Headset status | None |
| 4 | Emote | None; the emote is uploaded first |
| 5 | Audio meter | `METER_ON STYLE MEDIA_ON POSITION` |
| 6 | System information | See 1.7 |
| 7 | Off | Only `17 0D 07` |

- **Banner:** position 0 top, 1 bottom. Scroll 1 to 4 for left, right, up, down (the order is a GUESS). Picture 0 to 7, in Synapse's grid order.
- **Audio meter:** style 0 to 2; position 0 top, 1 bottom. SEEN.
- **Delays:** `17 04 01..04` is 5, 10, 15 or 20 seconds before the home screen. `17 06 01..04` is 1 to 4 minutes before dimming.
- **Screensaver:** `17 16 00 00` none, `01 01` "RAZER", `01 02` orb. `01 00` for the logo is a GUESS.

### 1.5 Images sent by the computer

Every picture uses 4 bits per pixel, left to right and top to bottom, with **the left pixel in the low nibble**. The background is level 1.

| Content | Start | Data | Size |
| --- | --- | --- | --- |
| Screen language | `0A 02` | `0A 03` | 256 × 13568 |
| Emote | `0A 04` | `0A 05` | 232 × 64 per frame |
| Banner text | `0A 0C` | `0A 0D` | 232 × 44 |
| Track title | `0A 0E` | `0A 0F` | 232 × 20, or 266 × 20 for long titles |
| System information background | `0A 10` | `0A 11` | 232 × 64 |

Data packets are `0A CMD LEN SEQ_HI SEQ_LO data`, with at most 59 (`3B`) data bytes. Wait for the acknowledgement of each packet before sending the next.

For the banner, title and system information, packet 0 holds the size and a 20-character identifier. The stream then starts at packet 1: two zero bytes, the sum of all pixel bytes on 3 bytes (big-endian), then the pixels. `17 8F TYPE INDEX` reads back the stored identifier (type 7 for the title, 8 for system information).

**Emotes** (SEEN for a still image)

1. `17 02 04` and `17 0D 04`.
2. `0A 04 00 01 NF CC CC`: number of frames, then number of packets. The answer takes 6 to 8 seconds because the hub erases the old emote.
3. Packet 0: `0A 05 3B 00 00 NF 00 00 PP` and the identifier. `PP` is `21` for a still image and `46` for an animation, probably 70 ms per frame.
4. The stream: 450 zero bytes, the pixel sum on 3 bytes, then the frames.
5. `17 02 04` and `17 0D 04` again.

### 1.6 Screen language (SEEN)

The hub does not store text. Synapse sends one large picture of 1,736,704 bytes with every label already drawn, split into 212 cells of 64 lines.

1. `02 00 60 00 00 00 00 17 85`.
2. `0A 02 00 01 72 FC 00 1A 80`: 29,436 packets and 6,784 blocks of 256 bytes. The acknowledgement `0A 82 02 01 72 FC 00 1A 80` takes about 9 seconds.
3. 29,436 packets `0A 03 LEN SEQ SEQ data`, each acknowledged with `0A 83 02 SEQ SEQ`.
4. `17 05 00` for English, `17 05 01` for another language.

A transfer takes about 5 minutes. We used it to put a French interface on the headset. Synapse's own picture belongs to Razer, so it is not included here.

### 1.7 System information (CAPTURE)

**Layout:** `17 02 06`, three slide bytes (high and low nibble are the left and right values, 0 is empty), the interval in seconds, `00 00`, then six `X Y` positions.

**Values:** `17 09` once per second, with eight records of five bytes:

```
01 cpu% 00 00 00    02 00 cpu°C 00 00    03 gpu% 00 00 00    04 00 gpu°C 00 00
05 mem% 00 00 00    06 00 00 00 00       07 hour min sec 02  08 battery% 00 00 00
```

Labels and the date are part of the background pictures. The hub only draws the numbers.

### 1.8 Open problems

- **System information and track titles never appear from Linux.** Every packet is acknowledged and the identifiers read back correctly. We never switched the hub to driver mode, so that is the next thing to test.
- **Knob events:** on two Linux computers, our hub stopped sending volume events on interface 3, although the knob still changes the volume. The same hub works on a clean Windows installation. RGBLizard reports normal events, so this may be specific to our unit.

## 2. HyperFlux V2 (`1532:00cf`)

Standard 90-byte Razer feature reports. The top bit of the transaction ID selects the device: clear for the mouse, set for the keyboard.

HyperFlux Next V2 already handles lighting, battery, DPI and polling rate. These points may add to it. Our mouse is a Basilisk V3 Pro (`00AB`) and our keyboard a DeathStalker V2 Pro (`0290`).

| Class | Command | Arguments | Meaning | Status |
| --- | --- | --- | --- | --- |
| `07` | `12` | `NN` | Set the charge limit: bit 7 is on/off, bits 0 to 6 the percentage. `D0` is on at 80 % | CAPTURE |
| `07` | `92` | `00` | Read the charge limit | CAPTURE |
| `07` | `84` | `00 00` | Second byte: 0 off the mat, 1 charging, **6 charging paused by the limit** | CAPTURE |
| `00` | `46` | `01` | Search for devices to pair, once per channel | CAPTURE |
| `00` | `41` | `01 PID_HI PID_LO` | Pair | CAPTURE |
| `00` | `42` | `PID_HI PID_LO` | Unpair | CAPTURE |
| `00` | `BF` | 80 bytes | List paired devices; `FFFF` is an empty slot | CAPTURE |

- **Charge limit:** HyperFlux Next V2 currently allows it on the Basilisk V3 Pro 35K only. Synapse also sends it with our Basilisk V3 Pro.
- **Pairing events** arrive on interface 1: `xx 37 01` searching, `xx 37 02 COUNT` followed by the PIDs when finished, `xx 36 01` and `xx 36 02` when pairing starts and ends, `05 09 03 INDEX` connected, `05 09 02 INDEX` disconnected.
- **Mouse LED order** (class `0F`, command `03`, 13 LEDs, SEEN): 0 logo, 1 wheel, 2 to 4 left side from top to bottom, 5 to 9 bottom from left to right, 10 to 12 right side from bottom to top.
- **The mat itself has no LED.** The 6 × 22 frames in a capture belong to the keyboard.
- **After sleep or screen lock,** the devices leave custom frame mode. Lumen Control requests it again every 5 seconds.

## 3. How we can help

- Test patches on a Kraken V4 Pro, a HyperFlux V2, a Basilisk V3 Pro and a DeathStalker V2 Pro.
- Provide the original captures on request, after removing serial numbers.
- Reuse our code: it is GPL-2.0-or-later, in `src/rc_kraken*.py` and `src/rc_hyperflux*.py`, with byte-level tests in `tests/`.

For the Kraken, a maintainer said in #2965 that the current driver and daemon structure is preferred for now, and that an open pull request already covers part of this 64-byte protocol. We would follow that direction.
