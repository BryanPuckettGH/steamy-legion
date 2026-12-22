// What owners of a handheld see that nobody tried on a real one yet, or that this app
// does not know. For the original Legion Go nothing in this file is ever shown.
import { ButtonItem, ConfirmModal, Focusable, showModal } from "@decky/ui";
import { useState } from "react";
import { openWeb } from "./about";
import { api, type State } from "./api";
import { PickButton } from "./pick";
import { me, newHere } from "./say";
import { T } from "./strings";
import { Styles } from "./styles";
import { TELL_PATH, TELL_SIZE } from "./tell-qr";
import { Note, Press, Row, VerdictBox, type Act } from "./ui";

const N = T.newcomer;
const PLAYED_S = 300;   // before that nobody can say whether it works

const Code = () => (
  <svg className="sl-qr" viewBox={`-3 -3 ${TELL_SIZE + 6} ${TELL_SIZE + 6}`} shapeRendering="crispEdges" role="img" aria-label={N.link}>
    <path d={TELL_PATH} fill="#000" />
  </svg>
);

/** Steam hands `closeModal` to whatever is shown in a pop-up; `close` is ours, in case it does not. */
function TellModal({ closeModal, close }: { closeModal?: () => void; close: () => void }) {
  const leave = closeModal ?? close;
  const [note, setNote] = useState<string>(N.report);
  const save = () => void api.saveReport().then((path) => setNote(T.help.reportSaved(path)), () => setNote(T.help.reportFailed));
  const here = () => {
    leave();
    openWeb(N.link);
  };
  return (
    <ConfirmModal bAlertDialog strTitle={N.tell} strOKButtonText={T.close} onOK={leave} onCancel={leave} closeModal={() => undefined}>
      <div className="sl sl-scroll">
        <Styles />
        <div className="sl-tell">
          <Code />
          <div>
            {N.how}
            <small>{note}</small>
            <Focusable className="sl-buttons" flow-children="row">
              <Press onPress={save}>{T.help.report}</Press>
              <Press onPress={here}>{N.here}</Press>
            </Focusable>
          </div>
        </div>
      </div>
    </ConfirmModal>
  );
}

export function openTell() {
  const modal: { Close: () => void } = showModal(<TellModal close={() => modal.Close()} />, window, { strTitle: N.tell });
}

/** Under the numbers at the top. */
export function Newcomer({ state, act }: { state: State; act: Act }) {
  const [thanks, setThanks] = useState<boolean | null>(null);   // the answer given just now
  const { handheld, supported, can, control, stats } = state;
  if (handheld.tested) return null;
  const tell = (
    <Row>
      <ButtonItem layout="below" onClick={openTell}>
        {N.tell}
      </ButtonItem>
    </Row>
  );
  if (!supported)
    return (
      <>
        <Row>
          <div style={{ marginTop: 10 }}>
            <VerdictBox v={{ tone: "wait", text: N.unknown, detail: N.unknownHelp(me(state)) }} />
          </div>
        </Row>
        <PickButton state={state} act={act}>
          {N.pick}
        </PickButton>
        {tell}
      </>
    );
  if (handheld.unfit)
    return (
      <>
        <Row>
          <div style={{ marginTop: 10 }}>
            <VerdictBox v={{ tone: "wait", text: N.unfit(me(state)), detail: N.unfitWhy }} />
          </div>
        </Row>
        <PickButton state={state} act={act}>
          {N.pick}
        </PickButton>
      </>
    );
  if (thanks !== null)
    return (
      <Row>
        <div style={{ marginTop: 10 }}>
          <VerdictBox v={{ tone: "good", text: N.thanks, detail: thanks ? N.thanksYes : N.thanksNo }} />
          <Focusable className="sl-buttons" flow-children="row">
            <Press on onPress={openTell}>{N.tell}</Press>
            <Press onPress={() => setThanks(null)}>{N.later}</Press>
          </Focusable>
        </div>
      </Row>
    );
  if (!can.power) return null;
  if (handheld.works !== null) return null;
  if (control === "off" || stats.seconds < PLAYED_S) return <Note>{newHere(state)}</Note>;
  const answer = (works: boolean) => {
    setThanks(works);
    void act(api.tellWorks(works));
  };
  return (
    <Row>
      <div style={{ marginTop: 10 }}>
        <VerdictBox v={{ tone: "idle", text: N.ask(me(state)), detail: N.askHelp }} />
        <Focusable className="sl-buttons" flow-children="row">
          <Press onPress={() => answer(true)}>{N.yes}</Press>
          <Press onPress={() => answer(false)}>{N.no}</Press>
        </Focusable>
      </div>
    </Row>
  );
}
