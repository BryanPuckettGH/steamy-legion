// The card at the top: what the fan really does, and the numbers.
import { ButtonItem } from "@decky/ui";
import { useRef, useState } from "react";
import { api, type State } from "./api";
import { tempColor } from "./charts";
import { batteryFlow, fanMissing, headline, me, num, slowVerdict, stoppedVerdict } from "./say";
import { T } from "./strings";
import { deg, FanIcon, Mini, Note, Row, VerdictBox, watts, type Act } from "./ui";

const M = T.metrics;

export function Hero({ state, act }: { state: State; act: Act }) {
  const { sensors: x, can, fan, rpm, limit } = state;
  const chipMissing = can.fan_missing && state.handheld.family === "legion";      // elsewhere the maker's fan is fine
  const showsFan = rpm != null || can.fan != null;
  // Some handhelds have no sensor for some of these. A tile that never shows anything only takes room.
  const seen = useRef({ gpu: false, drive: false, watts: false }).current;
  seen.gpu ||= x.gpu_c != null;
  seen.drive ||= x.board_c != null || x.nvme_c != null;
  seen.watts ||= x.apu_w != null || limit != null;
  const percent = `${x.battery_pct ?? "–"}%`;
  const limited = limit != null ? `${M.limit} ${limit} W` : undefined;
  const speed = (
    <>
      <FanIcon rpm={rpm} size={12} /> {rpm == null ? "–" : `${num(rpm)} RPM`}
    </>
  );
  const tiles = [
    <Mini key={M.cpu} label={M.cpu} value={deg(x.cpu_c)} color={tempColor(x.cpu_c)} sub={x.cpu_mhz ? `${(x.cpu_mhz / 1000).toFixed(1)} GHz` : undefined} />,
    seen.gpu && <Mini key={M.gpu} label={M.gpu} value={deg(x.gpu_c)} color={tempColor(x.gpu_c)} />,
    seen.drive &&
      (x.board_c != null ? (
        <Mini key={M.board} label={M.board} value={deg(x.board_c)} color={tempColor(x.board_c)} sub={`${M.ssd} ${deg(x.nvme_c)}`} />
      ) : (
        <Mini key={M.ssd} label={M.ssd} value={deg(x.nvme_c)} color={tempColor(x.nvme_c)} />
      )),
    showsFan && seen.watts && !seen.drive && <Mini key={M.battery} label={M.battery} value={percent} />,      // the smallest Steam Deck has no SSD
    showsFan && <Mini key={M.fan} label={M.fan} value={speed} sub={fan.requested != null ? `${M.asked} ${fan.requested}%` : undefined} />,
    !(showsFan && seen.watts) && <Mini key={M.battery} label={M.battery} value={percent} sub={batteryFlow(x)} />,
    seen.watts && <Mini key={M.power} label={M.power} value={watts(x.apu_w)} sub={limited} />,
  ].filter(Boolean);
  const first = tiles.length === 4 ? 2 : tiles.length === 3 && showsFan ? 1 : 3;      // the fan needs half a row
  const rows = [tiles.slice(0, first), tiles.slice(first)].filter((r) => r.length > 0);
  const [asked, setAsked] = useState(false);   // the fan program was started again just now
  const restart = () => {
    setAsked(true);
    setTimeout(() => setAsked(false), 20000);
    void act(api.restartFanProgram());
  };
  return (
    <>
      {chipMissing && <Note warn>{fanMissing(state)}</Note>}
      <Row>
        <div className="sl-card sl-hero">
          {state.fan_stopped ? <VerdictBox v={stoppedVerdict(state)} /> : state.supported && !state.handheld.unfit && !chipMissing && <VerdictBox v={headline(state)} />}
          {state.stays_slow && !state.fan_stopped && <VerdictBox v={slowVerdict(state.stays_slow, me(state))} />}
          {state.full_speed && <VerdictBox v={{ tone: "bad", text: T.help.overrideOn }} />}
          {rows.map((row, i) => (
            <div key={i} className="sl-tiles" style={{ gridTemplateColumns: `repeat(${row.length}, 1fr)` }}>
              {row}
            </div>
          ))}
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
