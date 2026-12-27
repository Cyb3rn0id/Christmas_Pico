# =============================================================================
# CHRISTMAS 2026 by CyB3rn0id - Raspberry Pi Pico (RP2040)
# tested with MicroPython v1.28.0
# ILI9341 SPI TFT (240 x 320), microSD and MAX98357A I2S audio amplifier
# =============================================================================
# This program draws an animated ASCII Christmas tree, flashing coloured lights,
# falling snow and 75 greetings in their native scripts. It optionally plays a
# mono PCM WAV file from a microSD card while the animation continues.
#
# REQUIREMENTS
#   - Raspberry Pi Pico with MicroPython, including machine.I2S.
#   - ILI9341 SPI display (240 x 320), with a compatible 3.3 V logic interface.
#   - FAT32 SD card containing one or more PCM WAV files.
#   - MAX98357A I2S amplifier and a compatible loudspeaker.
#   - Optional 10 kOhm linear potentiometer for analogue volume control.
#   - greetings_christmas.py or greetings_new_year.py (copy both to switch modes).
#   - No additional Python driver, font or logo image files are required.
#   - This is a WAV player, not a SID emulator.
#
# DEFAULT CONNECTION TABLE (GPIO numbers are NOT physical pin numbers)
# +-------------------+----------------------+----------------+--------------+
# | Device            | Signal / pin         | Pico GPIO/rail | Physical pin |
# +-------------------+----------------------+----------------+--------------+
# | ILI9341 TFT       | VCC                  | Module spec.*  | See below    |
# | ILI9341 TFT       | GND                  | GND            | 23           |
# | ILI9341 TFT       | CS                   | GP17           | 22           |
# | ILI9341 TFT       | RESET / RST          | GP14           | 19           |
# | ILI9341 TFT       | DC / RS              | GP15           | 20           |
# | ILI9341 TFT       | SDI / MOSI           | GP19           | 25           |
# | ILI9341 TFT       | SCK / CLK            | GP18           | 24           |
# | ILI9341 TFT       | SDO / MISO           | Not required   | -            |
# | ILI9341 TFT       | LED / BL             | Module spec.*  | See below    |
# +-------------------+----------------------+----------------+--------------+
# | SD slot           | SD_CS                | GP13           | 17           |
# | SD slot           | SD_MISO / DO         | GP16           | 21           |
# | SD slot           | SD_MOSI / DI         | GP19           | 25           |
# | SD slot           | SD_SCK / CLK         | GP18           | 24           |
# | SD slot           | Power / GND          | Via TFT module | See below    |
# +-------------------+----------------------+----------------+--------------+
# | MAX98357A         | BCLK / BCK           | GP10           | 14           |
# | MAX98357A         | LRC / LRCLK / WS     | GP11           | 15           |
# | MAX98357A         | DIN                  | GP12           | 16           |
# | MAX98357A         | GND                  | GND            | 18           |
# | MAX98357A         | VIN                  | VBUS (5 V)**   | 40           |
# | MAX98357A         | SPK+ / SPK-          | Speaker only   | -            |
# +-------------------+----------------------+----------------+--------------+
# | Potentiometer     | High terminal        | 3V3(OUT)       | 36           |
# | Potentiometer     | Wiper (centre pin)   | GP26 / ADC0    | 31           |
# | Potentiometer     | Low terminal         | AGND           | 33           |
# +-------------------+----------------------+----------------+--------------+
#
# * TFT VCC and LED power depend on the exact breakout board. If the board
#   specifies 3.3 V power, 3V3(OUT) is physical pin 36; if it accepts 5 V,
#   VBUS is physical pin 40 when USB-powered. Check the actual board's power
#   and backlight requirements, and never apply 5 V to Pico GPIO inputs.
#   The SD slot is assumed to be powered by the TFT breakout board.
# ** VBUS is available when the Pico is USB-powered. Use a suitable 5 V
#    supply if needed, with a common ground and sufficient current capacity.
#    The speaker is connected between SPK+ and SPK-; neither is grounded.
#    Leave MAX98357A gain/shutdown pins at their board-specific defaults.
# Optional volume potentiometer: use a 10 kOhm linear potentiometer wired as a
# voltage divider between 3V3(OUT) and AGND, with its wiper on the selected ADC.
# The ADC input range is 0-3.3 V; NEVER connect the potentiometer to 5 V.
# Reverse the two outer terminals if turning clockwise lowers the volume.
# The potentiometer is not required when VOLUME_USE_POTENTIOMETER is False.
#
# The table above reflects the default GPIO configuration. If you change the
# assignments below, adjust the physical wiring accordingly.
#
# BUS SHARING
#   SPI0: TFT and microSD share GP18 (clock) and GP19 (MOSI).
#   GP16 receives microSD data. Each device has its own active-low CS.
#   I2S: audio uses GP10/GP11/GP12 independently of the SPI bus.
#
# INSTALLATION
#   Save this file as main.py on the Pico, together with greetings_christmas.py
#   and greetings_new_year.py. Set NEW_YEAR_MODE to select the greeting set.
#   Place WAV files in the root of the FAT32 SD card.
#   The card is mounted at /sd in read-only mode.
#   Compatible WAV files are played in case-insensitive alphabetical order.
#   If the card or audio hardware is unavailable, the animation can still run.
# =============================================================================

from machine import Pin, SPI
import framebuf
import micropython
import random
from binascii import a2b_base64
from time import sleep_ms, ticks_ms, ticks_diff

# ----------------------- GPIO and peripheral configuration ------------------
# Use GPIO numbers (GPxx), NOT physical header pin numbers.
# All pin assignments are defined here; no GPIO numbers are hard-coded below.
#
# Shared SPI bus (ILI9341 TFT and microSD card):
# Select an SPI controller and a valid set of RP2040 SPI alternate-function pins.
SPI_ID = 0
PIN_SPI_SCK = 18
PIN_SPI_MOSI = 19
PIN_SPI_MISO = 16

# ILI9341 TFT control pins:
PIN_TFT_CS = 17
PIN_TFT_DC = 15
PIN_TFT_RST = 14

# microSD chip select (must be different from the TFT chip select):
PIN_SD_CS = 13

# MAX98357A I2S audio interface:
# On RP2040, the WS/LRC pin must be the GPIO immediately after BCLK.
I2S_ID = 0
PIN_I2S_BCLK = 10
PIN_I2S_LRC = 11
PIN_I2S_DIN = 12

