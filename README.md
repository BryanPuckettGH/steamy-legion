<img src="docs/images/logo.svg" width="96" align="right" alt="">

# Steamy Legion

A [Decky Loader](https://decky.xyz/) plugin for the **original Lenovo Legion Go (83E1)** on SteamOS. Fan and power in one place, in plain English, and it never says the fan is fixed unless the measured RPM agrees.

![Settings that change with the charger, settings that change by battery level, and an almost empty battery](docs/images/panel.png)

*Screenshots come from a simulated Legion Go, not a real one.*

> **Status:** on the first real Legion Go it found the cause of a roaring fan, Lenovo's full speed override stuck on, and brought it from 7,400 to about 1,500 RPM. By ear, it stayed calm after two full power offs and a sleep. See [docs/DIAGNOSIS.md](docs/DIAGNOSIS.md).

<a href="https://www.buymeacoffee.com/builtbyaveteran"><img src="docs/images/coffee-button.png" width="217" height="50" alt="Buy me a coffee"></a>

## Install

You need Decky Loader. If Legion of Fans, SimpleDeckyTDP or Legion Center is on, turn it off in Decky first. LegionGoRemapper can stay. There is no need to unzip anything.

**From the zip**

1. Download `SteamyLegion.zip` on the Legion Go: open [download/SteamyLegion.zip](download/SteamyLegion.zip) and press the download button.
2. In Game Mode open Decky, go to its settings, General, and turn on Developer mode.
3. In the new Developer tab choose **Install Plugin from ZIP File** and pick the file.

**With one command** (Desktop Mode, Konsole)

```bash
curl -fL https://raw.githubusercontent.com/BryanPuckettGH/steamy-legion/main/install.sh | bash
```

## Updates

Open Steamy Legion. When there is a new version, an **Update** button is at the top: press it to see what changed, then update. Settings are kept. The new screens open by themselves; if they cannot, the panel says so and offers a **Restart Steam** button. Without one, **Check for updates** is at the bottom, and shows what changed so far.

The panel asks GitHub for the newest version number when you open it, at most every 6 hours. Nothing about you or the device is sent. The download is checked before the old version is removed.

## First five minutes

1. Open Steamy Legion. Everything is off, and nothing on the device has changed.
2. Close any game. Open **Help** and press **Find out why the fan is loud** while the fan is loud. It takes about 4 minutes, gets loud, and changes the power light for a while. A report is saved to the desktop by itself.
3. Read the answer:

| It says | It means |
|---|---|
| The fan is quiet and does what it is told | Software control works. Run it again when the noise is back |
| Steamy Legion can slow it down | Pick one of the choices at the top |
| Lenovo's full speed setting was stuck on | Found and turned off |
| Lenovo's full speed setting turns itself back on | The firmware or another tool sets it again |
| The fan chip thinks it is hot | One of the chip's own sensors is the likely problem. No plugin can safely correct that |
| The fan calms down in another power mode | The noise depends on the mode |
| Nothing changes this fan | The chip is not taking orders. If the fan is quiet in the BIOS, the fan itself is fine |
| It reacts, but not to its speed table | This way of steering does not work on this unit or BIOS |

## The fan recorder

It is always on and only reads. It writes down when the fan starts and stops roaring, follows it for 3 minutes after every wake-up, notes every power mode change and who made it, and compares the fan chip's state in a loud moment with a quiet one. All of it goes into the report and survives restarts.

## What it does

**On battery and plugged in** each have their own choices, for example low watts on the go and full power at the desk. **When should settings change?** at the top decides that: **When I plug in**, **By battery level** (one set above a percentage you choose, one below), or **Never**. Below it, pick which of the two you want to see and change; the one in use is marked. Until you change something for one of them, both do the same.

**Help me save my game** is an option for an almost empty battery. At 10%, or another level from 5 to 20%, everything goes to 8 W and a quiet fan, with a message on screen. It can also dim the screen, turn off Wi-Fi, and turn off Bluetooth when nothing is connected with it. All of that is off until you pick it, and goes back when the charger is in, even if the battery ran empty in between.

![The window that decides when to switch](docs/images/switch.png)

**Then one question:** how do you want to control it?

- **Together:** pick the kind of game, and fan, power and light follow.
- **Separately:** pick the fan (Quiet, Balanced, Loud) and the power (8, 15, 20 or 30 W, or your own watts) on their own, for example a quiet fan at 15 W, or full power on a dock with its own cooling. Either one can also be left to the device.
  **Choose your own speeds** opens a window where you drag the fan speed for each temperature, or change it with the controller. 90°C stays at 100%.
- **Off:** Steamy Legion leaves the fan and the power alone.

Only the settings that belong to the answer are shown. Picked while a game runs, a choice is remembered for that game.

| Together | Fan | Lenovo mode | Light |
|---|---|---|---|
| Indie games | Quiet | Quiet, about 8 W | Blue |
| Mid-size games | Balanced | Balanced, about 15 W | White |
| AAA games | Loud | Performance, about 20 W | Red |
| Full power | Loud | Custom, 30 W with short bursts up to 41 W | Purple |

![The window for your own fan curve](docs/images/curve.png)

**Lenovo's own shortcut.** The firmware steps through its modes with Legion button + Y, and the panel follows. In the SteamOS controller mode the Linux driver documents that this moves to the **right** Legion button. The panel shows which side applies. Not yet confirmed on a real device.

**Graphics and processor** run on automatic. Under Separately they can be changed in Advanced, from Save battery to clock limits, threads, boost, governor and energy preference. They share the total power and can never use more than that. Lenovo's full speed setting is in Advanced too.

- **Proves it.** After every request it compares the real RPM with what it asked for, and says so either way.
- **Tries, then stops.** If the fan ignores it: rewrite the table, then release and retake the fan twice. After that the firmware gets the fan back and you are told what to do next.
- **One owner for power.** SteamOS (default, the plugin never writes the watts or power mode) or Steamy Legion.
- **Keeps Lenovo's full speed setting off**, if you ask it to, in case it returns after a restart or sleep.
- **Choices per game, and for battery and charger** for power, fan, graphics and processor.
- **Cleans up.** Turning a control off, disabling the plugin or uninstalling it puts back what was there before, and a crash is cleaned up at the next start.
- **Names conflicts** with other fan and power tools.
- **Kid Mode**, under Advanced: a four digit PIN in front of every setting. It cannot stop someone from removing the app or using Desktop Mode. Forgot the PIN? Uninstall the app in Decky's settings and install it again.
- **Save and restore settings**, under Advanced: as named files on the desktop, an SD card or a USB drive. They also work on another Legion Go of the same model.
- **Goes together with [Glowy Legion](https://github.com/BryanPuckettGH/glowy-legion)** for the stick lights, back buttons and startup movies. Each app can install and open the other, and one Kid Mode PIN covers both.
- **Optional:** charge limit, heat warning, lowering the watts when it stays hot.

## Safety

- 100% fan from 90°C, or whenever the temperature cannot be read, while fan control is on.
- The hot steps never go below the firmware's own minimums.
- Any unexpected error hands the fan back to the firmware.
- On any model other than 83E1 it only reads.

It runs as root and writes to the fan controller through an unofficial route. Use it at your own risk.

## Develop

```bash
pnpm install
pnpm test          # needs python3 and pytest
pnpm run typecheck
pnpm run package   # download/SteamyLegion.zip
```

`download/SteamyLegion.zip` is built by hand with the last command and committed. Raise the version in `package.json` with each new one, and say what changed in `changes.json`, in plain words: once it is on `main`, every installed copy offers it as an update. GitHub runs the tests on every push, and one of them fails if the zip was not rebuilt.

| File | Holds |
|---|---|
| `py_modules/steamy/fan.py` | Fan control, RPM check, recovery |
| `py_modules/steamy/diagnose.py` | The full diagnosis |
| `py_modules/steamy/power.py` | TDP, GPU, CPU, charge limit, restoring originals |
| `py_modules/steamy/hw.py` | The only code that touches the hardware |
| `py_modules/steamy/update.py` | Finding and checking updates |
| `src/strings.ts` | Every visible word, ready for translation |
| `tests/fakes.py` | The simulated Legion Go |

## Say thanks

The app is free. If it helped you, you can buy me a coffee: press the button, or scan the code with a phone.

<a href="https://www.buymeacoffee.com/builtbyaveteran"><img src="docs/images/coffee-button.png" width="217" height="50" alt="Buy me a coffee"></a>

<a href="https://www.buymeacoffee.com/builtbyaveteran"><img src="docs/images/coffee-qr.png" width="200" alt="QR code for buymeacoffee.com/builtbyaveteran"></a>

## Credits

Built on code from [Legion of Fans](https://github.com/marcodifatta/legion-of-fans) by marcodifatta, which itself follows [SimpleDeckyTDP](https://github.com/aarron-lee/SimpleDeckyTDP) by Aarron Lee for power handling. Both are BSD-3-Clause and their notices are in [LICENSE](LICENSE).

Hardware facts were learned from [Legate](https://github.com/Maikuh/legate), [Panel de Control](https://github.com/Hooandee/panel-de-control) and [LeGo Decky Toolbox](https://github.com/kazzzzzzzzzzuya/LeGo-decky-toolbox). No code was copied from them. None of these projects endorse this one.
