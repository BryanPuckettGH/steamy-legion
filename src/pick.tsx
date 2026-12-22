// Which handheld this is, and the way to say it yourself.
import { ButtonItem } from "@decky/ui";
import { api, type State } from "./api";
import { openKid } from "./kid";
import { openPickWindow } from "./pickwindow";
import { me } from "./say";
import { T } from "./strings";
import { ACCENT, ACCENT_SOFT } from "./styles";
import { Group, Row, type Act } from "./ui";

export function pickHandheld({ handheld }: State, done: () => void, closed?: () => void) {
  openPickWindow({
    accent: ACCENT,
    accentSoft: ACCENT_SOFT,
    now: { id: handheld.id, by_hand: !!handheld.by_hand, found: handheld.found ?? null },
    makers: api.getMakers,
    pick: api.pickHandheld,
    done,
    closed,
  });
}

export function PickButton({ state, act, help, children }: { state: State; act: Act; help?: string; children: string }) {
  const refresh = () => void act(Promise.resolve());
  return (
    <Row>
      <ButtonItem
        layout="below"
        description={help}
        onClick={() => (state.kid.locked ? openKid("unlock", state, refresh) : pickHandheld(state, refresh))}
      >
        {children}
      </ButtonItem>
    </Row>
  );
}

export function HandheldGroup({ state, act }: { state: State; act: Act }) {
  const { handheld } = state;
  const A = T.advanced;
  if (handheld.found === undefined) return null; // the page is newer than the app behind it
  return (
    <Group title={A.groups.handheld}>
      <Row>
        <div className="sl-card sl-kv" style={{ marginTop: 8 }}>
          <span>{handheld.id ? me(state) : T.about.unknown}</span>
          <span>{handheld.by_hand ? A.byHand : handheld.id ? A.byItself : (handheld.name ?? "–")}</span>
        </div>
      </Row>
      <PickButton state={state} act={act} help={A.pickHelp}>
        {T.newcomer.pick}
      </PickButton>
    </Group>
  );
}
