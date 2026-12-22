// What the page does about an app that got a new name. The other half, and why, is in
// rename.py. The same file in all our apps.
import { useEffect, useState } from "react";
import manifest from "./manifest";

type Backend = { call: (route: string, ...args: unknown[]) => Promise<unknown> };
type Listed = { name: string; disabled?: boolean };
type DeckyState = {
  publicState: () => { activePlugin: { name: string } | null; plugins: { name: string }[] };
  setActivePlugin: (name: string) => void;
  setPluginOrder?: (names: string[]) => void;
  setHiddenPlugins?: (names: string[]) => void;
  setFrozenPlugins?: (names: string[]) => void;
};
type OurWindow = { DeckyBackend?: Backend; DeckyPluginLoader?: { deckyState?: DeckyState } };

const decky = () => window as unknown as OurWindow;
const wait = (ms: number) => new Promise((done) => setTimeout(done, ms));

/** What Decky calls this copy at the moment. */
export const running = manifest.name;

/** "two": the app is there under both names, and only one of them works. "stuck": the old
 * one could not be removed. */
type Situation = "one" | "two" | "stuck";
let situation: Situation = "one";
const watching = new Set<(s: Situation) => void>();
const say = (s: Situation) => {
  situation = s;
  watching.forEach((tell) => tell(s));
};

export function useSituation() {
  const [now, set] = useState(situation);
  useEffect(() => {
    set(situation);
    watching.add(set);
    return () => void watching.delete(set);
  }, []);
  return now;
}

/** Decky keeps its order and its hidden plugins by name: the new name takes the old one's place. */
async function takePlace(call: Backend["call"], state: DeckyState | undefined, now: string, before: string) {
  const lists = { pluginOrder: "setPluginOrder", hiddenPlugins: "setHiddenPlugins", frozenPlugins: "setFrozenPlugins" } as const;
  for (const [key, show] of Object.entries(lists) as [keyof typeof lists, (typeof lists)[keyof typeof lists]][]) {
    const names = await call("utilities/settings/get", key, []);
    if (!Array.isArray(names) || !names.includes(before)) continue;
    const next = names.filter((n) => n !== now).map((n) => (n === before ? now : n));
    await call("utilities/settings/set", key, next);
    state?.[show]?.(next);
  }
}

async function tidy(now: string, before: string, stopped: () => boolean) {
  const backend = decky().DeckyBackend;
  if (!backend?.call) return;
  const call = backend.call.bind(backend);
  const both = async () => {
    const on = ((await call("loader/get_plugins")) as Listed[]).filter((p) => !p.disabled).map((p) => p.name);
    return on.includes(now) && on.includes(before);
  };
  const state = decky().DeckyPluginLoader?.deckyState;
  const twice = await both();
  if (twice) say("two");
  await wait(running === now ? 3000 : 8000);      // the page under the new name goes first
  if (stopped()) return;
  // Not from a copy under the old name: it may have come much later, and stand at the end.
  if (running === now) await takePlace(call, state, now, before);
  if (!twice) return;
  const open = state?.publicState().activePlugin?.name === before;
  if (await both()) await call("utilities/uninstall_plugin", before).catch(() => undefined);
  if (await both()) return say("stuck");
  say("one");
  if (open) state?.setActivePlugin(now);
}

/** Once, when the page is loaded. Gives back how to stop it. */
export function oneName(now: string, before: string | null) {
  let stop = false;
  if (before) tidy(now, before, () => stop).catch((e) => console.warn(`${now}: could not look after its old name`, e));
  return () => void (stop = true);
}
