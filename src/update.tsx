import { ButtonItem, PanelSection } from "@decky/ui";
import { Component, useEffect, useState, type ReactNode } from "react";
import { api, type UpdateCheck } from "./api";
import { T } from "./strings";
import { version as BUILT } from "../package.json";
import { Note, Row } from "./ui";

const INSTALL = 0; // Decky's numbers for its install window
const UPDATE = 2;

/** Decky's own installer, the one behind its store. It asks for confirmation, swaps
 * the files and restarts only this plugin. It is not an official plugin API. */
type DeckyBackend = { call: (route: string, ...args: unknown[]) => Promise<unknown> };

async function install(sister = false): Promise<string | null> {
  const file = await (sister ? api.downloadSister() : api.downloadUpdate());
  if (file.error !== undefined) return T.update.errors[file.error] ?? T.update.failed;
  const decky = (window as unknown as { DeckyBackend?: DeckyBackend }).DeckyBackend;
  if (!decky?.call) return T.update.failed;
  await decky.call("utilities/install_plugin", `file://${file.path}`, file.name, file.version, file.hash, sister ? INSTALL : UPDATE);
  return null;
}

type Loaded = { name: string };
type DeckyState = {
  publicState: () => { activePlugin: Loaded | null; plugins: Loaded[] };
  setActivePlugin: (name: string) => void;
  closeActivePlugin: () => void;
};

const deckyState = () => (window as unknown as { DeckyPluginLoader?: { deckyState?: DeckyState } }).DeckyPluginLoader?.deckyState;

/** Shows the other app's page in Decky. False: it is not running. */
function openSister(): boolean {
  try {
    const state = deckyState();
    if (!state?.publicState().plugins.some((p) => p.name === T.sister.name)) return false;
    state.setActivePlugin(T.sister.name);
    return true;
  } catch (e) {
    console.warn("Steamy Legion: could not open the other app", e);
    return false;
  }
}

/** "Get it" or "Open" for the other app. `before` makes room for what opens. */
export function useSister(installed: boolean | null, before?: () => void) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const S = T.sister;
  const press = async () => {
    if (busy || installed === false) return;
    if (installed) {
      before?.();
      if (!openSister()) setNote(S.notOpen);
      return;
    }
    setBusy(true);
    setNote(null);
    try {
      const problem = await install(true);
      if (problem) setNote(problem);
      else before?.();      // Decky's own window takes over
    } catch (e) {
      console.error("Steamy Legion: install failed", e);
      setNote(T.update.failed);
    }
    setBusy(false);
  };
  return { press: () => void press(), note, label: busy ? S.busy : installed === null ? S.get : installed ? S.open : S.off };
}

/** Decky keeps showing the old page after an update, even when the menu is closed and
 * opened again. The new version calls this when it loads: if the old page is open, it is
 * closed first, which also clears an error it may show, and the new one is opened. */
export function replaceOldPage(done: (replaced: boolean) => void, tries = 20) {
  let again: ReturnType<typeof setTimeout> | undefined;
  const timer = setInterval(() => {
    let replaced = false;
    try {
      const state = deckyState();
      const { activePlugin, plugins } = state?.publicState() ?? { activePlugin: null, plugins: [] };
      const mine = plugins.find((p) => p.name === T.name);
      const old = activePlugin?.name === T.name;
      if (state && old && mine && mine !== activePlugin) {
        state.closeActivePlugin();
        replaced = true;
        again = setTimeout(() => state.setActivePlugin(T.name), 200);
      } else if (old && --tries > 0) return;   // the new page is not in Decky's list yet
    } catch (e) {
      console.warn("Steamy Legion: could not replace the old page", e);
    }
    clearInterval(timer);
    done(replaced);
  }, 500);
  return () => {
    clearInterval(timer);
    clearTimeout(again);
  };
}

/** True once after each update, on the first start of the new version. */
export function justUpdated(): boolean {
  const key = "steamy-legion-version";
  try {
    const before = localStorage.getItem(key);
    localStorage.setItem(key, BUILT);
    return before !== null && before !== BUILT;
  } catch {
    return false;
  }
}

function restartSteam() {
  type User = { StartRestart?: (force: boolean) => void };
  (window as unknown as { SteamClient?: { User?: User } }).SteamClient?.User?.StartRestart?.(false);
}

/** Instead of the panel, when only a restart helps. */
export const RestartPage = ({ text }: { text: string }) => (
  <>
    <Note warn>{text}</Note>
    <Row>
      <ButtonItem layout="below" description={T.update.restartHelp} onClick={restartSteam}>
        {T.update.restart}
      </ButtonItem>
    </Row>
  </>
);

/** Keeps a mistake in our own screens away from Decky's error page, whose buttons
 * include removing the plugin. */
export class SafePage extends Component<{ children: ReactNode }, { broken: boolean }> {
  state = { broken: false };
  static getDerivedStateFromError() {
    return { broken: true };
  }
  componentDidCatch(e: unknown) {
    console.error("Steamy Legion: the page could not be shown", e);
  }
  render() {
    return this.state.broken ? (
      <PanelSection>
        <RestartPage text={T.update.broken} />
      </PanelSection>
    ) : (
      this.props.children
    );
  }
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
          <ButtonItem layout="below" disabled={busy} onClick={() => void (available ? run(() => install()) : look())}>
            {busy ? T.update.busy : available ? T.update.install(check?.latest ?? "") : T.update.check}
          </ButtonItem>
        </Row>
        {note && <Note>{note}</Note>}
      </>
    ),
  };
}
