// Every word the user can see lives in this file, so another language only needs
// another copy of it.
import type { Diagnosis, Num, Preset, Source, State, SwitchBy } from "./api";

const n = (v: Num | undefined) => (v == null ? "?" : v.toLocaleString("en-US"));

/** What the texts call this handheld. */
const me = (s: State) => s.handheld.name ?? "handheld";
/** The watts of a choice, or nothing where only the maker knows them. */
const watts = (s: State, id: Preset) => {
  const w = s.watts[id];
  return w == null ? null : `${s.can.exact ? "" : "about "}${w}\u00a0W`;
};
const and = (...parts: (string | null | false)[]) => parts.filter(Boolean).join(", ");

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
  override_on: "full speed on",
  override_off: "full speed off",
  table_1: "first speed table",
  table_2: "second speed table",
  "mode_low-power": "Quiet mode",
  mode_balanced: "Balanced mode",
  mode_performance: "Performance mode",
};

export const T = {
  name: "Steamy Legion",
  loading: "Reading your handheld…",
  chart: { now: "now", collecting: "Collecting data…", title: "Temperature, last 5 minutes" },
  fanMissing: (s: State) =>
    s.handheld.family === "legion"
      ? "The fan chip cannot be read on this system, so fan control is unavailable."
      : "This system has no driver for the fan yet, so the fan is left alone.",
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
  coffee: {
    title: "Buy me a coffee",
    text: "This app is free. To say thanks, point your phone's camera at the code.",
    link: "buymeacoffee.com/builtbyaveteran",
  },
  metrics: { cpu: "Processor", gpu: "Graphics", fan: "Fan", battery: "Battery", power: "Power", board: "Board", ssd: "SSD", limit: "limit", asked: "asked" },

  /** For handhelds that nobody tried on a real one, or that the app cannot control. */
  newcomer: {
    unknown: "Steamy Legion does not know this device yet, so it changes nothing on it.",
    unknownHelp: (s: State) =>
      `It calls itself "${me(s)}". You can watch the temperatures and get a warning when it is hot. Tell us about it, and it may be added.`,
    first: (s: State) =>
      `Nobody has tried this app on a real ${me(s)} yet. ${s.control === "off" ? "You can be the first. Off always puts everything back." : "If something looks wrong, pick Off: that puts everything back."}`,
    ask: (s: State) => `Does it work on your ${me(s)}?`,
    askHelp: "You are one of the first to use it here. Play for a few minutes, then tell us.",
    yes: "It works",
    no: "Something is wrong",
    thanks: "Thank you!",
    thanksYes: "One more step helps everybody: tell us on GitHub, so that others know it too.",
    thanksNo: "Tell us on GitHub what happened, so it can be fixed. Off puts everything back.",
    tell: "Tell us on GitHub",
    tellHelp: (s: State) => `So that others know how it works on the ${me(s)}`,
    later: "Not now",
    how: "Point your phone's camera at the code. It opens a short form. You need a free GitHub account.",
    report: "The report from this handheld helps a lot. It has no serial number, no names and no games in it.",
    here: "Open it here",
    link: "github.com/BryanPuckettGH/steamy-legion/issues/new?template=handheld.yml",
  },

  /** Where the power, or a part of it, cannot be set. */
  noPower: (s: State): Verdict => ({
    tone: "idle",
    text: `The power of the ${me(s)} cannot be set ${s.can.power_missing ? "on this system" : "yet"}.`,
    detail: s.can.power_missing
      ? "This version of Linux has no control for it. An update of SteamOS may bring it. Everything else works."
      : "Linux has no way to do that on this model so far. Temperatures and battery work, and graphics and processor are under Advanced.",
  }),
  noWatts: "This version of Linux cannot set exact watts here, so you get the closest of these choices.",

  source: {
    when: "When should settings change?",
    title: "Settings for",
    order: ["battery", "charger"] as Source[],
    inUse: "In use now",
    by: { same: "Never", charger: "When I plug in", level: "By battery level" },
    change: "Change",
    saving: {
      text: "The battery is almost empty. Everything is on low, so you can save your game.",
      detail: "Plug in the charger and your own choices come back by themselves.",
    },
    stopSaving: "Go back to my own choices now",
    stopped: "Your own choices are back, although the battery is almost empty. Save your game soon.",
  },

  switching: {
    title: "When should settings change?",
    list: [
      ["same", "Never", "The same settings all the time."],
      ["charger", "When I plug in", "Some settings on battery, others when plugged in."],
      ["level", "By battery level", "Some settings for a full battery, others when it runs low."],
    ] as [SwitchBy, string, string][],
    at: (v: number) => `Changes at ${v}%`,
    levelNote: (now: Num) => `Plugged in counts as a full battery.${now == null ? "" : ` It is at ${now}% now.`}`,
    emptyTitle: "When the battery is almost empty",
    save: "Help me save my game",
    saveHelp: (s: State) =>
      `Puts everything on low${s.can.fan === "chip" ? `: ${watts(s, "indie")} and a quiet fan` : and("", watts(s, "indie")) && ` (${watts(s, "indie")})`}, whatever you picked. You get a message when it starts.`,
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
    what: "Fan and power for your handheld, in plain words.",
    device: (s: State) => (s.handheld.id == null ? "Unknown device" : s.handheld.tested ? me(s) : `${me(s)}, not tested yet`),
    points: (s: State): [string, string][] => [
      ["A fan you can trust", "It measures the real fan speed and tells you when the fan does not listen."],
      [
        "The right power for the game",
        `One tap sets ${s.can.fan === "chip" ? "the watts, the fan and the light" : "the power that fits the game"}. It can switch by itself with the charger or the battery.`,
      ],
      ["Help when it matters", `It ${s.can.fan === "chip" ? "finds out why a fan is loud, and " : "warns you when it gets hot, and "}helps you save your game when the battery is almost empty.`],
    ],
    sister: "Made to go together",
    thanks: "Free and open source, BSD 3-Clause license. Built on ideas and code from Legion of Fans by marcodifatta and SimpleDeckyTDP by Aarron Lee, and on what the makers of Legion Go 2 Companion and Decky Ally Companion measured on their own handhelds. Not made by Valve or by the maker of any handheld.",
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
    restoreHelp: (s: State) => `Pick one to restore it. It also works on another ${me(s)} of the same model.`,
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
    /** Where the fan is not ours, "together" and "separately" would promise too much. */
    list: (s: State): ["together" | "separate" | "off", string, string][] => {
      const { fan, power } = s.can;
      const [one, two] = fan ? ["Together", "Separately"] : ["By game", "Yourself"];
      if (!power)
        return [
          ["separate", "Yourself", "You pick the fan yourself."],
          ["off", "Off", `The ${me(s)} runs its own fan. Pick "Yourself" to change that.`],
        ];
      return [
        ["together", one, fan === "chip" ? "Fan and power follow one choice." : fan ? "One choice sets the power, and the fan follows it." : "One choice sets the power."],
        ["separate", two, fan ? "You pick the fan and the power yourself." : "You pick the power yourself."],
        ["off", "Off", fan ? `The ${me(s)} runs its own fan and power. Pick ${one} to let Steamy Legion do it.` : `Steamy Legion changes nothing. Pick "${one}" or "${two}" to start.`],
      ];
    },
  },

  modes: {
    title: "What are you playing?",
    savedFor: (game: string) => `Saved for ${game}`,
    names: { indie: "Indie games", middle: "Mid-size games", aaa: "AAA games", full: "Full power", own: "Your own wattage" } as Record<string, string>,
    list: (s: State): [Preset, string, string][] => {
      const w = (id: Preset) => watts(s, id);
      const all: [Preset, string, string][] =
        s.can.fan === "chip"
          ? [
              ["indie", "#4c8dff", and("Quiet fan", w("indie"), "longest battery")],
              ["middle", "#ffffff", and("Balanced fan", w("middle"))],
              ["aaa", "#ff4d4d", and("Loud fan", w("aaa"))],
              ["full", "#b06cff", and("Loud fan", w("full"), "best plugged in")],
            ]
          : [
              ["indie", "#4c8dff", and("Longest battery", w("indie"))],
              ["middle", "#ffffff", and("For most games", w("middle"))],
              ["aaa", "#ff4d4d", and("For big games", w("aaa"))],
              ["full", "#b06cff", and("All it has", w("full"), "best plugged in")],
            ];
      return all.filter(([id]) => id !== "full" || s.can.full);
    },
    needsCustom: "On this Legion Go the fan only listens in Custom mode. You get the same watts and fan, but the light stays purple.",
    button: (side: string) => `Shortcut to try: hold the ${side} Legion button and press Y. Each press moves to the next choice.`,
    followed: (name: string) => `Switched to ${name}`,
  },

  fan: {
    speed: "Fan",
    /** [name, about]. A fan that the handheld steers itself is quietest when it is left alone. */
    list: (s: State): Record<string, [string, string]> => {
      const device = `The ${me(s)} decides, with the fan speeds built in by ${s.handheld.maker}.`;
      const custom: [string, string] = ["Choose your own speeds", "You decide how fast the fan runs at each temperature."];
      if (s.can.fan === "curve")
        return {
          device: ["Automatic", `${device} Usually the quietest.`],
          balanced: ["Cooler", "Faster than usual, so it stays cooler. You will hear it more."],
          loud: ["Coolest", "As cool as possible, and loud."],
          custom,
        };
      return {
        quiet: ["Quiet", "Off while it is cool, and as quiet as it safely can be after that."],
        balanced: ["Balanced", "Always a little air, faster in big games."],
        loud: ["Loud", "Keeps it as cool as possible."],
        custom,
        device: ["Automatic", device],
      };
    },
    change: "Change your fan speeds",
    autoQuieter: "Measured just now: Automatic is quieter than these speeds.",
    retry: "Try again",
    restart: "Start the fan program again",
    restartHelp: "This is Valve's own program. Its settings stay as they are.",
  },

  curve: {
    title: "Your own fan speeds",
    titleFor: (source: string) => `Your own fan speeds: ${source}`,
    how: "Left is cool, right is hot. Drag a point up to make the fan faster at that temperature. With the controller, pick a temperature and press Y for faster or X for slower.",
    howShort: "Drag a point, or pick a temperature and press Y for faster or X for slower.",
    at: (t: number, v: number) => (v ? `At ${t}°C the fan runs at ${v}%` : `At ${t}°C the fan is off`),
    faster: "Faster",
    slower: "Slower",
    startFrom: "Start from",
    guard: (t: number, s: State) =>
      s.fan.least_hot
        ? `Safety: from ${t}°C the fan always runs at 100%, and at 80°C never slower than ${s.handheld.maker} would turn it.`
        : `Safety: from ${t}°C the fan always runs at 100%.`,
    risky: (s: State, t: number) => `That is very little air at ${t}°C. The ${me(s)} may get hot and games may slow down.`,
    failed: "These speeds could not be saved. Try again.",
    save: "Save and use",
    cancel: "Cancel",
  },

  power: {
    choice: "Total power",
    intro: "Graphics and processor share the total power you picked, and can never use more than that. Leave both on Automatic for almost every game.",
    /** [name, about] */
    list: (s: State): Record<string, [string, string]> => {
      const light = (color: string) => (s.can.lights ? ` ${color} light.` : "");
      const { short } = s.can;
      const all: Record<string, [string, string]> = {
        indie: [and("Low", watts(s, "indie")), `Longest battery.${light("Blue")}`],
        middle: [and("Medium", watts(s, "middle")), `For most games.${light("White")}`],
        aaa: [and("High", watts(s, "aaa")), `For big games.${light("Red")}`],
        full: [and("Full", watts(s, "full")), `Short bursts of ${n(s.power.full.ppt_pl3_fppt)} W. Best plugged in.${light("Purple")}`],
        own: [
          "Choose your own wattage",
          `More watts: faster, hotter, shorter battery.${short && short > s.power.profile.tdp ? ` Short bursts still reach ${short} W.` : ""}${light("Purple")}${s.handheld.id === "gos" ? " The fan gets louder with your own watts." : ""}`,
        ],
        steamos: ["Automatic", "SteamOS decides. You can change it in Steam's performance menu."],
      };
      if (!s.can.full) delete all.full;
      if (!s.can.own) delete all.own;
      return all;
    },
    game: (g: string | null) => g ?? "this game",
    /** The watts files, and what they are called. */
    rails: [["ppt_pl1_spl", "steady"], ["ppt_pl2_sppt", "short"], ["ppt_pl3_fppt", "peak"]] as [string, string][],
    real: (s: State, names: string[]) => `Watts ${s.can.asked_only ? "last asked for" : "in use"} (${names.join(" / ")})`,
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
    pickSeparately: (s: State) => `Graphics and processor run on automatic. To change them, pick ${s.can.fan ? "Separately" : "Yourself"} at the top first.`,
    changed: "Changed",
    groups: { games: "Games", backup: "Your settings", gpu: "Graphics", cpu: "Processor", source: "Battery and plugged in", heat: "Heat", fan: "Full speed", info: "Technical details" },
    perGame: "Remember choices per game",
    perGameHelp: "What you change while a game runs is saved for that game",
    resetGame: (g: string) => `Forget my choices for ${g}`,
    follow: (other: string) => `Use the same as "${other}"`,
    followHelp: (shown: string) => `Forgets what you picked for "${shown}"`,
    gpuMin: (v: number) => `Never slower than ${v} MHz`,
    gpuMax: (v: number) => `Never faster than ${v} MHz`,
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
    heatCap: "Lower the watts when it stays hot",
    heatCapHelp: (s: State) =>
      `${!s.can.modes ? "" : s.can.full ? "For Full power and your own wattage. " : "For your own wattage. "}3 W less after every ${s.settings.heat_cap_minutes} minutes that it stays hot, never below ${s.can.heat_floor} W.`,
    heatCapTemp: (t: number) => `Hot means ${t}°C`,
    heatCapMinutes: (m: number) => `Every ${m} minutes`,
  },

  battery: {
    title: "Battery and alerts",
    level: "Battery",
    charging: (w: number) => `charging at ${w.toFixed(1)}\u00a0W`,
    using: (w: number) => `using ${Math.abs(w).toFixed(1)}\u00a0W`,
    /** When the watts cannot be read. */
    status: { Charging: "charging", Discharging: "on battery", Full: "full" } as Record<string, string>,
    idle: "not charging",
    left: "Battery left",
    about: (minutes: Num) => {
      if (minutes == null) return "measuring";
      if (minutes < 10) return "under 10\u00a0min";
      const m = minutes < 60 ? Math.round(minutes / 5) * 5 : Math.round(minutes / 10) * 10;
      const [hours, rest] = [Math.floor(m / 60), m % 60];
      return `about ${[hours && `${hours}\u00a0h`, rest && `${rest}\u00a0min`].filter(Boolean).join(" ")}`;
    },
    weak: "The charger gives less than the device uses, so the battery goes down. Pick fewer watts, or use a stronger charger.",
    limit: "Stop charging at about 80%",
    limitHelp: "Good for the battery if it is usually plugged in",
    limitAlready: "The device is already limiting its charge",
    full: "Always charge to 100%",
    fullHelp: "Without this, charging stops at about 80% here, even when no limit is set in Steam",
    alert: "Warn me when it is hot",
    alertHelp: "A message when it stays that hot for 10 seconds",
    alertTemp: (t: number) => `Warn me at ${t}°C`,
  },

  help: {
    title: "Help",
    hint: (s: State) => (s.can.fan === "chip" ? "Loud fan, lights" : s.handheld.tested ? undefined : "Report"),
    bios: (s: State) => {
      if (s.handheld.id !== "go1") return null;
      const why = "Lenovo took it back, because some devices did not start any more after it.";
      return s.info.bios?.startsWith("N3CN42WW")
        ? { warn: true, text: `You have BIOS N3CN42WW. ${why} If yours works, leave it as it is. If the screen ever stays black, Lenovo should repair it for free.` }
        : { warn: false, text: `Do not install BIOS N3CN42WW. ${why}` };
    },
    check: "Find out why the fan is loud",
    checkStop: "Stop the test",
    checkHelp:
      "Takes about 4 minutes. Close your game first. The fan gets loud and the power light changes color. If Lenovo's full speed setting is stuck on, it is turned off. Everything else is put back, and a report is saved.",
    checking: "Testing the fan. Leave the device alone.",
    progress: (stage: string | null, done: number) => `Step ${done} of about 8: ${STAGES[stage ?? ""] ?? "starting"}`,
    checkStart: {
      too_warm: "Too warm for a fair test. Wait until it is under 65°C and try again.",
      game: "Close the game first, then try again.",
      unavailable: "The fan chip cannot be read on this system.",
      running: "It is already running.",
      locked: "Kid Mode is on. Enter the PIN at the top first.",
    } as Record<string, string>,
    override: "Fan at full speed",
    overrideHelp: "Lenovo's own setting. It ignores everything you picked, and is very loud. It should normally be off.",
    turnOff: "Turn full speed off",
    keepOff: "Keep full speed off",
    keepOffHelp: "If it switches itself on again, for example after a restart, this turns it off within seconds. Never while the device is above 80°C.",
    keepOffLost: "Full speed keeps coming back, so Steamy Legion stopped fighting it for now. Save a report under Help.",
    overrideOn: "Lenovo's full speed setting is on. That is why the fan is so loud. Turn it off below.",
    report: "Save a report",
    reportHelp: (s: State) =>
      s.handheld.tested
        ? "A text file with everything about the fan, for someone who helps you."
        : "A text file that shows what this device has and what the app did. No serial number, no names, no games.",
    reportSaved: (p: string) => `Saved to ${p}`,
    reportFailed: "The report could not be saved.",
    lightTitle: "What the power light means",
    lights: [
      ["#4c8dff", "Blue: Quiet"],
      ["#ffffff", "White: Balanced"],
      ["#ff4d4d", "Red: Performance"],
      ["#b06cff", "Purple: Custom, for Full power or your own wattage"],
    ],
    modeNow: ({ mode: m, can }: State) => (m ? `${modeName(m)}${can.lights && MODE_LIGHTS[m] ? ` (${MODE_LIGHTS[m]} light)` : ""}` : "–"),
    modeChanged: (was: string | null, byPlugin: boolean, ago: number) => {
      const when = ago < 90 ? `${ago} seconds` : ago < 5400 ? `${Math.round(ago / 60)} minutes` : `${Math.round(ago / 3600)} hours`;
      return `Changed from ${modeName(was)} ${when} ago by ${byPlugin ? "Steamy Legion" : "SteamOS, the firmware or another tool, not by Steamy Legion"}.`;
    },
    recorderText: (loud?: string, quiet?: string) =>
      loud && quiet
        ? "The fan was both very loud and quiet since you installed this. A report shows what was different."
        : loud
          ? "The fan was very loud at some point. The next quiet moment is written down too, to compare them."
          : null,
    steamosMode: "SteamOS itself prefers Custom on this model. That is why the light turns purple after you pick another mode in the BIOS. It is not a fault. Picking a choice at the top changes it back.",
    info: { model: "Model", bios: "BIOS", os: "System", kernel: "Kernel", mode: "Power mode", chip: "Fan chip sensors (Lenovo's names)", lost: "Times the fan was taken back" },
  },

  update: {
    check: "Check for updates",
    install: (v: string) => `Update to ${v}`,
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
    title: "Temperature history",
    time: "Measured for",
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
    hot: (t: number) => `Your handheld has been at ${Math.round(t)}°C for 10 seconds. Try a choice with fewer watts.`,
    diagnosis: "The fan test is finished and a report is saved. Open Steamy Legion to read it.",
    stopped: (t: number | null, why?: string) =>
      why === "broken" || t == null
        ? "The fan does not turn. Open Steamy Legion to see what helps."
        : `The fan is standing still at ${Math.round(t)}°C. Close the game and let it cool down.`,
    runsAgain: "The fan is running again.",
    weakTitle: "The charger is too weak",
    weak: "The battery goes down although it is plugged in. Pick fewer watts, or use a stronger charger.",
    gaveUpTitle: "The fan is not listening",
    gaveUp: "The firmware has the fan again. Open Steamy Legion to see why.",
  },
};

