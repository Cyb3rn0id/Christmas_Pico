![Christmas 2026 — project header](images/header.jpg)

# Happy New Year / Christmas - Raspberry Pi Pico

A small Christmas/Happy New Year-themed display project powered by a Raspberry Pi Pico (RP2040) and written in MicroPython.

The project brings together an animated ASCII-art Christmas tree, flashing coloured lights, falling snow, multilingual Christmas or Happy New Year greetings and background music played from a SD card through an I²S audio amplifier.

## Features

- Animated ASCII-art Christmas tree with independently blinking coloured lights.
- Falling snow with randomly generated snowflakes.
- **75 Christmas or Happy New Year greetings** in different languages and native writing systems, displayed cyclically.
- Configurable kind of greetings: Merry Christmar OR Happy New Year
- Configurable greeting interval and second line of text (default: `2027ss`).
- Automatic discovery and sequential playback of WAV music files from microSD.
- Optional repeated playback of the entire playlist.
- Volume adjustable from 0 to 100%, either in software or through an analogue potentiometer.
- Automatic SD initialisation retries after a cold start.
- Continued animation if the SD card or audio playback is unavailable.
- Centralised GPIO assignments
- Diagnostic messages on REPL console
- Self-contained MicroPython application: no external display drivers, font files or logo files are required.

## Bill of materials

| Qty         | Component                       | Specification / notes                                                               |
| -----------:| ------------------------------- | ----------------------------------------------------------------------------------- |
| 1           | Raspberry Pi Pico               | RP2040 microcontroller, with MicroPython installed                                  |
| 1           | ILI9341 TFT display             | 3.2-inch SPI module, 240 × 320 pixels, with microSD slot and 3.3 V-compatible logic |
| 1           | MAX98357A amplifier             | I²S mono Class-D audio amplifier breakout                                           |
| 1           | Loudspeaker                     | 4–8 Ω, e.g. 3 W                                                                     |
| 1           | SD card                         | FAT32 formatted, with compatible PCM WAV files loaded on                            |
| 1           | Resistor                        | 220 Ω, 1/4 W, for the display backlight                                             |
| 1           | Potentiometer                   | 10 kΩ linear, optional analogue volume control                                      |
| 1           | Micro-USB cable                 | For programming and power                                                           |
| 1           | 5 V USB power source            | With sufficient current for the complete assembly                                   |
| As required | Jumper wires                    | For electrical connections between the modules                                      |
| Optional    | Breadboard or prototyping board | For assembly                                                                        |

## Wiring diagram

![Complete wiring diagram](images/schematic.png)

The following connections correspond to the default GPIO definitions in `main.py` and the hardware used in this project.

### ILI9341 TFT display

| Display pin                     | Raspberry Pi Pico connection             | Physical pin |
| ------------------------------- | ---------------------------------------- | ------------:|
| VCC                             | 3V3(OUT) — 3.3 V                         | 36           |
| GND                             | GND                                      | 23           |
| CS                              | GP17                                     | 22           |
| RESET / RST                     | GP14                                     | 19           |
| DC / RS                         | GP15                                     | 20           |
| SDI / MOSI                      | GP19                                     | 25           |
| SCK / CLK                       | GP18                                     | 24           |
| LED / BL                        | 3V3(OUT) through a 220 Ω series resistor | 36           |
| SDO / MISO                      | Not connected                            | —            |
| T_IRQ, T_DO, T_DIN, T_CS, T_CLK | Not connected (touch interface unused)   | —            |

The VCC and LED connections above are specific to the display module used in this build. Check the supply and backlight requirements of a different breakout before connecting it.

### SD card slot

| SD pin      | Raspberry Pi Pico connection           | Physical pin |
| ----------- | -------------------------------------- | ------------:|
| SD_CS       | GP13                                   | 17           |
| SD_MISO     | GP16                                   | 21           |
| SD_MOSI     | GP19                                   | 25           |
| SD_SCK      | GP18                                   | 24           |
| Power / GND | Are already supplied by the TFT module | —            |

The display and SD slot share the SPI0 clock and MOSI lines. Each device has its own chip-select signal so that the Pico can communicate with them independently.

