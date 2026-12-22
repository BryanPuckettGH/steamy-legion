import { ButtonItem, DropdownItem, Focusable, PanelSection, Router, staticClasses } from "@decky/ui";
import { addEventListener, definePlugin, removeEventListener, toaster } from "@decky/api";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  FaBatteryFull,
  FaBatteryQuarter,
  FaBatteryThreeQuarters,
  FaChartArea,
  FaCheck,
  FaChevronRight,
  FaBatteryHalf,
  FaEquals,
  FaFan,
  FaLifeRing,
  FaPlug,
  FaSlidersH,
  FaStethoscope,
} from "react-icons/fa";
import { version as BUILT } from "../package.json";
import { openAbout, openWeb, SisterCard } from "./about";
import { CoffeeCard } from "./coffee";
import { api, type HistoryPoint, type Source, type State } from "./api";
import { openBackups } from "./backup";
import { CurveChart, HistoryChart, tempColor } from "./charts";
import { openCurve } from "./curve";
import { KidBanner, KidGroup, openKid } from "./kid";
import { SteamyLogo } from "./logo";
import { AdvancedPower, engineChanged, HeatGroup } from "./power";
import { diagnosisLines, diagnosisVerdict, fanVerdict, sourceAbout, sourceName, T } from "./strings";
import { ACCENT, Styles } from "./styles";
import { openSwitch } from "./switch";
import { isOldPage, justUpdated, replaceOldPage, RestartPage, SafePage, useUpdate } from "./update";
import { FanIcon, Group, Mini, Note, Row, Section, Slide, Toggle, VerdictBox, type Act } from "./ui";

const deg = (v: number | null | undefined) => (v == null ? "–" : `${Math.round(v)}°`);
const watts = (v: number | null | undefined) => (v == null ? "–" : `${v.toFixed(1)} W`);
const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** Before anything else: when the settings change, and then which of them are shown below. */
function SourceChoice({ state, show, act }: { state: State; show: (source: Source) => void; act: Act }) {
  const S = T.source;
  const { in_use, shown, by } = state.source;
  const { saving } = state;
  const icons = by === "level" ? [<FaBatteryQuarter />, <FaBatteryFull />] : [<FaBatteryThreeQuarters />, <FaPlug />];
  const change = () => {
    const done = () => void act(Promise.resolve());
    if (state.kid.locked) openKid("unlock", state, done);
    else openSwitch(state, done);
  };
  return (
    <>
      {saving.on && (
        <Row>
          <div style={{ marginTop: 10 }}>
            <VerdictBox v={{ tone: "wait", ...S.saving }} />
          </div>
          <ButtonItem layout="below" onClick={() => act(api.stopSaving())}>
            {S.stopSaving}
          </ButtonItem>
        </Row>
      )}
      {saving.stopped && <Note>{S.stopped}</Note>}
      <Row>
        <div className="sl-metric-label" style={{ padding: "8px 0 6px" }}>{S.when}</div>
        <Focusable className="sl-sec-head" onActivate={change} onClick={change}>
          <span className="sl-sec-title">
            <span style={{ color: ACCENT, display: "inline-flex" }}>{by === "same" ? <FaEquals /> : by === "charger" ? <FaPlug /> : <FaBatteryHalf />}</span>
            {S.by[by]}
          </span>
          <span className="sl-sec-hint">
            {state.settings.save_game && <FaLifeRing />}
            {S.change}
            <FaChevronRight size={11} />
          </span>
        </Focusable>
        {by !== "same" && (
          <>
            <div className="sl-metric-label" style={{ paddingTop: 14 }}>{S.title}</div>
            <Focusable className="sl-tabs sl-two" flow-children="horizontal">
              {S.order.map((id, i) => (
                <Focusable key={id} className={`sl-tab${shown === id ? " on" : ""}`} onActivate={() => show(id)} onClick={() => show(id)}>
                  <span className="sl-tab-name">
                    {icons[i]} {sourceName(state, id)}
                  </span>
                  <small>{id === in_use && !saving.on ? S.inUse : "\u00a0"}</small>
                </Focusable>
              ))}
            </Focusable>
            <div className="sl-note" style={{ marginTop: 6 }}>{sourceAbout(state)}</div>
          </>
        )}
        <div className="sl-line" />
      </Row>
    </>
  );
}