/** What the two sets of choices are called depends on what switches between them. */
export function sourceName({ source, settings }: State, id: Source): string {
  if (source.by === "level") return id === "battery" ? `${settings.switch_level}% or less` : `Over ${settings.switch_level}%`;
  return id === "battery" ? "On battery" : "Plugged in";
}

export function sourceAbout({ source, settings }: State): string {
  const low = source.shown === "battery";
  const level = settings.switch_level;
  if (source.by === "level") return low ? `Pick below what you want at ${level}% or less.` : `Pick below what you want over ${level}%, or plugged in.`;
  return low ? "Pick below what you want on battery." : "Pick below what you want when plugged in.";
}

/** Some firmware is reported to follow a custom fan table only in Custom mode. */
const modeHint = (mode: string | null) =>
  mode && mode !== "custom"
    ? ` The power mode is "${mode}", and the fan chip may only listen in Custom (purple light). To check that, pick Separately at the top, set Total power to Choose your own wattage, then try again.`
    : "";

/** A fan that stands still although it should not, and what has helped other owners. */
export function stoppedVerdict(s: State): Verdict {
  const nap = `put the ${me(s)} to sleep, count to 10 and wake it up`;
  if (s.fan_stopped === "broken")
    return {
      tone: "bad",
      text: "The fan does not turn. It says itself that it is stuck.",
      detail: `Close your game, then ${nap}. That has helped other owners. If it stays like this, turn it off and let it cool down.`,
    };
  return {
    tone: "bad",
    text: `The fan stands still at ${Math.round(s.sensors.control_temp ?? 0)}°C.`,
    detail: s.can.fan_program
      ? `Close your game and press the button below. If that does not help, ${nap}.`
      : "Close your game and let it cool down. If the fan never starts again, it may need repair.",
  };
}

