import { DropdownItem } from "@decky/ui";
import { api, type Profile, type Settings, type State } from "./api";
import { sourceName, T } from "./strings";
import { Group, Note, Row, Slide, Toggle, type Act } from "./ui";

const P = T.power;
const A = T.advanced;
type Props = { state: State; act: Act };

const options = (labels: Record<string, string>, values = Object.keys(labels)) =>
  values.map((v) => ({ data: v, label: labels[v] ?? v }));

const engine = ({ settings: s, power }: State) => ({
  gpu: s.gpu_enabled ? power.profile.gpuMode : "BALANCE",
  cpu: s.cpu_enabled ? power.profile.cpuMode : "auto",
});

export function engineChanged(state: State) {
  const { gpu, cpu } = engine(state);
  return gpu !== "BALANCE" || cpu !== "auto";
}

/** Graphics and processor. Own limits and options start from the values in force. */
export function AdvancedPower({ state, act }: Props) {
  const { settings: s, power, source } = state;
  const p = power.profile;
  const setP = (field: keyof Profile) => (v: unknown) => act(api.setProfileValue(field, v, source.shown));
  const [lo, hi] = power.gpu_range;
  const { gpu, cpu } = engine(state);
  const which = source.split ? `, ${sourceName(state, source.shown)}` : "";
  const off = !state.supported;
  const low = state.game_mode === "indie" || (state.game_mode === "own" && p.tdp < 12);
  const wasted = gpu === "MAX" && low;
  return (
    <>
      <Group title={A.groups.gpu + which}>
        <Note>{P.intro}</Note>
        <Row>
          <DropdownItem
            label={P.gpu}
            layout="below"
            description={wasted ? P.gpuWasted : P.gpuHelp[gpu]}
            rgOptions={options(P.gpuModes)}
            selectedOption={gpu}
            disabled={off}
            onChange={(o) => act(api.setEngine("gpu", o.data, source.shown))}
          />
        </Row>
        {gpu === "RANGE" && (
          <>
            <Slide label={A.gpuMin} value={p.minGpuFrequency} min={lo} max={hi} step={50} save={setP("minGpuFrequency")} />
            <Slide label={A.gpuMax} value={p.maxGpuFrequency} min={lo} max={hi} step={50} save={setP("maxGpuFrequency")} />
          </>
        )}
      </Group>
      <Group title={A.groups.cpu + which}>
        <Row>
          <DropdownItem
            label={P.cpu}
            layout="below"
            description={P.cpuHelp[cpu]}
            rgOptions={options(P.cpuModes)}
            selectedOption={cpu}
            disabled={off}
            onChange={(o) => act(api.setEngine("cpu", o.data, source.shown))}
          />
        </Row>
        {cpu === "manual" && (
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
            <Toggle
              label={A.smtSleep}
              help={A.smtSleepHelp}
              on={s.smt_before_sleep}
              set={(v) => act(api.setSetting("smt_before_sleep", v, source.shown))}
            />
          </>
        )}
      </Group>
    </>
  );
}

export function HeatGroup({ state, act }: Props) {
  const { settings: s } = state;
  const set = (name: keyof Settings) => (v: unknown) => act(api.setSetting(name, v, state.source.shown));
  return (
    <Group title={A.groups.heat}>
      <Toggle label={A.heatCap} help={A.heatCapHelp(s.heat_cap_minutes)} on={s.heat_cap_enabled} set={set("heat_cap_enabled")} />
      {s.heat_cap_enabled && (
        <>
          <Slide label={A.heatCapTemp} value={s.heat_cap_temp} min={75} max={90} save={set("heat_cap_temp")} />
          <Slide label={A.heatCapMinutes} value={s.heat_cap_minutes} min={3} max={15} save={set("heat_cap_minutes")} />
        </>
      )}
    </Group>
  );
}