/** One question first. Only what its answer needs is shown below it. */
function MainChoice({ state, act }: { state: State; act: Act }) {
  const C = T.control;
  const M = T.modes;
  const { settings: s, power, control, source } = state;
  const app = source.live && s.power_owner === "app";   // the notes below are about the choices in use
  return (
    <>
      <Row>
        <div className="sl-metric-label" style={{ paddingTop: 8 }}>{C.title}</div>
        <Focusable className="sl-tabs" flow-children="horizontal">
          {C.list.map(([id, name]) => {
            const pick = () => state.supported && void act(api.setControl(id, source.shown));
            return (
              <Focusable key={id} className={`sl-tab${control === id ? " on" : ""}`} onActivate={pick} onClick={pick}>
                {name}
              </Focusable>
            );
          })}
        </Focusable>
        <div className="sl-note">{C.list.find(([id]) => id === control)?.[2]}</div>
        {control !== "off" && <div className="sl-line" />}
      </Row>
      {control === "together" && <GameChoice state={state} act={act} />}
      {control === "separate" && <SeparateChoices state={state} act={act} />}
      {app && !power.ready && <Note warn>{T.power.notReady}</Note>}
      {app && power.ready && power.status === "failed" && <Note warn>{T.power.failed}</Note>}
      {app && power.status === "contested" && <Note warn>{M.contested}</Note>}
      {source.live && power.cap != null && <Note warn>{T.power.capped(power.cap)}</Note>}
      {app && s.fan_needs_custom && <Note>{M.needsCustom}</Note>}
      {app && !state.kid.locked && state.legion_button && <Note>{M.button(state.legion_button)}</Note>}
    </>
  );
}

function GameChoice({ state, act }: { state: State; act: Act }) {
  const M = T.modes;
  const game = state.settings.per_game && state.game.appid ? T.power.game(state.game.name) : null;
  return (
    <Row>
      <div className="sl-metric-label">{M.title}</div>
      <Focusable className="sl-modes">
        {M.list.map(([id, color, text]) => {
          const on = state.game_mode === id;
          const pick = () => void act(api.setGameMode(id, state.source.shown));
          return (
            <Focusable key={id} className={`sl-mode${on ? " on" : ""}`} onActivate={pick} onClick={pick}>
              <span className="sl-dot" style={{ background: color }} />
              <span style={{ flex: 1 }}>
                {M.names[id]}
                <small>
                  {id === "full" ? M.full(state.power.full.ppt_pl1_spl) : text}
                  {on && game ? `. ${M.savedFor(game)}` : ""}
                </small>
              </span>
              {on && <FaCheck size={12} />}
            </Focusable>
          );
        })}
      </Focusable>
    </Row>
  );
}

