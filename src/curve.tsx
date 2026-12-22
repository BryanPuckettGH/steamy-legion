import { ConfirmModal, Focusable, showModal } from "@decky/ui";
import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent } from "react";
import { api, type State } from "./api";
import { HOT, tempColor } from "./charts";
import { curveGuard, fans, me, sourceName } from "./say";
import { T } from "./strings";
import { ACCENT, Styles, TEXT_DIM } from "./styles";
import { Press } from "./ui";

const C = T.curve;
const STEP = 5;
// The drawing area, in its own units: it is stretched to the width of the window.
const W = 480;
const HIGH = 210;
const LOW = 120;   // where the whole window would not fit: a Steam Deck, or a large text size
const FULL_WINDOW = 720;
const LEFT = 40;
const RIGHT = W - 12;
const TOP = 14;
const T_MIN = 35;
const T_MAX = 95;
const x = (t: number) => LEFT + ((Math.max(T_MIN, Math.min(T_MAX, t)) - T_MIN) / (T_MAX - T_MIN)) * (RIGHT - LEFT);

/** Moving one point drags its neighbours, so the curve can never go down. The last
 * point is the safety limit and always stays at 100. `least`: for each point. */
export function moveStep(steps: number[], index: number, value: number, least: number[]) {
  const v = Math.max(least[index], Math.min(100, Math.round(value / STEP) * STEP));
  return steps.map((old, i) =>
    i === steps.length - 1 ? 100 : i === index ? v : i > index ? Math.max(old, v) : Math.min(old, v),
  );
}

/** The fan speed the curve gives at a temperature, as the backend works it out. */
export function speedAt(temps: number[], steps: number[], t: number) {
  if (t <= temps[0]) return steps[0];
  const i = temps.findIndex((s) => t <= s);
  if (i < 0) return 100;
  return steps[i - 1] + ((steps[i] - steps[i - 1]) * (t - temps[i - 1])) / (temps[i] - temps[i - 1]);
}

/** Drag a point with a finger, or watch it move while the controls below change it. */
function CurveEditor(props: {
  temps: number[];
  steps: number[];
  selected: number;
  now: number | null;
  height: number;
  move: (index: number, value: number) => void;
  select: (index: number) => void;
}) {
  const { temps, steps, selected, now, height: H } = props;
  const BOTTOM = H - 24;
  const y = (d: number) => BOTTOM - (d / 100) * (BOTTOM - TOP);
  const dragging = useRef<number | null>(null);
  const last = temps.length - 1;
  const at = (e: PointerEvent<SVGSVGElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    return { px: ((e.clientX - box.left) / box.width) * W, py: ((e.clientY - box.top) / box.height) * H };
  };
  const drag = (e: PointerEvent<SVGSVGElement>) => {
    if (dragging.current == null) return;
    props.move(dragging.current, ((BOTTOM - at(e).py) / (BOTTOM - TOP)) * 100);
  };
  const start = (e: PointerEvent<SVGSVGElement>) => {
    const { px } = at(e);
    let nearest = 0;
    for (let i = 1; i < last; i++) if (Math.abs(x(temps[i]) - px) < Math.abs(x(temps[nearest]) - px)) nearest = i;
    if (px > (x(temps[last - 1]) + x(temps[last])) / 2) return;   // the safety limit does not move
    dragging.current = nearest;
    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      /* dragging still works while the finger stays on the chart */
    }
    props.select(nearest);
    drag(e);
  };
  const stop = () => (dragging.current = null);
  const line = [`${x(T_MIN)},${y(steps[0])}`, ...temps.map((t, i) => `${x(t)},${y(steps[i])}`), `${RIGHT},${y(100)}`].join(" ");
  return (
    <svg
      width="100%"
      viewBox={`0 0 ${W} ${H}`}
      style={{ display: "block", touchAction: "none", cursor: "ns-resize", userSelect: "none" }}
      onPointerDown={start}
      onPointerMove={drag}
      onPointerUp={stop}
      onPointerCancel={stop}
    >
      <defs>
        <linearGradient id="sl-curve-fill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={ACCENT} stopOpacity={0.4} />
          <stop offset="100%" stopColor={ACCENT} stopOpacity={0.03} />
        </linearGradient>
      </defs>
      <rect x={x(temps[last])} y={TOP} width={RIGHT - x(temps[last])} height={BOTTOM - TOP} fill={HOT} fillOpacity={0.18} />
      {[0, 25, 50, 75, 100].map((d) => (
        <g key={d}>
          <line x1={LEFT} x2={RIGHT} y1={y(d)} y2={y(d)} stroke="rgba(255,255,255,0.09)" />
          <text x={LEFT - 6} y={y(d) + 4} textAnchor="end" fontSize={11} fill={TEXT_DIM}>{d}%</text>
        </g>
      ))}
      <polygon points={`${x(T_MIN)},${BOTTOM} ${line} ${RIGHT},${BOTTOM}`} fill="url(#sl-curve-fill)" />
      <polyline points={line} fill="none" stroke={ACCENT} strokeWidth={3} strokeLinejoin="round" strokeLinecap="round" />
      {now != null && (
        <>
          <line x1={x(now)} x2={x(now)} y1={TOP} y2={BOTTOM} stroke={tempColor(now)} strokeDasharray="4 4" strokeWidth={1.5} />
          <circle cx={x(now)} cy={y(speedAt(temps, steps, now))} r={4.5} fill={tempColor(now)} />
        </>
      )}
      {temps.map((t, i) => (
        <g key={t}>
          <text x={x(t)} y={H - 6} textAnchor="middle" fontSize={12} fill={i === selected ? "#fff" : TEXT_DIM}>{t}°C</text>
          <circle
            cx={x(t)}
            cy={y(steps[i])}
            r={i === selected ? 10 : 7}
            fill={i === last ? HOT : i === selected ? "#fff" : ACCENT}
            stroke="#0e141b"
            strokeWidth={2.5}
          />
        </g>
      ))}
    </svg>
  );
}