/** Why the power is not what was picked, and what helps. */
export function powerProblem(s: State): Verdict | null {
  const { can, power, source, settings } = s;
  if (!can.power || !source.live || settings.power_owner !== "app") return null;
  switch (power.ready ? power.status : "failed") {
    case "ok":
      return s.limit_ignored
        ? { tone: "wait", text: `The ${me(s)} uses more watts than you picked.`, detail: "It may not listen to this limit. Please tell us with a report under Help." }
        : null;
    case "low_battery":
      return { tone: "wait", text: `The battery is low, so ${s.handheld.maker} limits the power.`, detail: "Your own choice comes back after charging." };
    case "yielded":
      return { tone: "wait", text: "Other watts are in use right now.", detail: "SteamOS or Steam's performance menu has set them. To use yours again, pick your choice once more." };
    case "contested":
      return { tone: "wait", text: "Something keeps changing the power back.", detail: "Most often it is the TDP limit in Steam's performance menu. Turn that off, then pick again." };
    default:
      return {
        tone: "wait",
        text: "The last power change did not work.",
        detail: can.asked_only || s.limit == null ? "Pick your choice once more." : "The limit next to Power is what the device really uses. Pick your choice once more.",
      };
  }
}

/** Whether the sentence at the top is about the fan. Then a problem with the power needs its own place. */
export const fanOnTop = (s: State) => s.can.fan === "chip" || s.fan.status !== "off";

