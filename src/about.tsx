import { ConfirmModal, Focusable, Navigation, showModal } from "@decky/ui";
import type { ReactNode } from "react";
import { FaBolt, FaFan, FaGithub, FaLifeRing } from "react-icons/fa";
import { SteamyLogo } from "./logo";
import { T } from "./strings";
import { Styles } from "./styles";

const A = T.about;
const ICONS: ReactNode[] = [<FaFan />, <FaBolt />, <FaLifeRing />];

/** Closes whatever is open and shows the page in Steam's browser. */
export function openWeb(address: string) {
  Navigation.CloseSideMenus?.();
  Navigation.NavigateToExternalWeb(`https://${address}`);
}

/** Steam hands `closeModal` to whatever is shown in a pop-up; `close` is ours, in case it does not. */
function AboutModal({ version, closeModal, close }: { version: string; closeModal?: () => void; close: () => void }) {
  const leave = closeModal ?? close;
  const visit = () => {
    leave();
    openWeb(T.credit.link);
  };
  return (
    <ConfirmModal bAlertDialog strTitle="" strOKButtonText={T.close} onOK={leave} onCancel={leave} closeModal={() => undefined}>
      <div className="sl sl-scroll">
        <Styles />
        <div className="sl-about-top">
          <SteamyLogo size={84} />
          <div>
            <div className="sl-about-name">{T.name}</div>
            <span className="sl-chip">{A.version(version)}</span>
            <div className="sl-note" style={{ marginTop: 6 }}>{A.what}</div>
          </div>
        </div>
        <div className="sl-about-list">
          {A.points.map(([title, text], i) => (
            <div key={title} className="sl-about-point">
              <span>{ICONS[i]}</span>
              <div>
                {title}
                <small>{text}</small>
              </div>
            </div>
          ))}
        </div>
        <Focusable className="sl-credit sl-credit-card" onActivate={visit} onClick={visit}>
          <FaGithub size={22} />
          <div>
            {T.credit.by}
            <small>{T.credit.link}</small>
          </div>
        </Focusable>
        <div className="sl-note" style={{ textAlign: "center", marginTop: 10 }}>{A.thanks}</div>
      </div>
    </ConfirmModal>
  );
}

export function openAbout(version: string) {
  const modal: { Close: () => void } = showModal(<AboutModal version={version} close={() => modal.Close()} />, window, {
    strTitle: A.title,
  });
}
