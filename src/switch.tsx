import { ConfirmModal, Focusable, showModal } from "@decky/ui";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { FaBatteryHalf, FaBluetoothB, FaCheck, FaEquals, FaLifeRing, FaPlug, FaSun, FaWifi } from "react-icons/fa";
import { api, type Settings, type State } from "./api";
import { T } from "./strings";
import { Styles } from "./styles";
import { Press } from "./ui";

const S = T.switching;
const ICONS = { same: <FaEquals />, charger: <FaPlug />, level: <FaBatteryHalf /> };
const EXTRAS: [keyof Settings, ReactNode][] = [["save_dim", <FaSun />], ["save_wifi", <FaWifi />], ["save_bluetooth", <FaBluetoothB />]];

function Card(props: { on: boolean; icon: ReactNode; title: string; text: string; pick: () => void }) {
  return (
    <Focusable className={`sl-pick${props.on ? " on" : ""}`} onActivate={props.pick} onClick={props.pick}>
      <span className="sl-pick-icon">{props.icon}</span>
      <span className="sl-pick-text">
        {props.title}
        <small>{props.text}</small>
      </span>
      <span className="sl-pick-check">{props.on && <FaCheck size={12} />}</span>
    </Focusable>
  );
}

function Percent(props: { text: string; value: number; min: number; max: number; save: (v: number) => void }) {
  const go = (by: number) => props.save(Math.max(props.min, Math.min(props.max, props.value + by)));
  return (
    <Focusable className="sl-buttons" flow-children="horizontal">
      <Press onPress={() => go(-5)}>− 5%</Press>
      <div className="sl-reading">{props.text}</div>
      <Press onPress={() => go(5)}>+ 5%</Press>
    </Focusable>
  );
}

/** Steam hands `closeModal` to whatever is shown in a pop-up; `close` is ours, in case it does not. */
function SwitchModal({ first, closeModal, close, done }: { first: State; closeModal?: () => void; close: () => void; done: () => void }) {
  const [state, setState] = useState(first);
  const [failed, setFailed] = useState(false);
  const refresh = useCallback(() => api.getState(null).then(setState, () => undefined), []);
  useEffect(() => {
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, [refresh]);
  const act = async (p: Promise<boolean>) => {
    try {
      setFailed(!(await p));
    } catch (e) {
      console.error("Steamy Legion: not saved", e);
      setFailed(true);
    }
    await refresh();
  };
  const set = (name: keyof Settings, value: unknown) => void act(api.setSetting(name, value, state.source.shown));
  const leave = () => {
    (closeModal ?? close)();
    done();
  };
  const { settings: s, sensors, source, saving } = state;
  return (
    <ConfirmModal bAlertDialog strTitle={S.title} strOKButtonText={T.done} onOK={leave} onCancel={leave} closeModal={() => undefined}>
      <div className="sl sl-scroll">
        <Styles />
        <Focusable className="sl-picks" flow-children="grid">
          {S.list.map(([id, title, text]) => (
            <Card key={id} on={source.by === id} icon={ICONS[id]} title={title} text={text} pick={() => void act(api.setSwitch(id))} />
          ))}
        </Focusable>
        {source.by === "level" && (
          <>
            <Percent text={S.at(s.switch_level)} value={s.switch_level} min={20} max={80} save={(v) => set("switch_level", v)} />
            <div className="sl-note">{S.levelNote(sensors.battery_pct ?? null)}</div>
          </>
        )}
        <div className="sl-group">{S.emptyTitle}</div>
        <div style={{ height: 8 }} />
        <Card on={s.save_game} icon={<FaLifeRing />} title={S.save} text={S.saveHelp} pick={() => set("save_game", !s.save_game)} />
        {s.save_game && (
          <>
            <Percent text={S.saveAt(s.save_game_level)} value={s.save_game_level} min={5} max={20} save={(v) => set("save_game_level", v)} />
            <div className="sl-note" style={{ marginBottom: 6 }}>{S.extras}</div>
            <Focusable className="sl-picks" flow-children="grid">
              {EXTRAS.map(([name, icon]) => (
                <Card key={name} on={!!s[name]} icon={icon} title={S.extra[name][0]} text={S.extra[name][1]} pick={() => set(name, !s[name])} />
              ))}
            </Focusable>
            <div className="sl-note" style={{ marginTop: 8 }}>
              {saving.waiting.includes("bluetooth") ? S.bluetoothUsed : S.back}
            </div>
          </>
        )}
        {failed && <div className="sl-note" style={{ color: "#ffa64d", marginTop: 8 }}>{S.failed}</div>}
      </div>
    </ConfirmModal>
  );
}

/** `done` runs when the window closes. Every choice in it is saved at once. */
export function openSwitch(state: State, done: () => void) {
  const modal: { Close: () => void } = showModal(
    <SwitchModal first={state} close={() => modal.Close()} done={done} />,
    window,
    { strTitle: S.title },
  );
}