### MAX98357A I²S audio amplifier

| Amplifier pin    | Raspberry Pi Pico connection  | Physical pin |
| ---------------- | ----------------------------- | ------------:|
| VIN              | VBUS — 5 V when USB-powered   | 40           |
| GND              | GND                           | 18           |
| BCLK             | GP10                          | 14           |
| LRC / LRCLK / WS | GP11                          | 15           |
| DIN              | GP12                          | 16           |
| GAIN             | Not connected (board default) | —            |
| SD (shutdown)    | Not connected (board default) | —            |
| SPK+             | Loudspeaker positive terminal | —            |
| SPK−             | Loudspeaker negative terminal | —            |

Connect the speaker **only** between SPK+ and SPK−. Neither speaker output should be connected to ground. Ensure the USB supply can support the amplifier's current requirements; if a separate amplifier supply is used, connect its ground to the Pico ground.

### Optional volume potentiometer

| Potentiometer terminal  | Raspberry Pi Pico connection | Physical pin |
| ----------------------- | ---------------------------- | ------------:|
| High terminal           | 3V3(OUT) — 3.3 V             | 36           |
| Centre terminal (wiper) | GP26 / ADC0                  | 31           |
| Low terminal            | AGND                         | 33           |

The potentiometer acts as a voltage divider. Use only 3.3 V for the analogue input, never 5 V. Swap the two outer terminals if turning clockwise decreases the volume.

**GPIO numbers are not physical header pin numbers.** The configuration in `main.py` uses GPIO numbers, tables here in readme uses the physical number.

## Installation

1. Install a Raspberry Pi Pico MicroPython firmware build that supports `machine.I2S`
2. Connect the hardware according to the wiring diagram and connection tables.
3. Format an SD card as FAT32 and copy one or more compatible WAV files to its root directory.
4. Insert the SD card into the TFT module's card slot.
5. Connect the Pico to your computer using a data-capable USB cable.
6. Using Thonny or another MicroPython file-transfer tool, copy the project scripts to the Pico as `main.py` `greetings_christmas.py` and `greetings_new_year.py`
7. Disconnect and reconnect power, or reset the Pico to start the application.

The SD card is mounted at `/sd` in read-only mode. 

## Configuration

All GPIO and user-adjustable settings are grouped near the beginning of `main.py`.

### Display and animation

| Parameter                  | Default      | Description                                                                        |
| -------------------------- | ------------ | ---------------------------------------------------------------------------------- |
| `LANGUAGE_INTERVAL_MS`     | `1600`       | Duration of each translated greeting in milliseconds                               |
| `NEW_YEAR_MODE`            | `True`       | `True`: shows Happy New Year Greetings<br/>`False`: show Merry Christmas Greetings |
| `SECOND_ROW`               | `"2027"`     | Fixed text below the rotating greetings                                            |
| `STARTUP_LOGO_DURATION_MS` | `2500`       | Duration of the startup logo; set to 0 to disable it                               |
| `SNOW_COUNT`               | `42`         | Number of simultaneous snowflakes                                                  |
| `FRAME_PAUSE`              | `15`         | Delay after each complete display refresh, in milliseconds                         |
| `SPI_HZ`                   | `20_000_000` | SPI operating clock in hertz                                                       |

The second row is centred automatically. Strings of up to 15 ASCII characters are rendered at double size, strings of 16–30 characters are rendered at normal size, and longer strings are truncated. Use an empty string to hide the second row.

### Music and volume

| Parameter                  | Default | Description                                                                                                                                  |
| -------------------------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `MUSIC_ENABLED`            | `True`  | Enables background music                                                                                                                     |
| `MUSIC_DIRECTORY`          | `"/sd"` | Directory scanned for WAV files                                                                                                              |
| `MUSIC_LOOP`               | `True`  | Repeats the complete playlist                                                                                                                |
| `VOLUME_USE_POTENTIOMETER` | `True`  | `True`: Adjust volume through a potentiometer on `PIN_VOLUME_POT` gpio<br/>`False`: no potentiometer, volume fixed at `MUSIC_VOLUME` percent |
| `MUSIC_VOLUME`             | `100`   | Fixed volume from 0 to 100%, when the potentiometer is disabled                                                                              |
| `PIN_VOLUME_POT`           | `26`    | GPIO used for the volume potentiometer (ADC0)                                                                                                |

