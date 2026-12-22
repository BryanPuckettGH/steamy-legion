import { ButtonItem, DropdownItem } from "@decky/ui";
import { api, type Profile, type Settings, type State } from "./api";
import { T } from "./strings";
import { Note, Row, Slide, Toggle, type Act } from "./ui";

const P = T.power;

export function profileName(state: State) {
  if (state.power.has_game_profile && !state.power.key.startsWith("default")) return P.game(state.game.name);
  return state.power.key === "default-ac-power" ? P.defaultAc : P.default;
}

export function PowerSection({ state, act }: { state: State; act: Act }) {
  const { settings: s, power } = state;
  const p = power.profile;
  const editingGame = s.per_game && state.game.appid ? P.game(state.game.name) : null;
  const plugin = s.power_owner === "plugin";
  const set = (name: keyof Settings) => (v: unknown) => act(api.setSetting(name, v));
  const setP = (field: keyof Profile) => (v: unknown) => act(api.setProfileValue(field, v));
  const [gmin, gmax] = power.gpu_range;
  const controlling = s.power_owner !== "steamos" || s.gpu_enabled || s.cpu_enabled;
  const options = (values: string[], labels: Record<string, string> = {}) =>
    values.map((v) => ({ data: v, label: labels[v] ?? v }));

  return (
    <>
      <Row>
        <DropdownItem
          label={P.owner}
          layout="below"
          description={P.ownerHelp[s.power_owner]}
          rgOptions={options(["steamos", "linked", "plugin"], P.owners)}
          selectedOption={s.power_owner}
          disabled={!state.supported}
          onChange={(o) => set("power_owner")(o.data)}
        />
      </Row>
      {s.power_owner !== "steamos" && !power.ready && <Note warn>{P.notReady}</Note>}
      {controlling && power.status === "contested" && <Note warn>{P.contested}</Note>}
      {controlling && power.ready && power.status === "failed" && <Note warn>{P.failed}</Note>}
      {power.cap != null && <Note warn>{P.capped(power.cap)}</Note>}

      <Row>
        <div className="sl-card">
          <div className="sl-kv">
            {controlling && <span>{P.inUse}</span>}
            {controlling && <span>{profileName(state)}</span>}
            <span>{P.realTdp}</span>
            <span>{["ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"].map((r) => power.rails[r] ?? "?").join(" / ")} W</span>
          </div>
        </div>
      </Row>

      {plugin && (
        <Slide
          label={P.tdp}
          help={P.savedFor(editingGame)}
          value={p.tdp}
          min={power.tdp_range[0]}
          max={power.tdp_range[1]}
          save={setP("tdp")}
        />
      )}

      <Toggle label={P.gpuControl} on={s.gpu_enabled} disabled={!state.supported} set={set("gpu_enabled")} />
      {s.gpu_enabled && (
        <>
          <Row>
            <DropdownItem
              label={P.gpuMode}
              layout="below"
              description={P.gpuHelp[p.gpuMode]}
              rgOptions={options(power.gpu_modes, P.gpuModes)}
              selectedOption={p.gpuMode}
              onChange={(o) => setP("gpuMode")(o.data)}
            />
          </Row>
          {p.gpuMode === "RANGE" && (
            <>
              <Slide label={P.gpuMin} value={p.minGpuFrequency} min={gmin} max={gmax} step={50} save={setP("minGpuFrequency")} />
              <Slide label={P.gpuMax} value={p.maxGpuFrequency} min={gmin} max={gmax} step={50} save={setP("maxGpuFrequency")} />
            </>
          )}
          {p.gpuMode === "FIXED" && (
            <Slide label={P.gpuFixed} value={p.fixedGpuFrequency} min={gmin} max={gmax} step={50} save={setP("fixedGpuFrequency")} />
          )}
        </>
      )}

      <Toggle label={P.cpuControl} on={s.cpu_enabled} disabled={!state.supported} set={set("cpu_enabled")} />
      {s.cpu_enabled && (
        <>
          {power.cpu.smt_supported && <Toggle label={P.smt} help={P.smtHelp} on={p.smt} set={setP("smt")} />}
          {power.cpu.boost_supported && <Toggle label={P.boost} help={P.boostHelp} on={p.cpuBoost} set={setP("cpuBoost")} />}
          {power.cpu.governors.length > 0 && (
            <Row>
              <DropdownItem
                label={P.governor}
                layout="below"
                rgOptions={options(power.cpu.governors)}
                selectedOption={p.powerGovernor}
                onChange={(o) => setP("powerGovernor")(o.data)}
              />
            </Row>
          )}
          {power.cpu.epps.length > 0 && (
            <Row>
              <DropdownItem
                label={P.epp}
                layout="below"
                description={p.powerGovernor === "performance" ? P.eppPinned : undefined}
                disabled={p.powerGovernor === "performance"}
                rgOptions={options(power.cpu.epps)}
                selectedOption={p.epp}
                onChange={(o) => setP("epp")(o.data)}
              />
            </Row>
          )}
          <Toggle label={P.smtSleep} help={P.smtSleepHelp} on={s.smt_before_sleep} set={set("smt_before_sleep")} />
        </>
      )}

      <Toggle label={P.perGame} help={P.perGameHelp} on={s.per_game} set={set("per_game")} />
      {power.has_game_profile && (
        <Row>
          <ButtonItem layout="below" onClick={() => act(api.resetGameProfile())}>
            {P.resetGame}
          </ButtonItem>
        </Row>
      )}
      {controlling && <Toggle label={P.ac} on={s.ac_profiles} set={set("ac_profiles")} />}
      {plugin && (
        <>
          <Toggle label={P.heatCap} help={P.heatCapHelp(s.heat_cap_minutes)} on={s.heat_cap_enabled} set={set("heat_cap_enabled")} />
          {s.heat_cap_enabled && (
            <>
              <Slide label={P.heatCapTemp} value={s.heat_cap_temp} min={75} max={90} save={set("heat_cap_temp")} />
              <Slide label={P.heatCapMinutes} value={s.heat_cap_minutes} min={3} max={15} save={set("heat_cap_minutes")} />
            </>
          )}
        </>
      )}
    </>
  );
}
