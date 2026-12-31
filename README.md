# cooler-screen

An open-source dashboard for the small LCD on some AIO CPU coolers. It runs on the cooler's 320x240 screen and
shows **CPU, GPU, free VRAM and RAM**, with a Matrix-style background that speeds up with load.

Editions:

| Edition | Command | Shows |
|---|---|---|
| **Plain** (default) | `run.py` | CPU, GPU, free VRAM, RAM, live graphs, clock |
| **Claude** | `run.py --claude` | Plain, plus your Claude usage rings (5-hour and weekly, with reset times) and a CRT static alert when a Claude Code session is waiting for you |
| **AI** | `run.py --ai` | Claude edition with a column each for Claude, ChatGPT and Antigravity allowance left |
| **AI + Gemini app** | `run.py --gemini-app` | The same plus the Gemini app (needs the small browser add-on in `browser-addon/`) |

![plain edition](docs/screenshot-plain.png)

*(Rendered preview with sample numbers.)*

## Compatibility note

This project is not affiliated with Thermalright or Anthropic. "Thermalright" is named only because the screen
protocol was worked out for their coolers (model code 51, USB `0416:5302`). The Claude edition uses Claude Code
on your own PC; it never reads your login token.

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
git clone https://github.com/Don-Steel/cooler-screen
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

## Claude edition

Run with `--claude`. For a screen that starts at logon with Claude on, add `--claude` to the task (`CoolerScreen`) in Task Scheduler, or edit `scripts\install-startup.ps1`.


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

### Alert when Claude is waiting for you

![alert burst](docs/alert-burst.jpg)

*(12 frames of one burst: hard static, tearing, vertical-hold jumps, dropout lines and a colour split, then it decays back to the dashboard.)*

Claude Code can run a small command when it needs you. `tools/claude_hook.py` records that state, one small file per session,
and the screen reacts:

- **Needs your OK / has a question** -> a burst of static every 5-9 seconds, faint scanlines and glitch lines in between, and the header
  reads `NEEDS YOUR OK` / `QUESTION FOR YOU`. It stops the moment you answer, and gives up after 30 minutes.
- **Claude finished its turn** -> one short, softer burst and `FINISHED`.
- If you leave Claude Code unanswered for about a minute, it sends an "idle" notification, which also counts as waiting.
- The alert wakes the screen from idle/sleep mode, and works with several sessions at once.

Install the hooks (edits your *user* settings, keeps your other hooks, makes a one-time backup, safe to re-run):

```powershell
python scripts\install_claude_hooks.py            # remove again with --remove
```

Restart open Claude Code sessions afterwards: Claude Code reads hooks when a session starts. The hook only records the event name,
whether it is a permission prompt or question, and a timestamp. It never stores your prompts or Claude's output.
Colour: `--alert-colour fallout` (default, Pip-Boy green), `matrix` or `amber`. How violent: `--alert-strength 1.0` (0.5 gentle, 2.0 brutal). Turn the effect off with `--no-alert`.

## AI edition

`--ai` shows what is left for Claude, ChatGPT and Antigravity. The big ring is the 5-hour window, with the weekly figure below it;
if a service only has a weekly limit, the ring shows that.

