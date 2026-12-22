# Steamy Legion

A [Decky Loader](https://decky.xyz/) plugin for the **original Lenovo Legion Go (83E1)** on SteamOS. Fan and power in one place, in plain English, and it never says the fan is fixed unless the measured RPM agrees.

![The panel when the fan listens, when it does not, and the power section](docs/images/panel.png)

*Screenshots come from a simulated Legion Go, not a real one.*

> **Status: version 1.1.0 has not fixed a real Legion Go yet.** It has run on one, where it correctly reported a fan that ignores it. The checklist in [docs/DIAGNOSIS.md](docs/DIAGNOSIS.md) is what makes it "done".

## Install

You need Decky Loader. Turn off Legion of Fans, SimpleDeckyTDP and Legion Center in Decky first. LegionGoRemapper can stay.

**From the zip**

1. Download `SteamyLegion.zip` on the Legion Go: open [download/SteamyLegion.zip](download/SteamyLegion.zip) and press the download button. While this repository is private you have to be signed in to GitHub.
2. In Game Mode open Decky, go to its settings, General, and turn on Developer mode.
3. In the new Developer tab choose **Install Plugin from ZIP File** and pick the file.

**With one command** (Desktop Mode, Konsole; only works while this repository is public)

```bash
curl -fL https://raw.githubusercontent.com/BryanPuckettGH/steamy-legion/main/install.sh | bash
```

## First five minutes

1. Open Steamy Legion. Everything is off, and nothing on the device has changed.
2. Close any game. Open **Fan check and report** and press **Run the fan check** while the fan is loud. It takes about a minute.
3. Read the answer:

| It says | It means |
|---|---|
| The fan chip listens, and it is on a cool step | Software control works. Turn on **Control the fan** and pick Quiet |
| The fan chip listens, but it thinks it is hot | The chip's own sensor is the likely problem. No plugin can safely fix that. Compare with a quiet unit, then look at repair |
| The fan ignored the test | If the power light is not purple, set a TDP limit in Steam's performance menu and run it again. Otherwise look at **Full speed override** on the same screen: if it is on, turn it off. If it is off, run the check on a quiet unit to compare |

4. Press **Save report**. The file lands on the desktop.

## What it does

- **Proves it.** After every request it compares the real RPM with what it asked for, and says so either way.
- **Tries, then stops.** If the fan ignores it: rewrite the table, then release and retake the fan twice. After that the firmware gets the fan back and you are told what to do next.
- **One owner for power.** Choose SteamOS (default) or this plugin. In SteamOS mode it never writes the TDP or power mode.
- **Per-game profiles** for fan, TDP, GPU and CPU.
- **Cleans up.** Turning a control off, disabling the plugin or uninstalling it puts back what was there before, and a crash is cleaned up at the next start.
- **Names conflicts** with other fan and power tools.
- **Optional:** charge limit, heat warning, lowering the TDP when it stays hot, copying profiles from Legion of Fans or SimpleDeckyTDP.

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

`download/SteamyLegion.zip` is built by hand with the last command and committed. Raise the version in `package.json` with each new one. The GitHub build only runs when started from the Actions tab.

| File | Holds |
|---|---|
| `py_modules/steamy/fan.py` | Fan control, RPM check, recovery, fan check |
| `py_modules/steamy/power.py` | TDP, GPU, CPU, charge limit, restoring originals |
| `py_modules/steamy/hw.py` | The only code that touches the hardware |
| `src/strings.ts` | Every visible word, ready for translation |
| `tests/fakes.py` | The simulated Legion Go |

## Credits

Built on code from [Legion of Fans](https://github.com/marcodifatta/legion-of-fans) by marcodifatta, which itself follows [SimpleDeckyTDP](https://github.com/aarron-lee/SimpleDeckyTDP) by Aarron Lee for power handling. Both are BSD-3-Clause and their notices are in [LICENSE](LICENSE).

Hardware facts were learned from [Legate](https://github.com/Maikuh/legate), [Panel de Control](https://github.com/Hooandee/panel-de-control) and [LeGo Decky Toolbox](https://github.com/kazzzzzzzzzzuya/LeGo-decky-toolbox). No code was copied from them. None of these projects endorse this one.