For a fixed volume of 40%:

```python
VOLUME_USE_POTENTIOMETER = False
MUSIC_VOLUME = 40
```

To enable the physical volume control:

```python
VOLUME_USE_POTENTIOMETER = True
PIN_VOLUME_POT = 26
```

If a different analogue pin is needed, the standard Pico exposes GP26, GP27 and GP28 for external ADC inputs. Change the physical wiring accordingly.

### SD initialisation

| Parameter                | Default   | Description                                       |
| ------------------------ | --------- | ------------------------------------------------- |
| `SD_STARTUP_DELAY_MS`    | `750`     | Initial power stabilisation delay                 |
| `SD_INIT_HZ`             | `250_000` | Low-speed SPI clock during SD initialisation      |
| `SD_INIT_ATTEMPTS`       | `3`       | Maximum full initialisation and mount attempts    |
| `SD_RETRY_DELAY_MS`      | `500`     | Delay between attempts                            |
| `SD_CMD0_ATTEMPTS`       | `10`      | Reset-command attempts within each initialisation |
| `SD_CMD0_RETRY_DELAY_MS` | `20`      | Delay between reset-command attempts              |

The card is initialised before the display to improve reliability when the Pico is powered on from a completely cold state.

## Supported audio files

The built-in player supports:

- RIFF/WAVE files with uncompressed PCM audio.
- One channel (mono).
- Signed 16-bit samples.
- Sample rates from 8,000 to 48,000 Hz.

A sample rate of 22,050 Hz is a sensible starting point for background music.

Files ending in `.wav` (case-insensitive) are discovered automatically and played in case-insensitive alphabetical order. Subdirectories are not scanned recursively. If one file is incompatible, the player attempts to continue to the next playable track.

For example, to convert an existing audio file that you are authorised to use with FFmpeg:

```bash
ffmpeg -i input.mp3 -ac 1 -ar 22050 -c:a pcm_s16le output.wav
```

MP3 and Commodore 64 SID files cannot be played directly by this application. Convert authorised recordings to compatible WAV files before copying them to the microSD card.

## How it works

The display is updated in 32-row framebuffer bands. This requires approximately 15 KiB of pixel buffer memory rather than approximately 150 KiB for a full 240 × 320 RGB565 framebuffer.

The Christmas tree is drawn using ASCII characters, while the multilingual greetings and startup logo use embedded monochrome bitmaps. This allows different writing systems to be displayed without installing additional fonts.

Music is streamed from the SD card using non-blocking I²S. The audio player is serviced between display band updates so the animation and music can run together. Volume control scales the PCM samples before sending them to the amplifier.

## Troubleshooting

| Symptom                           | Things to check                                                                                                                                   |
| --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| Display remains blank             | Check VCC, GND, backlight, CS, RESET, DC and SPI wiring.                                                                                          |
| Red and blue are swapped          | Try changing `MADCTL` from `0x48` to `0x40`.                                                                                                      |
| microSD card is not detected      | Check FAT32 formatting and all four dedicated SD signals. Consider increasing `SD_STARTUP_DELAY_MS` or `SD_RETRY_DELAY_MS`.                       |
| Display communication is unstable | Check wire lengths and SPI connections; try reducing `SPI_HZ` to `10_000_000`.                                                                    |
| No music                          | Check the audio connections, WAV format, `MUSIC_ENABLED` and volume settings. Inspect the English diagnostic messages in the MicroPython console. |
| Volume control does not respond   | Set `VOLUME_USE_POTENTIOMETER = True` and confirm the wiper is connected to the selected ADC input.                                               |

## Repository structure

```text
.
├── main.py
├── readme.md
└── images/
    ├── header.jpg
    └── schematic.png
```

The two images are used by this README only. The Pico requires just `main.py`; the audio files reside on the microSD card.

---

**CYB3rn0id solutions** — Christmas 2026
