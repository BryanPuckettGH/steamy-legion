// What this app says in the window that greets somebody the first time.
import { FaBatteryThreeQuarters, FaFan, FaSlidersH, FaStethoscope } from "react-icons/fa";
import { api, type State } from "./api";
import { openFanTest } from "./fantest";
import { SteamyLogo } from "./logo";
import { pickHandheld } from "./pick";
import { called, me, tour } from "./say";
import { T } from "./strings";
import { ACCENT, ACCENT_SOFT } from "./styles";
import { openWelcomeWindow } from "./welcomewindow";

const ICONS = { control: <FaFan />, battery: <FaBatteryThreeQuarters />, help: <FaStethoscope />, advanced: <FaSlidersH /> };

const F = T.fanTest;

/** `refresh` asks the app again, and gives what it said. */
export function openWelcome(state: State, refresh: () => Promise<State | null>) {
  const again = () => void refresh().then((next) => openWelcome(next ?? state, refresh));
  openWelcomeWindow({
    title: T.welcome.title(T.name),
    logo: <SteamyLogo size={84} />,
    accent: ACCENT,
    accentSoft: ACCENT_SOFT,
    handheld: { name: state.handheld.id && called(state), calls: state.handheld.name, by_hand: !!state.handheld.by_hand },
    asked: state.asked && state.handheld.id !== null,
    pick: () => pickHandheld(state, again, again),
    parts: tour(state).map(([part, title, text]) => ({ icon: ICONS[part], title, text })),
    test: state.fan_test?.locked && !state.kid.locked
      ? { title: F.title, text: `${F.recommend(me(state))}\n\n${F.openHelp}`, start: F.start, later: F.later, go: () => openFanTest(state, refresh, true) }
      : undefined,
    done: () => void api.welcomed().then(refresh, () => undefined),
  });
}
