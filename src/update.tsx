import { ButtonItem } from "@decky/ui";
import { useEffect, useState } from "react";
import { api, type UpdateCheck } from "./api";
import { T } from "./strings";
import { version as BUILT } from "../package.json";
import { Note, Row } from "./ui";

const UPDATE = 2; // Decky's number for "update" in its install window

/** Decky's own installer, the one behind its store. It asks for confirmation, swaps
 * the files and restarts only this plugin. It is not an official plugin API. */
type DeckyBackend = { call: (route: string, ...args: unknown[]) => Promise<unknown> };

async function install(): Promise<string | null> {
  const file = await api.downloadUpdate();
  if (file.error !== undefined) return T.update.errors[file.error] ?? T.update.failed;
  const decky = (window as unknown as { DeckyBackend?: DeckyBackend }).DeckyBackend;
  if (!decky?.call) return T.update.failed;
  await decky.call("utilities/install_plugin", `file://${file.path}`, T.name, file.version, file.hash, UPDATE);
  return null;
}

type Loaded = { name: string };
type DeckyState = {
  publicState: () => { activePlugin: Loaded | null; plugins: Loaded[] };
  setActivePlugin: (name: string) => void;
};

/** Decky keeps showing the old page after an update, until you leave it. The new
 * version calls this when it loads: if the old page is open, it takes its place. */
export function replaceOldPage(tries = 20) {
  const timer = setInterval(() => {
    try {
      const state = (window as unknown as { DeckyPluginLoader?: { deckyState?: DeckyState } }).DeckyPluginLoader?.deckyState;
      const { activePlugin, plugins } = state?.publicState() ?? { activePlugin: null, plugins: [] };
      const mine = plugins.find((p) => p.name === T.name);
      const old = activePlugin?.name === T.name;
      if (old && mine && mine !== activePlugin) state?.setActivePlugin(T.name);
      else if (old && --tries > 0) return;   // not in Decky's list yet
    } catch (e) {
      console.warn("Steamy Legion: could not replace the old page", e);
    }
    clearInterval(timer);
  }, 500);
  return () => clearInterval(timer);
}

/** The backend is newer than these screens: the page above was not replaced. */
export const isOldPage = (running: string) => /^\d+\.\d+\.\d+$/.test(running) && running !== BUILT;

/** At the top when there is a new version, otherwise a quiet button at the bottom. */
export function useUpdate() {
  const [check, setCheck] = useState<UpdateCheck | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const run = async (job: () => Promise<string | null>) => {
    setBusy(true);
    setNote(null);
    try {
      setNote(await job());
    } catch (e) {
      console.error("Steamy Legion: update failed", e);
      setNote(T.update.failed);
    }
    setBusy(false);
  };
  useEffect(() => {
    api.checkUpdate(false).then(setCheck, () => undefined);
  }, []);
  const look = () =>
    run(async () => {
      const r = await api.checkUpdate(true);
      setCheck(r);
      return r.error ? (T.update.errors[r.error] ?? T.update.failed) : r.available ? null : T.update.none;
    });
  const available = check?.available ?? false;
  return {
    available,
    ui: (
      <>
        <Row>
          <ButtonItem layout="below" disabled={busy} onClick={() => void (available ? run(install) : look())}>
            {busy ? T.update.busy : available ? T.update.install(check?.latest ?? "") : T.update.check}
          </ButtonItem>
        </Row>
        {note && <Note>{note}</Note>}
      </>
    ),
  };
}
