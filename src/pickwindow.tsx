// The window in which somebody says which handheld this is, for a device that hides its name
// or says a wrong one. This file is the same in Steamy Legion and Glowy Legion: whatever
// differs between the two comes in as `PickApp`, and the words come from strings.
import { ConfirmModal, Focusable, showModal } from "@decky/ui";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { T } from "./strings";

export type Maker = { maker: string; models: { id: string; name: string }[] };
export type PickApp = {
  accent: string;
  accentSoft: string;
  /** What is in use now. `found` is the name the app recognized by itself, or null. */
  now: { id: string | null; by_hand: boolean; found: string | null };
  makers: () => Promise<Maker[]>;
  /** An id from there, or null for "by itself". False when it was not taken. */
  pick: (id: string | null) => Promise<boolean>;
  /** After it was taken. */
  done: () => void;
  /** After the window was closed without picking anything. */
  closed?: () => void;
};

const W = T.pickWindow;

const CSS = `
.pw { color: #fff; }
.pw-label { font-size: 11px; letter-spacing: .06em; text-transform: uppercase; color: rgba(255,255,255,.62); margin: 14px 0 6px; }
.pw-grid { display: grid; gap: 8px; }
.pw-tile { display: flex; flex-direction: column; justify-content: center; min-height: 26px; padding: 9px 12px; border-radius: 10px; background: rgba(255,255,255,.045); border: 1px solid rgba(255,255,255,.08); font-size: 14px; font-weight: 600; line-height: 1.25; }
.pw-tile small { font-size: 12px; font-weight: 400; margin-top: 2px; color: rgba(255,255,255,.62); }
.pw-tile.on { background: var(--pw-soft); border-color: var(--pw); }
.pw-tile.gpfocus, .pw-tile:hover { outline: 2px solid #fff; }
.pw-busy { opacity: .5; }
.pw-note { font-size: 13px; line-height: 1.4; margin-top: 12px; color: rgba(255,255,255,.62); }
`;

const Tile = ({ on, first, press, children }: { on: boolean; first?: boolean; press: () => void; children: ReactNode }) => (
  <Focusable className={`pw-tile${on ? " on" : ""}`} onActivate={press} onClick={press} preferredFocus={first}>
    {children}
  </Focusable>
);

/** Steam hands `closeModal` to whatever is shown in a pop-up; `close` is ours, in case it does not. */
function PickWindow({ app, closeModal, close }: { app: PickApp; closeModal?: () => void; close: () => void }) {
  const [makers, setMakers] = useState<Maker[]>([]);
  const [maker, setMaker] = useState<Maker | null>(null);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const open = useRef(true);
  const leave = closeModal ?? close;
  useEffect(() => {
    app.makers().then(
      (list) => open.current && setMakers(list),
      () => open.current && setFailed(true),
    );
    return () => {
      open.current = false;
    };
  }, []);
  const { now } = app;
  const pick = async (id: string | null) => {
    if (busy) return;
    setBusy(true);
    setFailed(false);
    const taken = await app.pick(id).catch(() => false);
    if (taken) app.done();
    if (!open.current) return;
    if (taken) return leave();
    setBusy(false);
    setFailed(true);
  };
  const back = () => {
    if (maker) return setMaker(null);
    leave();
    app.closed?.();
  };
  const has = (m: Maker) => now.by_hand && m.models.some((model) => model.id === now.id);
  const columns = (n: number) => ({ gridTemplateColumns: `repeat(${n}, 1fr)` });
  return (
    <ConfirmModal bAlertDialog strTitle={W.title} strOKButtonText={maker ? W.back : W.close} onOK={back} onCancel={back} closeModal={() => undefined}>
      <Focusable className={`pw${busy ? " pw-busy" : ""}`} flow-children="column" style={{ "--pw": app.accent, "--pw-soft": app.accentSoft } as CSSProperties}>
        <style>{CSS}</style>
        {!maker && (
          <Tile on={!now.by_hand} press={() => void pick(null)}>
            {W.auto}
            <small>{now.found ? W.found(now.found) : W.notFound}</small>
          </Tile>
        )}
        <div className="pw-label">{maker ? W.model(maker.maker) : W.maker}</div>
        {/* The tiles keep their places in both lists, so the controller does not lose its place either. */}
        <Focusable className="pw-grid" flow-children="grid" style={columns(maker ? 3 : 5)}>
          {maker
            ? maker.models.map((m, i) => (
                <Tile key={i} first={i === 0} on={now.by_hand && m.id === now.id} press={() => void pick(m.id)}>
                  {m.name}
                </Tile>
              ))
            : makers.map((m, i) => (
                <Tile key={i} on={has(m)} press={() => setMaker(m)}>
                  {m.maker}
                </Tile>
              ))}
        </Focusable>
        <div className="pw-note" style={failed ? { color: "#ffa64d" } : undefined}>
          {failed ? W.failed : W.safe}
        </div>
      </Focusable>
    </ConfirmModal>
  );
}

export function openPickWindow(app: PickApp) {
  const modal: { Close: () => void } = showModal(<PickWindow app={app} close={() => modal.Close()} />, window, { strTitle: W.title });
}
