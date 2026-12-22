// The card at the top: what the fan really does, and the numbers.
import { ButtonItem } from "@decky/ui";
import { useState } from "react";
import { api, type State } from "./api";
import { tempColor } from "./charts";
import { headline, stoppedVerdict, T } from "./strings";
import { batteryFlow, deg, FanIcon, Mini, Note, Row, VerdictBox, watts, type Act } from "./ui";

const M = T.metrics;

export function Hero({ state, act }: { state: State; act: Act }) {
  const { sensors: x, can, fan, rpm, limit } = state;
  const chipMissing = can.fan_missing && state.handheld.family === "legion";      // elsewhere the maker's fan is fine
  const showsFan = rpm != null || can.fan != null;
  const battery = (sub?: string) => <Mini label={M.battery} value={`${x.battery_pct ?? "–"}%`} sub={sub} />;
  const [asked, setAsked] = useState(false);   // the fan program was started again just now
  const restart = () => {
    setAsked(true);
    setTimeout(() => setAsked(false), 20000);
    void act(api.restartFanProgram());
  };
  return (
    <>
      {chipMissing && <Note warn>{T.fanMissing(state)}</Note>}
      <Row>
        <div className="sl-card sl-hero">
          {state.fan_stopped ? <VerdictBox v={stoppedVerdict(state)} /> : state.supported && !chipMissing && <VerdictBox v={headline(state)} />}
          {state.full_speed && <VerdictBox v={{ tone: "bad", text: T.help.overrideOn }} />}
          <div className="sl-row3">
            <Mini label={M.cpu} value={deg(x.cpu_c)} color={tempColor(x.cpu_c)} sub={x.cpu_mhz ? `${(x.cpu_mhz / 1000).toFixed(1)} GHz` : undefined} />
            <Mini label={M.gpu} value={deg(x.gpu_c)} color={tempColor(x.gpu_c)} />
            {x.board_c != null ? (
              <Mini label={M.board} value={deg(x.board_c)} color={tempColor(x.board_c)} sub={`${M.ssd} ${deg(x.nvme_c)}`} />
            ) : x.nvme_c != null || !showsFan ? (
              <Mini label={M.ssd} value={deg(x.nvme_c)} color={tempColor(x.nvme_c)} />
            ) : (
              battery()     // the smallest Steam Deck has no SSD
            )}
          </div>
          <div className="sl-row3" style={{ gridTemplateColumns: "1fr 1fr" }}>
            {showsFan ? (
              <Mini
                label={M.fan}
                value={
                  <>
                    <FanIcon rpm={rpm} size={12} /> {rpm == null ? "–" : `${rpm.toLocaleString("en-US")} RPM`}
                  </>
                }
                sub={fan.requested != null ? `${M.asked} ${fan.requested}%` : undefined}
              />
            ) : (
              battery(batteryFlow(x))
            )}
            <Mini label={M.power} value={watts(x.apu_w)} sub={limit != null ? `${M.limit} ${limit} W` : undefined} />
          </div>
        </div>
      </Row>
      {state.fan_stopped === "hot" && can.fan_program && (
        <Row>
          <ButtonItem layout="below" disabled={asked} description={T.fan.restartHelp} onClick={restart}>
            {T.fan.restart}
          </ButtonItem>
        </Row>
      )}
      {state.full_speed && !state.diag.running && (
        <Row>
          <ButtonItem layout="below" onClick={() => act(api.setFullSpeed(false))}>
            {T.help.turnOff}
          </ButtonItem>
        </Row>
      )}
    </>
  );
}
