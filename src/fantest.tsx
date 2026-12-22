// The fan test: the app finds out whether it can steer the fan of this handheld. For models
// nobody tried that on. The test itself runs in the backend (fantest.py) and goes on there
// when this window closes, until everything is put back.
import { ButtonItem, ConfirmModal, Focusable, showModal } from "@decky/ui";
import { useEffect, useRef, useState } from "react";
import { api, type State } from "./api";
import { openTell } from "./newcomer";
import { list, me, num, testProblem, testVerdict } from "./say";
import { T } from "./strings";
import { ACCENT, Styles } from "./styles";
import { Note, Press, Row, VerdictBox } from "./ui";

const F = T.fanTest;
type Refresh = () => Promise<State | null>;

/** Steam hands `closeModal` to whatever is shown in a pop-up; `close` is ours, in case it does not. */
function TestWindow(props: { first: State; refresh: Refresh; begin: boolean; closeModal?: () => void; close: () => void }) {
  const [state, setState] = useState(props.first);
  const [started, setStarted] = useState(false);      // from this window: the result of an older one is not news
  const [stopping, setStopping] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const alive = useRef(true);
  const look = async () => {
    const next = await api.getState(null).catch(() => null);
    if (next && alive.current) setState(next);
  };
  const start = async () => {
    setNote(null);
    const answer = await api.startFanTest().catch(() => "error");
    if (answer === "started") {
      setStopping(false);
      setStarted(true);
    } else if (answer === false) setNote(T.help.checkStart.locked);
    else setNote(F.blocked[answer as string] ?? F.notStarted);
    await look();
  };
  useEffect(() => {
    const timer = setInterval(() => void look(), 700);
    if (props.begin) void start();
    return () => {
      alive.current = false;
      clearInterval(timer);
    };
  }, []);
  const test = state.fan_test;
  const last = test?.last;
  const running = !!last?.running;
  const stop = () => {
    setStopping(true);
    void api.stopFanTest().then(look, () => undefined);
  };
  const leave = () => {
    if (running) void api.stopFanTest().catch(() => undefined);
    (props.closeModal ?? props.close)();
    void props.refresh();
  };
  const problem = note ?? (test?.blocked ? F.blocked[test.blocked] : null);
  const result = started && last && !running;
  const phase = running
    ? { ok: F.stop, go: stop, no: undefined }
    : result
      ? { ok: T.done, go: leave, no: undefined }
      : { ok: F.start, go: () => void start(), no: F.later };
  return (
    <ConfirmModal
      strTitle={F.title}
      bAlertDialog={!phase.no}
      bOKDisabled={running ? stopping : !result && !!test?.blocked}
      strOKButtonText={phase.ok}
      strCancelButtonText={phase.no}
      onOK={phase.go}
      onCancel={leave}
      closeModal={() => undefined}
    >
      <div className="sl sl-scroll">
        <Styles />
        {running && last && (
          <>
            <div style={{ fontSize: 15, fontWeight: 600 }}>{stopping ? F.stopping : F.steps[last.step ?? "undo"]}</div>
            <div className="sl-bar" style={{ height: 8, margin: "12px 0" }}>
              <div style={{ width: `${Math.round(((last.done + 0.5) / last.of) * 100)}%`, background: ACCENT }} />
            </div>
            <div className="sl-note" style={{ fontSize: 14 }}>
              {list(F.now(num(state.rpm)), last.asked != null ? F.asked(num(last.asked)) : "")}
            </div>
            <div className="sl-note" style={{ marginTop: 10 }}>{F.louder}</div>
          </>
        )}
        {result && (
          <>
            <VerdictBox v={testVerdict(state)} />
            {!last.passed && (
              <Focusable className="sl-buttons" flow-children="row">
                <Press on onPress={openTell}>{T.newcomer.tell}</Press>
                {!last.restart && <Press onPress={() => void start()}>{T.fan.retry}</Press>}
              </Focusable>
            )}
            {note && <div className="sl-note" style={{ color: "#ffa64d" }}>{note}</div>}
          </>
        )}
        {!running && !result && (
          <>
            <div style={{ fontSize: 14, lineHeight: 1.45 }}>{F.how}</div>
            <div className="sl-note" style={{ marginTop: 10 }}>{(test?.seen ? F.seen : F.first)(me(state))}</div>
            <div className="sl-note" style={{ marginTop: 10, color: problem ? "#ffa64d" : undefined }}>{problem ?? F.ready}</div>
          </>
        )}
      </div>
    </ConfirmModal>
  );
}

/** `begin`: somebody said yes already. */
export function openFanTest(state: State, refresh: Refresh, begin = false) {
  const modal: { Close: () => void } = showModal(
    <TestWindow first={state} refresh={refresh} begin={begin} close={() => modal.Close()} />,
    window,
    { strTitle: F.title },
  );
}

/** Where the fan speed would be, and under Help. */
export function FanTestButton({ state, refresh }: { state: State; refresh: Refresh }) {
  const test = state.fan_test;
  if (!test || state.kid.locked) return null;
  const why = testProblem(state);
  return (
    <>
      {why && <Note warn>{why}</Note>}
      <Row>
        <ButtonItem layout="below" description={F.openHelp} onClick={() => openFanTest(state, refresh)}>
          {test.locked ? F.open : F.again}
        </ButtonItem>
      </Row>
    </>
  );
}
