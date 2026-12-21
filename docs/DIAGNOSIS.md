# Diagnosis and acceptance log

Fill this in as results arrive. A saved report has most of the answers.

## Results

| Check | Loud unit | Quiet unit |
|---|---|---|
| BIOS | | |
| SteamOS | 3.9.10 | |
| Board temperature at idle | | |
| Fan check, while loud / at idle | | |
| Windows, Full Fan Speed on or off | | |
| Windows, 30 minutes with it off | | |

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