/** Steam hands `closeModal` to whatever is shown in a pop-up; `close` is ours, in case it does not. */
function CurveModal({ first, closeModal, close, done }: { first: State; closeModal?: () => void; close: () => void; done: () => void }) {
  const { source } = first;   // stays the same while this is open, also when the charger goes in
  const { step_temps: temps, presets, choice } = first.fan;
  const last = temps.length - 1;
  const names = fans(first);
  const hot = Math.ceil((first.fan.least_hot ?? 0) / STEP) * STEP;
  const least = temps.map((t, i) => Math.max(first.can.fan_slowest, first.fan.least?.[i] ?? 0, t >= 80 ? hot : 0));
  const [steps, setSteps] = useState(() => startCurve(first).map((v, i) => Math.max(least[i], v)));
  const [selected, setSelected] = useState(2);
  const [now, setNow] = useState<number | null>(first.sensors.control_temp ?? null);
  const [failed, setFailed] = useState(false);
  const top = useRef<HTMLDivElement>(null);
  const [small, setSmall] = useState(false);
  // Our own code runs in another window than the one that shows this.
  useLayoutEffect(() => setSmall((top.current?.ownerDocument.defaultView?.innerHeight ?? FULL_WINDOW) < FULL_WINDOW), []);
  useEffect(() => {
    const timer = setInterval(() => {
      api.getState(null).then((s) => setNow(s.sensors.control_temp ?? null), () => undefined);
    }, 2000);
    return () => clearInterval(timer);
  }, []);
  const leave = () => {
    (closeModal ?? close)();
    done();
  };
  const move = (i: number, v: number) => setSteps((old) => moveStep(old, i, v, least));
  const save = async () => {
    try {
      const ok = (await api.setSteps(steps, source.shown)) && (choice === "custom" || (await api.setFanPreset("custom", source.shown)));
      if (!ok) return setFailed(true);
      leave();
    } catch (e) {
      console.error("Steamy Legion: the curve was not saved", e);
      setFailed(true);
    }
  };
  const slower = <Press onPress={() => move(selected, steps[selected] - STEP)}>− {C.slower}</Press>;
  const faster = <Press onPress={() => move(selected, steps[selected] + STEP)}>+ {C.faster}</Press>;
  const risky = temps.find((t, i) => (t >= 80 && steps[i] < 50) || (t >= 70 && steps[i] < 30));
  return (
    <ConfirmModal
      strTitle={source.split || !source.live ? C.titleFor(sourceName(first, source.shown)) : C.title}
      strOKButtonText={C.save}
      strCancelButtonText={C.cancel}
      onOK={() => void save()}
      onCancel={leave}
      closeModal={() => undefined}
    >
      <div className={`sl${small ? " sl-scroll" : ""}`} style={small ? { maxHeight: "calc(100vh - 222px)" } : undefined} ref={top}>
        <Styles />
        <div className="sl-note">{small ? C.howShort : C.how}</div>
        <Focusable className="sl-buttons" flow-children="row">
          <span className="sl-note" style={{ alignSelf: "center" }}>{C.startFrom}</span>
          {Object.keys(presets).filter((k) => k in names).map((k) => (
            <Press key={k} on={steps.join() === presets[k].join()} onPress={() => setSteps([...presets[k]])}>
              {names[k][0]}
            </Press>
          ))}
          {small && slower}
          {small && faster}
        </Focusable>
        <CurveEditor temps={temps} steps={steps} selected={selected} now={now} height={small ? LOW : HIGH} move={move} select={setSelected} />
        <Focusable className="sl-points" flow-children="row">
          {temps.slice(0, last).map((t, i) => (
            <Focusable
              key={t}
              className={`sl-point${i === selected ? " on" : ""}`}
              preferredFocus={i === selected}
              onGamepadFocus={() => setSelected(i)}
              onActivate={() => setSelected(i)}
              onClick={() => setSelected(i)}
              onSecondaryButton={() => move(i, steps[i] - STEP)}
              onSecondaryActionDescription={C.slower}
              onOptionsButton={() => move(i, steps[i] + STEP)}
              onOptionsActionDescription={C.faster}
            >
              <small>{t}°C</small>
              {steps[i]}%
            </Focusable>
          ))}
          <div className="sl-point locked">
            <small>{temps[last]}°C</small>
            100%
          </div>
        </Focusable>
        {!small && (
          <Focusable className="sl-buttons" flow-children="row">
            {slower}
            <div className="sl-reading">{(steps[selected] ? C.at : C.atOff)(temps[selected], steps[selected])}</div>
            {faster}
          </Focusable>
        )}
        <div className="sl-note" style={{ marginTop: 8, color: failed || risky ? "#ffa64d" : undefined }}>
          {failed ? C.failed : risky ? C.risky(risky, me(first)) : curveGuard(temps[last], first)}
        </div>
      </div>
    </ConfirmModal>
  );
}

/** Your own speeds if you drew one before, otherwise the speed you use now. */
function startCurve({ settings, fan }: State): number[] {
  const drawn = !Object.values(fan.presets).some((p) => p.join() === settings.steps.join());
  return [...(fan.choice === "custom" || drawn ? settings.steps : (fan.presets[fan.choice] ?? settings.steps))];
}

/** `done` runs after saving and after cancelling. */
export function openCurve(state: State, done: () => void) {
  const modal: { Close: () => void } = showModal(
    <CurveModal first={state} close={() => modal.Close()} done={done} />,
    window,
    { strTitle: C.title },
  );
}