function SeparateChoices({ state, act }: { state: State; act: Act }) {
  const F = T.fan;
  const P = T.power;
  const { settings: s, fan, power, source } = state;
  const game = s.per_game && state.game.appid ? P.game(state.game.name) : null;
  const fanNow = s.fan_enabled ? fan.choice : "device";
  const powerNow = s.power_owner === "app" ? (state.game_mode ?? "middle") : "steamos";
  const powers = P.choices(power.full.ppt_pl1_spl);
  const fans = ["quiet", "balanced", "loud", "custom", "device"];
  const [opened, setOpened] = useState(0);
  const edit = () => {
    const done = () => {
      setOpened((n) => n + 1);   // cancelled: the list shows the choice in use again
      void act(Promise.resolve());
    };
    if (state.kid.locked) openKid("unlock", state, done);
    else openCurve(state, done);
  };
  return (
    <>
      <Row>
        <DropdownItem
          key={opened}
          label={F.speed}
          layout="below"
          description={F.about[fanNow]}
          disabled={!state.ec_ok}
          rgOptions={fans.map((k) => ({ data: k, label: F.names[k] }))}
          selectedOption={fanNow}
          onChange={(o) => (o.data === "custom" ? edit() : act(api.setFanPreset(o.data, source.shown)))}
        />
      </Row>
      {fanNow === "custom" && (
        <Row>
          <div className="sl-card" style={{ marginTop: 6 }}>
            <CurveChart stepTemps={fan.step_temps} steps={s.steps} temp={state.sensors.control_temp} duty={source.live ? fan.requested : null} />
          </div>
          <ButtonItem layout="below" onClick={edit}>
            {F.change}
          </ButtonItem>
        </Row>
      )}
      <Row>
        <DropdownItem
          label={P.choice}
          layout="below"
          description={P.about(power.full.ppt_pl3_fppt)[powerNow]}
          rgOptions={Object.keys(powers).map((k) => ({ data: k, label: powers[k] }))}
          selectedOption={powerNow}
          onChange={(o) => act(api.setPower(o.data, source.shown))}
        />
      </Row>
      {powerNow === "own" && (
        <Slide
          label={P.tdp}
          value={power.profile.tdp}
          min={power.tdp_range[0]}
          max={power.tdp_range[1]}
          save={(v) => act(api.setProfileValue("tdp", v, source.shown))}
        />
      )}
      {game && <Note>{P.savedFor(game)}</Note>}
    </>
  );
}

function AdvancedSection({ state, act }: { state: State; act: Act }) {
  const { settings: s, fan, info, control, source } = state;
  const A = T.advanced;
  const H = T.help;
  return (
    <>
      <Note>{A.intro}</Note>
      <KidGroup state={state} act={act} />
      <Group title={A.groups.backup}>
        <Row>
          <ButtonItem
            layout="below"
            description={T.backup.openHelp}
            onClick={() => openBackups(state.kid.locked, () => void act(Promise.resolve()))}
          >
            {T.backup.open}
          </ButtonItem>
        </Row>
      </Group>
      {source.split && (
        <Group title={A.groups.source}>
          <Row>
            <ButtonItem layout="below" description={A.followHelp(sourceName(state, source.shown))} onClick={() => act(api.followOther(source.shown))}>
              {A.follow(sourceName(state, source.shown === "battery" ? "charger" : "battery"))}
            </ButtonItem>
          </Row>
        </Group>
      )}
      {control !== "off" && (
        <Group title={A.groups.games}>
          <Toggle label={A.perGame} help={A.perGameHelp} on={s.per_game} set={(v) => act(api.setSetting("per_game", v, state.source.shown))} />
          {state.power.has_game_profile && (
            <Row>
              <ButtonItem layout="below" onClick={() => act(api.resetGameProfile(source.shown))}>
                {A.resetGame(T.power.game(state.game.name))}
              </ButtonItem>
            </Row>
          )}
        </Group>
      )}
      {control !== "off" && <HeatGroup state={state} act={act} />}
      {control === "separate" ? <AdvancedPower state={state} act={act} /> : <Note>{A.pickSeparately}</Note>}
      {state.full_speed != null && (
        <Group title={A.groups.fan}>
          <Toggle label={H.override} help={H.overrideHelp} on={state.full_speed} set={(v) => act(api.setFullSpeed(v))} />
          <Toggle
            label={H.keepOff}
            help={H.keepOffHelp}
            on={s.keep_override_off}
            disabled={!state.supported}
            set={(v) => act(api.setSetting("keep_override_off", v, state.source.shown))}
          />
          {state.override_contested && <Note warn>{H.keepOffLost}</Note>}
        </Group>
      )}
      <Group title={A.groups.info}>
        <Row>
          <div className="sl-card sl-kv" style={{ marginTop: 8 }}>
            <span>{H.info.bios}</span>
            <span>{info.bios ?? "–"}</span>
            <span>{H.info.mode}</span>
            <span>{H.modeNow(state.mode)}</span>
            <span>{T.power.real}</span>
            <span>{["ppt_pl1_spl", "ppt_pl2_sppt", "ppt_pl3_fppt"].map((r) => state.power.rails[r] ?? "?").join(" / ")} W</span>
            <span>{H.info.lost}</span>
            <span>{fan.reasserts}</span>
          </div>
        </Row>
        {state.chip_temps && (
          <Note>
            {H.info.chip}: {Object.entries(state.chip_temps).map(([k, v]) => `${k} ${v ?? "?"}`).join(", ")}
          </Note>
        )}
        <Note>
          {H.info.os}: {info.os ?? "–"}
          <br />
          {H.info.kernel}: {info.kernel}
        </Note>
      </Group>
    </>
  );
}

