// Every word the user can see lives in this file, so another language only needs
// another copy of it.
import type { Diagnosis, Fan, Num } from "./api";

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
    `This plugin only controls the original Legion Go (83E1). This device reports "${model ?? "unknown"}", so everything here is read only.`,
  ecMissing: "The fan chip cannot be read on this system, so fan control is unavailable.",
  conflict: (name: string, controls: string) =>
    `${name} is also installed and can control ${controls}. Turn it off in Decky's plugin list so the two do not fight.`,
  foreignTable:
    "Another tool had already taken over the fan before this plugin started. It has been left alone. Turning on fan control here replaces it.",
  metrics: { cpu: "CPU", gpu: "GPU", fan: "Fan", power: "Power", board: "Board", ssd: "SSD", limit: "limit", asked: "asked" },

  modes: {
    title: "What are you playing?",
    savedFor: (game: string) => `Saved for ${game}`,
    list: [
      ["indie", "#4c8dff", "Indie games", "Quiet fan, about 8 W, longest battery"],
      ["middle", "#ffffff", "Mid-size games", "Balanced fan, about 15 W"],
      ["aaa", "#ff4d4d", "AAA games", "Cool fan, about 20 W, best performance"],
      ["off", "", "Off", "Lenovo runs the fan, SteamOS runs the power"],
    ] as [string, string, string, string][],
    own: "You are using your own mix of settings, set below.",
    needsCustom: "On this Legion Go the fan only listens in Custom mode. You get the same watts and fan, but the light stays purple.",
    contested: "Something keeps changing the power back, most often the TDP limit in Steam's performance menu. Turn that off, then pick a mode again.",
  },

  fan: {
    title: "Fan details",
    control: "Control the fan",
    controlOff: "Off. The firmware decides.",
    controlOn: (guard: number) => `Always 100% from ${guard}°C, whatever you pick`,
    preset: "Fan speed",
    presetGame: (game: string) => `Fan speed in ${game}`,
    sameAsUsual: "Same as usual",
    presets: {
      silent: "Silent",
      quiet: "Quiet",
      balanced: "Balanced",
      cool: "Cool",
      max: "Max",
      auto: "Auto",
      custom: "Custom",
    } as Record<string, string>,
    presetHelp: {
      silent: "Fan off up to 50°C, then the same as Quiet from 70°C",
      quiet: "Best for indie games and the home screen",
      balanced: "A little more air, still calm at idle",
      cool: "Full speed from 70°C, for heavy games",
      max: "Loud, coolest",
      auto: "Speeds up when it heats up fast, slows down gently",
      custom: "Your own curve, set below",
    } as Record<string, string>,
    link: "Fan speed also sets power and light",
    linkOff: "Off: the fan speed you pick changes only the fan. Power and light stay with whoever is chosen under Power.",
    linkOn: (mode: string) => `Now: ${mode}. If the light jumps back to purple, turn off the TDP limit in Steam's performance menu.`,
    asks: (level: number) => `Right now that is ${level}%, about ${n(level * 75)} RPM.`,
    notInControl: "This does nothing to the fan until you turn on Control the fan.",
    curve: "Fan curve",
    locked: "Safety: locked at 100%",
    retry: "Try again",
  },

  power: {
    title: "Power",
    owner: "Who controls power?",
    owners: { steamos: "SteamOS", linked: "The fan speed I pick", plugin: "My own TDP" } as Record<string, string>,
    ownerHelp: {
      steamos: "This plugin never touches the TDP or the power mode. Use the normal Steam performance menu.",
      linked: "Silent and Quiet use Lenovo's Quiet mode (blue). Balanced, Auto and Custom use Balanced (white). Cool and Max use Performance (red).",
      plugin: "You set the watts here. Lenovo only allows that in Custom mode, so the light stays purple.",
    } as Record<string, string>,
    notReady: "The Lenovo power driver is not available, so TDP cannot be set.",
    contested: "Something keeps changing the power settings back, so this plugin stopped insisting. Most often it is the TDP limit in Steam's performance menu: turn that off, then change any power setting here to try again.",
    failed: "The last power change did not stick. The values shown below are what the device really uses.",
    inUse: "Profile in use",
    default: "Default",
    defaultAc: "Default, plugged in",
    game: (g: string | null) => g ?? "This game",
    realTdp: "Real TDP (sustained / short / peak)",
    tdp: (w: number) => `TDP: ${w} W`,
    savedFor: (g: string | null) => (g ? `Saved for ${g}` : "Saved as your default"),
    resetGame: "Use my default for this game",
    gpuControl: "Control the GPU clock",
    gpuMode: "GPU mode",
    gpuModes: { BATTERY: "Battery", BALANCE: "Balanced", RANGE: "Range", FIXED: "Fixed" } as Record<string, string>,
    gpuHelp: {
      BATTERY: "Lowest clock: cooler and quieter",
      BALANCE: "The GPU decides (recommended)",
      RANGE: "Stays between two clocks you choose",
      FIXED: "Always the same clock",
    } as Record<string, string>,
    gpuMin: (v: number) => `Lowest clock: ${v} MHz`,
    gpuMax: (v: number) => `Highest clock: ${v} MHz`,
    gpuFixed: (v: number) => `Clock: ${v} MHz`,
    cpuControl: "Control the CPU",
    smt: "All 16 threads (SMT)",
    smtHelp: "Off uses 8 threads, which can save power in small games",
    boost: "CPU boost",
    boostHelp: "Off means less heat and noise, and lower peak speed",
    governor: "CPU governor",
    epp: "Energy preference",
    eppPinned: "The performance governor always uses performance",
    perGame: "Remember settings per game",
    perGameHelp: "Changes you make while a game runs are saved for that game",
    ac: "Separate default when plugged in",
    smtSleep: "Turn all threads on before sleep",
    smtSleepHelp: "Avoids trouble when waking up",
    heatCap: "Lower the TDP when it stays hot",
    heatCapHelp: (min: number) => `3 W less after every ${min} minutes above the limit, never below 15 W. Reacts at once from 92°C.`,
    heatCapTemp: (t: number) => `Limit: ${t}°C`,
    heatCapMinutes: (m: number) => `Every ${m} minutes`,
    capped: (w: number) => `Too hot for a while: TDP held at ${w} W until it cools down.`,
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
    } as Record<string, string>,
    override: "Full speed override",
    overrideHelp: "A separate Lenovo switch that ignores every fan curve. It should normally be off. Turning it on makes the fan loud.",
    keepOff: "Keep the override off",
    keepOffHelp: "If it switches itself on again, for example after a restart, this turns it off within seconds. Never while the device is above 80°C.",
    keepOffLost: "The override keeps coming back, so this plugin stopped fighting it for now. Save a report.",
    overrideOn: "The full speed override is ON. That alone explains a roaring fan. Turn it off below.",
    report: "Save report",
    reportHelp: "Writes everything worth knowing to a text file. No typing.",
    reportSaved: (p: string) => `Saved to ${p}`,
    reportFailed: "The report could not be saved.",
    import: (s: string) => `Copy my settings from ${s}`,
    importHelp: "Copies profiles only. Nothing gets switched on.",
    imported: (c: number | null) => (c == null ? "Nothing could be read." : `Copied ${c} profile${c === 1 ? "" : "s"}.`),
    lightTitle: "What the power light means",
    lights: [
      ["#4c8dff", "Blue: Quiet"],
      ["#ffffff", "White: Balanced"],
      ["#ff4d4d", "Red: Performance"],
      ["#b06cff", "Purple: Custom, used whenever a TDP is set by hand"],
    ],
    modeNow: (m: string | null) => (m ? `${modeName(m)}${MODE_LIGHTS[m] ? ` (${MODE_LIGHTS[m]} light)` : ""}` : "–"),
    modeChanged: (was: string | null, byPlugin: boolean, ago: number) => {
      const when = ago < 90 ? `${ago} seconds` : ago < 5400 ? `${Math.round(ago / 60)} minutes` : `${Math.round(ago / 3600)} hours`;
      return `Changed from ${modeName(was)} ${when} ago by ${byPlugin ? "this plugin" : "SteamOS, the firmware or another tool, not by this plugin"}.`;
    },
    recorder: "Fan recorder",
    recorderText: (loud?: string, quiet?: string) =>
      loud && quiet
        ? "It has caught the fan both roaring and quiet. Save a report: it shows what differed inside the fan chip."
        : loud
          ? "It has caught the fan roaring, and is waiting for a quiet moment to compare with. It also follows the fan for 3 minutes after every wake-up. Nothing to do here."
          : "Always on. It writes down when the fan starts or stops roaring, and what the fan chip was told at that moment.",
    steamosMode: "SteamOS itself prefers Custom on this model. That is why the light turns purple after you pick another mode in the BIOS. It is not a fault. Fan speed also sets power and light changes it back.",
    info: { bios: "BIOS", os: "System", kernel: "Kernel", mode: "Power mode", chip: "Fan chip sensors (Lenovo's names)", lost: "Times the fan was taken back" },
  },

  update: {
    check: "Check for updates",
    install: (v: string) => `Update to ${v}`,
    busy: "Working on it…",
    none: "You have the newest version.",
    failed: "The update did not start. Nothing was changed. You can still install the zip from GitHub.",
    errors: {
      offline: "GitHub could not be reached. Check the Wi-Fi and try again.",
      not_found: "The update was not found on GitHub. Is the repository still public?",
      too_soon: "The new version is still being published. Try again in 5 minutes.",
      bad_file: "The downloaded file was damaged, so nothing was changed. Try again later.",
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
    hot: (t: number) => `Your Legion Go has been at ${Math.round(t)}°C for 10 seconds. Try a lower TDP.`,
    diagnosis: "The diagnosis is finished and a report is saved. Open Steamy Legion to read it.",
    stopped: (t: number) => `The fan is standing still at ${Math.round(t)}°C. Close the game and let it cool down.`,
    gaveUpTitle: "The fan is not listening",
    gaveUp: "The firmware has the fan again. Open Steamy Legion to see why.",
  },
};

/** Some firmware is reported to follow a custom fan table only in Custom mode. */
const modeHint = (mode: string | null) =>
  mode && mode !== "custom"
    ? ` The power mode is "${mode}", and the fan chip may only listen in Custom (purple light). To check that, choose My own TDP under Power, then try again.`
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
      return { tone: "idle", text: `Lenovo runs the fan: ${n(rpm)} RPM` };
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
          return { tone: "bad", text: "Something keeps taking the fan away from this plugin.", detail: "Turn off other fan or power tools, then try again. The firmware has the fan for now." };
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
      return { tone: "good", text: "The firmware runs the fan too fast, and this plugin can slow it down.", detail: "Pick one of the choices at the top." };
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
      return { tone: "bad", text: "The fan reacts to some things, but not to its speed table.", detail: "So the fan itself works, but this plugin's way of steering it does not on this unit. A report from a second Legion Go that is quiet would show whether it is this unit or this BIOS." };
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
