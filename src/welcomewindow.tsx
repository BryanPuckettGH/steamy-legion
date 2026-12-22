// The window that greets somebody the first time an app is opened: which handheld it found, and
// where things are. The same file in Steamy Legion and Glowy Legion: whatever differs between
// the two comes in as `WelcomeApp`, and the words come from strings.
import { ConfirmModal, Focusable, showModal } from "@decky/ui";
import { useState, type CSSProperties, type ReactNode } from "react";
import { T } from "./strings";

export type WelcomeApp = {
  title: string;
  logo: ReactNode;
  accent: string;
  accentSoft: string;
  /** Its name, or null when the app does not know it. `calls` is what it calls itself. */
  handheld: { name: string | null; calls: string | null; by_hand: boolean };
  /** The other app has asked already whether that is right, so this one does not ask again. */
  asked?: boolean;
  /** Opens the list of handhelds. */
  pick: () => void;
  parts: { icon: ReactNode; title: string; text: string }[];
  /** What the app can find out about this handheld, if anything. */
  test?: { title: string; text: string; start: string; later: string; go: () => void };
  /** After it was read, or closed. */
  done: () => void;
};
type Step = "handheld" | "parts" | "test";

const W = T.welcome;

const CSS = `
.wl { color: #fff; }
.wl-top { display: flex; align-items: center; gap: 18px; }
.wl-label { font-size: 13px; color: rgba(255,255,255,.62); }
.wl-name { font-size: 26px; font-weight: 700; line-height: 1.2; margin: 2px 0 4px; }
.wl-list { display: flex; flex-direction: column; gap: 11px; }
.wl-part { display: flex; align-items: flex-start; gap: 12px; font-size: 14px; font-weight: 600; }
.wl-part > span { display: inline-flex; padding: 8px; border-radius: 9px; background: var(--wl-soft); color: var(--wl); font-size: 15px; flex: none; }
.wl-part small { display: block; margin-top: 1px; font-size: 12.5px; font-weight: 400; line-height: 1.35; color: rgba(255,255,255,.7); }
.wl-text { font-size: 14px; line-height: 1.45; white-space: pre-line; }
.wl-calm { margin-top: 14px; padding: 9px 12px; border-radius: 8px; font-size: 13px; line-height: 1.4; background: var(--wl-soft); }
`;

/** Steam hands `closeModal` to whatever is shown in a pop-up; `close` is ours, in case it does not. */
function WelcomeWindow({ app, closeModal, close }: { app: WelcomeApp; closeModal?: () => void; close: () => void }) {
  const [step, setStep] = useState<Step>(app.asked ? "parts" : "handheld");
  const { handheld, test } = app;
  const leave = (then?: () => void) => {
    (closeModal ?? close)();
    then?.();
  };
  const end = () => leave(app.done);
  const pick = () => leave(app.pick);
  const known = handheld.name != null;
  const buttons = {
    handheld: known
      ? { title: app.title, ok: W.right, go: () => setStep("parts"), no: W.wrong, leave: pick }
      : { title: app.title, ok: W.pick, go: pick, no: W.missing, leave: () => setStep("parts") },
    parts: { title: app.asked ? app.title : W.parts, ok: test ? W.next : W.start, go: () => (test ? setStep("test") : end()), no: undefined, leave: end },
    test: { title: test?.title, ok: test?.start, go: () => leave(() => (app.done(), test?.go())), no: test?.later, leave: end },
  }[step];
  return (
    <ConfirmModal
      strTitle={buttons.title}
      bAlertDialog={!buttons.no}
      strOKButtonText={buttons.ok}
      strCancelButtonText={buttons.no}
      onOK={buttons.go}
      onCancel={buttons.leave}
      closeModal={() => undefined}
    >
      <Focusable className="wl" noFocusRing style={{ "--wl": app.accent, "--wl-soft": app.accentSoft } as CSSProperties}>
        <style>{CSS}</style>
        {step === "handheld" && (
          <div className="wl-top">
            {app.logo}
            <div>
              <div className="wl-label">{known ? W.this : W.unknown}</div>
              <div className="wl-name">{handheld.name ?? handheld.calls ?? "?"}</div>
              <div className="wl-label">{!known ? W.unknownHelp : handheld.by_hand ? W.byHand : W.byItself}</div>
            </div>
          </div>
        )}
        {step === "parts" && (
          <>
            <div className="wl-list">
              {app.parts.map((part) => (
                <div key={part.title} className="wl-part">
                  <span>{part.icon}</span>
                  <div>
                    {part.title}
                    <small>{part.text}</small>
                  </div>
                </div>
              ))}
            </div>
            <div className="wl-calm">{W.calm}</div>
          </>
        )}
        {step === "test" && <div className="wl-text">{test?.text}</div>}
      </Focusable>
    </ConfirmModal>
  );
}

export function openWelcomeWindow(app: WelcomeApp) {
  const modal: { Close: () => void } = showModal(<WelcomeWindow app={app} close={() => modal.Close()} />, window, { strTitle: app.title });
}