/** The one sentence at the top. Where the maker's fan stays in charge, it is about the
 * power. Green only when the measured watts agree, which they can only do in a game. */
export function headline(s: State): Verdict {
  const { can, power, source, settings } = s;
  if (fanOnTop(s)) return fanVerdict(s);
  if (!can.power) return { tone: "idle", text: `The ${me(s)} runs its own fan.` };
  if (!source.live || settings.power_owner !== "app") return { tone: "idle", text: `The ${me(s)} runs its own fan and power.` };
  const problem = powerProblem(s);
  if (problem) return problem;
  const id = s.game_mode ?? "middle";
  const [name] = s.control === "together" ? [T.modes.names[id]] : T.power.list(s)[id][0].split(",");
  const w = id === "own" ? `${power.profile.tdp} W` : watts(s, id as Preset);
  const now = s.sensors.apu_w;
  const proven = s.limit != null && now != null && now > s.limit * 0.6 && now <= s.limit * 1.25 + 2;
  return {
    tone: proven ? "good" : "idle",
    text: `Set to ${id === "own" ? `your own ${w}` : and(name, w)}.`,
    detail: `${now != null ? `Measured: ${now.toFixed(1)} W. ` : ""}The ${me(s)} runs the fan.`,
  };
}

/** The same for a fan that is ours. Green only when the measured RPM agrees. */
function fanVerdict(s: State): Verdict {
  const { fan: f, rpm, mode } = s;
  const asked = `Asked for ${f.requested ?? "?"}%`;
  const is = `the fan is at ${n(rpm)} RPM`;
  const hotStep = f.step
    ? `That speed matches step ${f.step} of 10 in the fan chip, a hot step, although the processor is cool. The chip's own sensor may be reading wrong.`
    : "The firmware is ignoring the curve.";
  switch (f.status) {
    case "off":
      return { tone: "idle", text: `The ${me(s)} runs its own fan.` };
    case "set":
      return { tone: "idle", text: "Your fan speeds are set.", detail: `Now at ${n(rpm)} RPM. After a few minutes of play it shows whether the fan really follows them.` };
    case "ok":
      return { tone: "good", text: rpm === 0 ? "The fan is off, because it is cool." : "The fan does what you picked.", detail: `Measured: ${n(rpm)} RPM.` };
    case "settling":
      return { tone: "idle", text: "The fan is changing speed.", detail: `Now at ${n(rpm)} RPM.` };
    case "firmware_minimum":
      return { tone: "idle", text: "The fan is still cooling things down.", detail: "The inside is warm, so it runs faster than you picked. This is normal after a game." };
    case "recovering":
      return { tone: "bad", text: "The fan does not do what you picked.", detail: `${asked}, but ${is}. ${hotStep} Trying to fix it, attempt ${f.attempts} of ${f.max_attempts}.` };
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
            detail: `The firmware has the fan again.${s.can.fan === "chip" ? modeHint(mode) || " Next: run the full diagnosis below." : " Please tell us with a report under Help."}`,
          };
      }
    default:
      return { tone: "wait", text: f.status };
  }
}

