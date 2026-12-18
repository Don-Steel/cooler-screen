# cooler-screen

A small, open-source replacement for Thermalright's TRCC software for the LCD on AIO CPU coolers.
It draws a live dashboard on the cooler's 320x240 screen: **CPU, GPU, VRAM and RAM**, plus your
**Claude usage (5-hour session and weekly allowance, with reset countdowns)**.

![v2 screen](docs/screenshot-v2.png)

*(Rendered preview with sample numbers. v2 has a Matrix-style rain background that speeds up with CPU load,
glowing ring gauges that ease to new values and pulse red when you are nearly out, and live graphs behind the
CPU/GPU/VRAM/RAM tiles.)*

## Why

The stock TRCC app crashed for me (its bundled HWiNFO helper died inside NVIDIA's `nvml.dll`) and then showed
nothing. This project talks to the screen directly, has no kernel sensor driver, and reconnects by itself if the USB link drops.

## Status and compatibility

- **Tested on one device only:** Thermalright **Frozen Warframe**, USB `0416:5302`, model code `51` (320x240), Windows 11, NVIDIA GPU.
- Other coolers that share `0416:5302` may use a different resolution or orientation. The app logs a warning for any model code
  other than 51; please open an issue with the code if yours differs.
- **Windows only** (uses Windows fonts and the Windows idle timer).
- **CPU temperature and wattage are not shown.** Windows only exposes them to admin/driver-level tools. The CPU tile shows load and the busiest core.
- **Close TRCC before running this** (and disable its startup entry). Two programs writing to the screen will fight.

## Install

Requires Python 3.10+ and (for the Claude rings) the [Claude Code](https://claude.com/claude-code) CLI, installed and logged in.

```powershell
git clone https://github.com/DonEsposito/cooler-screen
cd cooler-screen
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe run.py            # run it
```

Start automatically at logon (per-user scheduled task, no admin needed):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-startup.ps1
# remove again:  scripts\uninstall-startup.ps1
```

## Claude usage

The two rings show how much of your allowance is **left** in the current 5-hour session and in the weekly window, and when each resets.

How the numbers are obtained: every 5 minutes the app runs one tiny headless request through the Claude Code CLI
(`claude -p`, Haiku, no tools, no connectors, no hooks; about **1,000 tokens**). The CLI's stream output includes a
`rate_limit_event` with the utilisation and reset time of both windows. The app **never reads your login token**; the CLI uses its own login.

- It works whether you use Claude Code in a terminal, in VS Code, or the desktop app.
- Turn it off with `--usage-every 0`; change the interval with `--usage-every 600` (seconds).
- If the `claude` command is not on your PATH, set the `COOLER_CLAUDE` environment variable to its full path.
- Optional second source: Claude Code's terminal status line can feed the same file for free. Add to `~/.claude/settings.json`:
  `"statusLine": {"type": "command", "command": "python -I \"C:/path/to/cooler-screen/tools/statusline.py\""}` (terminal version only).
- Rings are grey with "no data yet" until the first successful check. If the window has reset since the last check, the ring shows "ready".

> Note: this relies on Claude Code's current output format, which is not a documented public API and may change.

## Options

```
run.py [--style v1|v2] [--fps 8] [--idle-after 120] [--idle-fps 3] [--sleep-after 600]
       [--no-rain] [--usage-every 300] [--preview out.png [--demo]]
```

`--style v1` is the simpler static layout (bars instead of rings). `--preview out.png --demo` renders a frame to a PNG without touching the screen.

## CPU use

Measured on the author's PC (percent of one core; a 12-thread CPU would show about a twelfth of this overall):

| Mode | When | CPU |
|---|---|---|
| Active, 8 fps, with rain | you are at the PC | ~9% |
| Active, no rain (`--no-rain`) | | ~3.5% |
| Calm, 3 fps | 2 minutes without input | ~4% |
| Sleep, rain paused | 10 minutes without input | ~2% |

The app also runs at below-normal priority. Most of the cost is the 300 USB writes needed to send one full frame.

## How it works

- `cooler/device.py` is the whole screen driver: a 512-byte handshake, then 320x240 frames rotated 90 degrees, encoded as RGB565, with a 20-byte header,
  sent as 512-byte HID reports.
- `cooler/render2.py` draws the scene with Pillow; static layers and text are cached and redrawn only when they change; `cooler/rain.py` builds the rain from pre-rendered glyph bitmaps with numpy.
- `cooler/hub.py` reads sensors on a background thread (psutil, plus NVIDIA NVML in-process); `cooler/claude_probe.py` polls Claude usage.
- Logs: `%LOCALAPPDATA%\cooler-screen\app.log`.

`tools/` has small helpers: `test_pattern.py` (orientation test), `fps_test.py`, `probe_hid.py`.

## Credits and licence

The screen's USB protocol was worked out by the open-source
[thermalright-trcc-linux](https://github.com/Lexonight1/thermalright-trcc-linux) project (GPL-3.0-or-later), which in turn
reverse-engineered the vendor's Windows software. This project follows its protocol notes closely and is therefore released under the
same licence: **GPL-3.0-or-later** (see `LICENSE`).

Not affiliated with or endorsed by Thermalright or Anthropic. "Thermalright" and "Claude" belong to their respective owners and are used here only to describe compatibility.
Use at your own risk: this sends raw data to your cooler's display controller.