function BatterySection({ state, act }: { state: State; act: Act }) {
  const B = T.battery;
  const { settings: s, sensors: x, power } = state;
  const flow = !x.battery_w ? B.idle : x.battery_w > 0 ? B.charging(x.battery_w) : B.using(x.battery_w);
  return (
    <>
      <Row>
        <div className="sl-card sl-kv">
          <span>{B.level}</span>
          <span>
            {x.battery_pct ?? "–"}%, {flow}
          </span>
        </div>
      </Row>
      {power.charge_supported && (
        <Toggle
          label={B.limit}
          help={!s.charge_limit && power.charge_type === "Long_Life" ? B.limitAlready : B.limitHelp}
          on={s.charge_limit}
          disabled={!state.supported}
          set={(v) => act(api.setSetting("charge_limit", v, state.source.shown))}
        />
      )}
      <Toggle label={B.alert} help={B.alertHelp} on={s.alert_enabled} set={(v) => act(api.setSetting("alert_enabled", v, state.source.shown))} />
      {s.alert_enabled && (
        <Slide label={B.alertTemp} value={s.alert_temp} min={70} max={95} save={(v) => act(api.setSetting("alert_temp", v, state.source.shown))} />
      )}
    </>
  );
}

function HelpSection({ state, act }: { state: State; act: Act }) {
  const H = T.help;
  const [note, setNote] = useState<string | null>(null);
  const { diag } = state;
  const recorded = H.recorderText(state.chip_states.loud, state.chip_states.quiet);
  const say = (p: Promise<string | null>) => act(p.then(setNote, () => setNote(H.reportFailed)));
  return (
    <>
      {diag.result && !diag.running && (
        <Row>
          <VerdictBox v={diagnosisVerdict(diag.result)} />
          <div className="sl-note" style={{ padding: "6px 0" }}>
            {diagnosisLines(diag.result).map((l) => (
              <div key={l}>{l}</div>
            ))}
          </div>
        </Row>
      )}
      <Row>
        <ButtonItem
          layout="below"
          description={diag.running ? H.progress(diag.stage, diag.done) : H.checkHelp}
          disabled={!state.ec_ok}
          onClick={() =>
            diag.running ? act(api.stopDiagnosis()) : say(api.startDiagnosis().then((r) => H.checkStart[r] ?? null))
          }
        >
          {diag.running ? H.checkStop : H.check}
        </ButtonItem>
      </Row>
      <Row>
        <ButtonItem layout="below" description={H.reportHelp} onClick={() => say(api.saveReport().then(H.reportSaved))}>
          {H.report}
        </ButtonItem>
      </Row>
      {note && <Note>{note}</Note>}
      <Row>
        <div className="sl-card" style={{ marginTop: 8 }}>
          <div className="sl-metric-label" style={{ marginBottom: 6 }}>{H.lightTitle}</div>
          {H.lights.map(([color, text]) => (
            <div key={text} className="sl-note">
              <span className="sl-dot" style={{ background: color }} />
              {text}
            </div>
          ))}
          {state.mode_change && (
            <div className="sl-note" style={{ marginTop: 6 }}>
              {H.modeChanged(state.mode_change.was, state.mode_change.by_plugin, state.mode_change.ago)}
            </div>
          )}
          {state.steamos_mode === "custom" && (
            <div className="sl-note" style={{ marginTop: 6 }}>{H.steamosMode}</div>
          )}
        </div>
      </Row>
      {recorded && <Note>{recorded}</Note>}
    </>
  );
}