const WINDOWS = "Do you also use Windows? Legion Space and other fan tools there can leave it on.";

/** What the whole diagnosis points at, in one sentence plus what to do next. */
export function diagnosisVerdict(d: Diagnosis): Verdict {
  const rpm = n(d.firmware_rpm);
  switch (d.conclusion) {
    case "works_now":
      return { tone: "good", text: "The fan is quiet and does what it is told.", detail: "Software control works right now. If the noise comes back, run this again while it is loud." };
    case "table_fixes_it":
      return { tone: "good", text: "The firmware runs the fan too fast, and Steamy Legion can slow it down.", detail: "Pick one of the choices at the top." };
    case "override_was_stuck":
      return { tone: "good", text: "Found it: Lenovo's full speed setting was stuck on.", detail: `It is off now, and the fan went from ${rpm} to ${n(d.override_cleared_rpm)} RPM. ${WINDOWS} If the noise returns, look here first.` };
    case "override_returns":
      return { tone: "bad", text: "Lenovo's full speed setting turns itself back on.", detail: `Something in the firmware or another tool sets it again. ${WINDOWS} The saved report has the details.` };
    case "chip_thinks_hot":
      return { tone: "bad", text: `The fan chip listens, but it thinks it is hot${d.step ? ` (step ${d.step} of 10)` : ""}.`, detail: "The CPU is cool, so one of the chip's own sensors is the likely problem. The report lists all of them. No plugin can safely correct a sensor." };
    case "mode_matters":
      return { tone: "wait", text: `The fan calms down in another power mode: ${(d.quiet_modes ?? []).map(modeName).join(", ")}.`, detail: "So the noise depends on the power mode, not on the fan itself. The saved report has the details." };
    case "nothing_moves_it":
      return { tone: "bad", text: `Nothing changes this fan. It stayed near ${rpm} RPM through every test.`, detail: "The curve, the full speed setting and the power modes all made no difference, so the fan chip is not taking orders. If the fan is quiet in the BIOS, the fan itself is fine and something puts the chip in this state while the system starts. The saved report shows what the chip was told." };
    case "table_ignored":
      return { tone: "bad", text: "The fan reacts to some things, but not to its speed table.", detail: "So the fan itself works, but Steamy Legion's way of steering it does not on this unit. A report from a second Legion Go that is quiet would show whether it is this unit or this BIOS." };
    default:
      return {
        tone: "wait",
        text: "The test stopped early. Everything was put back.",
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
  if (d.override != null) out.push(`Full speed at the start: ${d.override ? "ON" : "off"}`);
  line("Full speed switched off", d.override_cleared_rpm);
  line("Full speed switched on for a test", d.override_on_rpm);
  line("Full speed off again", d.after_override_rpm);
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
