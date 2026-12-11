# Measuring frame rate

Working notes for frame-rate work in Star Citizen: the measuring tools, how to start each, and how
to read and compare captures. Written 2026-12-11.

The PC's own parts and settings are not in this public repo. They are kept privately, and the PC
is set up by a separate, private kit: change a PC setting through that kit, not by hand, or a later
run of its scripts sets it back.

**Rules for this work:**
- No heavy Claude work (crew test runs, headless browsers) while the game runs.
- The GPU's power limit stays at its default.
- The BIOS stays as it is.

## Measuring tools

None of these starts with Windows except PresentMon's service.

| Tool | How to start it | What it is for |
| --- | --- | --- |
| PresentMon 2.6.1 (Intel) | Start menu, "PresentMon" | Overlay and captures in game. For each frame it shows the frame time and how long the CPU and the GPU were busy on it. **GPU busy close to the frame time:** GPU-bound, so resolution, upscaler and graphics settings matter. **GPU busy well below it:** CPU-bound, the usual case in Star Citizen; busy places, background programs and memory matter. Its service, `PresentMonSharedService`, always runs and sits idle when nothing captures. |
| PresentMon, console | `"C:\Program Files\Intel\PresentMon\PresentMonConsoleApplication\PresentMon-2.6.1-x64.exe" --process_name StarCitizen.exe --output_file <file>.csv --timed 60 --terminate_after_timed --restart_as_admin` | A timed capture to a CSV that Claude can read. It needs administrator rights, which `--restart_as_admin` asks for. `--hotkey "ALT+SHIFT+F11"` starts and stops a capture by key instead. The column names are in the file's first line. |
| HWiNFO 8.60 (free) | Start menu, choose "Sensors-only" | CPU effective clocks, package power and temperature, GPU power and throttle flags, live or logged by hand. To log, press "Logging start"; it writes a CSV, every 2 s by default. The free version cannot start logging by itself. |
| CPU power meter in Windows | `Get-Counter '\Energy Meter(rapl_package0_pkg)\Power'` | CPU package power in milliwatts. No install and no administrator rights needed. |
| nvidia-smi | `nvidia-smi --query-gpu=power.draw,clocks.gr,utilization.gpu,pstate,temperature.gpu --format=csv -l 1` | GPU power, clock, load and P-state once a second. Comes with the NVIDIA driver. |
| Process Explorer (Sysinternals Suite, Microsoft Store) | Start menu | What else uses the CPU or GPU while the game runs. |
| Autoruns (same suite) | Start menu | Everything that starts with Windows. |
| CrystalDiskInfo | Start menu | Health of the drive the game streams from. |
| WinDbg | Start menu | Reads crash dumps after a blue screen. |

## Working on frame rate

The tools only measure. The frame rate changes with the game's settings, with what else runs, and
with where you are in the game.

1. Capture a normal stretch of play in one busy place and one quiet one.
2. Read whether each capture is CPU-bound or GPU-bound.
3. Change one thing.
4. Capture the same places again, and compare.

Note each capture's place, settings and time, so the comparisons stay honest.
