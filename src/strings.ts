// Every word the user can see lives in this file, so another language only needs
// another copy of it.
import type { Diagnosis, Fan, Num, Source, State, SwitchBy } from "./api";

const n = (v: Num | undefined) => (v == null ? "?" : v.toLocaleString("en-US"));

export type Verdict = { tone: "good" | "wait" | "bad" | "idle"; text: string; detail?: string };

const MODE_NAMES: Record<string, string> = {
  "low-power": "Quiet",
  balanced: "Balanced",
  performance: "Performance",
  custom: "Custom",
};
export const modeName = (m: string | null | undefined) => (m ? (MODE_NAMES[m] ?? m) : "unknown");

const MODE_LIGHTS: Record<string, string> = { "low-power": "blue", balanced: "white", performance: "red", custom: "purple" };

const STAGES: Record<string, string> = {
  firmware: "firmware in control",
  override_on: "full speed override on",
  override_off: "full speed override off",
  table_1: "first speed table",
  table_2: "second speed table",
  "mode_low-power": "Quiet mode",
  mode_balanced: "Balanced mode",
  mode_performance: "Performance mode",
};

export const T = {
  name: "Steamy Legion",
  loading: "Reading your Legion Go…",
  chart: { now: "now", collecting: "Collecting data…", title: "Temperature, last 5 minutes" },
  unsupported: (model: string | null) =>
    `Steamy Legion only controls the original Legion Go (83E1). This device reports "${model ?? "unknown"}", so everything here is read only.`,
  ecMissing: "The fan chip cannot be read on this system, so fan control is unavailable.",
  conflict: (name: string, controls: string) =>
    `${name} is also installed and can control ${controls}. Turn it off in Decky's plugin list so the two do not fight.`,
  foreignTable:
    "Another tool had already taken over the fan. It has been left alone. Picking a choice below replaces it.",
  sister: {
    name: "Glowy Legion",
    what: "Stick lights, buttons and startup movies",
    get: "Get it",
    open: "Open",
    off: "Off in Decky",
    busy: "Downloading",
    notOpen: "It is still starting. Try again in a moment.",
  },
  credit: { by: "Created by Bryan Puckett", link: "github.com/BryanPuckettGH/steamy-legion" },
  metrics: { cpu: "CPU", gpu: "GPU", fan: "Fan", power: "Power", board: "Board", ssd: "SSD", limit: "limit", asked: "asked" },

  source: {
    title: "Choices for",
    order: ["battery", "charger"] as Source[],
    inUse: "In use now",
    by: { same: "Always the same", charger: "Follows the charger", level: "Follows the battery level" },
    change: "Change",
    saving: {
      text: "The battery is almost empty. Everything is on low, so you can save your game.",
      detail: "Plug in the charger and your own choices come back by themselves.",
    },
    stopSaving: "Go back to my own choices now",
    stopped: "Your own choices are back, although the battery is almost empty. Save your game soon.",
  },

  switching: {
    title: "When should it switch?",
    list: [
      ["same", "Always the same", "One set of choices, plugged in or not."],
      ["charger", "With the charger", "One set on battery, another one plugged in."],
      ["level", "With the battery level", "One set for a full battery, another one when it runs low."],
    ] as [SwitchBy, string, string][],
    at: (v: number) => `Switches at ${v}%`,
    levelNote: (now: Num) => `Plugged in counts as a full battery.${now == null ? "" : ` It is at ${now}% now.`}`,
    emptyTitle: "When the battery is almost empty",
    save: "Help me save my game",
    saveHelp: "Puts everything on low: 8 W and a quiet fan, whatever you picked. You get a message when it starts.",
    saveAt: (v: number) => `Starts at ${v}%`,
    extras: "To win a few more minutes, it can also:",
    extra: {
      save_dim: ["Dim the screen", "Darker, but you can still read it."],
      save_wifi: ["Turn off Wi-Fi", "Stops online games, downloads and cloud saves."],
      save_bluetooth: ["Turn off Bluetooth", "Only if no headphones or controllers use it."],
    } as Record<string, [string, string]>,
    back: "All of it goes back by itself when you plug in the charger.",
    bluetoothUsed: "Bluetooth stays on for now, because something is connected with it.",
    failed: "That could not be saved. Try again.",
  },

  about: {
    title: "About this app",
    version: (v: string) => `Version ${v}`,
    what: "Fan and power for the Lenovo Legion Go, in plain words.",
    points: [
      ["A fan you can trust", "It measures the real fan speed and tells you when the fan does not listen."],
      ["The right power for the game", "One tap sets the watts, the fan and the light. It can switch by itself with the charger or the battery."],
      ["Help when it matters", "It finds out why a fan is loud, and helps you save your game when the battery is almost empty."],
    ] as [string, string][],
    sister: "Made to go together",
    thanks: "Free and open source, BSD 3-Clause license. Built on ideas and code from Legion of Fans by marcodifatta and SimpleDeckyTDP by Aarron Lee. Not made by Lenovo or Valve.",
  },
  kid: {
    title: "Kid Mode",
    about: "Locks every setting in this app, and in Glowy Legion if you have it, with one PIN. Playing works as always, and the fan stays just as safe.",
    cannot: "It cannot stop someone from removing the app in Decky or using Desktop Mode. Removing the app also clears the PIN.",
    on: "Kid Mode is on",
    onHelp: "Enter the PIN to change settings",
    open: (left: string) => `Kid Mode is open for ${left}`,
    lockNow: "Press here to lock it now",
    seconds: (s: number) => `${s} seconds`,
    minutes: (m: number) => `${m} minutes`,
    turnOn: "Turn on Kid Mode",
    turnOff: "Turn off Kid Mode",
    newPin: "Change the PIN",
    titles: { unlock: "Enter the PIN", new: "Pick a PIN", again: "Once more", done: "Kid Mode is ready" },
    texts: {
      unlock: "This opens the settings for 5 minutes.",
      new: "Four digits. You need them to change anything later.",
      again: "Enter the same four digits again.",
      done: "The settings lock when you close this window. If you ever forget the PIN, uninstall the app in Decky's settings and install it again. An update keeps the PIN.",
    },
    lockIt: "Lock now",
    wrong: "That was not right. Try again.",
    wait: (left: string) => `Too many tries. Wait ${left}.`,
    forgot: "Forgot the PIN? Ask a grown-up to uninstall Steamy Legion in Decky's settings and install it again. Settings you saved can be restored afterward.",
    different: "Those were not the same. Start again.",
    failed: "That did not work. Try again.",
  },
  backup: {
    title: "Save and restore settings",
    open: "Save or restore settings",
    openHelp: "Keeps all your choices in a file, also when you remove the app",
    save: "Save what you have now",
    name: "Name",
    defaultName: "My settings",
    device: "This device",
    deviceHelp: "In a folder on the desktop",
    driveHelp: "SD card or USB drive",
    saveNow: "Save",
    saved: (name: string, place: string) => `Saved as "${name}" on ${place === "This device" ? "this device" : place}.`,
    saveFailed: "It could not be saved there. Is there room, and is the drive still in?",
    list: "Your saved settings",
    none: "Nothing saved yet.",
    restoreHelp: "Pick one to restore it. It also works on another Legion Go of the same model.",
    locked: "Kid Mode is on. Enter the PIN first to restore or delete.",
    otherModel: "Made on another model, so it cannot be used here",
    restore: "Restore",
    restored: (name: string) => `Done. "${name}" is in use now.`,
    delete: "Delete",
    sure: "Press again to delete",
    deleted: (name: string) => `"${name}" is deleted.`,
    failed: "That did not work. Try again.",
  },
  done: "Done",
  cancel: "Cancel",
  close: "Close",

  control: {
    title: "How do you want to control it?",
    list: [
      ["together", "Together", "Fan and power follow one choice."],
      ["separate", "Separately", "You pick the fan and the power yourself."],
      ["off", "Off", "Steamy Legion leaves the fan and the power alone."],
    ] as ["together" | "separate" | "off", string, string][],
  },

  modes: {
    title: "What are you playing?",
    savedFor: (game: string) => `Saved for ${game}`,
    names: { indie: "Indie games", middle: "Mid-size games", aaa: "AAA games", full: "Full power", own: "Your own wattage" } as Record<string, string>,
    list: [
      ["indie", "#4c8dff", "Quiet fan, 8 W, longest battery"],
      ["middle", "#ffffff", "Balanced fan, 15 W"],
      ["aaa", "#ff4d4d", "Loud fan, 20 W"],
      ["full", "#b06cff", ""],
    ] as [string, string, string][],
    full: (steady: Num | undefined) => `Loud fan, ${n(steady)} W, best plugged in`,
    needsCustom: "On this Legion Go the fan only listens in Custom mode. You get the same watts and fan, but the light stays purple.",
    contested: "Something keeps changing the power back, most often the TDP limit in Steam's performance menu. Turn that off, then pick again.",
    button: (side: string) => `Shortcut to try: hold the ${side} Legion button and press Y. Each press moves to the next choice.`,
    followed: (name: string) => `Switched to ${name}`,
  },

  fan: {
    speed: "Fan",
    names: { quiet: "Quiet", balanced: "Balanced", loud: "Loud", custom: "Choose your own speeds", device: "Automatic" } as Record<string, string>,
    about: {
      quiet: "Off while it is cool, and as quiet as it safely can be after that.",
      balanced: "Always a little air, faster in big games.",
      loud: "Keeps it as cool as possible.",
      custom: "You decide how fast the fan runs at each temperature.",
      device: "The Legion Go decides, with the fan speeds built in by Lenovo.",
    } as Record<string, string>,
    change: "Change your fan speeds",
    retry: "Try again",
  },

  curve: {
    title: "Your own fan speeds",
    titleFor: (source: string) => `Your own fan speeds: ${source}`,
    how: "Left is cool, right is hot. Drag a point up to make the fan faster at that temperature. With the controller, pick a temperature and press Y for faster or X for slower.",
    at: (t: number, v: number) => (v ? `At ${t}°C the fan runs at ${v}%` : `At ${t}°C the fan is off`),
    faster: "Faster",
    slower: "Slower",
    startFrom: "Start from",
    guard: (t: number) => `Safety: from ${t}°C the fan always runs at 100%.`,
    risky: (t: number) => `That is very little air at ${t}°C. The Legion Go may get hot and games may slow down.`,
    failed: "These speeds could not be saved. Try again.",
    save: "Save and use",
    cancel: "Cancel",
  },

  power: {
    choice: "Total power",
    intro: "Graphics and processor share the total power you picked, and can never use more than that. Leave both on Automatic for almost every game.",
    choices: (full: Num | undefined): Record<string, string> => ({
      indie: "Low, 8 W",
      middle: "Medium, 15 W",
      aaa: "High, 20 W",
      full: `Full, ${n(full)} W`,
      own: "Choose your own wattage",
      steamos: "Automatic",
    }),
    about: (peak: Num | undefined): Record<string, string> => ({
      indie: "Longest battery. Blue light.",
      middle: "For most games. White light.",
      aaa: "For big games. Red light.",
      full: `Short bursts of ${n(peak)} W. Best plugged in. Purple light.`,
      own: "More watts: faster, hotter, shorter battery. Purple light.",
      steamos: "SteamOS decides. You can change it in Steam's performance menu.",
    }),
    notReady: "The Lenovo power driver is not available, so the power cannot be set.",
    failed: "The last power change did not stick. The limit next to Power is what the device really uses.",
    game: (g: string | null) => g ?? "this game",
    real: "Watts in use (steady / short / peak)",
    tdp: (w: number) => `${w} W`,
    savedFor: (g: string | null) => (g ? `Saved for ${g}` : "Saved as your default"),
    gpu: "Graphics",
    gpuModes: { BALANCE: "Automatic", BATTERY: "Save battery", MAX: "Never slow down", RANGE: "Set speed limits" } as Record<string, string>,
    gpuHelp: {
      BALANCE: "Best for almost everything. Uses only what the game needs, and speeds up when it needs more.",
      BATTERY: "Always slow. Cooler and quieter, for very simple games.",
      MAX: "Does not rest between frames. Stays within your total power, but uses more battery.",
      RANGE: "Picks its own speed between your limits.",
    } as Record<string, string>,
    cpu: "Processor",
    cpuModes: { auto: "Automatic", battery: "Save battery", max: "Never slow down", manual: "Choose every option" } as Record<string, string>,
    cpuHelp: {
      auto: "Best for almost everything. Uses only what the game needs.",
      battery: "No extra bursts of speed. Cooler and quieter.",
      max: "Does not rest between tasks. Stays within your total power, but uses more battery.",
      manual: "For people who know these settings.",
    } as Record<string, string>,
    gpuWasted: "With this little power it rarely helps, and can even make games slower. Automatic is better here.",
    capped: (w: number) => `Too hot for a while: held at ${w} W until it cools down.`,
  },

  advanced: {
    title: "Advanced",
    intro: "Nothing here is needed for normal use.",
    pickSeparately: "Graphics and processor run on automatic. To change them, pick Separately at the top first.",
    changed: "Changed",
    groups: { games: "Games", gpu: "Graphics", cpu: "Processor", source: "Two sets of choices", heat: "Heat", fan: "Fan override", backup: "Your settings", info: "Technical details" },
    perGame: "Remember choices per game",
    perGameHelp: "What you change while a game runs is saved for that game",
    resetGame: (g: string) => `Forget my choices for ${g}`,
    follow: (other: string) => `Use the same as "${other}"`,
    followHelp: (shown: string) => `Forgets what you picked for "${shown}"`,
    gpuMin: (v: number) => `Never slower than ${v} MHz`,
    gpuMax: (v: number) => `Never faster than ${v} MHz`,
    smt: "Use all 16 threads",
    smtHelp: "Off uses 8, which can save power in small games",
    boost: "Allow bursts of extra speed (boost)",
    boostHelp: "Off means less heat and noise, and lower top speed",
    governor: "Speed control (governor)",
    governors: { powersave: "Adjusts to the game", performance: "Always fast" } as Record<string, string>,
    epp: "Leans toward (energy preference)",
    epps: {
      performance: "Speed only",
      balance_performance: "Mostly speed",
      default: "Default",
      balance_power: "Mostly battery",
      power: "Battery only",
    } as Record<string, string>,
    eppPinned: "Always fast ignores this",
    smtSleep: "All threads on before sleep",
    smtSleepHelp: "Avoids trouble when waking up",
    heatCap: "Lower the watts when it stays hot",
    heatCapHelp: (min: number) => `For Full power and your own wattage. 3 W less after every ${min} minutes above the limit, never below 15 W.`,
    heatCapTemp: (t: number) => `Limit: ${t}°C`,
    heatCapMinutes: (m: number) => `Every ${m} minutes`,
  },

  battery: {
    title: "Battery and alerts",
    level: "Battery",
    charging: (w: number) => `charging at ${w.toFixed(1)} W`,
    using: (w: number) => `using ${Math.abs(w).toFixed(1)} W`,
    idle: "idle",
    limit: "Stop charging at about 80%",
    limitHelp: "Good for the battery if it is usually plugged in",
    limitAlready: "The device is already limiting its charge",
    alert: "Warn me when it is hot",
    alertHelp: "A notification after 10 seconds above the limit",
    alertTemp: (t: number) => `Limit: ${t}°C`,
  },

  help: {
    title: "Diagnosis and report",
    check: "Run the full diagnosis",
    checkStop: "Stop the diagnosis",
    checkHelp:
      "Takes about 4 minutes with no game running. It changes one thing at a time and measures the fan: the full speed override, the speed table and each power mode. The fan will get loud and the power light will change color. If the override is stuck on, it is turned off for good. Everything else is put back, and a report is saved. It stops at 70°C.",
    checking: "Diagnosing the fan. Leave the device alone.",
    progress: (stage: string | null, done: number) => `Step ${done} of about 8: ${STAGES[stage ?? ""] ?? "starting"}`,
    checkStart: {
      too_warm: "Too warm for a fair test. Wait until it is under 65°C and try again.",
      game: "Close the game first, then try again.",
      unavailable: "The fan chip cannot be read on this system.",
      running: "It is already running.",
      locked: "Kid Mode is on. Enter the PIN at the top first.",
    } as Record<string, string>,
    override: "Full speed override",
    overrideHelp: "A separate Lenovo switch that ignores every fan curve. It should normally be off. Turning it on makes the fan loud.",
    turnOff: "Turn the override off",
    keepOff: "Keep the override off",
    keepOffHelp: "If it switches itself on again, for example after a restart, this turns it off within seconds. Never while the device is above 80°C.",
    keepOffLost: "The override keeps coming back, so Steamy Legion stopped fighting it for now. Save a report.",
    overrideOn: "The full speed override is ON. That alone explains a roaring fan. Turn it off here.",
    report: "Save report",
    reportHelp: "Writes everything worth knowing to a text file. No typing.",
    reportSaved: (p: string) => `Saved to ${p}`,
    reportFailed: "The report could not be saved.",
    lightTitle: "What the power light means",
    lights: [
      ["#4c8dff", "Blue: Quiet"],
      ["#ffffff", "White: Balanced"],
      ["#ff4d4d", "Red: Performance"],
      ["#b06cff", "Purple: Custom, for Full power or your own wattage"],
    ],
    modeNow: (m: string | null) => (m ? `${modeName(m)}${MODE_LIGHTS[m] ? ` (${MODE_LIGHTS[m]} light)` : ""}` : "–"),
    modeChanged: (was: string | null, byPlugin: boolean, ago: number) => {
      const when = ago < 90 ? `${ago} seconds` : ago < 5400 ? `${Math.round(ago / 60)} minutes` : `${Math.round(ago / 3600)} hours`;
      return `Changed from ${modeName(was)} ${when} ago by ${byPlugin ? "Steamy Legion" : "SteamOS, the firmware or another tool, not by Steamy Legion"}.`;
    },
    recorder: "Fan recorder",
    recorderText: (loud?: string, quiet?: string) =>
      loud && quiet
        ? "It has caught the fan both roaring and quiet. Save a report: it shows what differed inside the fan chip."
        : loud
          ? "It has caught the fan roaring, and is waiting for a quiet moment to compare with. It also follows the fan for 3 minutes after every wake-up. Nothing to do here."
          : "Always on. It writes down when the fan starts or stops roaring, and what the fan chip was told at that moment.",
    steamosMode: "SteamOS itself prefers Custom on this model. That is why the light turns purple after you pick another mode in the BIOS. It is not a fault. Picking a choice at the top changes it back.",
    info: { bios: "BIOS", os: "System", kernel: "Kernel", mode: "Power mode", chip: "Fan chip sensors (Lenovo's names)", lost: "Times the fan was taken back" },
  },

  update: {
    check: "Check for updates",
    install: (v: string) => `Update to ${v}`,
    busy: "Working on it…",
    none: "You have the newest version.",
    done: (v: string) => `Updated to ${v}`,
    reopen: (v: string) => `Version ${v} is installed. Restart Steam once to finish the update.`,
    broken: "This page could not be shown. Restarting Steam usually fixes it. The fan keeps running as set.",
    restart: "Restart Steam",
    restartHelp: "Save and close your game first. It takes about half a minute.",
    failed: "The update did not start. Nothing was changed. You can still install the zip from GitHub.",
    errors: {
      offline: "GitHub could not be reached. Check the Wi-Fi and try again.",
      not_found: "The update was not found on GitHub. Is the repository still public?",
      too_soon: "The new version is still being published. Try again in 5 minutes.",
      bad_file: "The downloaded file was damaged, so nothing was changed. Try again later.",
      locked: "Kid Mode is on. Enter the PIN at the top first.",
      up_to_date: "You have the newest version.",
    } as Record<string, string>,
  },

  stats: {
    title: "This session",
    time: "Time",
    tempMax: "Highest temperature",
    tempAvg: "Average temperature",
    hot: "Time above 85°C",
    rpm: "Fastest fan",
    watts: "Most power",
    reset: "Start over",
  },

  toast: {
    savingTitle: (percent: number) => `Battery at ${percent}%: save your game`,
    saving: "Everything is on low to give you more time. Plug in the charger to go back.",
    hot: (t: number) => `Your Legion Go has been at ${Math.round(t)}°C for 10 seconds. Try a choice with fewer watts.`,
    diagnosis: "The diagnosis is finished and a report is saved. Open Steamy Legion to read it.",
    stopped: (t: number) => `The fan is standing still at ${Math.round(t)}°C. Close the game and let it cool down.`,
    gaveUpTitle: "The fan is not listening",
    gaveUp: "The firmware has the fan again. Open Steamy Legion to see why.",
  },
};

