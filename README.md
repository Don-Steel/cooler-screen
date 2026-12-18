# cooler-screen

Own replacement for Thermalright TRCC. Draws a 320x240 page on the CPU-cooler LCD
(Frozen Warframe, USB 0416:5302, model code 51): clock, Claude session + week usage, CPU / GPU / RAM.

## Run
    .venv\Scripts\python.exe run.py                 # v2 (default): matrix rain, Claude rings, CPU/GPU/VRAM/RAM graphs
    .venv\Scripts\python.exe run.py --style v1      # saved baseline (git tag v1): bars + tiles
    .venv\Scripts\python.exe run.py --fps 8 --no-rain   # lighter on the CPU (v2 uses ~25% of one core at 10 fps)
    .venv\Scripts\python.exe run.py                       # drive the screen
    .venv\Scripts\python.exe run.py --preview x.png --demo  # draw a frame to a PNG only
Log: %LOCALAPPDATA%\cooler-screen\app.log. Use `python -m`/python.exe only, never venv Scripts\*.exe launchers (Norton).

## Files
- cooler/device.py   HID driver (handshake + RGB565 frames, 90 deg clockwise rotate). Protocol from trcc-linux.
- cooler/render2.py  v2 scene (rings, rain, graphs). cooler/rain.py, cooler/hub.py (background sensor thread + history).
- cooler/render.py   v1 layout. cooler/sensors.py PC stats. cooler/claude_usage.py reads claude_usage.json.
- cooler/app.py      loop, auto-reconnect.  tools/statusline.py  Claude Code status-line feed.
- tools/test_pattern.py  orientation test (red TL, green TR, blue BL, yellow BR).

## Known facts / limits
- TRCC runs ELEVATED (scheduled task TRCCAppStartup, run level Highest); a normal shell cannot kill it.
  Both programs can write to the screen at once; close TRCC (its X button) for a clean test.
- CPU temperature and wattage need admin; not available yet (CPU tile shows busiest core instead).
- Claude usage: Claude Code's status line (settings.json "statusLine") feeds claude_usage.json, but the
  status line is terminal-CLI only; the VS Code panel does not run it. Undo: delete "statusLine" from ~/.claude/settings.json.
