# Diagnosis and acceptance log

Fill this in as results arrive. A saved report has most of the answers.

## Results

| Check | Loud unit | Quiet unit |
|---|---|---|
| BIOS | N3CN40WW | |
| SteamOS | 3.9.10 (20261217.1) | |
| Board temperature at idle | 39°C | |
| Fan check, while loud / at idle | Ignored: 7,284 before, 7,289 pass 1, 7,304 pass 2 | |
| Full speed override | **On at the start, stuck** | |
| Full diagnosis (1.3.0) | `override_was_stuck`: 7,404 RPM, then 3,405 once cleared | |
| Fan in the BIOS | Quiet | |
| Performance (red) mode | Not tried by hand, the diagnosis covers it | |
| History | Was packed with dust, probably loud in Windows too | |
| Windows, Full Fan Speed on or off | | |
| Windows, 30 minutes with it off | | |

## Found: the full speed override was stuck on (loud unit, December 21, 2026, 19:34)

Theory B was right. With version 1.3.0:

| Step | RPM |
|---|---|
| Firmware in control, override on | 7,404 |
| Override switched off | 3,405 after 35 seconds, still slowing down |
| Speed table asking for 3,000 | 2,988 |
| Firmware in control in Quiet, Balanced, Performance | 3,214, 3,220, 3,223 |
| Plugin asking for 21% (1,575) | 1,522 |

What else it settles:

- The addresses for the override and the table are right on N3CN40WW. BIOS and fan chip firmware versions match (1.40).
- A sleep from 19:14 to 19:27 did not clear the override, and it was still on after several restarts and BIOS visits. What set it is unknown. On Windows, Legion Space's Full Fan Speed is one way, and at least two other Windows fan tools for this model use the same setting by themselves. Any tool that is stopped or removed while it is on leaves it on.
- Full speed is not the same number everywhere: another owner [measured](https://github.com/shinks/legion-go-fan-bazzite) 7,986 to 8,325 RPM. So Steamy Legion reads the setting itself and does not guess from the speed.
- Lenovo's own idle speed is about 3,200 RPM in every mode at 45°C, so the plugin's Quiet is quieter than the firmware.
- SteamOS's own file on the device prefers Custom. After choosing Balanced in Steam's performance menu and in the BIOS, the next start stayed white.
- The sleep and awake flags were normal, so the idea about them below is not needed to explain the noise.

After the fix the fan stayed calm through two full power offs and a sleep, by ear. With the plugin's fan control off it runs at about 3,600 RPM, which is Lenovo's own curve.

Still open: does the table also work in Quiet, Balanced and Performance mode. So far it was only measured in Custom. If it does not, Steamy Legion (1.6.0 and later) notices and uses Custom with the same watts.

## Reading of the first report (loud unit, December 21, 2026)

CPU 37 to 40°C, on battery, power mode Custom, no other tool found. The table read back exactly as written, the switch stayed on, and control was never lost. The RPM only ever read 7,284 or 7,309, whatever was asked.

| Theory | After this report |
|---|---|
| A: the fan chip thinks it is hot | Weaker, not excluded. Steps 1 to 8 are excluded, because the RPM would have moved. Steps 9 and 10 remain possible only if this fan tops out near 7,300. The board sensor, which comes from the same chip, read a normal 39°C, but the chip has others |
| B: full speed override stuck on | Fits, now the first thing to check. Against it: another unit reportedly reaches 8,000 to 8,300 RPM with it on |
| C: two tools fighting | Excluded for this run: mode stayed Custom, control lost 0 times |
| D: failing hardware | Possible. A dead control line is less likely, since the fan was quiet in the BIOS and has dropped to 0 RPM before |

Not Custom mode being missing either: the mode was Custom.

**The override can be read directly.** Lenovo's DSDT ([published dumps](https://github.com/hhd-dev/hwinfo/tree/master/devices/legion_go)) shows that firmware feature `0x04020000` is one bit, `FFSS`, at `0xFE0B038A` bit 0, right before the RPM. It is in the same place in all ten published BIOS dumps, N3CN26WW to N3CN39WW. N3CN40WW is not published, so that is an inference. No `acpi_call` and no Windows needed.

## What the troubleshooting log adds

- **The fan can run slowly.** It is quiet in the BIOS and once stood at 0 RPM after the screen was turned off and on. So the fan and its control line work at least some of the time, and "nothing moves it" does not mean "replace the fan".
- **Already ruled out by hand:** all plugins off, Quiet, Balanced and Custom power modes, "Enable updated fan control", every Legion of Fans profile I tried, heat.
- **Purple after boot is most likely intended.** Valve's own device file for this model, in a July 2025 copy of `steamos-manager` (`legion-go-series.toml`), names Custom as the suggested mode. The report reads the file on the device to confirm it. The fan was loud in every mode anyway.

### New lead: what the chip is told about sleep

In all published firmware dumps, Lenovo's sleep code sets a flag (`ECMS`, `0xFE0B0353` bit 1) in the fan chip when the device goes to sleep. On waking it clears it and sets another (`ECRD`, bit 0). So the chip is told whether a system is awake. Quiet in the BIOS, loud once SteamOS loads, and 0 RPM right after waking would all fit a chip that behaves differently depending on those flags. **This is an idea, not a finding.** The recorder logs the flags so it can be checked. The plugin never writes them.

### Next tests, in order

1. Loud unit, version 1.2.0: run the full diagnosis while it is loud.
2. Put it to sleep, wake it, wait 3 minutes, save a report. The recorder catches whatever the fan does.
3. Quiet unit: run the full diagnosis once, as a control.

## The full diagnosis

One change at a time, 20 to 45 seconds each, with RPM, temperatures and flags logged every second:

1. Firmware in control.
2. Full speed override. If it was on: off, and left off. If it was off: on, then off again.
3. Speed table 1: `40 46 52 58 64 79 87 93 100 110` (level × 75 = RPM).
4. Speed table 2, only if table 1 is fast: `40 46 52 58 64 89 97 103 110 115`. If the RPM follows, the chip obeys and sits on a hot step. If not, the table is ignored.
5. Quiet, Balanced and Performance mode, noting whether something switches them back.

It stops at 70°C. The mode, watts, table and override are put back, also when it is stopped or the plugin is closed half way.

## Open questions the plugin helps answer

- **Does the fan table work outside Custom mode?** Fan control never changes the power mode. Set Balanced, turn on Quiet, and read the verdict. Legate says the curve only applies in Custom.
- **What forces Custom at boot?** `mode_changed` events in the report show changes made after the plugin started.

## Done means all of this passes on the loud unit

- [ ] Fresh install changes nothing until something is turned on
- [ ] With Quiet on and the CPU under 50°C, the measured RPM matches the request
- [ ] It still matches after 10 restarts and 10 sleep and wake cycles
- [ ] It survives a mode change made from SteamOS
- [ ] If the fan ignores the plugin, it says so within about a minute
- [ ] At 90°C the fan goes to 100%
- [ ] Killing the plugin never leaves the fan on an old table after restart
- [ ] Uninstalling returns fan, power and charging to how they were
- [ ] Everything on screen is in the language of Steam, or in English where there is no translation