/** What the two sets of choices are called depends on what switches between them. */
export function sourceName({ source, settings }: State, id: Source): string {
  if (source.by === "level") return id === "battery" ? `${settings.switch_level}% or less` : `Over ${settings.switch_level}%`;
  return id === "battery" ? "On battery" : "Plugged in";
}

export function sourceAbout(state: State): string {
  const { by, in_use, shown, follows, split } = state.source;
  if (by === "same") return "One set of choices for everything.";
  const other = sourceName(state, shown === "battery" ? "charger" : "battery");
  if (follows) return `The same as "${other}" until you change something below.`;
  const plug = in_use === "battery" ? "plug in" : "unplug";
  const level = state.settings.switch_level;
  const when = by === "charger" ? `when you ${plug} the charger` : in_use === "battery" ? `over ${level}%, or when you plug in the charger` : `at ${level}%`;
  if (shown !== in_use) return `Not in use now. It starts by itself ${when}.`;
  return split ? `It switches by itself ${when}.` : `Used all the time. Tap "${other}" if you want something else there.`;
}

/** Some firmware is reported to follow a custom fan table only in Custom mode. */
const modeHint = (mode: string | null) =>
  mode && mode !== "custom"
    ? ` The power mode is "${mode}", and the fan chip may only listen in Custom (purple light). To check that, pick Separately at the top, set Total power to Choose your own wattage, then try again.`
    : "";