function Content() {
  const [state, setState] = useState<State | null>(null);
  const [history, setHistory] = useState<HistoryPoint[]>([]);
  const tick = useRef(0);
  const view = useRef<Source | null>(null);   // null: the choices in use, also when the charger goes in or out
  const update = useUpdate();
  const refresh = useCallback(async () => {
    try {
      const asked = view.current;
      const next = await api.getState(asked);
      if (asked === view.current) setState(next);
      if (tick.current++ % 2 === 0) setHistory(await api.getHistory());
    } catch (e) {
      console.error("Steamy Legion: refresh failed", e);
    }
  }, []);
  useEffect(() => {
    void refresh();
    const timer = setInterval(refresh, 1000);
    return () => clearInterval(timer);
  }, [refresh]);
  const show = (source: Source) => {
    view.current = source === state?.source.in_use ? null : source;
    void refresh();
  };
  const act: Act = async (p) => {
    try {
      // Locked by Kid Mode: the backend said no, so ask for the PIN.
      if ((await p) === false && state?.kid.locked) openKid("unlock", state, () => void refresh());
    } catch (e) {
      console.error("Steamy Legion: action failed", e);
    }
    await refresh();
  };

  if (!state || isOldPage(state.version)) {
    return (
      <div className="sl">
        <Styles />
        <PanelSection>
          {state ? <RestartPage text={T.update.reopen(state.version)} /> : <Note>{T.loading}</Note>}
        </PanelSection>
      </div>
    );
  }
  const { sensors: x, settings: s, stats: st, fan } = state;
  const M = T.metrics;
  const locked = state.kid.locked ? "sl-locked" : undefined;
  const about = () => openAbout(state.version, state.sister);
  const visit = () => openWeb(T.credit.link);
  return (
    <div className="sl">
      <Styles />
      <PanelSection>
        <KidBanner state={state} act={act} />
        {update.available && update.ui}
        {!state.supported && <Note warn>{T.unsupported(state.info.model)}</Note>}
        {state.supported && !state.ec_ok && <Note warn>{T.ecMissing}</Note>}
        <Row>
          <div className="sl-card sl-hero">
            {state.ec_ok && <VerdictBox v={fanVerdict(fan, state.rpm, state.mode)} />}
            {state.full_speed && <VerdictBox v={{ tone: "bad", text: T.help.overrideOn }} />}
            <div className="sl-row3">
              <Mini label={M.cpu} value={deg(x.cpu_c)} color={tempColor(x.cpu_c)} sub={x.cpu_mhz ? `${(x.cpu_mhz / 1000).toFixed(1)} GHz` : undefined} />
              <Mini label={M.gpu} value={deg(x.gpu_c)} color={tempColor(x.gpu_c)} />
              <Mini label={M.board} value={deg(x.board_c)} color={tempColor(x.board_c)} sub={`${M.ssd} ${deg(x.nvme_c)}`} />
            </div>
            <div className="sl-row3" style={{ gridTemplateColumns: "1fr 1fr" }}>
              <Mini
                label={M.fan}
                value={
                  <>
                    <FanIcon rpm={state.rpm} size={12} /> {state.rpm == null ? "–" : `${state.rpm.toLocaleString("en-US")} RPM`}
                  </>
                }
                sub={fan.requested != null ? `${M.asked} ${fan.requested}%` : undefined}
              />
              <Mini label={M.power} value={watts(x.apu_w)} sub={`${M.limit} ${state.power.rails.ppt_pl1_spl ?? "–"} W`} />
            </div>
          </div>
        </Row>
        {state.conflicts.map((c) => (
          <Note key={c.name} warn>
            {T.conflict(c.name, c.controls)}
          </Note>
        ))}
        {fan.foreign_table && <Note warn>{T.foreignTable}</Note>}

        {state.full_speed && !state.diag.running && (
          <Row>
            <ButtonItem layout="below" onClick={() => act(api.setFullSpeed(false))}>
              {T.help.turnOff}
            </ButtonItem>
          </Row>
        )}
        <div className={locked}>
          <SourceChoice state={state} show={show} act={act} />
          {/* The key: a slider that still has to save does so before the other choices are shown. */}
          <MainChoice key={state.source.shown} state={state} act={act} />
        </div>
        {fan.gave_up && state.source.live && s.fan_enabled && (
          <Row>
            <ButtonItem layout="below" onClick={() => act(api.retryFan())}>
              {T.fan.retry}
            </ButtonItem>
          </Row>
        )}

        <Section id="battery" icon={<FaBatteryThreeQuarters />} title={T.battery.title} hint={x.battery_pct != null ? `${x.battery_pct}%` : undefined}>
          <div className={locked}>
            <BatterySection state={state} act={act} />
          </div>
        </Section>
        <Section id="stats" icon={<FaChartArea />} title={T.stats.title}>
          <Row>
            <div className="sl-card">
              <div className="sl-metric-label" style={{ marginBottom: 6 }}>{T.chart.title}</div>
              <HistoryChart points={history} alertTemp={s.alert_temp} guardTemp={fan.guard_temp} />
              <div className="sl-kv" style={{ marginTop: 10 }}>
                <span>{T.stats.time}</span>
                <span>{mmss(st.seconds)}</span>
                <span>{T.stats.tempMax}</span>
                <span>{deg(st.temp_max)}</span>
                <span>{T.stats.tempAvg}</span>
                <span>{deg(st.temp_avg)}</span>
                <span>{T.stats.hot}</span>
                <span>{mmss(st.above_85_s)}</span>
                <span>{T.stats.rpm}</span>
                <span>{st.rpm_max?.toLocaleString("en-US") ?? "–"} RPM</span>
                <span>{T.stats.watts}</span>
                <span>{watts(st.watts_max)}</span>
              </div>
            </div>
          </Row>
          <Row>
            <ButtonItem layout="below" onClick={() => act(api.resetStats())}>
              {T.stats.reset}
            </ButtonItem>
          </Row>
        </Section>
        <Section id="help" icon={<FaStethoscope />} title={T.help.title} hint={T.help.hint}>
          <HelpSection state={state} act={act} />
        </Section>
        <Section
          id="advanced"
          icon={<FaSlidersH />}
          title={T.advanced.title}
          hint={state.control === "separate" && engineChanged(state) ? T.advanced.changed : undefined}
        >
          <div className={locked}>
            <AdvancedSection key={state.source.shown} state={state} act={act} />
          </div>
        </Section>
        {!update.available && update.ui}
        <Row>
          <SisterCard installed={state.sister} />
        </Row>
        <Row>
          <Focusable className="sl-sec-head sl-sec" onActivate={about} onClick={about}>
            <span className="sl-sec-title">
              <SteamyLogo size={24} />
              {T.about.title}
            </span>
            <span className="sl-sec-hint">
              {state.version}
              <FaChevronRight size={11} />
            </span>
          </Focusable>
        </Row>
        <Row>
          <Focusable className="sl-credit" onActivate={visit} onClick={visit}>
            {T.credit.by}
            <small>{T.credit.link}</small>
          </Focusable>
        </Row>
        <Row>
          <CoffeeCard />
        </Row>
      </PanelSection>
    </div>
  );
}