# Optional analogue volume control:
# Pico exposes GP26 (ADC0, physical pin 31), GP27 (ADC1, pin 32),
# and GP28 (ADC2, pin 34). GP29 is connected internally to VSYS sensing.
# Choose one free ADC-capable GPIO; use the GPIO number, not the physical pin.
PIN_VOLUME_POT = 26

# ----------------------- User-adjustable configuration ----------------------
# Display size in portrait orientation and height of each framebuffer band.
WIDTH, HEIGHT = 240, 320
BAND = 32
SPI_HZ = 20_000_000  # Reduce to 10_000_000 if SPI communication is unstable.
# microSD cold-start timing and bounded retry settings:
SD_STARTUP_DELAY_MS = 750  # Wait for the card supply to stabilise.
SD_INIT_HZ = 250_000       # SD initialisation clock (100-400 kHz).
SD_INIT_ATTEMPTS = 3       # Total attempts to initialise and mount the card.
SD_RETRY_DELAY_MS = 500    # Pause between complete initialisation attempts.
SD_CMD0_ATTEMPTS = 10      # Reset-command attempts within each initialisation.
SD_CMD0_RETRY_DELAY_MS = 20
MADCTL = 0x48       # Portrait; BGR colour order. Try 0x40 if red and blue are swapped.
INVERT = False      # Set True only if the specific panel requires inversion.
# Number of simultaneous snowflakes.
SNOW_COUNT = 42
LANGUAGE_INTERVAL_MS = 1600  # Duration of each greeting in milliseconds.
# Select the greeting set: False = Christmas; True = New Year.
# Keep both greeting modules in the Pico filesystem, alongside main.py.
NEW_YEAR_MODE = True
# Fixed text below the rotating greeting; use ASCII characters or "" to hide it.
SECOND_ROW = "2027"
# Duration of the startup logo after the complete splash screen is drawn.
# Set to 0 to skip the splash screen entirely.
STARTUP_LOGO_DURATION_MS = 2000
FRAME_PAUSE = 15    # Delay between complete display refreshes, in milliseconds.
# Optional audio settings: disable playback without changing the wiring.
MUSIC_ENABLED = True
# Directory containing WAV PCM mono 16-bit files; /sd is the card root.
MUSIC_DIRECTORY = "/sd"
# True: repeat the entire playlist; False: stop after its last playable file.
MUSIC_LOOP = True
# True: use the analogue potentiometer; False: use the fixed value below.
VOLUME_USE_POTENTIOMETER = True
MUSIC_VOLUME = 100  # Fixed linear PCM amplitude: 0 = mute, 100 = original level.
MUSIC_BUFFER_BYTES = 32768  # Internal I2S/DMA audio buffer capacity, in bytes.