/** The one sentence at the top. It is green only when the measured RPM agrees. */
export function fanVerdict(f: Fan, rpm: Num, mode: string | null): Verdict {
  const asked = `Asked for ${f.requested ?? "?"}%`;
  const is = `the fan is at ${n(rpm)} RPM`;
  const hotStep = f.step
    ? `That speed matches step ${f.step} of 10 in the fan chip, a hot step, although the CPU is cool. The chip's own sensor may be reading wrong.`
    : "The firmware is ignoring the curve.";
  switch (f.status) {
    case "off":
      return { tone: "idle", text: `The Legion Go runs its own fan: ${n(rpm)} RPM` };
    case "ok":
      return { tone: "good", text: `${asked}, and ${is}.`, detail: "Measured, not assumed." };
    case "settling":
      return { tone: "wait", text: `${asked}. Waiting for the fan to get there: ${n(rpm)} RPM.` };
    case "firmware_minimum":
      return { tone: "wait", text: `${asked}, ${is}.`, detail: "The board is still warm, so the firmware minimum applies. This is normal after a game." };
    case "recovering":
      return { tone: "bad", text: `${asked}, but ${is}.`, detail: `${hotStep} Trying to fix it, attempt ${f.attempts} of ${f.max_attempts}.` };
    case "unverified":
      return { tone: "wait", text: `${asked}, but the fan speed cannot be read, so there is no proof it worked.` };
    case "guard":
      return { tone: "wait", text: `Safety: fan at 100%, now ${n(rpm)} RPM.`, detail: "The device is very hot, or its temperature cannot be read." };
    case "guard_slow":
      return { tone: "bad", text: `Very hot, and the fan is only at ${n(rpm)} RPM.`, detail: "Close the game and let it cool down. The fan may need repair." };
    case "paused":
      return { tone: "idle", text: "Going to sleep. The firmware has the fan." };
    case "checking":
      return { tone: "wait", text: T.help.checking };
    case "write_failed":
      return { tone: "bad", text: "The fan chip refused the new speed." };
    case "gave_up":
      switch (f.gave_up) {
        case "contested":
          return { tone: "bad", text: "Something keeps taking the fan away from Steamy Legion.", detail: "Turn off other fan or power tools, then try again. The firmware has the fan for now." };
        case "write_failed":
          return { tone: "bad", text: "The fan chip refused the new speed.", detail: "The firmware has the fan. Restart the device, then try again." };
        case "error":
          return { tone: "bad", text: "Fan control hit an error and stopped.", detail: "The firmware has the fan. Save a report below." };
        default:
          return {
            tone: "bad",
            text: `The fan ignored ${f.max_attempts} attempts and is at ${n(rpm)} RPM.`,
            detail: `The firmware has the fan again.${modeHint(mode) || " Next: run the full diagnosis below."}`,
          };
      }
    default:
      return { tone: "wait", text: f.status };
  }
}

