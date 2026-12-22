import { DropdownItem } from "@decky/ui";
import { useState } from "react";
import { api, type Profile, type Settings, type State } from "./api";
import { T } from "./strings";
import { goTo, Group, Note, Row, Slide, Toggle, type Act } from "./ui";

const P = T.power;
const A = T.advanced;
type Props = { state: State; act: Act };

const MORE = "more";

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

export function EngineSection({ state, act }: Props) {
  const { power } = state;
  const { gpu, cpu } = engine(state);
  const [asked, setAsked] = useState(0);
  const pick = (part: "gpu" | "cpu", value: string) => {
    if (value !== MORE) return void act(api.setEngine(part, value));
    setAsked((n) => n + 1);   // the list goes back to the choice in use
    goTo("advanced", part);
  };
  return (
    <>
      <Note>{P.intro}</Note>
      <Row>
        <DropdownItem
          key={`gpu${asked}`}
          label={P.gpu}
          layout="below"
          description={P.gpuHelp[gpu]}
          rgOptions={options({ ...P.gpuModes, ...(gpu === "RANGE" && { RANGE: P.ownChoice }), [MORE]: P.more })}
          selectedOption={gpu}
          disabled={!state.supported}
          onChange={(o) => pick("gpu", o.data)}
        />
      </Row>
      <Row>
        <DropdownItem
          key={`cpu${asked}`}
          label={P.cpu}
          layout="below"
          description={P.cpuHelp[cpu]}
          rgOptions={options({ ...P.cpuModes, ...(cpu === "manual" && { manual: P.ownChoice }), [MORE]: P.more })}
          selectedOption={cpu}
          disabled={!state.supported}
          onChange={(o) => pick("cpu", o.data)}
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
  const setP = (field: keyof Profile) => (v: unknown) => act(api.setProfileValue(field, v));
  const [lo, hi] = power.gpu_range;
  const { gpu, cpu } = engine(state);
  const off = !state.supported;
  return (
    <>
      <Group id="gpu" title={A.groups.gpu}>
        <Toggle label={A.gpu} on={gpu === "RANGE"} disabled={off} set={(v) => act(api.setEngine("gpu", v ? "RANGE" : "BALANCE"))} />
        {gpu === "RANGE" && (
          <>
            <Slide label={A.gpuMin} value={p.minGpuFrequency} min={lo} max={hi} step={50} save={setP("minGpuFrequency")} />
            <Slide label={A.gpuMax} value={p.maxGpuFrequency} min={lo} max={hi} step={50} save={setP("maxGpuFrequency")} />
          </>
        )}
      </Group>
      <Group id="cpu" title={A.groups.cpu}>
        <Toggle label={A.cpu} on={cpu === "manual"} disabled={off} set={(v) => act(api.setEngine("cpu", v ? "manual" : "auto"))} />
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
              set={(v) => act(api.setSetting("smt_before_sleep", v))}
            />
          </>
        )}
      </Group>
      <Group id="ac" title={A.groups.ac}>
        <Toggle label={A.ac} help={A.acHelp} on={s.ac_profiles} set={(v) => act(api.setSetting("ac_profiles", v))} />
      </Group>
    </>
  );
}

export function HeatGroup({ state, act }: Props) {
  const { settings: s } = state;
  const set = (name: keyof Settings) => (v: unknown) => act(api.setSetting(name, v));
  return (
    <Group id="heat" title={A.groups.heat}>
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
