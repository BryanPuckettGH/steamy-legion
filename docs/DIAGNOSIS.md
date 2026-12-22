# Diagnosis and acceptance log

Fill this in as results arrive. A saved report has most of the answers.

## Results

| Check | Loud unit | Quiet unit |
|---|---|---|
| BIOS | N3CN40WW | |
| SteamOS | 3.9.10 (20261217.1) | |
| Board temperature at idle | 39°C | |
| Fan check, while loud / at idle | Ignored: 7,284 before, 7,289 pass 1, 7,304 pass 2 | |
| Full speed override (from 1.1.0) | | |
| Windows, Full Fan Speed on or off | | |
| Windows, 30 minutes with it off | | |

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

### Next tests, in order

1. Loud unit, while loud, version 1.1.0: read **Full speed override**. If on, turn it off and listen.
2. If it is off: run the fan check on the quiet unit. If that passes, the method works and this unit is at fault. If the quiet unit ignores it too, the method is wrong for this BIOS.
3. Compare the fan chip sensors in both reports. One far above the others points to Theory A or D.

## Fan check

It writes a different level to each of the ten steps and reads the RPM (level × 75).

- Pass 1: `40 46 52 58 64 79 87 93 100 110`
- Pass 2, only if pass 1 is fast: `40 46 52 58 64 89 97 103 110 115`

If the RPM follows from pass 1 to pass 2, the chip obeys the table and is sitting on a hot step. If it does not move, the table is being ignored, or the fan is already at its limit. It stops at 70°C and always hands the fan back.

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
- [ ] Everything on screen is in English