/** What the whole diagnosis points at, in one sentence plus what to do next. */
export function diagnosisVerdict(d: Diagnosis): Verdict {
  const rpm = n(d.firmware_rpm);
  switch (d.conclusion) {
    case "works_now":
      return { tone: "good", text: "The fan is quiet and does what it is told.", detail: "Software control works right now. If the noise comes back, run this again while it is loud." };
    case "table_fixes_it":
      return { tone: "good", text: "The firmware runs the fan too fast, and Steamy Legion can slow it down.", detail: "Pick one of the choices at the top." };
    case "override_was_stuck":
      return { tone: "good", text: "Found it: the full speed override was stuck on.", detail: `It is off now, and the fan went from ${rpm} to ${n(d.override_cleared_rpm)} RPM. If the noise returns, look here first.` };
    case "override_returns":
      return { tone: "bad", text: "The full speed override switches itself back on.", detail: "Something in the firmware or another tool sets it again. The saved report has the details." };
    case "chip_thinks_hot":
      return { tone: "bad", text: `The fan chip listens, but it thinks it is hot${d.step ? ` (step ${d.step} of 10)` : ""}.`, detail: "The CPU is cool, so one of the chip's own sensors is the likely problem. The report lists all of them. No plugin can safely correct a sensor." };
    case "mode_matters":
      return { tone: "wait", text: `The fan calms down in another power mode: ${(d.quiet_modes ?? []).map(modeName).join(", ")}.`, detail: "So the noise depends on the power mode, not on the fan itself. The saved report has the details." };
    case "nothing_moves_it":
      return { tone: "bad", text: `Nothing changes this fan. It stayed near ${rpm} RPM through every test.`, detail: "The curve, the override and the power modes all made no difference, so the fan chip is not taking orders. If the fan is quiet in the BIOS, the fan itself is fine and something puts the chip in this state while the system starts. The saved report shows what the chip was told." };
    case "table_ignored":
      return { tone: "bad", text: "The fan reacts to some things, but not to its speed table.", detail: "So the fan itself works, but Steamy Legion's way of steering it does not on this unit. A report from a second Legion Go that is quiet would show whether it is this unit or this BIOS." };
    default:
      return {
        tone: "wait",
        text: "The diagnosis stopped early. Everything was put back.",
        detail:
          d.why === "temperature" ? "The device got too warm. Let it cool down and try again."
          : d.why === "write_failed" ? "The fan chip refused a write."
          : d.why === "no_rpm" ? "The fan speed could not be read."
          : undefined,
      };
  }
}

