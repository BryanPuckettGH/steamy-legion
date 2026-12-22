import { ButtonItem, ConfirmModal, Focusable, showModal } from "@decky/ui";
import { useEffect, useState } from "react";
import { FaBackspace, FaLock, FaLockOpen } from "react-icons/fa";
import { api, type State } from "./api";
import { T } from "./strings";
import { Styles } from "./styles";
import { Group, Note, Press, Row, type Act } from "./ui";

const K = T.kid;
const PIN = 4;
const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9"];
const minutes = (s: number) => (s < 90 ? K.seconds(s) : K.minutes(Math.ceil(s / 60)));

/** Digits only, for a finger or the controller. */
function Pad({ enter, hidden }: { enter: (digits: string) => void; hidden?: boolean }) {
  const [typed, setTyped] = useState("");
  const press = (d: string) => {
    const next = typed + d;
    if (next.length < PIN) return setTyped(next);
    setTyped("");
    enter(next);
  };
  return (
    <>
      <div className="sl-dots">
        {Array.from({ length: PIN }, (_, i) => (
          <span key={i} className={i < typed.length ? "on" : ""}>
            {i < typed.length && !hidden ? typed[i] : ""}
          </span>
        ))}
      </div>
      <Focusable className="sl-pad" flow-children="grid">
        {KEYS.map((d) => (
          <Press key={d} onPress={() => press(d)}>
            {d}
          </Press>
        ))}
        <span />
        <Press onPress={() => press("0")}>0</Press>
        <Press onPress={() => setTyped(typed.slice(0, -1))}>
          <FaBackspace />
        </Press>
      </Focusable>
    </>
  );
}

type Step = "unlock" | "new" | "again" | "done";

/** Steam hands `closeModal` to whatever is shown in a pop-up; `close` is ours, in case it does not. */
function KidModal({ start, kid, closeModal, close, done }: { start: "unlock" | "new"; kid: State["kid"]; closeModal?: () => void; close: () => void; done: () => void }) {
  const [step, setStep] = useState<Step>(start);
  const [first, setFirst] = useState("");
  const [note, setNote] = useState<string | null>(null);
  const [left, setLeft] = useState(kid.wait_s);
  const [forgot, setForgot] = useState(kid.forgot);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (left <= 0) return;
    const timer = setTimeout(() => setLeft(left - 1), 1000);
    return () => clearTimeout(timer);
  }, [left]);
  const leave = () => {
    (closeModal ?? close)();
    if (step === "done") void api.kidLock().then(done, done);
    else done();
  };
  const go = (next: Step, text: string | null = null) => {
    setStep(next);
    setNote(text);
  };
  const unlock = async (digits: string) => {
    const r = await api.kidUnlock(digits);
    setLeft(r.wait_s);
    setForgot(r.forgot);
    if (r.how === "open") leave();
    else setNote(r.how === "wrong" && !r.wait_s ? K.wrong : null);
  };
  const choose = async (digits: string) => {
    if (step === "new") {
      setFirst(digits);
      return go("again");
    }
    if (digits !== first) return go("new", K.different);
    if (await api.kidSetup(digits)) go("done");
    else go("new", K.failed);
  };
  const enter = (digits: string) => {
    if (busy) return;
    setBusy(true);
    (step === "unlock" ? unlock(digits) : choose(digits))
      .catch((e) => {
        console.error("Steamy Legion: Kid Mode failed", e);
        setNote(K.failed);
      })
      .finally(() => setBusy(false));
  };
  return (
    <ConfirmModal
      bAlertDialog
      strTitle={K.titles[step]}
      strOKButtonText={step === "done" ? K.lockIt : T.cancel}
      onOK={leave}
      onCancel={leave}
      closeModal={() => undefined}
    >
      <div className="sl sl-scroll">
        <Styles />
        <div className="sl-note">{K.texts[step]}</div>
        {step === "unlock" && left > 0 ? (
          <div className="sl-code">{K.wait(minutes(left))}</div>
        ) : (
          step !== "done" && <Pad key={step} hidden={step === "unlock"} enter={enter} />
        )}
        {note && <div className="sl-note" style={{ color: "#ffa64d", textAlign: "center" }}>{note}</div>}
        {step === "unlock" && forgot && <div className="sl-note" style={{ textAlign: "center", marginTop: 8 }}>{K.forgot}</div>}
      </div>
    </ConfirmModal>
  );
}

/** "unlock" asks for the PIN, "new" sets one. `done` runs when the window closes. */
export function openKid(start: "unlock" | "new", state: State, done: () => void) {
  const modal: { Close: () => void } = showModal(
    <KidModal start={start} kid={state.kid} close={() => modal.Close()} done={done} />,
    window,
    { strTitle: K.titles[start] },
  );
}

/** At the very top while Kid Mode is on. */
export function KidBanner({ state, act }: { state: State; act: Act }) {
  const { kid } = state;
  if (!kid.on) return null;
  const press = () => (kid.locked ? openKid("unlock", state, () => void act(Promise.resolve())) : void act(api.kidLock()));
  return (
    <Row>
      <Focusable className={`sl-kid${kid.locked ? "" : " open"}`} onActivate={press} onClick={press}>
        {kid.locked ? <FaLock /> : <FaLockOpen />}
        <span style={{ flex: 1 }}>
          {kid.locked ? K.on : K.open(minutes(kid.open_s))}
          <small>{kid.locked ? K.onHelp : K.lockNow}</small>
        </span>
      </Focusable>
    </Row>
  );
}

/** Under Advanced: turn it on, and everything that belongs to it. */
export function KidGroup({ state, act }: { state: State; act: Act }) {
  const { kid } = state;
  const again = () => void act(Promise.resolve());
  return (
    <Group title={K.title}>
      <Note>{K.about}</Note>
      {!kid.on && (
        <Row>
          <ButtonItem layout="below" description={K.cannot} onClick={() => openKid("new", state, again)}>
            {K.turnOn}
          </ButtonItem>
        </Row>
      )}
      {kid.on && (
        <>
          <Row>
            <ButtonItem layout="below" disabled={kid.locked} onClick={() => openKid("new", state, again)}>
              {K.newPin}
            </ButtonItem>
          </Row>
          <Row>
            <ButtonItem layout="below" disabled={kid.locked} description={K.cannot} onClick={() => act(api.kidOff())}>
              {K.turnOff}
            </ButtonItem>
          </Row>
        </>
      )}
    </Group>
  );
}
