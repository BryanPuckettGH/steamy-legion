import { callable } from "@decky/api";

export type Num = number | null;

export type Profile = {
  tdp: number;
  gpuMode: string;
  minGpuFrequency: number;
  maxGpuFrequency: number;
  fixedGpuFrequency: number;
  smt: boolean;
  cpuBoost: boolean;
  powerGovernor: string | null;
  epp: string | null;
  fan: string | null;
};

export type Settings = {
  fan_enabled: boolean;
  preset: string;
  steps: number[];
  power_owner: "steamos" | "plugin";
  gpu_enabled: boolean;
  cpu_enabled: boolean;
  charge_limit: boolean;
  per_game: boolean;
  ac_profiles: boolean;
  smt_before_sleep: boolean;
  heat_cap_enabled: boolean;
  heat_cap_temp: number;
  heat_cap_minutes: number;
  alert_enabled: boolean;
  alert_temp: number;
};

export type Probe = {
  verdict: "cool" | "hot" | "ignored" | "unclear" | "aborted";
  why?: string;
  rpm?: Num;
  step?: Num;
  before: Num;
  mode: string | null;
  first: Num;
};

export type Fan = {
  status: string;
  driving: boolean;
  requested: Num;
  requested_rpm: Num;
  step: Num;
  gave_up: string | null;
  attempts: number;
  max_attempts: number;
  reasserts: number;
  foreign_table: boolean;
  probing: boolean;
  probe: Probe | null;
  choice: string;
  guard_temp: number;
  step_temps: number[];
  presets: Record<string, number[]>;
};

export type State = {
  version: string;
  supported: boolean;
  info: { model: string | null; bios: string | null; os: string | null; kernel: string };
  ec_ok: boolean;
  ec_error: string | null;
  settings: Settings;
  sensors: {
    cpu_c?: Num;
    gpu_c?: Num;
    nvme_c?: Num;
    board_c?: Num;
    apu_w?: Num;
    cpu_mhz?: Num;
    control_temp?: Num;
    battery_pct?: Num;
    battery_w?: Num;
    ac_online?: boolean;
  };
  rpm: Num;
  mode: string | null;
  fan: Fan;
  power: {
    status: "ok" | "contested" | "failed";
    ready: boolean;
    key: string;
    profile: Profile;
    has_game_profile: boolean;
    rails: Record<string, Num>;
    tdp_range: [number, number];
    gpu_range: [number, number];
    gpu_modes: string[];
    cpu: { governors: string[]; epps: string[]; smt_supported: boolean; boost_supported: boolean };
    cap: Num;
    charge_supported: boolean;
    charge_type: string | null;
  };
  game: { appid: Num; name: string | null };
  stats: { seconds: number; temp_max: Num; temp_avg: Num; above_85_s: number; rpm_max: Num; watts_max: Num };
  conflicts: { name: string; controls: string }[];
  full_speed: boolean | null;
  chip_temps: Record<string, Num> | null;
  report_path: string | null;
  import_sources: string[];
};

export type HistoryPoint = [number, Num, Num, Num];

export const api = {
  getState: callable<[], State>("get_state"),
  getHistory: callable<[], HistoryPoint[]>("get_history"),
  setSetting: callable<[name: keyof Settings, value: unknown], boolean>("set_setting"),
  setFanPreset: callable<[name: string, thisGame: boolean], boolean>("set_fan_preset"),
  setSteps: callable<[steps: number[]], boolean>("set_steps"),
  retryFan: callable<[], boolean>("retry_fan"),
  startFanCheck: callable<[], string>("start_fan_check"),
  stopFanCheck: callable<[], boolean>("stop_fan_check"),
  setFullSpeed: callable<[on: boolean], boolean>("set_full_speed"),
  setProfileValue: callable<[field: keyof Profile, value: unknown], boolean>("set_profile_value"),
  resetGameProfile: callable<[], boolean>("reset_game_profile"),
  setRunningGame: callable<[appid: Num, name: string | null], boolean>("set_running_game"),
  resetStats: callable<[], boolean>("reset_stats"),
  importSettings: callable<[source: string], number | null>("import_settings"),
  saveReport: callable<[], string>("save_report"),
  onSuspend: callable<[], boolean>("on_suspend"),
  onResume: callable<[], boolean>("on_resume"),
};
