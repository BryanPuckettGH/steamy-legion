// Every word the user can see lives in this file, so another language only needs
// another copy of it.
import type { Fan, Num, Probe } from "./api";

const n = (v: Num | undefined) => (v == null ? "?" : v.toLocaleString("en-US"));

export type Verdict = { tone: "good" | "wait" | "bad" | "idle"; text: string; detail?: string };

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

  fan: {
    control: "Control the fan",
    controlOff: "Off. The firmware decides.",
    controlOn: (guard: number) => `Always 100% from ${guard}°C, whatever you pick`,
    preset: "Fan speed",
    presetGame: (game: string) => `Fan speed in ${game}`,
    sameAsUsual: "Same as usual",
    presets: {
      quiet: "Quiet",
      balanced: "Balanced",
      cool: "Cool",
      max: "Max",
      auto: "Auto",
      custom: "Custom",
    } as Record<string, string>,
    presetHelp: {
      quiet: "Best for indie games and the home screen",
      balanced: "A little more air, still calm at idle",
      cool: "Full speed from 70°C, for heavy games",
      max: "Loud, coolest",
      auto: "Speeds up when it heats up fast, slows down gently",
      custom: "Your own curve, set below",
    } as Record<string, string>,
    curve: "Fan curve",
    locked: "Safety: locked at 100%",
    retry: "Try again",
  },

  power: {
    title: "Power",
    owner: "Who controls power?",
    steamos: "SteamOS",
    plugin: "This plugin",
    steamosHelp: "This plugin never touches the TDP or the power mode. Use the normal Steam performance menu.",
    pluginHelp: "TDP comes from here. The power light stays purple, which is expected.",
    notReady: "The Lenovo power driver is not available, so TDP cannot be set.",
    contested: "Something keeps changing the power settings back, so this plugin stopped insisting. Change any power setting here to try again.",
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
    title: "Fan check and report",
    check: "Run the fan check",
    checkStop: "Stop the fan check",
    checkHelp:
      "Takes about a minute with no game running. It gives every step of the fan chip a different speed for a moment, then listens to which one the fan picks. The fan will get louder. It stops at 70°C and hands the fan back when it is done.",
    checking: "Checking the fan. Leave the device alone for about a minute.",
    checkStart: {
      too_warm: "Too warm for a fair test. Close the game, wait until it is under 65°C, and try again.",
      no_rpm: "The fan speed cannot be read, so the check would prove nothing.",
      unavailable: "The fan chip cannot be read on this system.",
      running: "The check is already running.",
    } as Record<string, string>,
    override: "Full speed override",
    overrideHelp: "A separate Lenovo switch that ignores every fan curve. It should normally be off. Turning it on makes the fan loud.",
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
    info: { bios: "BIOS", os: "System", kernel: "Kernel", mode: "Power mode", chip: "Fan chip sensors (Lenovo's names)", lost: "Times the fan was taken back" },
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
    gaveUpTitle: "The fan is not listening",
    gaveUp: "The firmware has the fan again. Open Steamy Legion to see why.",
  },
};

/** Some firmware is reported to follow a custom fan table only in Custom mode. */
const modeHint = (mode: string | null) =>
  mode && mode !== "custom"
    ? ` The power mode is "${mode}", and the fan chip may only listen in Custom (purple light). Set a TDP limit in Steam's performance menu, or let this plugin control power, then try again.`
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
      return { tone: "idle", text: `The firmware runs the fan: ${n(rpm)} RPM` };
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
            detail: `The firmware has the fan again.${modeHint(mode) || " Next: run the fan check below, then save a report."}`,
          };
      }
    default:
      return { tone: "wait", text: f.status };
  }
}

export function probeVerdict(p: Probe, fullSpeed: boolean | null): Verdict {
  switch (p.verdict) {
    case "cool":
      return {
        tone: "good",
        text: `The fan chip listens, and it is on cool step ${p.step}.`,
        detail: `The fan went to ${n(p.rpm)} RPM as told. Software control can work right now. If the noise comes back, run this again while it is loud.`,
      };
    case "hot":
      return {
        tone: "bad",
        text: `The fan chip listens, but it thinks it is hot${p.step ? ` (step ${p.step} of 10)` : ""}.`,
        detail: "The CPU was cool during this test, so this points to the chip's own temperature sensor. No plugin can safely fix that. Run the same check on your quiet Legion Go to compare, and look at a repair.",
      };
    case "ignored":
      return {
        tone: "bad",
        text: `The fan ignored the test and is at ${n(p.rpm)} RPM.`,
        detail: fullSpeed
          ? "The full speed override is on, which explains it. Turn it off below and run this again."
          : modeHint(p.mode).trim() ||
            "The full speed override is off, so that is not the reason. Next: run this check on a Legion Go that is quiet. If that one passes, this unit is at fault, not the software.",
      };
    case "unclear":
      return { tone: "wait", text: "The fan speed never settled, so the result is unclear.", detail: "Run it again with no game open." };
    default:
      return {
        tone: "wait",
        text: "The fan check stopped early.",
        detail: p.why === "temperature" ? "The device got too warm. Let it cool down and try again." : undefined,
      };
  }
}