/** The measurements behind the verdict, one line each. */
export function diagnosisLines(d: Diagnosis): string[] {
  const out: string[] = [];
  const line = (label: string, v: Num | undefined) => v != null && out.push(`${label}: ${n(v)} RPM`);
  line("Firmware in control", d.firmware_rpm);
  if (d.override != null) out.push(`Full speed override at the start: ${d.override ? "ON" : "off"}`);
  line("Override switched off", d.override_cleared_rpm);
  line("Override switched on for a test", d.override_on_rpm);
  line("Override off again", d.after_override_rpm);
  line("Speed table 1", d.table_1_rpm);
  line("Speed table 2", d.table_2_rpm);
  for (const [m, v] of Object.entries(d.modes ?? {})) {
    if (v.refused) out.push(`${modeName(m)} mode: refused by the firmware`);
    else line(`${modeName(m)} mode`, v.rpm);
    if (v.reverted_after != null) out.push(`${modeName(m)} was switched back to ${modeName(v.reverted_to)} after ${v.reverted_after} s`);
  }
  for (const f of d.findings) {
    if (f.code === "ec_version") out.push(`BIOS ${f.bios} and fan chip firmware ${f.ec} do not match. Reinstalling the BIOS update may help.`);
    if (f.code === "other_tool") out.push(`${f.name} was on during the test and may have interfered. Turn it off in Decky and run this again.`);
    if (f.code === "sensor_hot") out.push(`Fan chip sensor ${f.name} reads ${f.temp}°C while the CPU is at ${f.cpu}°C`);
  }
  return out;
}
