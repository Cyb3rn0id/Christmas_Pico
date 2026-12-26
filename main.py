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
#   - Raspberry Pi Pico with MicroPython
#   - ILI9341 SPI display (240 x 320), with a compatible 3.3 V logic interface.
#   - FAT32 microSD card containing one or more PCM WAV files.
#   - MAX98357A I2S amplifier and a compatible loudspeaker.
#   - Optional 10 kOhm linear potentiometer for analogue volume control.
#   - No additional Python driver or logo image files are required.
#
# DEFAULT CONNECTION TABLE
# +-------------------+----------------------+----------------+--------------+
# | Device            | Signal / pin         | Pico GPIO/rail | Physical pin |
# +-------------------+----------------------+----------------+--------------+
# | ILI9341 TFT       | VCC                  | 3.3V           | See below    |
# | ILI9341 TFT       | GND                  | GND            | 23           |
# | ILI9341 TFT       | CS                   | GP17           | 22           |
# | ILI9341 TFT       | RESET / RST          | GP14           | 19           |
# | ILI9341 TFT       | DC / RS              | GP15           | 20           |
# | ILI9341 TFT       | SDI / MOSI           | GP19           | 25           |
# | ILI9341 TFT       | SCK / CLK            | GP18           | 24           |
# | ILI9341 TFT       | SDO / MISO           | Not required   | -            |
# | ILI9341 TFT       | LED / BL             | Module spec.*  | See below    |
# +-------------------+----------------------+----------------+--------------+
# | microSD slot      | SD_CS                | GP13           | 17           |
# | microSD slot      | SD_MISO / DO         | GP16           | 21           |
# | microSD slot      | SD_MOSI / DI         | GP19           | 25           |
# | microSD slot      | SD_SCK / CLK         | GP18           | 24           |
# | microSD slot      | Power / GND          | Via TFT module | See below    |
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
# * I powered the led through a 220ohm resistor on the 3.3V line
#
# ** VBUS is only available when the Pico is USB-powered. Use a suitable 5 V
#    supply if needed, with a common ground and sufficient current capacity.
#    The speaker is connected between SPK+ and SPK-; neither is grounded.
#    Leave MAX98357A gain/shutdown pins at their board-specific defaults.
#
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
#   Save this file as main.py on the Pico. Place WAV files in the root of
#   the FAT32 microSD card. The card is mounted at "/sd" in read-only mode.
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
# Fixed text below the rotating greeting; use ASCII characters or "" to hide it.
SECOND_ROW = "2026"
# Duration of the startup logo after the complete splash screen is drawn.
# Set to 0 to skip the splash screen entirely.
STARTUP_LOGO_DURATION_MS = 2000
FRAME_PAUSE = 15    # Delay between complete display refreshes, in milliseconds.
# Optional audio settings: disable playback without changing the wiring.
MUSIC_ENABLED = True
# Directory containing WAV PCM mono 16-bit files; "/sd" is the card root.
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
# '+' sign will be changed into a light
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


# Startup splash screen
# 144 x 144 pixels, one bit per pixel, MSB first, 18 bytes per row, Base64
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


# Show splash once, using the existing small framebuffer bands
# instead of allocating a full-screen buffer or reading an external image file.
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

        centered("CyB3rn0id", title_y, WHITE, top, title_scale)
        centered("solutions", subtitle_y, WHITE, top, subtitle_scale)
        show_band(top, buf)

    # Keep the entire splash visible for the configured duration.
    sleep_ms(STARTUP_LOGO_DURATION_MS)


