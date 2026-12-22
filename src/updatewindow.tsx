// The window behind "Check for updates". This file is the same in Steamy Legion and
// Glowy Legion: whatever differs between the two comes in as `UpdateApp`.
import { ConfirmModal, Focusable, showModal } from "@decky/ui";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

export type Change = { version: string; date?: string; changes: string[] };
export type Found = { latest: string | null; available: boolean; error: string | null; changes?: Change[] };
export type UpdateApp = {
  name: string;
  /** The version these screens belong to. */
  version: string;
  logo: ReactNode;
  accent: string;
  accentSoft: string;
  /** Everything up to this version, newest first. Shown when there is nothing new. */
  history: Change[];
  /** Asks GitHub now. `changes` holds only the versions that are newer than this one. */
  check: () => Promise<Found>;
  /** Downloads the update and hands it to Decky. Returns what went wrong, or null. */
  install: () => Promise<string | null>;
  /** The sentence for an error of `check`. */
  explain: (error: string) => string;
};

const T = {
  title: "Updates",
  looking: "Looking for a new version…",
  newest: "You have the newest version",
  found: "A new version is ready",
  problem: "Could not check for updates",
  have: "You have",
  get: "You will get",
  changed: "What changed",
  before: "What changed so far",
  noList: "The list of changes could not be loaded. You can still update.",
  kept: "Your settings are kept. Decky asks you once more before it starts.",
  update: (v: string) => `Update to ${v}`,
  updateKey: "Update",
  busy: "Downloading…",
  later: "Later",
  again: "Try again",
  close: "Close",
};

const FIRST = 0; // Steam's number for "start at the top of the list"

const CSS = `
.lu { color: #fff; }
.lu-top { display: flex; align-items: center; gap: 14px; margin-bottom: 14px; }
.lu-head { font-size: 19px; font-weight: 700; line-height: 1.25; }
.lu-dim { font-size: 13px; line-height: 1.4; color: rgba(255,255,255,.62); }
.lu-versions { display: flex; align-items: center; gap: 10px; margin-bottom: 14px; }
.lu-versions > div { flex: 1; padding: 8px 14px; border-radius: 10px; background: rgba(255,255,255,.045); border: 1px solid rgba(255,255,255,.08); }
.lu-versions > div.new { background: var(--lu-soft); border-color: var(--lu); }
.lu-versions b { display: block; font-size: 20px; font-variant-numeric: tabular-nums; }
.lu-versions .new b { color: var(--lu); }
.lu-label { font-size: 11px; letter-spacing: .06em; text-transform: uppercase; color: rgba(255,255,255,.62); margin-bottom: 6px; }
.lu-list { max-height: 34vh; overflow-y: auto; padding: 4px 8px; border-radius: 10px; background: rgba(0,0,0,.22); }
.lu-version { display: inline-block; font-size: 13px; font-weight: 700; color: var(--lu); padding: 8px 8px 2px; }
.lu-line { display: flex; gap: 10px; font-size: 14px; line-height: 1.4; padding: 5px 8px; border-radius: 6px; }
.lu-line::before { content: "•"; color: var(--lu); }
.lu-line.gpfocus { background: rgba(255,255,255,.12); outline: 2px solid #fff; outline-offset: -2px; }
`;

/** Every line can be selected, so the list scrolls with the controller as well as by touch. */
const Changes = ({ list }: { list: Change[] }) => (
  <Focusable className="lu-list" flow-children="column" navEntryPreferPosition={FIRST}>
    {list.map((v) => (
      <div key={v.version}>
        <div className="lu-version">{v.version}</div>
        {v.changes.map((text) => (
          <Focusable
            key={text}
            className="lu-line"
            noFocusRing
            onActivate={() => undefined}
            onGamepadFocus={(e) => (e.currentTarget as HTMLElement | null)?.scrollIntoView?.({ block: "center" })}
          >
            {text}
          </Focusable>
        ))}
      </div>
    ))}
  </Focusable>
);

/** Steam hands `closeModal` to whatever is shown in a pop-up; `close` is ours, in case it does not. */
function UpdateWindow({ app, closeModal, close }: { app: UpdateApp; closeModal?: () => void; close: () => void }) {
  const [found, setFound] = useState<Found | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const open = useRef(true);
  const leave = closeModal ?? close;
  const look = async () => {
    setFound(null);
    let result: Found;
    try {
      result = await app.check();
    } catch (e) {
      console.error(`${app.name}: checking for updates failed`, e);
      result = { latest: null, available: false, error: "offline" };
    }
    if (open.current) setFound(result);
  };
  useEffect(() => {
    void look();
    return () => {
      open.current = false;
    };
  }, []);
  const update = async () => {
    if (busy) return;
    setBusy(true);
    setNote(null);
    let problem: string | null;
    try {
      problem = await app.install();
    } catch (e) {
      console.error(`${app.name}: update failed`, e);
      problem = app.explain("failed");
    }
    if (!open.current) return;
    setBusy(false);
    if (problem) setNote(problem);
    else leave(); // Decky's own window takes over
  };

  const ready = !!found?.available && !!found.latest;
  const failed = !!found && !ready && !!found.error;
  const list = ready ? (found.changes ?? []) : app.history;
  const head = !found ? T.looking : ready ? T.found : failed ? T.problem : T.newest;
  return (
    <ConfirmModal
      strTitle={T.title}
      bAlertDialog={!ready && !failed}
      bOKDisabled={busy}
      strOKButtonText={ready ? (busy ? T.busy : T.update(found.latest ?? "")) : failed ? T.again : T.close}
      strCancelButtonText={ready ? T.later : T.close}
      onOK={() => (ready ? void update() : failed ? void look() : leave())}
      onCancel={leave}
      closeModal={() => undefined}
    >
      <Focusable
        className="lu"
        style={{ "--lu": app.accent, "--lu-soft": app.accentSoft } as CSSProperties}
        {...(ready && { onSecondaryButton: () => void update(), onSecondaryActionDescription: T.updateKey })}
      >
        <style>{CSS}</style>
        <div className="lu-top">
          {app.logo}
          <div>
            <div className="lu-head">{head}</div>
            <div className="lu-dim">{failed ? app.explain(found.error ?? "") : ready ? T.kept : `${app.name} ${app.version}`}</div>
          </div>
        </div>
        {ready && (
          <div className="lu-versions">
            <div>
              <span className="lu-dim">{T.have}</span>
              <b>{app.version}</b>
            </div>
            <div className="new">
              <span className="lu-dim">{T.get}</span>
              <b>{found.latest}</b>
            </div>
          </div>
        )}
        {found && !failed && (
          <>
            <div className="lu-label">{ready ? T.changed : T.before}</div>
            {list.length ? <Changes list={list} /> : <div className="lu-dim">{T.noList}</div>}
          </>
        )}
        {note && <div className="lu-dim" style={{ color: "#ffa64d", marginTop: 10 }}>{note}</div>}
      </Focusable>
    </ConfirmModal>
  );
}

export function openUpdateWindow(app: UpdateApp) {
  const modal: { Close: () => void } = showModal(<UpdateWindow app={app} close={() => modal.Close()} />, window, { strTitle: T.title });
}
