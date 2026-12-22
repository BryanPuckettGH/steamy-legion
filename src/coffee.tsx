// The same file in Steamy Power, Glowy Lights and Remappy Buttons: change all together.
import { ConfirmModal, Focusable, showModal } from "@decky/ui";
import { COFFEE_QR } from "./coffee-qr";
import { T } from "./strings";

const C = T.coffee;

const CSS = `
.bmc { display: flex; flex-direction: column; align-items: center; gap: 10px; margin: 10px 0 4px; padding: 14px 12px; border-radius: 12px; text-align: center; color: #fff; background: rgba(255,221,0,.1); border: 1px solid rgba(255,221,0,.55); }
.bmc.wide { flex-direction: row; gap: 16px; text-align: left; padding: 12px; }
.bmc.gpfocus, .bmc:hover { outline: 2px solid #fff; }
.bmc b { display: block; font-size: 16px; color: #ffdd00; }
.bmc small { display: block; margin-top: 3px; font-size: 12px; line-height: 1.4; color: rgba(255,255,255,.78); }
.bmc-qr { display: block; flex: none; box-sizing: border-box; padding: 10px; border-radius: 10px; background: #fff; }
.bmc-big { display: flex; flex-direction: column; align-items: center; gap: 12px; color: #fff; font-size: 14px; text-align: center; }
`;

function Code({ size }: { size: number | string }) {
  return <img className="bmc-qr" src={COFFEE_QR} alt={C.link} style={{ width: size, height: size }} />;
}

function BigCode({ closeModal, close }: { closeModal?: () => void; close: () => void }) {
  const leave = closeModal ?? close;
  return (
    <ConfirmModal bAlertDialog strTitle={C.title} strOKButtonText={T.close} onOK={leave} onCancel={leave} closeModal={() => undefined}>
      <div className="bmc-big">
        <style>{CSS}</style>
        <Code size="min(280px, 48vh)" />
        {C.link}
      </div>
    </ConfirmModal>
  );
}

/**
 * The code, ready to scan without pressing anything. It can be focused, because Steam only
 * scrolls to what the controller can reach. Pressing it shows the code larger.
 */
export function CoffeeCard({ wide, before }: { wide?: boolean; before?: () => void }) {
  const open = () => {
    before?.();
    const modal: { Close: () => void } = showModal(<BigCode close={() => modal.Close()} />, window, { strTitle: C.title });
  };
  return (
    <Focusable className={wide ? "bmc wide" : "bmc"} onActivate={open} onClick={open}>
      <style>{CSS}</style>
      <Code size={wide ? 150 : 200} />
      <div>
        <b>{C.title}</b>
        <small>{C.text}</small>
      </div>
    </Focusable>
  );
}
