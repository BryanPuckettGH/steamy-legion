import { ConfirmModal, Focusable, showModal, TextField } from "@decky/ui";
import { useCallback, useEffect, useState } from "react";
import { FaDesktop, FaSave, FaSdCard } from "react-icons/fa";
import { api, type Backup, type Place, type State } from "./api";
import { me } from "./say";
import { T } from "./strings";
import { Styles } from "./styles";
import { Card, Press } from "./ui";

const B = T.backup;
const same = (a: Backup | null, b: Backup) => a?.place === b.place && a.name === b.name;

/** Steam hands `closeModal` to whatever is shown in a pop-up; `close` is ours, in case it does not. */
function BackupModal({ state, closeModal, close, done }: { state: State; closeModal?: () => void; close: () => void; done: () => void }) {
  const { locked } = state.kid;
  const [places, setPlaces] = useState<Place[]>([]);
  const [backups, setBackups] = useState<Backup[] | null>(null);
  const [place, setPlace] = useState("device");
  const [name, setName] = useState(B.defaultName);
  const [picked, setPicked] = useState<Backup | null>(null);
  const [sure, setSure] = useState(false);     // a second press deletes
  const [note, setNote] = useState<string | null>(null);
  const refresh = useCallback(async () => {
    const r = await api.getBackups();
    setPlaces(r.places);
    setBackups(r.backups);
    // The card that was picked may have been pulled out.
    setPlace((old) => (r.places.some((p) => p.id === old) ? old : "device"));
    setPicked((old) => r.backups.find((b) => same(old, b)) ?? null);
  }, []);
  useEffect(() => {
    const look = () => void refresh().catch((e) => console.error("Steamy Legion: no backups", e));
    look();
    const timer = setInterval(look, 4000);
    return () => clearInterval(timer);
  }, [refresh]);
  const run = async (work: Promise<unknown>, good: (r: unknown) => string, bad: string) => {
    try {
      const r = await work;
      setNote(r ? good(r) : bad);
    } catch (e) {
      console.error("Steamy Legion: backup failed", e);
      setNote(bad);
    }
    setSure(false);
    await refresh().catch(() => undefined);
  };
  const leave = () => {
    (closeModal ?? close)();
    done();
  };
  const placeName = (id: string) => places.find((p) => p.id === id)?.name || B.device;
  const pick = (b: Backup) => {
    setPicked(same(picked, b) ? null : b);
    setSure(false);
    setNote(null);
  };
  const remove = (b: Backup) =>
    sure ? void run(api.deleteBackup(b.place, b.name), () => B.deleted(b.name), B.failed) : setSure(true);
  return (
    <ConfirmModal bAlertDialog strTitle={B.title} strOKButtonText={T.done} onOK={leave} onCancel={leave} closeModal={() => undefined}>
      <div className="sl sl-scroll">
        <Styles />
        <div className="sl-group" style={{ marginTop: 4 }}>{B.save}</div>
        <div style={{ margin: "8px 0" }}>
          <TextField label={B.name} value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <Focusable className="sl-picks" flow-children="grid">
          {places.map((p) => (
            <Card
              key={p.id}
              on={place === p.id}
              icon={p.id === "device" ? <FaDesktop /> : <FaSdCard />}
              title={p.name || B.device}
              text={p.id === "device" ? B.deviceHelp : B.driveHelp}
              pick={() => setPlace(p.id)}
            />
          ))}
        </Focusable>
        <Focusable className="sl-buttons">
          <Press on onPress={() => void run(api.saveBackup(place, name), (n) => (place === "device" ? B.savedHere(String(n)) : B.saved(String(n), placeName(place))), B.saveFailed)}>
            {B.saveNow}
          </Press>
        </Focusable>
        {note && <div className="sl-note" style={{ color: "#fff", textAlign: "center" }}>{note}</div>}
        <div className="sl-group">{B.list}</div>
        <div className="sl-note" style={{ margin: "8px 0" }}>{backups?.length === 0 ? B.none : locked ? B.locked : B.restoreHelp(me(state))}</div>
        {backups?.map((b) => (
          <div key={`${b.place}/${b.name}`} style={{ marginBottom: 8 }}>
            <Card
              on={same(picked, b)}
              icon={<FaSave />}
              title={b.name}
              text={`${placeName(b.place)}, ${b.saved_at ? new Date(b.saved_at * 1000).toLocaleString(T.locale, { dateStyle: "medium", timeStyle: "short" }) : "?"}${b.fits ? "" : `. ${B.otherModel}`}`}
              pick={() => pick(b)}
            />
            {same(picked, b) && !locked && (
              <Focusable className="sl-buttons" flow-children="row">
                {b.fits && (
                  <Press on onPress={() => void run(api.restoreBackup(b.place, b.name), () => B.restored(b.name), B.failed)}>
                    {B.restore}
                  </Press>
                )}
                <Press onPress={() => remove(b)}>{sure ? B.sure : B.delete}</Press>
              </Focusable>
            )}
          </div>
        ))}
      </div>
    </ConfirmModal>
  );
}

/** `done` runs when the window closes. */
export function openBackups(state: State, done: () => void) {
  const modal: { Close: () => void } = showModal(
    <BackupModal state={state} close={() => modal.Close()} done={done} />,
    window,
    { strTitle: B.title },
  );
}