# Greeting bitmaps (native scripts, no external font files required).
# Each entry contains width, height and a Base64-encoded monochrome bitmap.
# Languages list(75 entries):
# Italian, English, French, Spanish, German, Portuguese, Dutch,
# Russian, Simplified Chinese, Japanese, Korean, Arabic, Greek,
# Polish, Ukrainian, Romanian, Turkish, Hindi, Bengali, Hebrew,
# Czech, Slovak, Hungarian, Bulgarian, Serbian, Croatian,
# Estonian, Slovenian, Macedonian, Albanian, Danish, Scottish Gaelic,
# Swedish, Finnish, Icelandic, Bosnian, Latvian, Lithuanian,
# Irish, Welsh, Norwegian, Catalan, Galician, Basque,
# Traditional Chinese, Vietnamese, Thai, Indonesian, Malay,
# Filipino, Persian, Urdu, Punjabi, Gujarati, Marathi, Nepali,
# Tamil, Telugu, Kannada, Malayalam, Sinhala, Georgian, Armenian,
# Azerbaijani, Kazakh, Uzbek, Mongolian, Swahili, Afrikaans,
# Esperanto, Haitian Creole, Maltese, Luxembourgish, Amharic, Latin
GREETINGS = (
    (173, 18, b"/8B4DwD/APgHAD4BwB8P/8HwDwA/+P/weA8B/4D8BwA/AcAfj//B+A8AP/j/+HgPB//A/gcAP4HAP4//w/gPAD/48Ph4DwfD4P4HAD+BwD+AeAP4DwA8APB4eA8PgfD/BwA/wcA7wHgDvA8APADweHgPDwDw/wcAP8HAe8B4B7wPADwA8Ph4Dw8A8PeHAD3hwHnAeAecDwA8AP/weA8PAPD3hwA94cBx4HgHHg8AP/D/4HgPHwDw88cAPPHA8eB4Dx4PAD/w//B4Dx8A8PPnADz5wPHgeA8eDwA/8PD4eA8PAPDx5wA8ecDw8HgPDw8APADweHgPDwDw8fcAPH3B//B4H/8PADwA8Hx4Dw8A8PD3ADw9wf/weB//DwA8APB4eB8PgfDwfwA8H8P/+Hg//48APADw+D4+B8Pg8H8APB/DwHh4PAePADwA//g//gf/wPA/ADwPw8B4eDwHj/4/+P/wH/wB/4DwPwA8D8fAPHh8A8/+P/j/wAfwAP8A8B8APAfHgDx4eAPP/j/4"),  # Italian: BUON NATALE
    (215, 17, b"+AfD/x/gP8HgeAB+DwPD/A/g/P/4+AfAeAH4+A/D/x/4P/DweAH/jwPD/w/j///4+A/A/Af+/A/D/h/8P/jw8AP/DwPD/4/j/v/4/A/A/Af8/A/DwB48PHh48APDDwPDx4OHhgcA/A/A/A8M/B/DwB4cPDh54AeADwPDw4OHgAcA/B/B/g8A/h/DwB4cPDg94AcADwPDw4OHgAcA/h/Bzg8A7h/DwB4cPDg/wA8ADwPDw4OD4AcA7h/DzgfA7jvD/h48PHgfwA8AD//Dx4OD+AcA7jvDzwfw7jvD/h/4P/AfgA8AD//D/wOB/AcA7jvDhwP45zvD/h/wP+APAA8AD//D/gOAfgcA5zvHhwD853PDwB/wP+APAA8ADwPD/gOAHwcA53PH/4A+53PDwB5wPOAPAAcADwPDzgOADwcA53PH/4Ae4/PDwB54PPAPAAeADwPDzwOADwcA4/PP/4Ae4+PDwB48PHgPAAfBDwPDx4OGDwcA4+PPA8we4+PD/h4ePDwPAAP/DwPDw8fH/gcA4+PPA8/84+PD/x4ePDwPAAH/DwPDw8/n/AcA4+PeAc/44cPD/x4PPB4PAAD+DwPDwe/j+AcA4cPeAefw"),  # English: MERRY CHRISTMAS
    (149, 25, b"AAAAAAAAAAAAAAAAAAAAAEQAAAAAAAAAAAAAAAAAAAAAAADuAAAAAAAAAAAAAAAAAAAAAAAA5gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAOAfgeB7/hwPOB4A+BwD8B/xwADgf+Dg8/4cDzwcAPgcD/wf8cAA4P/w8OP+HA8ePAD8HB/+H/HAAOHg8HHjgBwPDjgA/Bw8HhwBwADh4Hh5w4AcDw9wAP4cPA8cAcAA48B4O8P8HA8H8ADvHHgPH+HAAOPAOB+D/hwPA+AA7xx4Bx/xwADjwDgfg/4cDwPgAOeceAcf8cAA48A4DwOAHA8H4ADjnHgHHAHAAOPAeA8DgBwPB/AA49x4DxwBwADh4HgPA4AcDw94AOH8PA8cAcAA4eDwDwOAHh4eOADh/DweHAHAAOD/8A8D/g/+HDwA4Pwf/h/x/4Dgf+APA/4P/DweAOB8D/wf8f+A4D+ADwP+A/B4HgDgfAfwH/H/gOAAAAAAAAAAAAAAAAAAAAAAAADgAAAAAAAAAAAAAAAAAAAAAAAP4AAAAAAAAAAAAAAAAAAAAAAAD8AAAAAAAAAAAAAAAAAAAAAAAA+AAAAAAAAAAAAAAAAAAAAAAAAA=="),  # French: JOYEUX NOËL
    (185, 18, b"/+P/jwB/n/8AfAOAfB4B7/H/gAfAP/AA/+P/jwB/n/8AfgOAfh4B7/H/4AfgP/wA/+P/jwB/H/8AfwOA/g8Bz+H/8A/gP/4A8APADwAeAB4AfwOA/g8Dw8Hh+A/gPD8A8APADwAeADwAf4OA7w8Dw8HgeA7wPA8A8APADwAeAHwAf4OB7weDg8HgfB7wPA+A8APADwAeAHgAe8OB5weHg8HgPB5wPAeA8AP/DwAeAPAAe8OBx4eHg8HgPBx4PAeA/8P/DwAeAfAAeeODx4PHA8HgPDx4PAeA/8P/DwAeAeAAefODx4PPA8HgPDx4PAeA/8PADwAeA8AAePODw8PPA8HgPDw8PAeA8APADwAeB8AAePuH/8HOA8HgPH/8PAeA8APADwAeB4AAeHuH/8HuA8HgfH/8PA+A8APADwAeDwAAeD+P/+H+A8HgeP/+PA8A8APADwAeHwAAeD+PAeD8A8Hh+PAePD8A8AP/j/5/H/8AeB+PAeD8D+H/8PAeP/4A8AP/j/5/n/8AeB+fAPD8D/H/wfAPP/gA8AP/j/5/n/8AeA+eAPB4D/H/AeAPP+AA"),  # Spanish: FELIZ NAVIDAD
    (219, 14, b"/x/AH4Dg8f4Dg4Of5+ODx4HAeAPw4Pf/H+PA4P8f8H/g4PH+A4PDn+fjg8fBwPgP+OD3/x/j4ODgHfD/8ODxwAHHw5wDw4PHwcD8H/jg8HgcA+Dg4Bx44HDg8cABx8ecA4ODx+HA/BwA4PBwHAPw4OAceeBw4PHAAcfHHAODg8fhwcw8AODwcBwD8ODgHHHgeODxwAHG5xwDg4PGccHOPADg8HAcAzjg/x/xwHj/8f4A7ucf44P/x3nBzjgA//BwH+O84P8fwcB4//H+AO7mH+OD/8c5w4c4AP/wcB/jnODgHeHgeODxwADubhwDg4PHPcP/PADg8HAcA57g4Bzh4HDg8cAA7H4cA4ODxx3D/zwA4PBwHAOO4OAccOBw4PHAAHx+HAODg8cfx/+cAODwcBwDj+DgHHj/8ODxwAB8PBwDw4PHD8cDn3jg8HAcA4fg4Bw4f+Dg8f4AfDwf5+ODxwfPA4/44PBwH+OD4OAcPB+A4PH+AHg8H+fjg8cHzgPD8ODwcB/jg+A="),  # German: FROHE WEIHNACHTEN
    (149, 18, b"/+P/jwB/n/8AfAOAfD//B8A8AP/j/48Af5//AH4DgH4//wfgPAD/4/+PAH8f/wB/A4D+P/8P4DwA8APADwAeAB4AfwOA/gHgD+A8APADwA8AHgA8AH+DgO8B4A7wPADwA8APAB4AfAB/g4HvAeAe8DwA8APADwAeAHgAe8OB5wHgHnA8APAD/w8AHgDwAHvDgceB4Bx4PAD/w/8PAB4B8AB544PHgeA8eDwA/8P/DwAeAeAAefODx4HgPHg8AP/DwA8AHgPAAHjzg8PB4Dw8PADwA8APAB4HwAB4+4f/weB//DwA8APADwAeB4AAeHuH/8Hgf/w8APADwA8AHg8AAHg/j//h4P/+PADwA8APAB4fAAB4P48B4eDwHjwA8AP/j/5/H/8AeB+PAeHg8B4/+PAD/4/+f5//AHgfnwDx4fAPP/jwA/+P/n+f/wB4D54A8eHgDz/4"),  # Portuguese: FELIZ NATAL
    (222, 20, b"8Bz/AB+A4A/nBweAcHj/j/APx/+f8f8P+D8//PA8/8B/4OAP5wcHAHBw/4/8P+f/n/H/D/j/v/xwOP/g//DgB8cHDwBw8P+P/n/j/5/x/w/5/5/8eDjh4eDw4AOHBx4AceDgDh54ADgcAcAOAeABwDh44eHgeOADhwc8AHPA4A4eeAA4HAHADgHgAcA4cOHjwHjgA4cHeAB3gP8OHnwAOBwB/g/x8AHAPHD/w8A44AOHB/AAfwD/j/w/ADgf4f8P+PwBwBzw/4PAOOADhwf4AH+A/4/4H8A4H/H/D/h/AcAc4P8DwDjgA4cH+AB/gOAP8AfgOB/xwA4AH4HAHuDng8B44AOHB7wAe8DgDngB4DgcAcAOAAeBwA/g48HgeOADhwceAHHg4A48AOA4HAHADgADgcAPwOHB4PDgA4cHHgBx4OAOHEDgOBwBwA4BA4HAD8Dh4P/w/8eHBw8AcPD/jh5/4DgcAf8P+f+BwAfA4PB/4P/P5wcHgHB4/44Pf8A4HAH/D/n/AcAHgODwP4D/z+cHB4BweP+ODz+AOBwB/w/4/gHAAAAAAAAAAAAHAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB+AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAfAAAAAAAAAAAAAAAAAAAAAAAAAA="),  # Dutch: VROLIJK KERSTFEEST
    (210, 23, b"B/AB/wAf4DweDwP/B/8B/H/+P/AD/APwD4fAD/wB/8A/8DweHgP/B/8D/3/+P/wH/gPwD4fAH/wB/+D/+B4eHgf/B/8H/3/+P/4f/wPwH4PAPhgB4+D4fA8ePAePB4APhgPAPD4fD4P4H4PAfAAB4fHwPg8eeAePB4AfAAPAPB4+B8P4H4PAeAAB4PHgHgeecAcPB4AeAAPAPB48A8P4P4OAeAAB4PHgHgPe8AcPB4AeAAPAPD48A8P4O4OAeAAB4eHgHgPf4A8PB/4eAAPAP/w8A8P8O4OA8AAB4+PgHgH/wA8PB/48AAPAP/h8A8Pcc4OA8AAB/+PgHgH/4A4PB/48AAPAP/x8A8Pcc4OA+AAB/8HgHgPe8B4PB4A+AAPAPD48A8Pec4OAeAAB/wHgHgee8B4PB4AeAAPAPB48A8PO44OAeAAB4AHgHgeeeBwPB4AeAAPAPB88A8PO44AAfAAB4AHwPg8efDwPB4AfAAPAPB4+B8PP44AAPggB4AD4fB4ePDwPB4APggPAPD4fD4PH44OAP/gB4AD/+B4eHv//5/8P/gPAP/4f/wPHw4fAH/gB4AA/8DweH///5/8H/gPAP/wH/gPHw4fAB/AB4AAf4HgeD///5/8B/APAP/AD/APDw4OAAAAAAAAAAAAAAPAB4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPAB4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPAB4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPAB4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPAB4AAAAAAAAAAAAAAAAAAA"),  # Russian: С РОЖДЕСТВОМ!
    (98, 25, b"AAAAAAAABwHAAAACAAAAADj4HgcBwAAD/gA///A4//8HAcAD//8AP//4PPv8BwHAA//+AD//8B45+Acf/gP8AAAPAeAOODgf3/8DgAAAB4fACDA4P9//B4eAAAP/gABxuD/BzwcHgAAB/wB8cbg/4c8HB4AAA/+AfP2/P2HPBweAAP///nz9vzcBzw///4D/h/4c3b83Ac8P//+AfAB8HB24N3//h///gAA4ABxduAd//4AHgAAAOAAc2bgHP/+AB4AAH//wHPm4BwPgAceMAB//8Bz5uAcD8APHngAf//Adef8HB/gDh44AADgAH3n/Bwd4B4ePAAA4AB95/wcPPA8Hh4AAOAAefgAHHh4PB4OA///+PP//Bz4fngeDwP///jnP/wd8D4w/gcD///4Qwf8HeAcAPwAAAAAAAAAAByABAD4AAA=="),  # Simplified Chinese: 圣诞快乐
    (194, 23, b"AAAAAAAAAAAAADgAAAAAAAAAAAAAAAAAAAADAAAAAAAAAAA8AAAAAAAAAAAAAAAAAAAAA8AcA8AAAAAAPAADgHgAAAgAAAAAAAQAAAPAHAPAAAAAAHgAA4B4A//8D///Af/+AAAHgBwDwAAAAAD/+AOAeAP//g///8H//wAIB4AcA8AAAAAA//wDgHgD//wP//+B//4AHg8AHAPAAAAAAf/8A4B4AAA8AAAPgAAeAD8PABwDwAAAAAPAPAOAeAAAeAAAHwAAPAAP3gAcA8AAAAAHgHgDgHgAAHgAAB4AADwAB/4AHAPAf//8D4B4A4B4AADwAAA+AAB4AAH8ABwDwH///D8A8AOAeAAB4ABAfAAA8AAA/AAcA8B///w+APADgHgAAeAA8PgAAPAAAP4AHAPAf//8CAHgA4B4AAPAAfnwAAHgAAD/ABwDwAAAAAAB4AOAeAAH4AD/4AAD8AAB/4AcA8AAAAAAA8ADgHgAD/AAP8AAB/gAB+fAAAeAAAAAAAfAAADwAB/4AB+AAA/8AA/D4AAHgAAAAAAPgAAA8AB+fAAPgAA/PgAfgeAAHwAAAAAAPwAAA+AA/D4AB8AAfh8AfgDAAD8AAAAAAP4AAAfgA/AfAAPgAfgPgPwAAAD+AAAAAAP8AAAfwA/gD4AD4AfwB8D4AAAB+AAAAAAH8AAAPwAHwA+AAfAD4AfAIAAAAPAAAAAAB+AAAB4ABwAGAADgA4ADAAAAAABAAAAAAAOAAAAIAAAAAAAAQAAAAAA="),  # Japanese: メリークリスマス
    (165, 24, b"ABzgAAOAAAAAAAAcAAAAAADgAAAAABzgAAOAAAAAAAAcABwAAADgAHAA/5zh/8OAA//+D/4cABwAP/jgAHAA/5zh/8OAA//+D/4cADwAP/jgAPAA/5zh/8OAA//+D/4cADwAP/jgAPAA45zgAcOAAAAeAA4cAD4AOHjgAPgA45zgAcOAAAAeAA4cAH4AOHjgAfgA45zgAcOAAAAeAA4cAH8AOHjgAfwA4/zh/8OAAP/+D/4cAPeAOHjgA94A4/zh/8OAA//+D/4cA+fgOHj+D5+A4/zh/8OAA//+D/4cD8P4OHj+Pw/g45zh4AOAAAAeDwAcH4H8OHj8fgfw45zh4AOAAAAcDwAcHwB8OHjgfAHw45zh4AOAAAAcDwAcCAAYOHjgIABg45zh4AOAAAAcDwAcAAAAOHjgAAAA/5zh//uAAAAcD//cAAAAP/jgAAAA/5zh//uAAAAAD//cAAAAP/jgAAAA/5zh/+OAAAAAD/8cAAAAP/jgAAAAABzgAAOAD///gAAcP//+AADg///4ABzgAAOAD///gAAcP//+AADg///4ABzgAAOAD///gAAcP//+AADg///4ABzgAAOAAAAAAAAcAAAAAADgAAAAABzgAAOAAAAAAAAcAAAAAADgAAAAAADgAAOAAAAAAAAcAAAAAADgAAAA"),  # Korean: 메리 크리스마스
    (160, 24, b"AAAAAAAAAAAAAA8AAAAAAAAAAAAAAAAAAAAAAAAABwAAAAAAAAAAAAAAAAAAAAAAAAAHAAAAAAAAAAAAAAAAAAAAAAAAAAcAAAAAAAAAAAAAAAAAAAAAAAAMBwAAAAAAAAAAAAIAAAAAAAAACB4HAAAAAABAAAAABwAAAAAAAAAcDwcAAAAAAOAAAfwPgAB/AAAAAD4HhwAAAAAB8AAD/AeAAH/AB+AAHgPHAAA/AADwAAf4A8BAP/AP8AAPAeeBAH+AAHgIB8ADwHAj/g/4AA8A/4HAf8AAeA4HgAHgcAB+HngAB4B/gcDzwAA8DgeAAeDwAH4eOAAHgH+DwPHAADweB4IB4PAB/jw4AAeAP4PB4cAAPB4D3nP//D/+/3gBz4//3/f7wA5//4P/////////+AP/n//////AH////////9//H//wA/8f8/9//4Af//v//H8fj/gH4+AB/B/B/j8fAA/j8f/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAO4A4AAAAAAAAAO4AAAAAB3AAAAA7wHgAAAAAAAAA7wAAAAAHeAAAADmAMAAAAAAAAADmAAAAAAcwAA"),  # Arabic: عيد ميلاد مجيد
    (221, 15, b"4PB4AeAHgAcDj/D+/8//D8Dwef8f8eBw8DgPAOHgfAPgB8AHh4/4/v/P/x/wcHH/H/HwcPg4D4DjwPwD4A/AA4cP/Hj/x/8/+Hjx/x/h8HD4OB+A44DsA/AOwAPPDhx4cADweDw44cAcAfhw/DgdgOcA7gfwDuAB7g4ceDgA8HAcPeHAHAH8cP44HcDvAc4HcBzgAPwOHHgcAPDwHB3BwB/h3HDuODnA/gHHBzgccAD8Djx4DgDw8BwfwcAf4d5w7zg44P4Bxw84HHAAeA/4eA8A8PAeD4HAH+HOcOc4OOD/A/8OPD/wAPwP+HgeAPDwHA+BwBwBz3DnuH/g54P/jhw/+AH8D8B4PADw8BwHAcAcAcdw47h/8OeD/54cP/gBzg4AeDgA8HA8BwHAHAHH8OP4f/DjxwOcHnA4A88OAHhwAPB4PAcBwBwBw/Dh+OBw4ccD3A5wPAOHDgB4/+DwP/gHAcAf4cHw4PjgeOHvAfwO8BwHB44A/v/g8B/wBwHAH/HB8OD54Djg/wH4D/AcDwPOAP7/4PAPwAcBwB/xwPDgeeA4"),  # Greek: ΚΑΛΑ ΧΡΙΣΤΟΥΓΕΝΝΑ
    (192, 26, b"AAAAAAAAAAAAAAAAAAAAAA4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAADwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA4HA5/wPwD8BwHgeD8OB4AH5wOB38D4//8Hg5/w/4P/BwDg8P+OB4Af94PB38D4//cPh5/x/4f/hwDw4f+OB4A/84fDz4D8f/cPhxwB4A8HhwBx48AOB4A8A4fDhwHcBwcPxxwB4A8DxwB5w4AOB4A8A4fjhwHcBwedxx/h8B4Dx+A7x4AP/4A+A87jhwPOBwOdzx/w/B4Bx+Afh4AP/4Afgc7nhwOOBwOdzh/wfx4Bz4Afh4AP/4AP4c7nBwOOBwOc7hwAH54B3wAPB4AOB4AD8c53Bwf/BwP47hwAB54DzwAPB4AOB4AA8fx3Bwf/BwH4/hwAA48DxwAPA4AOB4AAcPx/Bwf/hwH4/BwBA48HhwAPA8AOB4AgcPx+Bw8DhwH4fB/x/4f/h/4PAf+OB4A/8Pw+Dw4DhwDwfB/x/wP/B/4PAP+OB4A/4Hg+H94DxwDweB/w/gH8B/4PAH8OB4AfwHg8H94DxwAAAAAAAAAAAAAAAAAAAAAAAAAAAAADgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADwA"),  # Polish: WESOŁYCH ŚWIĄT
    (149, 23, b"H+AA/4P8H+AH/g/8AH+AfgHw+H/wAP/j/H/wB/4P/wD/wH4B8Pj/+AD/8/j/+A/+D/+D/+B+A/B4cHwA8fDwcHwPHg8Pg+HwfwPweAA8APD48AA8Dx4PB4fA+H8D8HgAOADwePAAOA4eDweHgHh/B/BwAPgA8HjwAPgOHg8Ph4B4fwdwcB/wAPDw8B/wHh4P/weAeH+HcHAfwADx8PAfwB4eD/4PgHh7jnBwH/gA//DwH/gcHg//D4B4e45wcAD8AP/g8AD8PB4PD4eAeHvOcHAAPAD/gPAAPDweDweHgHh53HBwADwA8ADwADw4Hg8Hx4B4edxwAAA8APAA8AA8eB4PB4fA+Hn8cADgfADwAPDgfHgeDw+D4fB4/HBw//gA8AP4//n//8//g//gePhw+P/wAPAD/P/x///P/wD/wHj4cPg/wADwA/w/wf//z/wAf4B4eHBwAAAAAAAAAAHgA8AAAAAAAAAAAAAAAAAAAAAB4APAAAAAAAAAAAAAAAAAAAAAAeADwAAAAAAAAAAAAAAAAAAAAAHgA8AAAAAAAAAAAAAAAAAAAAAB4APAAAAAAAAAAAA="),  # Ukrainian: З РІЗДВОМ!
    (213, 23, b"AAAAABgwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/gAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAfAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB/B/wAfAA/h/jwHh8A4AP/n/x/wH+B/D/f/4D/x/8AfgB/5/jwHh+A4AP/n/x/8H+D/z/f/4H/x/+A/gD/5/DwHh/A4AP/n/x/+H8H/z+f/4Phh4+A/gHwweDwHh/A4APAHgB4+B4Phg8A8AfAB4fA7wPgAeDwHh/g4APAHgB4fB4fAA8A8AeAB4PB7wPAAeDwHh/g4APAHgB4PB4eAA8A8AeAB4fB5wPAAeDwHh7w4APAHgB4fB4eAA8A8AeAB4eBx4PAAeDwHh7w4APAH/h4eB4eAA8A8A8AB/8Dx4eAAeDwHh544AP/H/h/8B48AA8A8A8AB/4Dx4eAAeDwHh584AP/H/h/4B48AA8A8A+AB/4Dw8fAAeDwHh484AP/HgB/4B4+AA8A8AeAB54H/8PAAeDwHh4+4APAHgB54B4eAA8A8AeAB48H/8PAAeDwHh4e4APAHgB48B4eAA8A8AfAB4+P/+PgAeDwPh4P4APAHgB4+B4fAA8A8APgh4ePAeHwQeB8fB4P4APAHgB4eB4Pgg8A8AP/h4PPAeH/x/B//B4H4APAH/x4PH8P/j+A8AH/h4P/APD/x/g/+B4H4APAH/x4Pn+H/j/A8AB/B4H+APA/h/gP4B4D4APAH/x4Hn+B/D/A8A"),  # Romanian: CRĂCIUN FERICIT
    (207, 18, b"/APg8B7//HgB4DwA+AcAf4D/48AHgB/8f8D8A+DwHv/8eAHgPAD8BwD/wP/jwAeAH/x/8PwH4PAe//x4AeA8AP4HA//g/+PAB4Af/H/4/gfg8B4HgHgB4DwA/gcD4fDwA8AHgB4AePj+B+DwHgeAeAHgPAD/BwfA+PADwAeAHgB4fP4P4PAeB4B4AeA8AP8HB4B48APAB4AeAHg8/g7g8B4HgHgB4DwA94cHgHjwA8AHgB4AeHz/DuDwHgeAeAHgPAD3hweAeP/DwAeAH/h4ePcc4PAeB4B4AeA8APPHD4B4/8PAB4Af+H/w9xzg8B4HgHgB4DwA8+cPgHj/w8AHgB/4f+D3nODwHgeAeAHgPADx5weAePADwAeAHgB/4PO44PAeB4B4AeA8APH3B4B48APAB4AeAHng87jg8B4HgHgB4DwA8PcHgHjwA8AHgB4AePDz+ODwPgeAeAHgfADwfwfA+PADwAeAHgB4+PH44Hx8B4B4APj4APB/A+Hw8APAB4AeAHh48fDgf/wHgH/w//gA8D8D/+D/4/+H/x/8eDzx8OA/+AeAf/B/8ADwPwD/wP/j/4f/H/x4PvDw4A/gB4B/8B/AAPAfAH+A/+P/h/8f/Hge"),  # Turkish: MUTLU NOELLER
    (215, 26, b"H8AAAAAAAAAAAAD8AAAAAAAAAAAAAAAAAAJkP/AAAAAAAAAAAAP/AAAAAAAAAAAAAAAAAAd2f/wAAAAAAAAAAAP/gAAAAAAAAAAAAAAAAAducB4AAAAAAAAAAAeD4AAAAAAAAAAAAAAAAAP+cA8AAAAAAAAAAAOA4AAAAAAAAAAAAAAAAAH8cAOAAAAAAAAAAAOAcAAAAAAAAAAAAAAAAADw////////////g////gHj++P///7////////8////////////g////gP7//P///7////////8////f////v//A////Af7//P///7////////4OAHAB4ccPA8OAAOAOAc853jgBwA44eAHDnhwOD3AB4ccPA8OAD+AOAPc57jgfwA44eAHDnhwOP38PwccPH4OAP/4OAHc4bjh//A44ef/DnhwOf3+P/8//H/+Afv+OAA44P/j9/w5/+f/DnjwOcH+P/8//H/+AcP+OAJ44P/jh/w5/+f/DnnwOcPPPf8//Hv+AcPOOAfw4P/jh5w5/+eHDjjgOefHHgc8PDwOAf+OOAfg4Hjj/xw54eOHDjyAOP/ODwccPB4OAP+OOAfw4DDh/xw44eAHDh8AOH3OB4cAPA8OAHueOAP44ADg9zw4AeAHDg+AOfHOA8cAPAeOAAOMOAA44ADgBxg4AeAHDgPgOeHAAYcAPAMOAAOAOAAZ4ADgBwA4AeAHDgHwAIAAAAAAAAAAAAAAAAAD8AAAAAAAAAAAAABwAAAAAAAAAAAAAAAAAAAx8AAAAAAAAAAAAABwAAAAAAAAAAAAAAAAAAA8OAAAAAAAAAAAAABwAAAAAAAAAAAAAAAAAAAf8AAAAAAAAAAAAABgAAAAAAAAAAAAAAAAAAAP8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADwAAAAAAAAAAAAAAA"),  # Hindi: क्रिसमस की शुभकामनाएँ
    (111, 24, b"AAAAAAAAAAAAAfgAAAAAAAAAAAAAAAAH/wAAAAAAAAAAAAAAAA//wAAAAAAAAAAAAAAAHwPgAAAAAAAAAAAAAAAcAOAAAAAAAAAAAAAAABwAQAAAAAAAAAAAAAAADgAAAAAe85//+B///////////h//n//4H//////////+H//f//Af//////////wDncAAAAAfAcAOHAAAeAPBznHAAP85xw4cOBx47/POf+AD/znPjhx8f3jv/45/4A/POf+OHfx/+Pxnzx7gDw88/44f/HH4eAXHAOAPzxxzjh+8cPg8AceA4AfvHgOOHzx4eD4Bw8HgAP8PB44MPDh4D//B/+AAPwf/DgAcEHgH/4D/wAAfA/8OABwAeAH+AD8AAA8A/A4AHAB4AAAAAAAAAADgAAAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAA4AAAAAAA"),  # Bengali: শুভ বড়দিন
    (147, 19, b"AAAAAAAAAAAAHAAAAAAAAAAAAAAAAAAAAAAAAB4AAAAAAAAAAAAAAAAAAAAAAAAeAAAAAAAAAAAAAAAAAAAAAAAAHgAAAAAAAAAAAP/wePgePPAH/9/+fjx8AB8P/wD/+Hn+HjzwB//f/n48/wAfj/+A//w7/x488Af/n/5+Hf+AH8//wDg8P58ePPAADwA+Hh/PgAfDg8B4Hj8PnjjwAA4APB4fh8ADx4HgeB4eB5548AAeADweDwPAA8eB4HgeHgef+PAAHgB4Hg8DwAPHgeB4Hh4Hn/DwAB4AeB4PA8ADx4HgeB48B4/A8AAeAHgeHgPAA8eB4HgePAePAPAAHgDwHh4DwAPHgeB4HjwPD4HgAB4A8B4eB4AHx4HgeB48HwfD4AAeAPAeHg+AD8eB4HgePP4H/8AAHgHgHh5/AH3HgeB4Hnz8Af+AAB4B4B4+fgB954HgeB54+AD+AAAeAeAePHwAcceB4A=="),  # Hebrew: חג מולד שמח
    (194, 23, b"AAAAAAAAAAAAAPAAAAAHgAAAAAAAAAAAAAAAAAAAAAAAAAHgAAAADwAAAAAAAAAAAAAAAAAAAAAAAAADwAAAAB4AAAAAAAAAAAAAAAAAAAAAAAAAB4AAAAA8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADwDz/4P4P/jwA/+AeAeD4B8A4B/gAfwf/A8A8/+H/j/48AP/gHgHg/AfgOA/8AP/H/wHgOP/j/w/+PAD/4A8BwfwH8Dg//gH/x/8B4HjwB8MPADwA8AAPA8H8B/A4Ph8D4YeAAeB48AeADwA8APAADwPB3gf4OHwPh8AHgADwcPAHgA8APADwAAeDg94H+Dh4B4eAB4AA8PDwB8APADwA8AAHh4POB7w4eAeHgAeAAPDw/8PwD/w8AP/AB4eDjwe8OHgHh4AH/gB44P/B/A/8PAD/wAPHB48Hnjj4B48AB/4AeeD/wP4P/DwA/8ADzwePB584+AePAAf+AHng8AA/DwA8APAAA88Hh4ePOHgHj4AHgAA5wPAAD48APADwAAHOD/+Hj7h4B4eAB4AAPcDwAAePADwA8AAB7g//h4e4eAeHgAeAAD/A8AAHjwA8APAAAf4f/8eD+HwPh8AHgAAfgPAHD48APADwAAD8HgPHg/g+HwPgh4AAH4D/5/8P/j/4/+AA/B4Dx4H4P/4D/4f/AB+A/+f+D/4/+P/gAPw+AeeB+A/8Af+H/wAPAP/j/A/+P/j/4AB4PAHngPgH+AB/B/8A="),  # Czech: VESELÉ VÁNOCE
    (205, 23, b"AAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPAPP/g/g/+PAD/4B4B7/AfAPgHAP8AD+D/48A8/+H/j/48AP/gHgHv8B+A/AcB/4Af+P/h4Dj/4/8P/jwA/+APAc/gP4D+Bwf/wD/4/+HgePAHww8APADwAA8Dw8A/gP4HB8PgfDDwAeB48AeADwA8APAADwPDwDvA/wcPgfD4APAA8HDwB4APADwA8AAHg4PAe8D/Bw8A8PAA8ADw8PAHwA8APADwAAeHg8B5wPeHDwDw8ADwAPDw/8PwD/w8AP/AB4eDwHHg94cPAPDwAP/AeOD/wfwP/DwA/8ADxwPA8eDzxx8A8eAA/8B54P/A/g/8PAD/wAPPA8Dx4PPnHwDx4AD/wHng8AA/DwA8APAAA88DwPDw8ecPAPHwAPAAOcDwAA+PADwA8AABzgPB//Dx9w8A8PAA8AA9wPAAB48APADwAAHuA8H/8PD3DwDw8ADwAD/A8AAHjwA8APAAAf4Dw//48H8PgfD4APAAH4DwBw+PADwA8AAA/APDwHjwfwfD4HwQ8AAfgP/n/w/+P/j/4AD8D+PAePA/B//Af/D/4B+A/+f+D/4/+P/gAPwP98A88D8B/4A/8P/gDwD/4/wP/j/4/+AAeA/3gDzwHwD/AA/g/+A=="),  # Slovak: VESELÉ VIANOCE
    (212, 18, b"AAAAAAAAAAAAAAAAAAAAADgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/wD4DgH8APgB+AHDg8D+APAHwfgfAeDnB//w/4P+DgH/A/4H/AHHh8D/AfAf4/x/weDjh3/w54ffDgHPh98P/AHPB8DvgfA+57j74fDjjwcA44cHDgHDhwcOAAHOBuDjgbg4BwDg4fDhzgcA448HjgHDzweeAAHcDuDjg7h4BwHg8bjh3gcA544DjgHBzgOcAAH4DuDng7hwB8HAcbzg/AcA/w4DjgHBzgOcfAH4HHD/BxxwA/HAcZzg/AcA/44DjgHBzgOcfAH8HHD+BxxwAfnAcZ7geAcA484DjgHBzgOcHAHcH/DuB/xwAHnAcY7geAcA4c8HjgHDzweeHAHOP/jnD/54AB3g8Y/gcAcA4ccHDgHDhwcOHAHPP/jnD/44ABzg4YfgcAcA58ffD/Hfh98PvAHHODjjjg4+53j74YPgcAcA/4P+D/H/A/4H/AHH+Bzj3gcf5/h/wYPgcAcA/wD4D/H8APgD/AHD8Bzh3AcP5/AfAYHgcAcA"),  # Hungarian: BOLDOG KARÁCSONYT
    (206, 23, b"/8B/8B/B/8D/4B8AAeB4H+AD/4f/Af+AHwD/8H/wP/H/wP/gH4AB4PA/8AP/h/8B/4AfgP/4f/B/8f/A/+A/gAHg8P/4A/+H/wP/gD+A8Ph4APhh4ADg4D+AAeHg+HwDg4eAA8eAP4DweHgB8AHgAeDgO8AB48HwPgeDh4ADx4A7wPB4eAHgAeAB4OB7wAHngeAeB4OHgAOHgHvA8Ph4AeAB4AHg4HnAAeeB4B4Hg4eAA4eAecD/8H/h4AH/geDgceAB7wHgHgeDh/4Hh4Bx4P/gf+PAAf+B4ODx4AH+A+AeB4OH/geHgPHg//B/48AB/4HA4PHgAf8D4B4HA4f+BweA8eDw+HgD4AHgA8Dg8PAB7wHgHg8Dh4APB4Dw8PB4eAHgAeADwOH/8AHngeAeDwOHgA8Hgf/w8Hx4AeAB4APA4f/wAePB4B4PA4eADgeB//DweHgB8AHgA8Dj//gB4+HwPg8Dh4AeB4P/+PD4eAD4IeAHgOPAeAHh4Ph8HgOHgB4Hg8B4//h/8P/h/9+A48B4AeDw//h+A4f/f//zwHj/8H/wf+H/3wDnwDwB4Pg/8HwDh/9///fAPP/Af/Afwf/eAOeAPAHgfB/geAOH/3//94A8AAAAAAAAAAAAAAAAAAAAAAAAAAAAeADwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB4APAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHgA8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAeADwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB4APAAAA=="),  # Bulgarian: ВЕСЕЛА КОЛЕДА
    (206, 18, b"B/B/wH/3/+AB8A8B4AP/wD/A8Hg8eA+f/4AP/H/wf/f/4AH4DwHgA//Af+DweHh4D5//gB/8f/h/9//gA/gPAeAD/8H/8Hh4eHgfn/+APhh4+HgAPAAD+A8B4APAAfD4PHjweB+A8AB8AHh8eAA8AAO8DwHgA8AD4Hw8eeB4P4DwAHgAeDx4ADwAB7wPAeADwAPAPB55wHh7gPAAeAB4PHgAPAAHnA8B4APAA8A8D3vAeHuA8AB4AHh4f+A/+AceD//gA/4DwDwPf4B484D/4PAAePh/4D/+Dx4P/+AD/4fAPAf/AHjzgP/48AB/+H/gP/4PHg//4AP/x8A8B/+AeeOA//j4AH/weAA8Hw8PDwHgA8PjwDwPe8B7w4DwfHgAf8B4ADwPH/8PAeADwePAPB57wHvDgPA8eAB4AHgAPA8f/w8B4APB48A8Hnngf4OA8Dx8AHgAeAA8Dz//jwHgA8Hj4Hw8efB/g4DwPD4IeAB4ADwPPAePAeADw+Hw+Hh48H8DgPA8P/h4AH/wPA88B48B4AP/wf/weHh4fgOA8Dwf+HgAf/A8D3wDzwHgA/+Af+DweHx+A4DwPAfweAB/8DwPeAPPAeAD/gA/weB4PHwDgPA8"),  # Serbian: СРЕЋАН БОЖИЋ
    (176, 23, b"AAAAAAAAAAAAAAAAAAAAAAAcPAAAHgAAAAAAAAAAAAAAAAAAAAAAD3gAADwAAAAAAAAAAAAAAAAAAAAAAAfwAAB4AAAAAAAAAAAAAAAAAAAAAAAD4AAA4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAfwf8B/9//g+AfAOAD/wAf4D/+/wH8P/H/wf/f/4PwH4DgA//AP/A//v8D/3/h/+H/3/+H8B/A4AP/4P/4P/7+B//4YePh4ADwB/AfwOADw+D4fAA8PA+G8AHh8eAA8Ad4H+DgA8Hh8D4AeDwfAPAB4PHgAPAPeB/g4APB4eAeAPg8HgD4AeHx4ADwDzge8OADw+HgHgDwPB4AfgHh4f+A8A48HvDgA//B4B4B4DweAD+B/8H/gPAePB544AP/g+AeA+A8PAAfwf+B/4DwHjwefOAD/8PgHgPAPDwAB+H/geAA8B4eHjzgA8Ph4B4HgDw+AAHx54HgAPA//h4+4APB4eAeD4A8HgAA8ePB4ADwP/4eHuADwfHgHg8APB4AAPHj4eAA8H//Hg/gA8Hh8D4eADwfAOHx4eHgAPB4Dx4P4APD4Ph8PgA8D4L/4eDx/8DweA8eB+AD/+D/+D/+/g/+/8Hg+f/A8PgHngfgA//AP/A//v8H/n+B4Hn/wPDwB54D4AP/AB/gP/7/Afw="),  # Croatian: SRETAN BOŽIĆ
    (125, 26, b"AAAAAAAAAAAAMIAAAAAAAAAACIAAAAAAAH+AAAAAAAAAAB3AAAAAAAB/gAAAAAAAAAAcwAAAAAAAzwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA4HgPgfx/gAHAPwHA8OAP+OB4D4H8f+ABwP/BwPDgD/jgeA/A+H/wAcH/4cDw4A/44HgdwHBweAHDweHA8OAOAOB4HcBwcDwBw8DxwPDgDgD/+DzgcHA8AceA8cDw4A/w//g44HBwPAHHgHHA8OAP+P/4OOBwcDwBx4BxwPDgD/jgeH/wcHA8AceAccDw4A4A4Hh/8HBwPAHHgPHA8OAOAOB4f/hwcDwBw8DxwPDgDgDgePA4cHB4AcPB4eHg4A4A4HjgOPB/8AHB/+D/4P/P+OB54D38f+ABwP/A/8D/z/jgeeA9/H+AAcB/AD8A/8/4AAAAAAAAAAHAAAAAAAAAAAAAAAAAAAABwAAAAAAAAAAAAAAAAAAAH8AAAAAAAAAAAAAAAAAAAB+AAAAAAAAAAAAAAAAAAAAfAAAAAAAAAAA="),  # Estonian: HÄID JÕULE
    (154, 23, b"AAAAAAAAAAAAAAAAAAAHDwABw8AAAAAAAAAAAAAAAAAAAAPeAAD3gAAAAAAAAAAAAAAAAAAAAfwAAH8AAAAAAAAAAAAAAAAAAAAA+AAAPgAAAAAAAAAAAAAAAAAAAAAAAAAAAPAPP/g/g/+PAAB/4Af4D/+f4H8A8A8/+H/j/48AAH/4D/wP/5/g/8B4Dj/4/8P/jwAAf/w//g//n8H/wHgePAHww8APAAB4fD4fAA8Hg+GAeB48AeADwA8AAHg8fA+AHgeHwAA8HDwB4APADwAAeDx4B4A+B4eAADw8PAHwA8APAAB4fHgHgDwHh4AAPDw/8PwD/w8AAH/4eAeAeAeHgAAeOD/wfwP/DwAAf/D4B4D4B48AAB54P/A/g/8PAAB/+PgHgPAHjwAAHng8AA/DwA8AAHh8eAeB4AePgAAOcDwAA+PADwAAeDx4B4PgB4eAAA9wPAAB48APAAB4PngHg8AHh4AAD/A8AAHjwA8AAHg8fA+HgAeHwAAH4DwBw+PADwAAeHw+Hw+AB4PggAfgP/n/w/+P/gB//D/+D/+fw/+AB+A/+f+D/4/+AH/4D/wP/5/h/4ADwD/4/wP/j/4Af+AH+A//n+B/AA=="),  # Slovenian: VESEL BOŽIČ
    (198, 23, b"AAAAAAAAA+AAAAAAAAAAAAAAAAAAAAAD4AAAAAAAAAPAAAAAAAAAAAAAAAAAAAAAA8AAAAAAAAAHAAAAAAAAAAAAAAAAAAAAAAcAAAAAAAAADgAAAAAAAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH8H/Af/Hgef/HgPAB/+Af4Hg8HjwHweB4D/x/8H/x4PH/x4DwAf/gP/B4PDw8B8Hg8B/8f/h/8eDx/8eA8AH/4P/4PDw8PA/B4PA+GHj4eAHh4eAHgPAB4AD4fB48eDwPweHgfAB4fHgB48HgB4DwAeAB8D4ePPA8H8HjwHgAeDx4AeeB4AeA8AHgAeAeDzzgPD3B54B4AHg8eAHngeAHgPAB4AHgHge94Dw9weeAeAB4eH/h7wH/h//wAf8B4B4Hv8A8ecHvAPAAePh/4f4B/4f/8AH/w+AeA/+APHnB/gDwAH/4f+H/Af+H//AB/+PgHgP/wDzxwf8A+AB/8HgB7wHgB4DwAeHx4B4HveA94cHvAHgAf8B4AeeB4AeA8AHg8eAeDz3gPeHB54B4AHgAeAHjweAHgPAB4PHgHg888D/BwePAfAB4AHgB4+HgB4DwAeDx8D4ePPg/wcHj4D4IeAB4AeHh4AeA8AHh8Ph8PDx4P4HB4eA/+HgAf/Hg8f/HgPAB/+D/+Dw8PD8BweDwH/h4AH/x4Pn/x4DwAf/AP/B4PD4/AcHg+AfweAB/8eB9/8eA8AH/AB/g8DwePgHB4Hw="),  # Macedonian: СРЕЌЕН БОЖИЌ
    (223, 21, b"AADcAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA3AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD8H+/44OA8D+AHDj+H4fjg5/84H48HH8Bw///j/h/v+ODgfA/wBx4/x+P84Of/OB+PBx/wcP//5/4cAHjg4HwO+Ac8O+PHuODgcDgPD4cc+HDgDgcAHABw4OBuDjgHODjjhwDg4HA4Dg+HHDhw4A4PABwA8ODg7g44B3A444cA4OBwOA4Nxxw8cOAODgAcAODg4O4OeAfgOeOHwODgcDgODeccHHDgDg4+H8HA4OHHD/AH4D/Dg/D/4HA4DgznHBxw/g4OPh/DwODhxw/gB/A/g4H4/+BwOA4M9xwccP4ODg4cA4Dg4f8O4AdwO4OAeODgcDgODHccHHDgDg8OHAcA4OP/jnAHODnDgBzg4HA4Dgx/HDxw4A4HDhwPAOHj/45wBzw5w4Ac4OBwOA4MPxw4cOAOB94cDwD/w4OOOAccOOOHeODgcD/ODB8d+HDgDgP+H//8f4eBzjwHHjj35/jg4HA/34wfH/Bw/w4B/h///D8HAc4cBw44f+fw4OBwP/+MDx/AcP8OAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA8AAAA"),  # Albanian: GËZUAR KRISHTLINDJET
    (176, 23, b"A/weAAH/+H/gD/48Af4D/AA8PAeHgA/+HgAD//h/+A/+PAH+D/4APDwHh4Af/h4AA//4f/wP/jwB/B/+ADw8B4eAPwweAAeeAHh+DwA8AHg/DAA8PAeHgHwAHgAHngB4Hg8APAB4fAAAPDwHh4B4AB4ADx4AeB8PADwAeHgAADw8B4eAeAAeAA8eAHgPDwA8AHh4AAA8PAeHgPgAHgAOH/h4Dw/8PAB4+AAAPDwHh4Dw/h4AHh/4eA8P/DwAePD+ADw8B4eA8P4eAB4f+HgPD/w8AHjw/gA8PAeHgPj+HgA8HgB4Dw8APAB4+P4APDwHh4B4Hh4AP/4AeA8PADwAeHgeADw8B4eAeB4eAH/+AHgfDwA8AHh4HgA8PAeHgHweHgB//gB4Hg8APAB4fB4APDwPh4A+Hh4A+B4AeH4PADwAeD4eADwfHweAP/4f/PAf+H/8D/4/+fw//gA8H/8H/x/+H/zwH/h/8A/+P/n+H/4APA/+B/8H/B/94B/4f8AP/j/5/gf8ADwD+Af/AAAAAAAAAAAAAAAAAAAAAAA8AAAAAAAAAAAAAAAAAAAAAAAAAAAAfAAAAAAAAAAAAAAAAAAAAAAAAAAAA/gAAAAAAAAAAAAAAAAAAAAAAAAAAAP4AAAAAAAAAAAAAAAAAAAAAAAAAAAD4AAAAAA="),  # Danish: GLÆDELIG JUL
    (213, 15, b"8DgPwDgDgAeB/A/AAPw4HD/B/P8A4HD/n84A+Dgf8DgDgAfB/D/gAf84HD/h/P/A4HD/n84A+Dg/+DgDgA/A8H/gA/44HD/w8P/g4HD/Dw4A/Dh4PDgDgA7A8PAAB4A4HDhw8ODg4HDgDw4A/jhwHDgDgA7g8OAABwA4HDhw8ODw4HDgDw4A7jjwHDgDgBzg8eAADwA//Dhw8OBw//D/Dw4A7zjwHDgDgBxw8ePgDwA//D/w8OBw//D/Dw4A5zjwHjgDgBxw8efwDwA//D/g8OBw//D/Dw4A57jwHDgDgD/w8efwDwA4HD/A8OBw4HDgDw4A47jwHDgDgD/48eDwDwA4HDnA8OBw4HDgDw4A4/hwPDgDgD/48ODwBwA4HDjg8ODw4HDgDw4A4fh4PDgDgHA48PDwB4A4HDjw8OHg4HDgDw4A4Pg/+D/j/nA88H/wB/44HDhw8P/g4HD/Dw/44Pgf8D/j/vAd/H/wA/44HDh5/P/A4HD/n8/44HgPwD/j/vAf/B/gAP44HDg9/P8A4HD/n8/4"),  # Scottish Gaelic: NOLLAIG CHRIDHEIL
    (102, 23, b"A/wB/gH/gADw8B4eAA/+A/8B/+AA8PAeHgAf/g//gf/wAPDwHh4APwwPh8Hh+ADw8B4eAHwAHwPh4HgA8PAeHgB4AB4B4eB8APDwHh4AeAAeAeHgPADw8B4eAPgAHgHh4DwA8PAeHgDw/j4B4eA8APDwHh4A8P4+AeHgPADw8B4eAPj+HgHh4DwA8PAeHgB4Hh4B4eA8APDwHh4AeB4eAeHgfADw8B4eAHweHwPh4HgA8PA+HgA+Hg+HweH4APB8fB4AP/4P/4H/8ADwf/wf/B/+A/8B/8AA8D/4H/wH/AH+Af8AAPAP4B/8AAAAAAAAAADwAAAAAAAAAAAAAAAB8AAAAAAAAAAAAAAAD+AAAAAAAAAAAAAAAA/gAAAAAAAAAAAAAAAPgAAAAAA="),  # Swedish: GOD JUL
    (163, 25, b"AAAAAAABEAIgAAAAAAAAAAAAAAAAAAAAAAADuAdwAAAAAAAAAAAAAAAAAAAAAAADmAcwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA4Hngf4Dh8APgAOAfgHA8OAOB4HwA4Hjg94Hh8APgAOB/4HA8OAOB4HwA4Hjw44HB+APwAOD/8HA8OAOB4H4A4Hhx48HDuAdwAOHg8HA8OAOB4O4A4Hh5wcPDuAdwAOHgeHA8OAOB4O4A//g7wcOHnA84AOPAeHA8OAOB4ecA//gfgeOHHA44AOPAOHA8OAOB4ccA//gfgOeHHA44AOPAOHA8OAOB4ccA4HgPAOcP/h/8AOPAOHA8OAOB4/+A4HgPAPcP/h/8AOPAeHA8OAOB4/+A4HgPAH8P/x/+AOHgeHA8OAOB4//A4HgPAH4eBzwOAOHg8Hh4OAPDx4HA4HgPAH4cBzgOAOD/8D/4P/H/xwHA4HgPAD48B/gPAOB/4D/wP/H/jwHg4HgPADw8B/gPAOA/gA/AP/B+DwHgAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAAAAAAAAAAD+AAAAAAAAAAAAAAAAAAAAAAAAAAD8AAAAAAAAAAAAAAAAAAAAAAAAAAD4AAAAAAAAAAAAAA"),  # Finnish: HYVÄÄ JOULUA
    (148, 26, b"AAAAAAAAAAAAAAAAAAAAAeAAAAAAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAAAAAADgAAAAAAAAAAAAAAAAAAAAAAABwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB/BwB/w/wH8cAf8B/ABwD8A4AB/4cAf8P/B/HAH/B/4AcD/wOAA/8HAH/D/4PhwB/w/8AHB/+DgAfABwBwA4PBwcAcAfAABw8Hg4AHgAcAcAOB4cHAHAHgAAcPA8OADwAHAH+DgeHBwB/jwAAHHgPDgA8fhwB/z/HhwcAf88fgBx4Bw4APH4cAf8/x4cHAH/PH4AceAcOADx+HAHAH8eHBwBwDx+AHHgHDgA8DhwBwA4HhwcAcA8DgBx4Dw4AHA4cAcAOB4cHAHAHA4AcPA8OAB4OHAHADg8HBwBwB4OAHDweDgAP/h/5/w/+Dwf+f8P/gBwf/g/8B/4f+f8P/B/H/n/B/4AcD/wP/AP8H/n/D/Afx/5/wP8AHAfwD/wAAAAAAAAAAAAAAAAAABwAAAAAAAAAAAAAAAAAAAAAAAAcAAAAAAAAAAAAAAAAAAAAAAAB/AAAAAAAAAAAAAAAAAAAAAAAAfgAAAAAAAAAAAAAAAAAAAAAAAHwAAAAAA="),  # Icelandic: GLEÐILEG JÓL
    (176, 23, b"AAAAAAAAAAAAAAAAAAAAAAAcPAAAHgAAAAAAAAAAAAAAAAAAAAAAD3gAADwAAAAAAAAAAAAAAAAAAAAAAAfwAAB4AAAAAAAAAAAAAAAAAAAAAAAD4AAA4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAfwf8B/9//g+AfAOAD/wAf4D/+/wH8P/H/wf/f/4PwH4DgA//AP/A//v8D/3/h/+H/3/+H8B/A4AP/4P/4P/7+B//4YePh4ADwB/AfwOADw+D4fAA8PA+G8AHh8eAA8Ad4H+DgA8Hh8D4AeDwfAPAB4PHgAPAPeB/g4APB4eAeAPg8HgD4AeHx4ADwDzge8OADw+HgHgDwPB4AfgHh4f+A8A48HvDgA//B4B4B4DweAD+B/8H/gPAePB544AP/g+AeA+A8PAAfwf+B/4DwHjwefOAD/8PgHgPAPDwAB+H/geAA8B4eHjzgA8Ph4B4HgDw+AAHx54HgAPA//h4+4APB4eAeD4A8HgAA8ePB4ADwP/4eHuADwfHgHg8APB4AAPHj4eAA8H//Hg/gA8Hh8D4eADwfAOHx4eHgAPB4Dx4P4APD4Ph8PgA8D4L/4eDx/8DweA8eB+AD/+D/+D/+/g/+/8Hg+f/A8PgHngfgA//AP/A//v8H/n+B4Hn/wPDwB54D4AP/AB/gP/7/Afw="),  # Bosnian: SRETAN BOŽIĆ
    (215, 15, b"AAAAAAAH4AAAAAAAAAAAAAAAAAAA/AAAAAAAAAAAAAAH4AAAAAAAAAAAAAAAAAAA/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/j+P38H34fjhx+D//v54PBwPx+4N/f847hx+/z/H38fz4/jhz+D/vv54PD4fz+4d/f847hz+5znDHAcRhwDhzgAHGOB8fD4cDgYdwDg5zhzg4zjDHA4BjgDhzAAHGOB8fDYYDAcZwDg7jhzA4zjDHA4BjgDhzwAOGOB8fHceDwcZwDg/Dhzw5znDH84Bjnjhx4AMGP58fHcPB4M5/Dg/Dhx4/z+DH84Bjnjhw+AcGP5+3GMHw+Mx/Dg/Dhw+/D+DHA4BjhjhwOA4GOB23P+BwOOxwDg7jhwO4DuDHA4BjhjhwGAwGOB33P+AwGHxwDg5zhwG4DnDHAcBhxhziOBwGOB3nMGRyOHhwDg5xziO4Djn38fz5/h/j+D/vv5zncHfz+Hh/Dg45/j+4Djv38H34fg/D4D//v5zncHfD4Dh/Dg44/D4"),  # Latvian: PRIECĪGUS ZIEMASSVĒTKUS
    (193, 25, b"AAAAAAAAAAAAAAAAAAAAAAAAABgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADgH8fA4cHg/D4D44HgBweD4BwB/x/gDgeA4B/HwOHBw/4+A+OB4AcHA+AcAf8f+A4HgOAPh+Dhw8f+PgfjgeAHDwPwHAH/H/wOB4DgBwfg4ceHgD8H44HgBx4HcBwBwBweDgeA4AcH8OHPB4A/B+OB4Ac8B3AcAcAcDw4HgOAHB3jh3gfAOw7jgeAHeA84HAH+HA8OB4DgBwd44fwD8DuO44HgB/AOOBwB/xwPDgeA4AcHPOH+Afw7jOOB4Af4DjgcAf8cDw4HgOAHBxzh/gB+OZzjgeAH+B/8HAHAHA8OB4DgBwce4e8AHjnc44HgB7wf/BwBwBwPDgeA4AcHD+HHgA452OOB4AceH/4cAcAcDw4HgOAHBw/hx4QOOfjjw+AHHjwOHAHAHB4PD4D/zwcH4cPH/jj44f/ABw84Dh/5/x/8B/8A/9/HA+HB5/w48OH/gAcH+A8f+f8f+Af+AP/fxwPhweP4OPDgfwAHB/gPH/n/H+AB/AAAAAAAAAAAAAAAAAYAAAAAAAAAAAAAABgAAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAA4AAAAAAAAAAAAAAAADgAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAeAAAAAAAAAAAAAAB4AAAAAAAAAAAAAAAAHgAAAAAAAAAAAAAAeAA=="),  # Lithuanian: LINKSMŲ KALĖDŲ
    (208, 18, b"+AcA/wDwA8AA+Af4D/AAP4PAeAf4B8A4B8D8BwH/gPADwAD8B/g/+AB/48B4D/wH4DgH4P4HB//A8APAAfwH8H/4AP/DwHg//gfwOA/g/gcHw+DwA8AB/AHg/DAB8MPAeD4fB/A4D+D/Bw+B8PADwAHeAeHwAAHgA8B4fA+H+DgO8P8HDwDw8APAA94B4eAAAeADwHh4B4f4OB7w94cPAPDwA8ADzgHh4AAB8APAeHgHh7w4HnD3hw8A8PADwAOPAePgAAD8A//4eAeHvDgcePPHHwDw8APAB48B48P4AH8D//j4B4eeODx48+cfAPDwA8AHjwHjw/gAP4P/+PgHh584PHjx5w8A8PADwAeHgePj+AAPw8B4eAeHjzg8PPH3DwDw8APAD/+B4eB4AAPjwHh4B4ePuH/88PcPAPDwA8AP/4Hh4HgAAePAeHgHh4e4f/zwfw+B8PADwB//weHweAAB48B4fA+Hg/j//vB/B8Pg8APAHgPB4Ph4AcPjwHg+HweD+PAe8D8H/8D/4/+eA8fw//gB/8PAeD/+B4H48B7wPwH/gP/j/74B5/h/+AH/g8B4D/wHgfnwD/AfAP8A/+P/vAHn+B/wAP8DwHgH+AeA+eAP"),  # Irish: NOLLAIG SHONA
    (214, 17, b"+A4A+A/4AD+AeAP8B/AB4AeAAfDwPB5/4fAc/A4B+A/+AP/geAP8H/gB4AeAA/DwfB5/4fgc/A4B+A//Af/weAH4P/gB4AeAA/BwfB5/4fgc/g4B/A8PgeD4eADwfBAB4AeAA/hwfBx4Afwc/g4D3A8Hw8B4eADw+AAB4AeAB7h4fjx4Afwc7w4D3g8Dw8B4eADw8AAB4AeAB7x4/jx4Ad4c544Dng8Dx4A8eADx8AAB4AeABzw47jx4Ac8c544Hjg8Dx4A8eADx4fgB4AeADxw47jh/4c8c484Hjw8Dx4A8eADx4fwB4AeADx487zh/4cec484HDw8Dx4A8eADx4fwB4AeADh4953h/4cec4e4P/w8Dx4A8eADx4DwB4AeAH/4dx3h4AcPc4f4P/48Dw8B4eADw8DwB4AeAH/8dx3B4AcP84P4P/48Hw8B4eADw8DwB4AeAH/8fx/B4AcH84H4eB48PgeD4eADw+DwB4AeAPA8fg/B4AcD84H4eA8//Af/wf/H4f/wB/8f/PAePg/B/4cD84D48A8/+AP/gf/P8P/wB/8f/eAePg+B/4cB84D48A8/4AD+Af/P8D/AB/8f/eAePgeB/4cB8"),  # Welsh: NADOLIG LLAWEN
    (102, 23, b"A/wB/gH/gADw8B4eAA/+A/8B/+AA8PAeHgAf/g//gf/wAPDwHh4APwwPh8Hh+ADw8B4eAHwAHwPh4HgA8PAeHgB4AB4B4eB8APDwHh4AeAAeAeHgPADw8B4eAPgAHgHh4DwA8PAeHgDw/j4B4eA8APDwHh4A8P4+AeHgPADw8B4eAPj+HgHh4DwA8PAeHgB4Hh4B4eA8APDwHh4AeB4eAeHgfADw8B4eAHweHwPh4HgA8PA+HgA+Hg+HweH4APB8fB4AP/4P/4H/8ADwf/wf/B/+A/8B/8AA8D/4H/wH/AH+Af8AAPAP4B/8AAAAAAAAAADwAAAAAAAAAAAAAAAB8AAAAAAAAAAAAAAAD+AAAAAAAAAAAAAAAA/gAAAAAAAAAAAAAAAPgAAAAAA="),  # Norwegian: GOD JUL
    (147, 18, b"/8AH+AfAOAD4BwD4B/4AHwDwAP/wD/wH4DgA/AcA/Af/gB+A8AD/+D/+B/A4AP4HAfwH/8A/gPAA8Pg+HwfwOAD+BwH8B4fgP4DwAPB4fA+H+DgA/wcB3geB4DvA8ADweHgHh/g4AP8HA94HgfB7wPAA8Ph4B4e8OAD3hwPOB4DwecDwAP/weAeHvDgA94cDjweA8HHg8AD/4PgHh544APPHB48HgPDx4PAA//D4B4efOADz5wePB4Dw8eDwAPD4eAeHjzgA8ecHh4eA8PDw8ADweHgHh4+4APH3D/+HgPH/8PAA8Hx4B4eHuADw9w//h4Hx//DwAPB4fA+Hg/gA8H8f/8eB4//48ADw+D4fB4P4APB/HgPHh+PAePAA//g//geB+ADwPx4Dx//DwHj/4P/wD/wHgfgA8D8+Aef/B8A8/+D/wAf4B4D4APAfPAHn/AeAPP/g"),  # Catalan: BON NADAL
    (127, 18, b"/8AH+AAfAOAPgH/gAfAPAP/wD/wAH4DgD8B/+AH4DwD/+D/+AB/A4B/Af/wD+A8A8Pg+HwAfwOAfwHh+A/gPAPB4fA+AH+DgHeB4HgO8DwDweHgHgB/g4D3geB8HvA8A8Ph4B4Ae8OA84HgPB5wPAP/weAeAHvDgOPB4DwceDwD/4PgHgB544HjweA8PHg8A//D4B4AefOB48HgPDx4PAPD4eAeAHjzgeHh4Dw8PDwDweHgHgB4+4P/4eA8f/w8A8Hx4B4AeHuD/+HgfH/8PAPB4fA+AHg/h//x4Hj//jwDw+D4fAB4P4eA8eH48B48A//g//gAeB+HgPH/8PAeP/v/wD/wAHgfj4B5/8HwDz/7/wAf4AB4D48Aef8B4A8/+"),  # Galician: BO NADAL
    (167, 18, b"/+Af4PAeH/gP/j/gP+A/wAH+AfAO/+B/8PAeH/4P/j/4P/g/wAP/AfgO/+D/8PAeH/8P/j/8P/w/gA//gfwO8AH4YPAeHh8PADx8PHwPAA+HwfwO8APgAPAeHg8PADw+PD4PAB8D4f4O8APAAPAeHg8PADwePB4PAB4B4f4O8APAAPAeHh8PADw+PD4PAB4B4e8O/8fAAPAeH/4P/Dw8PDwPAB4B4e8O/8eH8PAeH/wP/D/4P/gPAD4B4eeO/8eH8PAeH/4P/D/wP/APAD4B4efO8AfH8PAeHh8PAD/wP/APAB4B4ePO8APA8PAeHg8PADzwPPAPAB4B4ePu8APA8PAeHg+PADx4PHgPAB4B4eHu8APg8PA+Hg8PADx8PHwPAB8D4eD+8AHw8Hx8Hh8PADw8PDwPAA+HweD+/+H/8H/8H/8P/jwePB4/gA//geB+/+D/8D/4H/4P/jwfPB8/wAP/AeB+/+A/4A/gH/gP/jwPPA8/wAH+AeA+"),  # Basque: EGUBERRI ON
    (98, 25, b"AAAACAAABwHAAAcAAP/wABh8HgcBwAMHBgD/9/wc/f8HAcAHBw4AOOf8HP3+BwHABx/OADjn/Bwd+Acf/gbf3YA/5xx/GBgf3/8O3d3AP+ccfzgYP9//H93/gD/nHAA52D/Bzw+f/4A/5xw+cdg/4c8Dn9cAOOf8Pn3fP2HPB93PgP/n/AD93zcBzw7dzYD/5/wAXd83Ac8f///A4OAAPg3YN3//n///wAAP8D592Ad//4hHHMA///gAfdgHP/+P//+AH//Af33YBwOYH///wAA4AH952AcDuB///8A///h3e/8HB7wABwAAf//8dzv/BwceAGcwAH///Hc9/wcPDgD3PAAAOAB3fgAHHg8H5z8AADgAf///BzwHH8cPgP///n/n/wd8B58HA8D///5wwf8HcAMMBwGAAAAAAAAAByAAAAcAAA=="),  # Traditional Chinese: 聖誕快樂
    (220, 23, b"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHgAAAAAB4AAAAAAAAAAAAAAAAAAAAAAAAAAAAB8AAAAAA8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAHAAAAAAOAAAAAAAAAAAAAAAAAAAAAAAAAAAAADgAAAAAHAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB/B/AeA+B4B/AAPw/nwPDwPAPAeeB5/AeA8/8A/8fwPwPgeA/8AP/P58Dw8DwDwHngefwHgPP/A/+H8D8D8Hg/+AD/j+fg8PA8AcBx4Hn8A4Dj/gPggcA/A/B4PggB4YOH4PDwPAHg8eB4cAPB48AHgAHAf4P4eHgAAeADh/Dw8DwB4PHgeHADwePAB4ABwHODvHh4AAHgA4d48PA8AODh4HhwAcHDwA8AAcDzg7x48AAA+AOHePDwPADx4eB4cAHjw8APH8HA88OeePH8AP4Dhzzw//wA8eHgeHAB48P+Dx/BwOHDnnjx/AB/A4c88P/8AHHB4HhwAOOD/g8fwcHhw4948fwAH4OHHvD//ABzweB4cADng/4PA8HB/+OHOPA8AAfDhw5w8DwAe8HgeHAA94PABwPBwf/jh7hwPAADw4cPcPA8ADuB4HBwAHcDwAeDwcP/44P4eDwAA8OHB/DwPAA/geDwcAB/A8AHw8HDwPOD+Hw8AYPDhwfw8DwAP4Hw8HAAfwPAA//D48Dzgfg//AH/h8cD8PA8AB8A/+D4AD4D/gH/x/eAc4H4H/wB/w/nA/DwPAAfAH/B/AA+A/8Af4f3gHuA+Af4AP4P5wHw8DwAHwA/gfwAPgP/A="),  # Vietnamese: GIÁNG SINH VUI VẺ
    (190, 25, b"AAAAAAAAAAB8AAAAAAAAAAAAHwAAAAAAAAAAAOAAAAD8HAAAAAAAAAAAPwAAAAAAAAAAAP+AAAH8H/AAAAB/wAAAfwAAAAAAAAAAAP+AAAHgH/AAAAD/wAAAeAAAAAAAAAAAAH+AAADAD/AAAAD/wAAAMAAAAAAAAHAAAA4AAAAAAAAAAAAAAAOAAAAAAAAcP/Pnh/44OD3g/A4OB/Afwf+HvBwc/A/8f+Pnj/w4OH/x/g4OD/g/w/8P/hwd/h/4f+H3j/w4OH/x/w4OH/x/w/8P/hwd/h/4QeDniDw4OPJ4Dw4OHjx4Ag8eTxwcDhB4AODngBw4OPB4B44OHBx4AAceDxwcDgA4H+Hng/w4OPB4B44OHBw/AP8eDxwcDgf4f+HHj/w4OPB4B44OHZwfw/8eDxwcDh/4/eHHn7w4ePB4B44eH5wH5+8eDxwcDj948OHHnhw4ePB4B44eH5wB54ceDx4cDjw48OHHnhw8ePB4Dw8eHhwh54ceDx48Djw4/OH/n5w/+H55/w/+HBx/5+cPzx/8Dj84/OD/H5w/+D55/g/+HBx/x+cHzx/4Dj84POB+B5wPOB54/APOHBw/gecDzx3wDg84AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAeAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAeAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"),  # Thai: สุขสันต์วันคริสต์มาส
    (197, 18, b"H8H/x4AB8A/APgD4f/4A+AcAfD//B8A8AD/x/8eAAfgPwD4A/H/+APwHAH4//wfgPAB/4f/HgAP4D8B+Afx//gD+BwD+P/8P4DwA+GHgB4AD+A/gfgH8A8AA/gcA/gHgD+A8APAB4AeAA7wP4H4B3gPAAP8HAO8B4A7wPADwAeAHgAe8D+D+A94DwAD/BwHvAeAe8DwA+AHgB4AHnA/g7gPOA8AA94cB5wHgHnA8AH4B/4eABx4P8O4DjwPAAPeHAceB4Bx4PAA/gf+HgA8eD3HOB48DwADzxwPHgeA8eDwAH8H/h4APHg9xzgePA8AA8+cDx4HgPHg8AAfh4AeADw8Pec4Hh4PAAPHnA8PB4Dw8PAAB8eAHgB//DzuOD/+DwADx9wf/weB//DwAAPHgB4Af/w87jg//g8AA8PcH/8Hgf/w8AADx4AeAP/+PP44f/8PAAPB/D//h4P/+PADh8eAHgDwHjx+OHgPDwADwfw8B4eDwHjwA/+H/x/88B48fDh4Dw8AA8D8PAeHg8B4/+P/B/8f/fAPPHw4+AePAAPA/HwDx4fAPP/h/gf/H/3gDzw8OPAHjwADwHx4A8eHgDz/4"),  # Indonesian: SELAMAT NATAL
    (214, 13, b"Ph/GAHgPB4Hj/wGDgeB/H8Bh5/P4+Hg8DwD4fx/GAHgPB4Hj/wGDgeB/j4Bhx/nx/Hg8DwH84hwGAHwPB4HwOAGDgfBzhwBjhzjjiHg8D4OI4BgGAOwPD4OwOAGDg7BhxwBnBhzjgHh8HYOA4BgGAO4Pj4O4OAGDg7hhxwBvBhzjgHx8HcOA+B/GAM4NjYM4OAH/gzhzhwB+Bzjj4GxsGcPgfh/GAc4NnYc4OAH/hzh/BwB+B/Dh+GzsOcH4HxwGAc8N2Yc8OAHDhzx+BwB/B+DgfG7MOeB8BxgGA/8M2Y/8OAGDj/xnBwB3BnDgHGbMf+AcBxgGA/8M+Y/8OAGDj/xjhwBjhjjgHGfMf+AcxxwHA4OM8Y4OOAGDjg5jhwBjhjjjHGeMcHMc/x/H/wOMcZwOOAGDnA5hz4Bhxh3z/GOM4HP8/B/H/wOMcZwOOAGDnA5h/8Bh5h/78GOM4HPw"),  # Malay: SELAMAT HARI KRISMAS
    (213, 15, b"8B8B4DgH8D8AeHg8PAeBwD8AH+A8A/BweD8A+B8B8DgH8P+AfDg4PgfBwP+AH/A+B/xw8H/A+B8D8DgDwf+A/Dx4fgfBwf+AH/h+D/hx4P/g+D8DsDgDw8AA7Bxwdgfhw8AAHDh2DgBxweDw/D8DuDgDw4AA7h7wdwfxw4AAHDh3DgBzgcBw/DcHODgDx4ABzg7g5wdxx4AAHDjnDwB3g8Bw7HcHHDgDx4+Bxw/g44d5x4+AHHjjh8B/A8Bw7ncHHDgDx5/BxwfA44c5x5/AH/Djg/B/A8B47mcP/DgDx5/D/wfB/4c9x5/AH/H/gPh/g8Bw7ucP/jgDx4PD/4OB/8cdx4PAH4H/wDxzw8Bw5+cP/jgDw4PD/4OB/8cfw4PAHAH/wDxzwcDw58ccDjgDw8PHA4ODgccPw8PAHAOByDxx4eDw58ccDz/jwf/HA8ODgecHwf/AHAOB7/hw4P/g48c8Bz/n8f/PAcOHgOcHwf/AHAeA7/hw8H/A44c8Bz/n8H+PAcOHgOcDwH+AHAeA5+BweD8A"),  # Filipino: MALIGAYANG PASKO
    (179, 24, b"AAAAAHgAAAAAAAAAAAAAAAAAAAAAAEAAABgAeAAAAAAAAAAAAAAAAAAAAAAB4AAAeAB4AAAAAAAAAAAAAAAAAAAAAAfgAAH8ADgAAAAAAAAAAAAAAAAAAAAAH+AAB/gAOAAAAAAAAAAAAAAAAAAAAAA/gAAPwAA4AAAAAAAAAAAAAAAAAAAAAH4AAB8AADgAAAAAAAAAAAAAAAAAAEAAeAAAHgAAOAAAAAAAAAAAAAAAAAAB4AB8AAAfgAA4AAPwAAAAAA8AeAAABwHgAD4A4A/AODgIB/gAAAIADwD8AAAHAeAwHwDwB8A8PB4H/AAADgcPAf4Hh4cA4HgPgOAB4Dw8Hg88AAAPBw8D/weHhwDgeAeA4AHwHjweDxwAYA8PDwePB4eHgPA8B8DwAPAePB4eHADwDw8Ph4eHh4eA4DwDwPgA8B4+//+8APAH35/fx//f3+PgP4fA/wfwHj////wA4Af//////////+A//4B///AeH///+ADgB/////////3/wD//gD//4DwP4/HwAOAP+Pj8/vj8+H8Ae/4AD/8AfAAAAAAA8A8AAAA8AAAAAAD4AAAAAAH4AAAAAAD4PgAAAAAAAAAAA/AAAAAAB/AAAAAAAH/+AAAAAAAAAAAP4AAAAAAH4AAcAAAAP/wAAAAAAAAADn/AAAAAAAOAABwAAAAf8AAAAAAAAAAP9wAAAAAAAgAAHAAAAAAAAAAAAAAAAAZkAAAA"),  # Persian: کریسمس مبارک
    (168, 24, b"AAAAAHgAAAAAAAAAAAAAAAAAAAACAAAYAHgAAAAAAAAAAAAAAAAAAAAPAAB4AHgAAAAAAAAAAAAAAAAAAAA/AAH8ADgAAAAAAAAAAAAAAAAAAAD/AAf4ADgAAAAAAAAAAAAAAAAAAAH8AA/AADgAAAAAAAAAAAAAAAAAAAPwAB8AADgAAAAAAAAAAAAAAAACAAPAAB4AADgAAAAAAAAAAAAAAAAPAAPgAB+AADgAA/AAAAAADwB4AAAPAAHw4A/AODgIB/gAAAIADwD8AAAPAYD48AfAPDweB/wAAA4HDwH+B4eHA8B84AHgPDweDzwAAA8HDwP/B4eHA8A84AHwHjweDxwAYA8PDwePB4eHgeA+8ADwHjweHhwA8A8PD4eHh4eHgeAe+ADwHj7//7wA8Affn9/H/9/fAfw+/wfwHj////wA4Af/////////Af/8f//wHh////gA4Af////////+Af/8P//gPA/j8fAA4A/4+Pz++Pz8A9/wD/8AfAAAAAAA8A8AAAA8AAAAB8AAAAAB+AAAAAAA+D4AAAAAAAAAH4AAAAAH8AAAAAAAf/4AAAAAAAAAfwAAAAAH4AAcAAAAP/wAAAAAAAAAfgAAAAADgAAcAAAAH/AAAAAAAAAAOAAAAAACAAAcAAAAAAAAAAAAAAAAIAAA"),  # Urdu: کرسمس مبارک
    (131, 26, b"B4AAAAAAAAAAAAAAAAAAAAAfwAAAAAAAAAAAAAAAAAAAAD/gAAAAAAAAAAAAAAAAAAAAOOAAAAAAAAAAAAAAAAAAAAA44AAAAAAAAAAAAAAAAAAAADgAAAAAAAAAAAAAAAAAAAAA//////4P//4Hg////////+D//////g///geD////////4P//9///D//+B8P//3/////AOADhw4cOHDgBw54OOADgA4A4POHDhw4cOAHDj/44P+DzgDj/4cOHDhw4AcOH/jh/4/+AOf/h/4f+H/gB/4f+OP/n/4A5w8H/h/4f+AH/ng444OcPADnBwf+H/h/4Af+cDhjg5wcAOcPjw48OPDgDw54eAODnD4A5/+PDjw48OAPDj/4A8Of/gDj+44OODjg4A4OH/gB/4/uAODzgA4AOADgAA4HuAD/B44A4HPADgA4AOAADgA4AD4ADwAAcAAAAAAAAAAAAAAAAAAAAABwAAAAAAAABAAAAAAAAAAAA/AAAAAAAAAH/AAAAAAAAAAD+AAAAAAAAAf8AAAAAAAAAAPcAAAAAAAAAfAAAAAAAAAAAAwAAAAAAAAAAAAAAAAAAAA=="),  # Punjabi: ਕ੍ਰਿਸਮਸ ਮੁਬਾਰਕ
    (116, 23, b"B4AAAAAAAAAAAAAAAAAAB+AB8AAD4AAAAAAAAAAAB+AH+AAP+AAAAAAAAAAAAPAH/AAP/AAAAAAAAAAAAHAPHgAePgAAAAAAAAAAAHgPDgAeDgAAAAAAAAAAADAPDwAcDAAAAAAAAAAAAAAABwAcAAAAAAAAAAAA8Hh+BwAcA/B+Dx4PH4PA+Hj/BwAcB/D/Dx8PP8PA+Hj/hwAcD/D/jx8PP+PAOHgDxwAcDwAHjwcPAePAOHgDxwAcDxwDjwcPAOPAOHgDxwAcD/4DjwcPAOPAOHgDxwAcP/wH/wcPAf/A//j/hwAcP/D//x//P//A//j/hwAcP/j//x//P//A//j/BwAcB7z+Dx//P4PAeHj8BwAcBzz8Dw8PPwPAOHgeB4AeGDwfBwcPB8HAAD4P58AfP/wP58AHw/nwAD4H58AfP/gH58AHwfnwAB4B48APD+AB48ADwHjw"),  # Gujarati: મેરી ક્રિસમસ
    (167, 26, b"AAAAAAAAAAAAAAAAAAAAHgAAAAAAAAAAAAAAAAAAAAAAAAAAH4AAAAAAAAAAAAAAAAAAAAAAAAAAH4AAAAAAAAAAAAAAAAAAAAAAAAAAAcAAAAAAAAAAAAAAAAAAAAAAAAAAAcAAAAAAAAAAAAAAAAAAAAAAAAAAAOAAAAAA///////////////wB8f3x//////+///////////////wD+f/5//////+//////////f////wH/fv8//////+AHDgA8cAA4AAcOHAHHOOcOAAPHg4AHDgA8cHj8P8cOHAD3OPcOP8/Pw4f/Dgf8cP/+P88OHAB3ODcOP8/f44f/Dh/8cf/+P98OHAAPOA/+P84c44f/Dj/8ccPPDxwOHACOOB/+Dw/e84fHDjg8ccOPDh4eHAH+OB/+DhfP44OHDjg8ccePD//+HAH8OA8OD//C44AHDjw8cf/+B//+HAH8OAcOB/8D44AHDh48cP/+AePOHAB+OAAOAef/w4AHDg88cDx4AAAOHAAPOAAOAAP/g4AHDgY8cAAAAAAOHAAGPAAOAAH8A4AAAAAAAAAAAAAAAAAAfgAAAAAAAAAAAAAAAAAAAAAAAAAGPgAAAAAAAAAAAAAAAAAAAAAAAAAPBwAAAAAAAAAAAAAAAAAAAAAAAAAH/gAAAAAAAAAAAAAAAAAAAAAAAAAB/gAAAAAAAAAAAAAAAAAAAAAAAAAAeAAAAAAAAA"),  # Marathi: नाताळच्या शुभेच्छा
    (204, 26, b"H+AAAAAAAAAAAAAeAAAAAAAAAAAAAAAAAAA/+AAAAAAAAAAAAB8AAAAAAAAAAAAAAAAAAH/+AAAAAAAAAAAAH4AAAAAAAAAAAAAAAAAAeB8AAAAAAAAAAAABwAAAAAAAAAAAAAAAAABwB4AAAAAAAAAAAAHAAAAAAAAAAAAAAAAAAHgDwAAAAAAAAAAAAMAAAAAAAAAAAAAAAAAA////////////////+APj++P///////////D////////////////4B/P/8///////////8P////////////////gP+/f5//////////fwOADgAcOHhwHDgA4A4A45xzhwAcAcPDgBwcA4HuABw4eHAcOB7gDgB7nHuHA9wBw8OAHBwDh+/h/Dh4cfw4fv4OADucG4cP38HDw5/8HAOH7/n/+P/x//j+/w4AB5wH/x/f4cf/n/wcA48P+f/4//H/+OD/jgBHHA//HB/xx/+f/BwDjg457/j/8e/44eOOAP8cD/8cPHHH/58cHAOPPjjwOHhw8Dj/444A/hwHhx/8ccPDjhwcA4f+OHg4MHB4OH/jjgD+HAOHD/xxwYOAHBwDg+54PDgAcDw4P+eOAD8cAAcH/PHAA4AcHAOPjjAeOABwHjgA4w4AB5wABwAcYcADgBwcA48OAAw4AHAMOADgDgADHgAHABwBwAOAHBwABAAAAAAAAAAAAAAAAAA/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAx8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHg4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAP8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAA=="),  # Nepali: क्रिसमसको शुभकामना
    (219, 18, b"AHAABwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH+AB/AAYAAAAAAAAwAAAAAAAYAGAAAAAAAMAADjgA44AGAAAAAAAAMAAAAAAAGABgAAAAAADAAAwcAMGAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAMDADBgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB/4x54YPnjD/xnHwfPGAPwZ/zj4f+P/GP/B//gf8M//GH/84/4Zz+P/5wH+Gf85/H/D/hj/g//4H/DO4xzxzGP8Gc5njmMDxxnMOcx/g/wY/4eOYD/47GOc/cx3/xnOZ+5jg/MZzDnM/+f/Gf/H7mAx3OxjnM3Mdj8ZzmZuY4MzGcw5zMd2PxmO5m5gMczsY5zNzmY7mc5mbnMDMxnMOczHNjuZjmZuYD+87GOc/c/n8Zn/5+5/A/f5zD/8/jfxmf3n7mAfOOxjHHnHw+GZ/8POPgHn+cw/+Hxz4Zj5w85gAAAABwAAAAADmAAAAAAAAAAAGcAA8AOYAAAAAAAAB/4AAAAH//gAAAAAAAAAADz4f+f/+AAAAAAAAA/wAAAAD//4AAAAAAAAAAAx+P8P//gAAAAAAAAcAAAAAAf+AAAAAAAAAAAAP4DAB/4AAAAAAAAACAAAAAAB8AAAAAAAAAAAAB8AwAHwAAAAAAA"),  # Tamil: கிறிஸ்துமஸ் வாழ்த்துகள்
    (169, 26, b"AAAAAAf+AAAAAAAAAAAAAAAAAAAAAAAAAAAP/gAAAAAAAAAAAAAAAAAAAAAfAAAAD/wAAAIAAAAAAAAAAAAAAAAAH4AHAA4AAAAOAAAAAAAAAAABwAAAADnADwAP4AAAHgAAAAAAAAAAA8AAAAAfwB4AB+AABjgAAAAAAAAAAAeAAAAAD8c8AA/gAA5wAAAAAAAAAAHOAAAAAB/H+AYPAAAP8IHz/+H//wAB/geGCAB/4/OHD44AB/nD+//5//+Bg/8PxxwAf+Hjx4ePAAF54/3/+f//z+P/H++eAHDgA+OAD4Af+POceZnBHN/zhxznjwB/gYDjhgOAP/BweDn5/x3ce/wf44cAf+fg4Z+DgD/4efA5+f+PnDv/H8PHgD/38POfw8A5+DvGOPB/xxw5/58Dw4Agd3jznePAO5x7jjgAgcAcOQOeA8eA//c/5xz/gAP/8//4Af/AH/f/j///AH/nH+8cf4AD//P/8AH/gA/z/wf//wAfxgff2B8AAfPh8eAAfwAHwP4B/D4AQCAAP8AAAAAAAA4AAAAAAAIBgAAAAMBwAH7gAAAAAAAOAAAAAAAHOYAAAADg4ABvwAAAAAAADgAAAAAAB/+AAAAAf+AAZ8AAAAAAAAAAAAAAAAPvwAAAAD/AAHMwAAAAAAAAAAAAAAABz8AAAAAfgAB/8AAAAAAAAAAAAAAAAAHgAAAAAAAAP+AAAAAAAAAAAAAAAAAAAAAAAAAAAB/AAAAAAAAAAAAAAAAAAAAAAAA="),  # Telugu: క్రిస్మస్ శుభాకాంక్షలు
    (201, 26, b"AAAACAAAAAAAAwAAAAAAAGAAAQAABAACAAAAAAAcAAAAAAAHAAAAAAAA4AADgAAOAAcAAB8AABwAAAD4AAOAAAAAAABwAAOAAA4ABwAAP4AAHAAAA/gAA4AAAAAAAHAAAcAABwADgAAzgAAcAAAD8AADgAAAAAAAcAADwAAPAAeAAD/A//wD///AD/+wHx//wf/wfj/IH/8fP5gAH8D//AP///AP/zw/n//x/+H/P54f/j+/HAADgP/wA///8A/+PD/P//n/wf+/Hx/8P74+AAeAAwAADAdwDz8eOcOAeefjw8ePBxwzhw8A//ADnAAOd3AGf48zgcA8z/ODw4eODj+HhwD/8DscAOxz8APzjw8A4xx+c4HDw54OPweHgPvw/BwD8HHgD+OHHgDnnfxzgcPDng8//weA4OD+HAP4cAAPB4c8cO+d4POBw8OcDw//B4Dw4O8cA7xwAA4Pjzjx7j3B88PDw5wPB/+HAP/g5/wDn/AAD//+P//v+f/h////nA8HO/8Af+zj/MOP8AAP//4//8f5/8H///8cDwf5/gA/juHww4fAAAP4/A+fg+B/AH4+PhwPA/B8AAAGAADAAAAAAAAAAHAAAAAAAAAAAAAAAAAAAAYAAPAAAAAAAAAAcAAAAAAAAAAAAAAAAAAADgAB+AAAAAAAAABwAAAAAAAAAAAAAAAAAAAeAAPYAAAAAAAAAAAAAAAAAAAAAAAAAAAAD/wAB/gAAAAAAAAAAAAAAAAAAAAAAAAAAAAP+AAHeAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/gAAMMAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA/4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB+AAAAAAAAAAAAAAAAAAAAAAAAAAAAA=="),  # Kannada: ಕ್ರಿಸ್ಮಸ್ ಶುಭಾಶಯಗಳು
    (212, 18, b"AAAHgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAfwAAOcAAAAHOAAAAAAAAAAAAAAAAAAAPAAAAdwAAOcAAAAHOAAAAAAAAAAAAAAAAAAAPgAAAc4AAH4AAAAD8AAAAAAAAAAAAAAAAAAADgAAAA4AADwAAAAB4AAAAAAAAAAAAAAAAAAADgcD4A4++CA/AffBAA/+PwAg/gAD74IAfAGD/AcH8A5//HD/w//jgD///4Bx/wAH/8cA/gHH/AYGOA7jjDnPxxxhwHnZ4cDjw4AOOMOAxwOPPg4OGA7DjjnO5hxxwHOdx/Djn8eMOOOBwwOOdw5//w7DjjnO5hxxwGN5z/jDv8/MOOOP/+MO5wz//87DjjnO5hxxwGN5zHzDuczsOOOf//sO5wzOGc7jjjnc5xxxwGMd3G7DOdxuOOOZwzsM5w3GOc7jjjn45xxxwHOd3O7nOczuOOO4xzuc5wz//85zh/H/45w/gDv9z85/H4/nOH8f//n8fgx/545jg+H/4xwfABD5x44+DweGOD4P/PD4PA4AAAAAAAAAAAAAAAAAABwAAAAAAAAAAAAAAAeAAAAAAAAAAAAAAAAAA/gAAAAAAAAAAAAAAAOAAAAAAAAAAAAAAAAAA/AAAAAAAAAAAAAAAA"),  # Malayalam: ക്രിസ്മസ് ആശംസകൾ
    (150, 26, b"AAAAAAAAAAAAACYAAAAAAAAAGAAAAAAAAAAAAAA/AAAAAAAAAPwAAAAAAAAAAAAAOwAAAAAAAADsAAAD/AAAAAAAAB8AAAAAAAAAfAAAH/8AAAAAAAAeAAAAAAAAAHgAAD8PgAAAAAAAGAAAAAAAAABgAAAQA8AAAAAAABgAAAAAAAAAYAAAAAHAAAAAAAAYAAAAAAAAAGA8PgAA4AA8fgeP+Dx/AA/wPD/gfn8H4OAAf/+P//h//8A//H7/4H93D/hgAO/Hnfx87+Pg/Dzv4fD/fB54YADn4dz+HOfw4eAO5/h4/384HGAAR/DJ/w5P+HHP9k/+OHAHMBxgAA5448eOHjxzj/YeHhjgA7AcYADeOOcDhjgcM4OOOAcYwAO3mGAA/BjnAYY4DDOD/DgHGMHDv/jgAPgY7wGOeAxzgfh4wxjjwz344ADgOM+Djnwcc4AGeOc4//85+cAAfPvDx7wePeOABh3neH//H/+AAD//gf/4D//DgAYf//A+Pw+fAAAPzwD+cAfzg8AODzzgQAcAAAAAAAAAAAAAAAHAHgAAAOAHAAAAAAAAAAAAAAAA8DwAAADgBwAAAAAAAAAAAAAAAH/4AAAA//8AAAAAAAAAAAAAAAA/4AAAAH//AAAAAAAAAAAAAAAAAAAAAAA="),  # Sinhala: සුබ නත්තලක්
    (216, 24, b"AAAAAAAAAAAAAAAAAAAAAAADjwAAABwAAA8AAAAAAAAAAAAAAAAAAAAAAAAD/4AAAB4AAA8AAAAAAAAAAAAAAAAAAAAAAAAD/8AAAA8AAA8AAAAAAAAAAAAAAAAAAAAAAAAAc8AAAAcAAA8AAAAAAAAAAAAAAAAAAAAAAAAAc8AAAAcAAA8AH4B+A8ePAHh4HHAHAH4D4eAAA8Hh4B+AHA8cP8D/B+/fwPz8PHgHgP8H8/AAe8Pz8D/gHg8cf+H/j///wf/+PHwHgf+P//gB/8f/+H/gHg8eeePHnnz548eOODwDweeePjwB/88eOPnwDw8OeePD3jxx48ePeB4B48OeHjwD488ePPDwB48PAePD3jhw48ePeB4A88OeHjwDw88ePPBwA88PD8PD3jhw48ePeB548cOeHjwDw88ePPBx488HP4PD3jhw48ePePxwcAeeHjwDw88ePPBxwc8Hf+PD3jhx48ePePB4cB8eHDwDw88ePPDx4c8HeePDzgAB48APePx48B4OPDwD448APHjx48eP8PPDjwAB4cAOeDx/8B+P/DgB/4cAOH/h/8f+8PHDh4ABwcAeeB4/4AeH+DgA/wcAeD/A/4P+8PHng/AAAeAeeB4Pg8PD4HgAfgeAeB+APgH48PAAAP4AAAAAeB4AA4PAAAAAAAAAAAAAAAAA8PAAA/+AAAAAPB4AA8PAAAAAAAAAAAAAAAAA8PAAA//gAAAAPD4AA8PAAAAAAAAAAAAAAAAAf+AAAQHgAAAAH/wAAf+AAAAAAAAAAAAAAAAAP8AAAADwAAAAD/gAAf8AAAAAAAAAAAAAAAAAH4AAAABgAAAAB/AAAH4AAAAAAAAAAAAAAAAA"),  # Georgian: გილოცავთ შობას
    (217, 14, b"ADAAAAAAAAAAAAAAAAAAAAAAAAABgAAABgAAAP4wA+B8DxgwBwfA+AwYfDAHwPgMOYAfDAYAeAD/PAfw/h+YMAcP4fwMGP4wD+H8D/ngP4wHgf4AORgOOcY4GDAHHHOMDBnHPBxjjgfAwHHPAwGOAHAYDjnGMBgwBxxzjAwZxz4cY44H8MBxz4MBhgDgOMwZgDAYMYcYMwAMGYM3GAMABnnGYM3HGAYAwDDMGYAwGDGHGDMADBmDMxgD/gw5hmDMxhgHgMEwzBmAcBgxzxgzAAwZgzGYA/4MGYZgzGYYB4DDMMwZgGAcff8YMwAOOYMx2AMADBmGYMx2GAYA4znMGYBwHHx3GDMADjmDMBgDAA45zmDMBzgGAH8fjBmAfg/uB9gzAAfxgzAYAwAH8PxgzAPwBgA8DwwZgB8HxgfYMwAD4YMwGAMAA+B4YMwB4AYAAAAAAAADAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA4AAAAAAAAAAAAAAAAAAAAAAAAAAAAA="),  # Armenian: ՇՆՈՐՀԱՎՈՐ ՍՈՒՐԲ ԾՆՈՒՆԴ
    (215, 13, b"AAMAAAAAAAAAAAAAAAAAAAAAAAGgAAAAAAAAAAMAAAAAAAAAAAAAAAAAAAAAAAGwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA4O+YBw/APwOcd+Dg4O+cN9/hwcYZ+Dg/B8GO8eeYB4/gP4PMZ/Dw8eeeM8/h48YZ/Dw/j+GM8eMYB4xwMYPOxjDw8eMeMYDB48YZjDwxgDGY8eMYDYwwMYbGxjGw8eMbMYGB48YZjGwxgDG42WMYDMw4P4Znh/GY2WMbsYOBssYZ/GY/n/nw22MYDMw4P4Zjh+GY22MZsYcBtsYZ/GY/H/n422MYH8wwMc/jhmP422MZ8YYBtsYZjv4zGDnYzmMYH+xwMc/zhnP8zmMY8YwBnMcZjv8zjDGczmefuG/gP5wzhjcMzmeY89/hnMP5/cMxj/GMzm+f+H/APxw7hh8Ozm+Yd9/hnMHx+cOwx8GO"),  # Azerbaijani: MİLAD BAYRAMINIZ MÜBARƏK
    (220, 13, b"/B+OMcfx/H7/fwfgHHOH/v84GB/B+D+H5wMcMP4/xzOH8fj+/3+P8Bzhj/7/OBgfw/w/j+cDHDDncOMzBnHBwBxznDgdwdw4HDgYHAcOM5wHAxww53DhtgZxwcAcc5w4HYD4OBw4GBwHDnOcBwMcMP5gYf4OcfmAHH8YGB8AeDgcPxgfhgZzmAfjH/D8YGH+DHH5gBx/mBgfgHA4HD+YH8YGY5gH8x/w4HDjtwxxwcAccZw4HYH8OBw52BznDmOcBzscMOBw4zMcccHAHHGcOB3B/DgcOdgc5w5jnAc7HDDgP8cxv/n4/hx/j/Ac+HA4HD+YH+P944/n8xww4B+OMf/5/HwcfwfgHHhwOBw/GB+B+cOHx+McMAAAAAAwGAAAAAAAAAAYAAAAAAAAAAAAAAAAAAAAAAAAMBgAAAAAAAAAGAAAAAAAAAAAAAAAAAAAAAAAADAYAAAAAAAAABgAAAAAAAAAAAAAAAAAAA=="),  # Kazakh: РОЖДЕСТВО ҚҰТТЫ БОЛСЫН
    (220, 18, b"/gD8Bw/wH+H5//gOD8ADwHhweP8AfgP4A8Bw8P+D/wcP+B/j/f/8Hj/wA8D4cHj/gf+D/gfAcODvh/+HDnwcB/weHBx/+APg+HB458P/w74H4HHA48cDhw4eHAcAHBwccDgD4PhweOHDgcOPB+BzwOPPA4cODhwHABwePPA4A+H4cHjhx4HDjw5gd4DjjwPHDg8cB8AcDjjwPAPx+HB458eB444OcH8A/44Dxw4PH+PwHA444DwD8bhweP+HAeP+DnB/AP4OA8cODx/h+BwHcOA8A7O4cHj/hwHj+Bw4fwDvDwPHDg8cAHwcB3DwPAO7uHBw48eB47wf+H+A5w8Dhw4OHAAcHAdw8DgDuzhwcOHHgcOcH/hzgOOHA4cOHhwAHBwD4HA4A584cHDhw4HDjj/8ccDjx/+HDnwcB/wcA+B/+AOfOH/w58P/w484HHHg4cP/Bw/4H+f4HAPgP/ADnjg/4P+B/4OHeBxw4OHg/AcP4B/j8BwBwA/AA444H8D/AH4Dh/AecPAAAAAHAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAB8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"),  # Uzbek: ROJDESTVO MUBORAK
    (210, 15, b"fnBj/AHwcD+OAzhwPB4/DhwfgOH4d/H+/B/A/zDj/Afw+D/OAzhwPB4/jhw/gHHYZ/n+/h/AxzjjHAcQ+DnOAzhwPj4hzhw5gDOc5znAhxwAAxjDHA4A2DjOAzhwPj4AzhwxgDsMxxnAAxwABx3DHA4B3DjOAzhwPj4A7hwxgB8PxxnAA5wAfg2HHA4B3DnPwz/wPj4f7/wxgB4HhznAf5/Afg+HHA4BjD/P8z/wP24f7/xxgB4Hh/nAf5/ABweHHA4D/j8OczhwO24A7hxhgB8DB+HAA5wAA4cGHA4D/jgOMzhwO+4AzhxhgDuDBwHAAxwAA48GHAcDBjgOczhwO84BzhzhgHODBwHABxwA/z4eHAf3BzgP8zhwOc4/jh3/4HHDBwHA/h/A/jwcHAH3BzgP4zhwOc4/Dh3/4ODDBwHA/B/AAAAAAAAAAAAAAAAAAAAAAAHA4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHA4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHA4AAAAAAAAAAA"),  # Mongolian: ЗУЛ САРЫН МЭНД ХҮРГЭЕ
    (213, 17, b"8Dw/8P+B/geA8HwADwff8D/B/D4B+AfAH8f48Dw/8P/h/gPB4PwADwef/D/D/j8B+A/AP+f48Dw/8P/g/APB4PwADw8f/B+H/j8B+A/Af+Pw8Dw8APHweAHjwP4ADx4ePg8PBD8D+A/g8EHg8Dw8APDweAHjwe4ADzweHg8PAD+D+B7g8AHg8Dw8APDweAD3ge8AD3weHg8PADuD+B7w8AHg8Dw8APDweAD/Ac8AD3geHg8HwDuHeBzwfAHg//w/8PHweAB/A8cAD/AePg8H8DvHeDxwfwHg//w/8P/geAA+A8eAD/gf/A8D+DnHeDx4P4Hg//w/8P/AeAA+A4eAD/gf+A8A/DnOeDh4D8Hg8Dw8AP+AeAAcB/+AD7wf8A8APjnOeH/4A+Hg8Dw8APPAeAAcB//ADz4eeA8AHjjueH/8AeHg8Dw8APHgeAAcB//ADx4ePA8ADjj8eH/8AOHg8Dw8APHgeAAcDwPADw8ePA8MHjj8ePA8weHg8Dw/8PDw/AAcDwHgDw8eHh+P/jh8ePAe/+Pw8Dw/8PB5/gAcHgHgDweeDz/P/Dh4eeAe/8f48Dw/8PB9/gAcHgHgDwfeD7/H8Dh4eeAefwf4"),  # Swahili: HERI YA KRISMASI
    (217, 20, b"AAAAAAAAAIgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHcAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABzAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH8H/B+H/D/j4HD/AP+AODx/x/gD8P+P+P+D8AH/h/x/x/w/4+Bw/8D/gDg4f8f+D/j/j/j/j/gD/wf8/8f8P+PwcP/g/4A4eH/H/x/4/4/4/5/4B8AHAPAHADgD8HDg8OAAOPBwBw8eAOAOAOAeAAeABwDwBwA4A/hw4HjgADngcAcPHgDgDgDgHgAPAAf4+Af4P8O8cOB4/wA7wH+HDx8A4A/w/x8ADx+H/H4H/D/jvHDgeP+AP4B/x/4PwP8P+P+PwA8fh/w/h/w/455w4Hj/gD/Af8f8B/D/j/j/h/APH4cAD8cAOAOOcOB44AA/wHAH+AH4/44A4AH4DwOHAAPHADgDj3DgeOAAPeBwBzwAeOAOAOAAeAcDhwABxwA4A4fw4HjgADjwcAceADjgDgDgADgHg4cAgccAOAOH8ODw4AA48HAHDhA44A4A4BA4A/+H/P/H/D/jg/D/4P+AOHh/xw8f+OAP+P+f+AH/h/z/h/w/44Hw/8D/gDg8f8cHn/DgD/j/n/AA/wf8fwf8P+OB8P8A/4A4PH/HB4/g4A/4/4/gA="),  # Afrikaans: GESEËNDE KERSFEES
    (213, 22, b"B4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHOAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAD+A/AcB4DwOAcPH8H4fn/zwOB4B+HDwfgPA4H/D/wcD4D4OAcOH/H4/3/z4OD4D/HDh/4Pg4PuH/4cD8D4OAccHfDx/weD4OD8H/HHD/8Pg4eAHA4cD8D8OAc8HHjhwAcD8OD8HAHPDgcPw48APA4cHMD8OAd4HHjhwAcD8OHMHAHeHgcPw48APA8cHODOOAfwHHDh8AcDOOHOHwH8HgeM444/OA8cHODvOAfwH/Dg/AcDvOHOD8H8HAeO844/OA8cOHDnOAfwH8DgfgcDnOOHB+H8HAeOc48PPA8cP/DnuAf4HeDgHwcDnuP/AfH+HgeOe48HPA4cP/DjuAc4HODgBwcDjuP/AHHOHgcOO4cHHA4cf/jj+AccHHDgBwcDj+f/gHHHDgcOP4fvH/4ccDjh+AceHHjx/wcDh+cDn/HHj/8OH4P/D/wc8Djg+AcOHDn5/gcDg+8Dn+HDh/4OD4D+A/Ac4Dzg+AcPHD34/AcDg+4Dz8HDwfgOD4AAAAAcAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA8AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH4AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"),  # Esperanto: ĜOJAN KRISTNASKON
    (126, 26, b"AAAAAAAAAAAAAAAAAHAAAAAAAAAAAAAAAAAAAAB4AAAAAAAAAAAAAAAAAAAAPAAAAAAAAAAAAAAAAAAAAAwAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAADnA4HeB7/gD4HOBwOP+OAA54PBzg8/4A+BzweDj/jgAOOHw88OP+APwccPh4/44ADjh8OHHjgAD8HHD4cOAOAA44fjh5w4AA/hxw/HDgDgAOPO44O8P8AO8cedxw/w4ADhzueB+D/gDvHDnc8P+OAA4c7nAfg/4A55w53OD/jgAOHOdwDwOAAOOcOc7g4A4ADh/HcA8DgADj3D+O4OAOAA4Px/APA4AA4fwfj+DgDgAOD8fgDwOAAOH8H4/A4A4ADg/D4A8D/gDg/B+HwP+P/A4Hg+APA/4A4HwPB8D/j/wOB4PADwP+AOB8DweA/4/8DgAAAAAAAAAAAAAAAAAAAA4AAAAAAAAAAAAAAAAAAAD+AAAAAAAAAAAAAAAAAAAA/AAAAAAAAAAAAAAAAAAAAPgAAAAAAAAAAAAAAAAAAAA="),  # Haitian Creole: JWYE NWÈL
    (215, 22, b"/jwAA+AfH8eAfx/4/4AD+//gf/w8AeHh/5/w/jwAA+A/H8eAfx/4/+AD+//gf/x+AeHh/5/8/jwAA/A/H8eAfx/w//AD+//gf/x+AeHh/x/+ODwAA/A/BweAHB4A8PgA4BwAA4B+AeHh4B4eODwAA/B/BweAHB4A8HgA4BwAA4D/AeHh4B4eODwAA/h/BweAHB4A8DgA4BwAA4DnAeHh4B4eODwAA7h/BweAHB4A8DwA4BwAA4HnAeHh4B48ODwAA7jvBweAHB/w8DwA4BwAA4HngeHh/x/8ODwAA7jvBweAHB/w8DwA4BwAA4HDgeHh/x/4ODwD85zvBweAHB/w8DwA4Bwfg4PDgeHh/x/8ODwD853PBweAHB4A8DwA4Bwfg4P/weHh4B4eODwD853PBweAHB4A8HgA4Bwfg4P/weHh4B4eODwAA4/PBweAHB4A8HgA4BwAA4f/weHh4B4eODwAA4+PBweAHB4A8PAA4BwAA4eB4eHh4B4efD/wA4+PD4f+Ph/w//AB8BwAA4eB4eHh/x/+/j/wA4+PH8f+fx/4/+AD+BwAA48A4eHh/5/8/j/wA4cPH8f+fx/4/4AD+BwAA48A8eHh/5/wAAAAAAAAAAAAAAAAAAAAAAAAAAAAAcHAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA8PAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH9/AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAH5+AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAHh4AAAAA"),  # Maltese: IL-MILIED IT-TAJJEB
    (216, 18, b"AAAAAAAPAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAcAAAAAAAAADMAAAAAAAAAAAAAAAAAAAAAAAA4AAAAAAAAADMAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAPwH4cHj/PwAfhweP4H+D8B+ODz/5/gP8f4D+f4f8cHj/PwB/xweP+H+H+H/ODz/5/wP8f4H//4/8cHjgHgD/xweO+HAP+P/ODwPBz4OAcAPu4A4AcHjgHADgBweOPHAOAOAODwOBw8OAcAeA4B4AcHjgHAHgBweOPHAOAeAODwOBwcOAcA8A+B4AcHjgHAHgBweOOHAPgeAODwOBweOAcA8AfhwAf/j/HAHAB/+P+H+H4cAP/wOBweP8f44/PxwAf/j/HAHAB/+P4H+D8cAP/wOBweP8f44/D54AcHjgHAHgBweO8HAA+eAODwOBweOAcA8PA54AcHjgHAHgBweOcHAAOeAODwOBwcOAcA8HA44AcHjgHADgBweOOHAAOOAODwOBw8OAcAcH/4+8cHjgHgD7xweOPHAP+PvODwOBz4OAcAfv/wf8cHj/PwB/xweOHH+P8H/ODwOB/wP8f4P/fgH4cHj/PwAfhweOHn+H4B+ODwOB/AP8f4D+"),  # Luxembourgish: SCHÉI CHRËSCHTDEEG
    (120, 19, b"AAAAAAAeAAAAAAAAAAAAB//4AeAeAAH//4Af4AD+H//8APAeAAP//8Af+AH+P//+APAeAAf//+Af/AP+PPPfAPAf/A+eeeA4fAfHeOPPAfgP/g8eeeAwPg+DeOPPA/gH/w8eeeAAHg8AcOPPB/wHjw4ef+AAHg8A8OPPDzwHjw8ef8AAHg4A8OPPDh4PB48+f4AAHg4A8OPPDh4PB4/+AAAADh/w8OPPH88PB4f8AAAADh/w8OPPH+8PB4P8AAAADh/w8OPeH+eAB4A4AAAADgDweOP+HPeAB4B4AAAADgDweeP8PPeAB4B4AAAADgDwf+P4P+PAB4DwAAAADgDwP8AAP+PAB4DwAAAADgDwH4AAP4HgB4HgAAAADgDw"),  # Amharic: መልካም ገና
    (202, 18, b"/+P/jwB/ngPAHwDgHwf/7/eAe/3/+HwAfwD/4/+PAH+fB4AfgOAfh//v94B7/f/4fgD/wP/j/48Afw8HgB/A4D+H/+/jwHP5//j+Af+A8APADwAeB48AH8DgP4A8A8PA8PAPAP4D4YDwA8APAB4HnwAf4OA7wDwDw8Dw8A8A7wPAAPADwA8AHgPeAB/g4HvAPAPB4ODwDwHvA8AA8APADwAeA/wAHvDgecA8A8Hh4PAPAecD4ADwA/8PAB4B/AAe8OBx4DwDweHg8A8Bx4H4AP/D/w8AHgD4AB544PHgPAPA8cDwDwPHgP4A/8P/DwAeAfgAHnzg8eA8A8DzwPAPA8eAfwD/w8APAB4B/AAePODw8DwDwPPA8A8Dw8AfgPADwA8AHgP8AB4+4f/wPAPAc4DwDwf/wAfA8APADwAeB54AHh7h//A8A8B7gPAPB//AA8DwA8APAB4HjwAeD+P/+DwDwH+A8A8P/+ADwPADwA8AHg8PAB4P48B4PAPAPwDwDw8B44fA8AP/j/5/DweAHgfjwHg8D+A/A/gPDwHj/4DwA/+P/n+eB8AeB+fAPDwP8D8D/A8fAPP/APAD/4/+f7wDwB4D54A8PA/wHgP8Dx4A8f4A"),  # Latin: FELIX NATIVITAS
)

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