# Prepare the second row to fit the display: prefer double-size text,
# use normal size for longer strings, and trim any characters beyond the width.
SECOND_ROW_TEXT = SECOND_ROW[:WIDTH // 8]
SECOND_ROW_SCALE = 2 if len(SECOND_ROW_TEXT) * 16 <= WIDTH else 1
SECOND_ROW_Y = 290 + (16 - 8 * SECOND_ROW_SCALE) // 2

# ------------------------------ Greeting set --------------------------------
# Import only the selected module to avoid keeping both bitmap arrays in RAM.
try:
    if NEW_YEAR_MODE:
        from greetings_new_year import GREETINGS
    else:
        from greetings_christmas import GREETINGS
except ImportError as e:
    # Explain a missing or invalid module before stopping startup.
    print("Unable to load the selected greetings module:", e)
    print("Copy greetings_christmas.py and greetings_new_year.py to the Pico.")
    raise

# --------------------------- Hardware interfaces -----------------------------
# Deselect both SPI devices before configuring the shared SPI bus.
cs = Pin(PIN_TFT_CS, Pin.OUT, value=1)
sd_cs = Pin(PIN_SD_CS, Pin.OUT, value=1)
spi = SPI(SPI_ID, baudrate=SPI_HZ, polarity=0, phase=0,
          sck=Pin(PIN_SPI_SCK), mosi=Pin(PIN_SPI_MOSI),
          miso=Pin(PIN_SPI_MISO))
dc = Pin(PIN_TFT_DC, Pin.OUT, value=1)
rst = Pin(PIN_TFT_RST, Pin.OUT, value=1)


# Send an ILI9341 command byte and optional parameter bytes over SPI.
# Why: Control DC and CS explicitly so the TFT distinguishes commands from data.
def command(cmd, data=b''):
    cs(0)
    dc(0)
    spi.write(bytes((cmd,)))
    if data:
        dc(1)
        spi.write(data)
    cs(1)


# Reset and configure the ILI9341 power, gamma, pixel format and orientation.
# Why: A known hardware state makes display startup and portrait drawing predictable.
def init_display():
    rst(1)
    sleep_ms(10)
    rst(0)
    sleep_ms(30)
    rst(1)
    sleep_ms(150)
    command(0x01)  # Software reset
    sleep_ms(150)
    # Controller-specific power, timing, pixel-format and gamma registers.
    settings = (
        (0xEF, b'\x03\x80\x02'),
        (0xCF, b'\x00\xC1\x30'),
        (0xED, b'\x64\x03\x12\x81'),
        (0xE8, b'\x85\x00\x78'),
        (0xCB, b'\x39\x2C\x00\x34\x02'),
        (0xF7, b'\x20'),
        (0xEA, b'\x00\x00'),
        (0xC0, b'\x23'),
        (0xC1, b'\x10'),
        (0xC5, b'\x3E\x28'),
        (0xC7, b'\x86'),
        (0x36, bytes((MADCTL,))),
        (0x3A, b'\x55'),  # RGB565, 16 bit per pixel
        (0xB1, b'\x00\x18'),
        (0xB6, b'\x08\x82\x27'),
        (0xF2, b'\x00'),
        (0x26, b'\x01'),
        (0xE0, b'\x0F\x31\x2B\x0C\x0E\x08\x4E\xF1\x37\x07\x10\x03\x0E\x09\x00'),
        (0xE1, b'\x00\x0E\x14\x03\x11\x07\x31\xC1\x48\x08\x0F\x0C\x31\x36\x0F'),
    )
    for cmd, data in settings:
        command(cmd, data)
    command(0x21 if INVERT else 0x20)
    command(0x11)  # Sleep out
    sleep_ms(150)
    command(0x29)  # Display on
    sleep_ms(20)


# Set the TFT address window and transfer one full-width, 32-row pixel band.
# Why: Band transfers avoid allocating an entire screen buffer in Pico RAM.
def show_band(y, data):
    last = y + BAND - 1
    # 0x2A: column window; 0x2B: page window; 0x2C: memory write.
    command(0x2A, bytes((0, 0, (WIDTH-1) >> 8, (WIDTH-1) & 255)))
    command(0x2B, bytes((y >> 8, y & 255, last >> 8, last & 255)))
    command(0x2C)
    cs(0)
    dc(1)
    spi.write(data)
    cs(1)


# Convert three 8-bit RGB components into a byte-swapped RGB565 colour.
# Why: Match the TFT wire byte order while using MicroPython framebuf drawing methods.
def rgb(r, g, b):
    # framebuf stores RGB565 values in little-endian byte order;
    # the ILI9341 expects the most significant byte first.
    v = ((r & 248) << 8) | ((g & 252) << 3) | (b >> 3)
    return ((v & 255) << 8) | (v >> 8)


# ----------------------------- Colour palette -------------------------------
NIGHT = rgb(4, 12, 32)
GREEN = rgb(50, 210, 105)
GREEN2 = rgb(19, 143, 75)
GOLD = rgb(255, 216, 103)
WHITE = rgb(244, 250, 255)
BLUEWHITE = rgb(155, 201, 230)
BROWN = rgb(166, 100, 54)
DIM = rgb(22, 89, 49)
LIGHTS = (rgb(255, 45, 70), rgb(255, 213, 45), rgb(38, 207, 255),
          rgb(231, 95, 255), rgb(255, 145, 35))

# Only 15 KiB is allocated instead of a full 150 KiB framebuffer.
buf = bytearray(WIDTH * BAND * 2)
fb = framebuf.FrameBuffer(buf, WIDTH, BAND, framebuf.RGB565)
# Small monochrome scratch glyph used only when scaling ASCII text.
glyph = framebuf.FrameBuffer(bytearray(8), 8, 8, framebuf.MONO_HLSB)

# ASCII tree geometry: three tiers of branches.
# + sign will be changed into a light
TREE = (
    " /\\ ",
    "/^+\\",
    "/^^^+\\",
    "/^^+^^+\\",
    "/+^^^+^^+\\",
    "/__________\\",
    "/+^^^^+\\",
    "/^^+^^^+^\\",
    "/^+^^+^^^^+\\",
    "/^^^+^^^^+^^+\\",
    "/______________\\",
    "/^^+^^^+^^+\\",
    "/^+^^^^+^^^^+\\",
    "/^^+^+^^^+^^^^+\\",
    "/+^^^^+^^^^+^^^^+\\",
    "/^+^^+^^+^^^^^+^^^+\\",
    "/____________________\\",
)

# Calculate lamp positions, colours, blink periods and phase offsets.
lamps = []
for i, line in enumerate(TREE):
    x0 = (WIDTH - len(line)*8)//2
    for j, char in enumerate(line):
        # if char in "^+" and (char == "+" or (i*7+j*3) % 13 == 0):
        if char == "+":
            lamps.append((x0 + j*8, 46+i*10,
                          LIGHTS[(i+j) % len(LIGHTS)],
                          random.randrange(250, 750),
                          random.randrange(0, 1200)))

# Each mutable snowflake record stores x, y, speed, size and brightness type.
snow = []
# Generate a snowflake state: x, y, fall speed, size and brightness type.
# Why: Randomise the first frame across the sky and start later flakes at the top.
def new_flake(first=False):
    return [random.randrange(WIDTH),
            random.randrange(250) if first else 0,
            random.randrange(1, 4), random.randrange(1, 4),
            random.randrange(0, 3)]

for _ in range(SNOW_COUNT):
    snow.append(new_flake(True))


# Move each flake downwards, add sideways drift and recycle it at the bottom.
# Why: Reuse the existing list to maintain continuous snowfall with limited allocations.
def update_snow():
    for s in snow:
        s[1] += s[2]
        s[0] = (s[0] + random.randrange(-1, 2)) % WIDTH
        if s[1] >= 249:
            s[:] = new_flake()


# Draw an ASCII string at screen coordinates, optionally with enlarged glyphs.
# Why: Clip drawing to the current band; scale the 8x8 bitmap font without extra fonts.
def txt(s, x, y, color, top, scale=1):
    # Skip strings entirely outside the current screen band.
    if y+8*scale <= top or y >= top+BAND:
        return
    if scale == 1:
        fb.text(s, x, y-top, color)
        return
    # Render one glyph at a time; each lit pixel becomes a scale-by-scale square.
    for i, c in enumerate(s):
        glyph.fill(0)
        glyph.text(c, 0, 0, 1)
        for gy in range(8):
            for gx in range(8):
                if glyph.pixel(gx, gy):
                    fb.fill_rect(x+(i*8+gx)*scale, y-top+gy*scale,
                                 scale, scale, color)


# Calculate the horizontal origin of a string and delegate drawing to txt().
# Why: Keep tree branches, the star and the second row centred at any supported scale.
def centered(s, y, color, top, scale=1):
    txt(s, (WIDTH-len(s)*8*scale)//2, y, color, top, scale)


# --------------------------- Startup splash screen --------------------------
# Embedded monochrome bitmap converted from the supplied transparent white logo.
# 144 x 144 pixels, one bit per pixel, MSB first, 18 bytes per row.
STARTUP_LOGO_WIDTH = 144
STARTUP_LOGO_HEIGHT = 144
STARTUP_LOGO_BITMAP = (
    b"AAAAAAAAAAAAAAAAAAAAAAAAAf/////x/8AAAAf/D/////4AB//////4/+AAAA/+H/////+AD//////4/+AAAB/+H//////A"
    b"D//////4f/gAAB/8H//////gP//////4P/gAAD/4H//////wP//////4H/wAAH/4H//////wP//////4H/4AAP/wH//////4"
    b"f//////4D/4AAP/gH//////4f//////4B/8AAf/gH//////4f//////wB/+AA//AH//////4f+AAAAAAA//AB/+AH/gAAA/4"
    b"f+AAAAAAAf/gD/8AH/gAAA/4f+AAAAAAAP/wD/4AH/gAAA/4f+AAAAAAAP/wH/4AH/gAAA/4f+AAAAAAAH/4P/wAH/gAAA/4"
    b"f+AAAAAAAD/8P/wAH/gAAA/4f+AAAAAAAD/8f/gAH/gAAA/4f+AAAAAAAB////AAH//////4f+AAAAAAAA///+AAH//////4"
    b"f+AAAAAAAAf//+AAH//////4f+AAAAAAAAf//8AAH//////4f+AAAAAAAAP//4AAH//////4f+AAAAAAAAH//wAAH//////8"
    b"f+AAAAAAAAH//wAAH//////8f+AAAAAAAAD//gAAH//////+f+AAAAAAAAB//gAAH//////+f+AAAAAAAAB//AAAH//////+"
    b"f+AAAAAAAAA/+AAAH/gAAAf+f+AAAAAAAAAf8AAAH/gAAAf+f+AAAAAAAAAf8AAAH/gAAAf+f+AAAAAAAAAf8AAAH/gAAAf+"
    b"f+AAAAAAAAAf8AAAH/gAAAf+f+AAAAAAAAAf8AAAH/gAAAf+f+AAAAAAAAAf8AAAH/gAAAf+f+AAAAAAAAAf8AAAH/gAAAf+"
    b"f/AAAAAAAAAf8AAAH/gAAAf+f//////wAAAf8AAAH//////+f//////4AAAf8AAAH//////+f//////4AAAf8AAAH//////+"
    b"P//////4AAAf8AAAH//////8P//////4AAAf8AAAH//////8H//////4AAAf8AAAH//////4D//////4AAAf8AAAH//////w"
    b"B//////4AAAf8AAAH//////gAf/////wAAAf8AAAH/////+AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    b"AAAAAAAAAAAAAAAAAAAAAAAAAH///8AAAAAAAAAAD/gAAAP8A/////gAH/////+AD/wAAAf+D/////4AH//////AD/4AAAf+"
    b"H/////8AH//////gD/8AAAf+H/////8AH//////wD/+AAAf+P/////+AH//////wD/+AAAf+P/////+AH//////4D//AAAf+"
    b"f/////+AH//////4D//gAAf+f//////AH//////4D//wAAf+f//////AH//////4D//wAAf+f+AAAH/AH/AAAA/4D//4AAf+"
    b"f8AAAH/AH/AAAA/4D//8AAf+f8AAAH/AH/AAAA/4D//+AAf+AAAAAH/AH/AAAA/4D///AAf+AAAAAH/AH/AAAA/4D///gAf+"
    b"AAAAAH/AH/AAAA/4D///gAf+AAAAAH/AH/AAAA/4D/v/wAf+AAAAAH/AH/AAAA/4D/n/4Af+AP/////AH/AAAA/4D/n/8Af+"
    b"AP/////AH/AAAA/4D/h/+Af+AP/////AH/AAAA/4D/h/+Af+AP////+AH//////4D/g//Af+AP/////AH//////4D/gf/gf+"
    b"AP/////AH//////4D/gP/wf+AP/////gH//////4D/gP/4f+AP/////gH//////wD/gH/4f+AP/////gH//////wD/gD/8f+"
    b"AP/////wH//////gD/gB/+f+AAAAAD/wH//////AD/gA//f+AAAAAD/wH/////+AD/gA///+AAAAAD/wH/////wAD/gAf//+"
    b"AAAAAD/wH/AAf/gAD/gAP//+AAAAAD/wH/AAP/wAD/gAH//+f8AAAD/wH/AAP/wAD/gAH//+f8AAAD/wH/AAH/4AD/gAD//+"
    b"f+AAAD/wH/AAD/8AD/gAB//+f//////gH/AAB/+AD/gAA//+f//////gH/AAB//AD/gAAf/+f//////gH/AAA//gD/gAAf/+"
    b"P//////gH/AAAf/gD/gAAP/+P//////AH/AAAP/wD/gAAH/+H//////AH/AAAH/4D/gAAD/+H/////+AH/AAAH/4D/gAAB/+"
    b"D/////8AH/AAAD/4D/gAAB/+A/////4AH/AAAB/4D/gAAA/+AH///+AAH+AAAAf4D/AAAAP8AAAAAAAAAAAAAAAAAAAAAAAA"
    b"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAf////4AAAAf+AAAH/////+AB/////+AAAAf+AAAH//////g"
    b"D//////AAAAf+AAAH//////wH//////gAAAf+AAAH//////4P//////gAAAf+AAAH//////8P//////wAAAf+AAAH//////8"
    b"f//////wAAAf+AAAH//////8f//////wAAAf+AAAH//////+f//////4AAAf+AAAH//////+f+AAB//4AAAf+AAAH/AAAAf+"
    b"f+AAB//4AAAf+AAAH/AAAAf+f+AAD//4AAAf+AAAH/AAAAf+f+AAH//4AAAf+AAAH/AAAAf+f+AAf//4AAAf+AAAH/AAAAf+"
    b"f+AA///4AAAf+AAAH/AAAAf+f+AB///4AAAf+AAAH/AAAAf+f+AD///4AAAf+AAAH/AAAAf+f+AH///4AAAf+AAAH/AAAAf+"
    b"f+AP///4AAAf+AAAH/AAAAf+f+A//5/4AAAf+AAAH/AAAAf+f+B//x/4AAAf+AAAH/AAAAf+f+D//h/4AAAf+AAAH/AAAAf+"
    b"f+H//B/4AAAf+AAAH/AAAAf+f+P/+B/4AAAf+AAAH/AAAAf+f+f/4B/4AAAf+AAAH/AAAAf+f///wB/4AAAf+AAAH/AAAAf+"
    b"f///gB/4AAAf+AAAH/AAAAf+f///AB/4AAAf+AAAH/AAAAf+f//+AB/4AAAf+AAAH/AAAAf+f//8AB/4AAAf+AAAH/AAAAf+"
    b"f//wAB/4AAAf+AAAH/AAAAf+f//gAB/4AAAf+AAAH/AAAAf+f//AAB/4AAAf+AAAH/AAAAf+f/+AAB/4AAAf+AAAH/AAAAf+"
    b"f/+AAB/4AAAf+AAAH/AAAAf+f//////4AAAf+AAAH//////+f//////wAAAf+AAAH//////+f//////wAAAf+AAAH//////+"
    b"P//////wAAAf+AAAH//////8P//////wAAAf+AAAH//////8H//////gAAAf+AAAH//////4D//////AAAAf+AAAH//////w"
    b"B/////+AAAAf+AAAH//////gA/////8AAAAf+AAAH//////AAP////wAAAAP8AAAH/////8AAAAAAAAAAAAAAAAAAAAAAAAA"
)


def show_startup_logo():
    if STARTUP_LOGO_DURATION_MS <= 0:
        return

    bitmap = a2b_base64(STARTUP_LOGO_BITMAP)
    w, h = STARTUP_LOGO_WIDTH, STARTUP_LOGO_HEIGHT
    stride = (w + 7) // 8
    # Centre the complete logo and two-line wordmark as a single vertical group.
    x0 = (WIDTH - w) // 2
    title_scale, subtitle_scale = 3, 2
    logo_gap, text_gap = 16, 8
    group_height = h + logo_gap + 8 * title_scale + text_gap + 8 * subtitle_scale
    y0 = (HEIGHT - group_height) // 2
    title_y = y0 + h + logo_gap
    subtitle_y = title_y + 8 * title_scale + text_gap

    for top in range(0, HEIGHT, BAND):
        fb.fill(0)  # Black background; transparent logo pixels stay black.
        first = max(0, top - y0)
        last = min(h, top + BAND - y0)
        for y in range(first, last):
            row = y * stride
            x = 0
            # Draw consecutive white pixels as horizontal spans.
            while x < w:
                if not (bitmap[row + x // 8] & (128 >> (x % 8))):
                    x += 1
                    continue
                start = x
                x += 1
                while x < w and (bitmap[row + x // 8] & (128 >> (x % 8))):
                    x += 1
                fb.hline(x0 + start, y0 + y - top, x - start, WHITE)

        centered("CYB3rn0id", title_y, WHITE, top, title_scale)
        centered("solutions", subtitle_y, WHITE, top, subtitle_scale)
        show_band(top, buf)

    # Keep the entire splash visible for the configured duration.
    sleep_ms(STARTUP_LOGO_DURATION_MS)


# Decode only once whenever the active language changes.
# Store horizontal runs as byte triples: x, y and length.
# Decode one language bitmap and extract consecutive lit pixels per row.
# Why: Cache compact horizontal runs so rendering needs no Unicode font engine.
def greeting_runs(index):
    w, h, encoded = GREETINGS[index]
    bitmap = a2b_base64(encoded)
    stride = (w + 7) // 8
    x0 = (WIDTH - w) // 2
    # Centre the greeting vertically in the band covering screen rows 256-287.
    y0 = 272 - h // 2
    runs = bytearray()
    for y in range(h):
        x = 0
        row = y * stride
        while x < w:
            if not (bitmap[row + x//8] & (128 >> (x % 8))):
                x += 1
                continue
            start = x
            x += 1
            while x < w and (bitmap[row+x//8] & (128 >> (x % 8))):
                x += 1
            # Convert screen y to band-local y and store the horizontal span.
            runs.append(x0 + start)
            runs.append(y0 + y - 256)
            runs.append(x - start)
    return runs


# Repaint one band with the background, tree, lamps, snow, greeting and second row.
# Why: Use elapsed time for blinking and draw only the current band to save RAM.
def render(top, elapsed, runs):
    fb.fill(NIGHT)

    # Alternate the star between gold and white.
    centered('*', 18, GOLD if (elapsed//500)%2 else WHITE, top, 3)
    for i, line in enumerate(TREE):
        centered(line, 46+i*10, GREEN if i%2 else GREEN2, top)

    centered('|||', 218, BROWN, top)
    centered('|||', 228, BROWN, top)

    # Blink each lamp independently using its own timing and phase.
    for x, y, color, period, phase in lamps:
        on = ((elapsed+phase)//period)%2 == 0
        if top <= y+7 and y < top+BAND:
            # Erase the original branch character before drawing the coloured bulb.
            fb.fill_rect(x, y-top, 8, 8, NIGHT)
            txt('o', x, y, color if on else DIM, top)

    # Draw snow after the tree so flakes can pass in front of it.
    for x, y, speed, size, kind in snow:
        yy = y-top
        if -4 <= yy < BAND+4:
            c = WHITE if kind else BLUEWHITE
            if size == 1:
                fb.pixel(x, yy, c)
            elif size == 2:
                fb.fill_rect(x, yy, 2, 2, c)
            else:
                fb.hline(x-1, yy, 3, c)
                fb.vline(x, yy-1, 3, c)

    # Show the greeting and the configurable second row on separate lines.
    if top == 256:
        for i in range(0, len(runs), 3):
            fb.hline(runs[i], runs[i+1], runs[i+2], WHITE)
    if SECOND_ROW_TEXT:
        centered(SECOND_ROW_TEXT, SECOND_ROW_Y, GOLD, top, SECOND_ROW_SCALE)


# -------- Read-only SPI microSD driver on the shared TFT bus --------
# Minimal read-only block-device adapter for a microSD card using SPI.
class SDReader:
    # Initialise the card in SPI mode, determine address type and read its capacity.
    # Why: Start slowly as SD requires, then restore TFT SPI speed even if startup fails.
    def __init__(self, spi, cs):
        self.spi, self.cs = spi, cs
        self.sectors = 0
        self.addr_mult = 512
        self.cs(1)
        # SD initialisation clock must be slow; the TFT is deselected.
        try:
            init_hz = max(100_000, min(400_000, SD_INIT_HZ))
            self.spi.init(baudrate=init_hz, polarity=0, phase=0)
            for attempt in range(max(1, SD_CMD0_ATTEMPTS)):
                # Provide 128 idle clocks with CS and MOSI high before CMD0.
                self.cs(1)
                self.spi.write(b'\xff' * 16)
                if self.cmd(0, 0, 0x95) == 1:
                    break
                # Allow a slow card more time to enter SPI mode after power-up.
                sleep_ms(max(0, SD_CMD0_RETRY_DELAY_MS))
            else:
                raise OSError("SD: no response to CMD0")
            # CMD8 checks whether the card supports the newer SD protocol.
            r = self.cmd(8, 0x1aa, 0x87, extra=4)
            if isinstance(r, tuple):
                status, info = r
            else:
                status, info = r, b''
            v2 = status == 1 and len(info) == 4 and info[-2:] == b'\x01\xaa'
            if not v2 and status != 5:
                raise OSError("SD: invalid CMD8 response")
            # CMD55 + ACMD41 exits idle state; HCS requests high capacity support.
            for _ in range(250):
                self.cmd(55, 0)
                if self.cmd(41, 0x40000000 if v2 else 0) == 0:
                    break
                sleep_ms(10)
            else:
                raise OSError("SD: initialisation timed out")
            # Read OCR to distinguish block-addressed SDHC from byte-addressed SDSC.
            status, ocr = self.cmd(58, 0, extra=4)
            if status != 0:
                raise OSError("SD: OCR read failed")
            self.addr_mult = 1 if v2 and (ocr[0] & 0x40) else 512
            if self.addr_mult == 512 and self.cmd(16, 512) != 0:
                raise OSError("SD: unable to set the 512-byte block size")
            # CMD9 returns CSD (card-specific data), including the capacity fields.
            csd = bytearray(16)
            try:
                if self.cmd(9, 0, keep=True) != 0:
                    raise OSError("SD: CSD read failed")
                self.read_data(csd)
            finally:
                self.release()
            if csd[0] >> 6 == 1:
                size = ((csd[7] & 0x3f) << 16) | (csd[8] << 8) | csd[9]
                self.sectors = (size + 1) * 1024
            elif csd[0] >> 6 == 0:
                read_len = csd[5] & 15
                size = ((csd[6] & 3) << 10) | (csd[7] << 2) | (csd[8] >> 6)
                mult = ((csd[9] & 3) << 1) | (csd[10] >> 7)
                self.sectors = ((size + 1) * (1 << (mult + 2 + read_len))) // 512
            else:
                raise OSError("SD: unsupported CSD format")
        finally:
            self.cs(1)
            # Restore the normal shared SPI clock for TFT drawing and SD reading.
            self.spi.init(baudrate=SPI_HZ, polarity=0, phase=0)

    # Deselect the microSD and send eight additional idle clock pulses.
    # Why: Finish the card transaction and release the shared bus for the TFT.
    def release(self):
        self.cs(1)
        self.spi.write(b'\xff')

    # Send an SD command frame, wait for its response and optionally read extra bytes.
    # Why: Centralise SPI command framing and leave CS asserted only for a following data block.
    def cmd(self, cmd, arg, crc=0x01, extra=0, keep=False):
        self.cs(0)
        # Six-byte command: start/index, 32-bit argument, CRC/end bit.
        self.spi.write(bytes((0x40 | cmd, (arg >> 24) & 255,
                              (arg >> 16) & 255, (arg >> 8) & 255,
                              arg & 255, crc)))
        for _ in range(32):
            r = self.spi.read(1, 0xff)[0]
            # A normal R1 response begins with bit 7 cleared.
            if not r & 0x80:
                break
        else:
            r = 0xff
        response = self.spi.read(extra, 0xff) if extra else None
        if not keep:
            self.release()
        return (r, response) if extra else r

    # Wait for a data-start token, read the payload and consume its CRC bytes.
    # Why: Receive a sector or register safely; timeout rather than wait forever on a bad card.
    def read_data(self, dest):
        start = ticks_ms()
        while True:
            token = self.spi.read(1, 0xff)[0]
            # 0xFE marks the start of a single SD data block.
            if token == 0xfe:
                break
            if token != 0xff or ticks_diff(ticks_ms(), start) > 250:
                raise OSError("SD: invalid data token or read timeout")
        self.spi.readinto(dest, 0xff)
        self.spi.read(2, 0xff)  # Discard the two CRC bytes (SPI CRC checking is disabled).

    # Read consecutive 512-byte logical sectors into a caller-provided buffer.
    # Why: Implement the MicroPython block-device interface used by the FAT filesystem.
    def readblocks(self, block, buf):
        mv = memoryview(buf)
        if len(mv) % 512:
            return 1
        for offset in range(0, len(mv), 512):
            try:
                # CMD17 reads one sector; multiply by 512 only for SDSC cards.
                if self.cmd(17, block * self.addr_mult, keep=True) != 0:
                    raise OSError("SD: sector read failed")
                self.read_data(mv[offset:offset+512])
            finally:
                self.release()
            block += 1
        return 0

    # Reject any block write request.
    # Why: Keep the music card read-only and prevent accidental modification of files.
    def writeblocks(self, block, buf):
        return 1  # Reject writes: the card is intentionally read-only.

    # Return geometry and handle basic lifecycle operations for the block device.
    # Why: Expose sector count and block size so MicroPython can mount the FAT volume.
    def ioctl(self, op, arg):
        # op 4 = block count; op 5 = block size; 1/2/3 are lifecycle operations.
        if op == 4:
            return self.sectors
        if op == 5:
            return 512
        if op in (1, 2, 3):
            return 0
        return None


# -------- 16-bit PCM WAV player with non-blocking I2S --------
# Scan the RIFF/WAVE chunks and return sample rate, PCM offset and byte count.
# Why: Validate mono 16-bit PCM and locate audio data even if metadata chunks are present.
def wav_info(f):
    import struct
    # Verify the container signature before searching its chunks.
    head = f.read(12)
    if len(head) != 12 or head[:4] != b'RIFF' or head[8:] != b'WAVE':
        raise ValueError("Not a RIFF/WAVE file")
    fmt = None
    data = None
    while True:
        ch = f.read(8)
        if not ch:
            break
        if len(ch) != 8:
            raise ValueError("WAV: incomplete chunk header")
        tag, size = struct.unpack('<4sI', ch)
        pos = f.tell()
        # fmt specifies sample encoding, channels, rate and alignment.
        if tag == b'fmt ':
            first = f.read(min(16, size))
            if len(first) != 16:
                raise ValueError("WAV: incomplete fmt chunk")
            fmt = struct.unpack('<HHIIHH', first)
        # data identifies the start and length of the actual PCM samples.
        elif tag == b'data':
            data = (pos, size)
            if fmt is not None:
                break
        # RIFF chunks are word-aligned, including a pad byte for odd lengths.
        f.seek(pos + size + (size & 1))
        if fmt is not None and data is not None:
            break
    if fmt is None or data is None:
        raise ValueError("WAV: missing fmt or data chunk")
    # Accept only PCM format 1, one channel and signed 16-bit samples.
    encoding, channels, rate, byte_rate, align, bits = fmt
    if encoding != 1 or channels != 1 or bits != 16 or align != 2:
        raise ValueError("WAV: expected 16-bit mono PCM")
    if rate < 8000 or rate > 48000 or byte_rate != rate * align:
        raise ValueError("WAV: unsupported or inconsistent sample rate")
    start, size = data
    if size < 2 or size % align:
        raise ValueError("WAV: invalid or unaligned PCM data size")
    f.seek(start)
    return rate, start, size


# Scale signed little-endian 16-bit PCM samples in place, using Q15 gain.
# Why: Viper compiles the loop to native machine code, reducing CPU load and
# avoiding temporary sample arrays while audio and display run together.
# The buffer must be writable and halfword-aligned; count is in 16-bit samples.
# gain_q15 ranges from 0 (silence) to 32768 (original amplitude).
@micropython.viper
def scale_pcm16(buffer, count: int, gain_q15: int):
    samples = ptr16(buffer)
    for i in range(count):
        # ptr16 loads unsigned halfwords; restore the signed PCM interpretation.
        value = int(samples[i])
        if value >= 32768:
            value -= 65536
        # The signed product fits in a 32-bit integer at every allowed gain.
        samples[i] = ((value * gain_q15) >> 15) & 0xffff


# Stateful PCM streamer: one staging buffer and one I2S DMA buffer.
class MusicPlayer:
    # Open and validate the WAV file, allocate the sample buffer and configure I2S TX.
    # Why: Use the file sample rate and DMA-backed I2S so audio and display can coexist.
    def __init__(self, path, repeat_one=False):
        from machine import I2S
        self.f = open(path, 'rb')
        self.out = None
        self.ready = True
        self.finished = False
        self.volume_adc = None
        self.volume_filtered = None
        self.repeat_one = repeat_one
        try:
            if VOLUME_USE_POTENTIOMETER:
                from machine import ADC
                # Reject internal or non-ADC pins and conflicts with existing wiring.
                if PIN_VOLUME_POT not in (26, 27, 28):
                    raise ValueError("Volume potentiometer: use GP26, GP27 or GP28")
                if PIN_VOLUME_POT in (PIN_SPI_SCK, PIN_SPI_MOSI, PIN_SPI_MISO,
                                      PIN_TFT_CS, PIN_TFT_DC, PIN_TFT_RST, PIN_SD_CS,
                                      PIN_I2S_BCLK, PIN_I2S_LRC, PIN_I2S_DIN):
                    raise ValueError("Volume potentiometer: ADC pin already in use")
                self.volume_adc = ADC(Pin(PIN_VOLUME_POT))
            rate, self.start, self.size = wav_info(self.f)
            self.rate = rate
            self.left = self.size
            # Reuse an 8 KiB staging buffer to avoid allocating per audio block.
            self.buffer = bytearray(8192)
            self.mv = memoryview(self.buffer)
            self.out = I2S(I2S_ID, sck=Pin(PIN_I2S_BCLK),
                           ws=Pin(PIN_I2S_LRC), sd=Pin(PIN_I2S_DIN),
                           mode=I2S.TX, bits=16, format=I2S.MONO,
                           rate=rate, ibuf=MUSIC_BUFFER_BYTES)
            # Registering a callback makes I2S.write non-blocking.
            self.out.irq(self._ready)
            print("WAV audio:", rate, "Hz, mono, 16 bit")
        except Exception:
            self.close()
            raise

    # Mark the audio staging buffer as reusable when the I2S callback fires.
    # Why: Signal completion without reading the microSD or changing playback inside the callback.
    def _ready(self, _):
        # Scheduler callback: never perform SD access from an interrupt.
        self.ready = True

    # Return the current linear PCM volume as an integer percentage (0..100).
    # Why: Sample and smooth the potentiometer only when audio needs a new buffer,
    # reducing noise and processing overhead while retaining manual volume control.
    def get_volume(self):
        if self.volume_adc is None:
            # Fixed volume mode: no ADC reads or analogue pin configuration.
            return max(0, min(100, int(MUSIC_VOLUME)))

        # Average four ADC conversions to reduce short-term electrical noise.
        raw = 0
        for _ in range(4):
            raw += self.volume_adc.read_u16()
        raw = raw // 4

        # First reading is immediate; later readings use a lightweight IIR filter.
        if self.volume_filtered is None:
            self.volume_filtered = raw
        else:
            self.volume_filtered = (self.volume_filtered + raw + 1) // 2

        # Small endpoint dead zones ensure that mute and full volume are reachable.
        if self.volume_filtered <= 512:
            return 0
        if self.volume_filtered >= 65023:
            return 100
        return (self.volume_filtered * 100 + 32767) // 65535

    # Refill the staging buffer, handle EOF/looping, apply gain and queue PCM to I2S.
    # Why: Return immediately if a previous transfer is pending so the TFT remains responsive.
    def service(self):
        # Never overwrite the staging buffer while the I2S driver still uses it.
        if not self.ready or self.finished:
            return
        self.ready = False
        filled = 0
        while filled < len(self.buffer):
            if self.left == 0:
                if not self.repeat_one:
                    self.finished = True
                    break
                # Seek to the PCM payload, not the WAV header, when looping.
                self.f.seek(self.start)
                self.left = self.size
            n = min(len(self.buffer) - filled, self.left)
            got = self.f.readinto(self.mv[filled:filled+n])
            if got != n:
                raise OSError("WAV: truncated file or SD read error")
            self.left -= got
            filled += got
        if filled:
            data = self.mv[:filled]
            # Clamp volume to 0..100 and convert the percentage to Q15 gain.
            # Skip all sample processing at 100%; at 0% send silent PCM.
            volume = self.get_volume()
            if volume < 100:
                gain_q15 = (volume * 32768 + 50) // 100
                scale_pcm16(self.buffer, filled // 2, gain_q15)
            # Keep the buffer unchanged until the completion callback arrives.
            self.out.write(data)
        else:
            # EOF on a block boundary: no transfer was queued, so no callback
            # will fire. Mark ready to allow the playlist to advance.
            self.ready = True

    # Stop playback, deinitialise I2S and close the input file.
    # Why: Release hardware and file resources when playback fails or is stopped.
    def close(self):
        self.finished = True
        if self.out is not None:
            self.out.deinit()
        self.f.close()


# Initialise and mount the microSD before sending any TFT commands.
# Why: On cold power-up, an SD card needs stable power, idle clocks and time to
# enter SPI mode. Retry the complete initialisation/mount instead of giving up
# permanently after a transient failure.
def mount_sd():
    if not MUSIC_ENABLED:
        return False

    import gc
    try:
        try:
            import vfs
        except ImportError:
            import os as vfs
    except Exception as e:
        print("SD filesystem unavailable:", e)
        return False

    # Both devices must be deselected before providing SD idle clocks.
    cs(1)
    sd_cs(1)
    sleep_ms(max(0, SD_STARTUP_DELAY_MS))

    # Allow restarting this script from Thonny without a full hardware reset.
    try:
        vfs.umount('/sd')
    except OSError:
        pass

    attempts = max(1, SD_INIT_ATTEMPTS)
    for attempt in range(1, attempts + 1):
        try:
            print("SD initialisation attempt", attempt, "of", attempts)
            card = SDReader(spi, sd_cs)
            vfs.mount(vfs.VfsFat(card), '/sd', readonly=True)
            print("SD mounted successfully")
            return True
        except Exception as e:
            print("SD initialisation failed:", e)
            # Each retry starts with both chip selects high and a fresh driver.
            cs(1)
            sd_cs(1)
            gc.collect()
            if attempt < attempts:
                sleep_ms(max(0, SD_RETRY_DELAY_MS))

    print("SD unavailable after", attempts, "attempts; continuing without audio")
    return False


# Find regular WAV files in the configured directory and sort them by name.
# Why: A deterministic playlist allows files to be replaced or added on the
# microSD card without editing source code; mixed-case extensions are accepted.
def find_wav_files():
    import os
    directory = MUSIC_DIRECTORY.rstrip('/')
    if not directory:
        directory = '/'
    prefix = directory if directory == '/' else directory + '/'
    paths = []
    for entry in os.ilistdir(directory):
        name, file_type = entry[0], entry[1]
        if file_type & 0x4000:
            continue  # Ignore directories, including directories ending in .wav.
        if name.lower().endswith('.wav'):
            paths.append(prefix + name)
    paths.sort(key=lambda path: (path.lower(), path))
    return paths


# Sequential player: manages an alphabetically ordered list of WAV files.
class MusicPlaylist:
    # Create the playlist and open its first playable track.
    # Why: Keep only one WAV file and one I2S player open at a time to save RAM.
    def __init__(self, paths):
        self.paths = paths
        self.next_index = 0
        self.current = None
        self.drain_start = None
        self.drain_ms = 0
        self.finished = False
        self.open_next()

    # Find the next playable WAV, skipping unsupported files.
    # Why: A damaged or incompatible header should not prevent later tracks
    # from playing. Bound the number of skipped files to avoid an endless loop.
    def open_next(self):
        import gc
        self.drain_start = None
        for _ in range(len(self.paths)):
            if self.next_index >= len(self.paths):
                if not MUSIC_LOOP:
                    break
                self.next_index = 0

            path = self.paths[self.next_index]
            self.next_index += 1
            try:
                gc.collect()
                # With only one track, repeat its PCM data without a gap.
                self.current = MusicPlayer(path, repeat_one=(
                    MUSIC_LOOP and len(self.paths) == 1))
                print("Playing WAV:", path)
                return True
            except (OSError, ValueError) as e:
                print("Skipping WAV:", path, "-", e)

        self.finished = True
        self.current = None
        print("Playlist finished or no playable WAV files remain")
        return False

    # Service the active track, then advance once its queued audio has drained.
    # Why: I2S callbacks indicate that staging data has been copied, not that
    # the loudspeaker has played it. Give the DMA buffer time to drain before
    # closing I2S, and permit a different sample rate in the following file.
    def service(self):
        if self.finished or self.current is None:
            return

        self.current.service()
        if not (self.current.finished and self.current.ready):
            return

        now = ticks_ms()
        if self.drain_start is None:
            self.drain_start = now
            # Conservative upper estimate: mono 16-bit input bytes per second,
            # including the internal buffer, one staging block and DMA margin.
            self.drain_ms = (
                (MUSIC_BUFFER_BYTES + len(self.current.buffer)) * 1000
                // (self.current.rate * 2) + 100)
            return
        if ticks_diff(now, self.drain_start) < self.drain_ms:
            return

        self.current.close()
        self.current = None
        self.open_next()
        if self.current is not None:
            self.current.service()

    # Close any active track and stop the playlist.
    # Why: Release the file and I2S resources if playback is stopped or fails.
    def close(self):
        self.finished = True
        if self.current is not None:
            self.current.close()
            self.current = None


# Scan the mounted card and create the optional music playlist.
# Why: Keep the animation available if no compatible audio files are found.
def start_music(sd_ready):
    if not MUSIC_ENABLED or not sd_ready:
        return None

    player = None
    try:
        paths = find_wav_files()
        if not paths:
            print("No WAV files found in", MUSIC_DIRECTORY)
            return None
        print("WAV files found:", len(paths))
        player = MusicPlaylist(paths)
        if player.finished:
            return None
        player.service()
        return player
    except Exception as e:
        if player is not None:
            player.close()
        print("Audio unavailable:", e)
        return None


# Service the audio player if present and disable it if an audio error occurs.
# Why: Isolate audio failures from the main animation rather than stopping the display.
def service_music(player):
    if player is not None:
        try:
            player.service()
        except Exception as e:
            print("Audio interrupted:", e)
            player.close()
            return None
    return player


# Mount the microSD first, initialise the display, show the splash and start audio.
# Why: Give the card its SPI-mode command sequence before any TFT traffic and
# interleave non-blocking audio servicing with animation afterwards.
def main():
    sd_ready = mount_sd()
    init_display()
    show_startup_logo()
    player = start_music(sd_ready)
    start = ticks_ms()
    last_index = -1
    runs = None
    while True:
        elapsed = ticks_diff(ticks_ms(), start)
        index = (elapsed // max(1, LANGUAGE_INTERVAL_MS)) % len(GREETINGS)
        # Rebuild greeting spans only on a language change, not every frame.
        if index != last_index:
            runs = greeting_runs(index)
            last_index = index
        update_snow()
        # Service audio between bands to reduce the chance of I2S buffer underrun.
        for top in range(0, HEIGHT, BAND):
            player = service_music(player)
            render(top, elapsed, runs)
            show_band(top, buf)
        player = service_music(player)
        sleep_ms(FRAME_PAUSE)


main()