- **ChatGPT**: asks the [Codex](https://github.com/openai/codex) CLI (`codex app-server`, `account/rateLimits/read`). OpenAI
  says ChatGPT and Codex [share one allowance](https://help.openai.com/en/articles/20001625-understanding-chatgpt-and-codex-shared-usage-limits)
  on Plus, Pro and Business from December 2026; Instant text chats do not count towards it. If `codex` is not on your PATH, set `COOLER_CODEX`.
- **Antigravity**: asks its CLI (`agy usage --json`) for its "Gemini Models" weekly quota. Google says each product
  has [its own limits](https://support.google.com/googleone/answer/16286513), so this is not the Gemini app's allowance. If `agy` is not on your PATH or in
  `~/.gemini/bin`, set `COOLER_AGY`.

You need to be signed in to each tool. These two checks send no prompt, so they use no allowance, and the app never reads a login
token or saves an account id. If a check stops working for over an hour, that column shows how old its numbers are.

### Gemini app column

`--gemini-app` adds a fourth column for the Gemini app. Google has no official way for a program to read that number, so a small
add-on reads it from Gemini's own usage page in Chrome or Edge, where you are already signed in:

1. Open `chrome://extensions` (or `edge://extensions`) and turn on **Developer mode**.
2. Choose **Load unpacked** and pick the `browser-addon` folder.

Every 15 minutes while the browser is open, it opens `gemini.google.com/usage` in a background tab, reads the two percentages and
reset times, closes the tab, and passes them to this app on `127.0.0.1:8777`. It has no access to cookies or passwords and sends
nothing anywhere else. The page must be in English. It will stop working if Google changes the page; the column then shows how old
its number is. Click the add-on's icon to update straight away.

## Second screen: Cheap Yellow Display

`--cyd` also shows the allowances on an ESP32-2432S028 "Cheap Yellow Display" plugged in by USB. It uses the cable, not Wi-Fi, so
there are no addresses or passwords to set up. Flash it once with [PlatformIO](https://platformio.org/) (this replaces what is on it):

```powershell
cd cyd
pio run -t upload --upload-port COMx
```

Then start the app with `--cyd` (finds the port by itself) or `--cyd COMx`. Add `--gemini-app` for the Gemini column. If the PC stops
sending for 30 seconds, the display says "PC offline" and greys the numbers out. The message format is at the top of `cyd/src/main.cpp`.

## Options

```
run.py [--claude | --ai | --gemini-app] [--cyd [COMx]] [--style plain|v1|v2|v3] [--fps 8] [--idle-after 120] [--idle-fps 3] [--sleep-after 0]
       [--no-rain] [--alert-colour fallout|matrix|amber] [--no-alert] [--alert-strength 1.0] [--usage-every 300] [--preview out.png [--demo]]
```

`--claude` is the Claude edition (the old `--style v3`). `--style v2` is the Claude rings without the alert; `--style v1` is the older bars layout. The default is the plain edition. `--preview out.png --demo` renders a frame to a PNG without touching the screen.

## CPU use

Measured on the author's PC (percent of one core; a 12-thread CPU would show about a twelfth of this overall):

| Mode | When | CPU |
|---|---|---|
| Active, 8 fps, with rain | you are at the PC | ~9% |
| Active, no rain (`--no-rain`) | | ~3.5% |
| Calm, 3 fps (default while away) | 2 minutes without input | ~4% |
| Sleep, rain paused (`--sleep-after 600`, optional) | 10 minutes without input | ~2% |
| Alert flashing | Claude waiting for you | ~13% |

The app also runs at below-normal priority. Most of the cost is the 300 USB writes needed to send one full frame.

## How it works

- `cooler/device.py` is the whole screen driver: a 512-byte handshake, then 320x240 frames rotated 90 degrees, encoded as RGB565, with a 20-byte header,
  sent as 512-byte HID reports.
- `cooler/render2.py` draws the scene with Pillow; static layers and text are cached and redrawn only when they change; `cooler/rain.py` builds the rain from pre-rendered glyph bitmaps with numpy.
- `cooler/crt.py` is the static/tearing alert effect and `cooler/attention.py` reads what the hooks recorded. `cooler/hub.py` reads sensors on a background thread (psutil, plus NVIDIA NVML in-process); `cooler/claude_probe.py` polls Claude usage.
- Logs: `%LOCALAPPDATA%\cooler-screen\app.log`.

`tools/` has small helpers: `claude_hook.py` (the hook), `statusline.py`, `test_pattern.py` (orientation test), `fps_test.py`, `probe_hid.py`.

## Credits and licence

The screen's USB protocol was worked out by the open-source
[thermalright-trcc-linux](https://github.com/Lexonight1/thermalright-trcc-linux) project (GPL-3.0-or-later), which in turn
reverse-engineered the vendor's Windows software. This project follows its protocol notes closely and is therefore released under the
same licence: **GPL-3.0-or-later** (see `LICENSE`).

Not affiliated with or endorsed by Thermalright or Anthropic. "Thermalright" and "Claude" belong to their respective owners and are used here only to describe compatibility.
Use at your own risk: this sends raw data to your cooler's display controller.
