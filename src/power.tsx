import { DropdownItem } from "@decky/ui";
import { api, type Profile, type Settings, type State } from "./api";
import { T } from "./strings";
import { Note, Row, Slide, Toggle, type Act } from "./ui";

const P = T.power;
const A = T.advanced;
type Props = { state: State; act: Act };

const options = (labels: Record<string, string>, values = Object.keys(labels)) =>
  values.map((v) => ({ data: v, label: labels[v] ?? v }));

export function PowerSection({ state, act }: Props) {
  const { settings: s, power } = state;
  const p = power.profile;
  const app = s.power_owner === "app";
  const own = state.game_mode === "own";
  const editingGame = s.per_game && state.game.appid ? P.game(state.game.name) : null;
  const gpu = s.gpu_enabled ? p.gpuMode : "BALANCE";
  const cpu = s.cpu_enabled ? p.cpuMode : "auto";
  return (
    <>
      <Row>
        <DropdownItem
          label={P.owner}
          layout="below"
          description={P.ownerHelp[s.power_owner]}
          rgOptions={options(P.owners)}
          selectedOption={s.power_owner}
          disabled={!state.supported}
          onChange={(o) => act(api.setSetting("power_owner", o.data))}
        />
      </Row>
      {app && !power.ready && <Note warn>{P.notReady}</Note>}
      {(app || s.gpu_enabled || s.cpu_enabled) && power.ready && power.status === "failed" && <Note warn>{P.failed}</Note>}
      {power.cap != null && <Note warn>{P.capped(power.cap)}</Note>}
      {app && <Toggle label={P.own} help={P.ownHelp} on={own} set={(v) => act(api.setGameMode(v ? "own" : "middle"))} />}
      {own && (
        <Slide
          label={P.tdp}
          help={P.savedFor(editingGame)}
          value={p.tdp}
          min={power.tdp_range[0]}
          max={power.tdp_range[1]}
          save={(v) => act(api.setProfileValue("tdp", v))}
        />
      )}
      <Row>
        <DropdownItem
          label={P.gpu}
          layout="below"
          description={P.gpuHelp[gpu]}
          rgOptions={options(gpu === "RANGE" ? { ...P.gpuModes, RANGE: P.ownChoice } : P.gpuModes)}
          selectedOption={gpu}
          disabled={!state.supported}
          onChange={(o) => act(api.setEngine("gpu", o.data))}
        />
      </Row>
      <Row>
        <DropdownItem
          label={P.cpu}
          layout="below"
          description={P.cpuHelp[cpu]}
          rgOptions={options(cpu === "manual" ? { ...P.cpuModes, manual: P.ownChoice } : P.cpuModes)}
          selectedOption={cpu}
          disabled={!state.supported}
          onChange={(o) => act(api.setEngine("cpu", o.data))}
        />
      </Row>
      <Row>
        <div className="sl-card sl-kv">
          <span>{P.real}</span>
          <span>{["ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"].map((r) => power.rails[r] ?? "?").join(" / ")} W</span>
        </div>
      </Row>
    </>
  );
}

/** The technical half. Turning a group on starts from the values in force. */
export function AdvancedPower({ state, act }: Props) {
  const { settings: s, power } = state;
  const p = power.profile;
  const set = (name: keyof Settings) => (v: unknown) => act(api.setSetting(name, v));
  const setP = (field: keyof Profile) => (v: unknown) => act(api.setProfileValue(field, v));
  const [lo, hi] = power.gpu_range;
  const ownGpu = s.gpu_enabled && p.gpuMode === "RANGE";
  const ownCpu = s.cpu_enabled && p.cpuMode === "manual";
  const off = !state.supported;
  return (
    <>
      <Toggle label={A.gpu} on={ownGpu} disabled={off} set={(v) => act(api.setEngine("gpu", v ? "RANGE" : "BALANCE"))} />
      {ownGpu && (
        <>
          <Slide label={A.gpuMin} value={p.minGpuFrequency} min={lo} max={hi} step={50} save={setP("minGpuFrequency")} />
          <Slide label={A.gpuMax} value={p.maxGpuFrequency} min={lo} max={hi} step={50} save={setP("maxGpuFrequency")} />
        </>
      )}
      <Toggle label={A.cpu} on={ownCpu} disabled={off} set={(v) => act(api.setEngine("cpu", v ? "manual" : "auto"))} />
      {ownCpu && (
        <>
          {power.cpu.smt_supported && <Toggle label={A.smt} help={A.smtHelp} on={p.smt} set={setP("smt")} />}
          {power.cpu.boost_supported && <Toggle label={A.boost} help={A.boostHelp} on={p.cpuBoost} set={setP("cpuBoost")} />}
          {power.cpu.governors.length > 0 && (
            <Row>
              <DropdownItem
                label={A.governor}
                layout="below"
                rgOptions={options(A.governors, power.cpu.governors)}
                selectedOption={p.powerGovernor}
                onChange={(o) => setP("powerGovernor")(o.data)}
              />
            </Row>
          )}
          {power.cpu.epps.length > 0 && (
            <Row>
              <DropdownItem
                label={A.epp}
                layout="below"
                description={p.powerGovernor === "performance" ? A.eppPinned : undefined}
                disabled={p.powerGovernor === "performance"}
                rgOptions={options(A.epps, power.cpu.epps)}
                selectedOption={p.epp}
                onChange={(o) => setP("epp")(o.data)}
              />
            </Row>
          )}
          <Toggle label={A.smtSleep} help={A.smtSleepHelp} on={s.smt_before_sleep} set={set("smt_before_sleep")} />
        </>
      )}
      <Toggle label={A.ac} help={A.acHelp} on={s.ac_profiles} set={set("ac_profiles")} />
      <Toggle label={A.heatCap} help={A.heatCapHelp(s.heat_cap_minutes)} on={s.heat_cap_enabled} set={set("heat_cap_enabled")} />
      {s.heat_cap_enabled && (
        <>
          <Slide label={A.heatCapTemp} value={s.heat_cap_temp} min={75} max={90} save={set("heat_cap_temp")} />
          <Slide label={A.heatCapMinutes} value={s.heat_cap_minutes} min={3} max={15} save={set("heat_cap_minutes")} />
        </>
      )}
    </>
  );
}