function runningGame(): { appid: number | null; name: string | null } {
  try {
    const app = Router.MainRunningApp;
    return app ? { appid: Number(app.appid), name: app.display_name ?? null } : { appid: null, name: null };
  } catch {
    return { appid: null, name: null };
  }
}

export default definePlugin(() => {
  const icon = <FaFan />;
  const onHot = addEventListener<[temp: number]>("temp_alert", (t) => {
    toaster.toast({ title: T.name, body: T.toast.hot(t), icon });
  });
  const onStopped = addEventListener<[temp: number]>("fan_stopped_hot", (t) => {
    toaster.toast({ title: T.name, body: T.toast.stopped(t), icon });
  });
  const onDiagnosis = addEventListener<[conclusion: string]>("diagnosis_done", () => {
    toaster.toast({ title: T.name, body: T.toast.diagnosis, icon });
  });
  const onFollowed = addEventListener<[choice: string]>("mode_followed", (c) => {
    toaster.toast({ title: T.name, body: T.modes.followed(T.modes.names[c] ?? c), icon });
  });
  const onSaving = addEventListener<[percent: number]>("saving_started", (percent) => {
    toaster.toast({ title: T.toast.savingTitle(percent), body: T.toast.saving, icon, duration: 10000 });
  });
  const onGaveUp = addEventListener<[reason: string]>("fan_gave_up", () => {
    toaster.toast({ title: T.toast.gaveUpTitle, body: T.toast.gaveUp, icon });
  });

  // Follow the running game while the menu is closed. Steam sometimes reports "no
  // game" for a few seconds, so a game counts as closed after 10 seconds without it.
  let last: number | null | undefined;
  let missing = 0;
  const gameTimer = setInterval(() => {
    const g = runningGame();
    if (g.appid == null && last != null && ++missing < 5) return;
    missing = 0;
    if (g.appid === last) return;
    api.setRunningGame(g.appid, g.name).then(
      () => (last = g.appid),
      (e) => console.error("Steamy Legion: game change failed", e),
    );
  }, 2000);

  const updated = justUpdated();
  const stopReplacing = replaceOldPage((replaced) => {
    if (updated || replaced) toaster.toast({ title: T.name, body: T.update.done(BUILT), icon });
  });

  const hooks: { unregister: () => void }[] = [];
  try {
    type Register = (cb: () => void) => { unregister: () => void };
    const sys = (window as unknown as { SteamClient?: { System?: Record<string, Register | undefined> } }).SteamClient?.System;
    const a = sys?.RegisterForOnSuspendRequest?.(() => void api.onSuspend());
    const b = sys?.RegisterForOnResumeFromSuspend?.(() => void api.onResume());
    for (const h of [a, b]) if (h) hooks.push(h);
  } catch (e) {
    console.warn("Steamy Legion: no sleep hooks, the backend detects waking up by itself", e);
  }

  return {
    name: T.name,
    titleView: (
      <div className={staticClasses.Title} style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <span style={{ color: ACCENT, display: "inline-flex" }}>{icon}</span>
        {T.name}
      </div>
    ),
    content: (
      <SafePage>
        <Content />
      </SafePage>
    ),
    icon,
    onDismount() {
      removeEventListener("temp_alert", onHot);
      removeEventListener("fan_gave_up", onGaveUp);
      removeEventListener("diagnosis_done", onDiagnosis);
      removeEventListener("mode_followed", onFollowed);
      removeEventListener("saving_started", onSaving);
      removeEventListener("fan_stopped_hot", onStopped);
      clearInterval(gameTimer);
      stopReplacing();
      hooks.forEach((h) => h.unregister());
    },
  };
});
