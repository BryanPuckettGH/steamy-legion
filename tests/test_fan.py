import pytest
from fakes import FIRMWARE, FakeEC
from steamy.fan import HOT_FLOOR, PRESETS, PROBE_1, PROBE_2, FanController, interp, sanitize_steps


class Rig:
    def __init__(self, tmp_path, ec):
        self.ec, self.now, self.events = ec, 1000, []
        self.marker = tmp_path / "run" / "fan.json"
        self.fan = self.controller()

    def controller(self):
        return FanController(self.ec, str(self.marker), lambda code, **kw: self.events.append((code, kw)))

    def run(self, seconds, want=15, temp=40):
        seen = []
        for _ in range(seconds):
            self.now += 1
            self.ec.step()
            self.fan.tick(self.now, want, temp, self.ec.rpm())
            seen.append(self.fan.status)
        return seen

    def codes(self):
        return [c for c, _ in self.events]


@pytest.fixture
def rig(tmp_path):
    return lambda **kw: Rig(tmp_path, FakeEC(**kw))


def test_off_means_no_writes_at_all(rig):
    r = rig()
    r.fan.startup()
    r.run(120, want=None)
    assert r.ec.ops == [] and not r.marker.exists()


def test_healthy_fan_is_confirmed_by_rpm(rig):
    r = rig(rpm=7300)
    seen = r.run(60)
    assert "ok" not in seen[:19]
    assert seen[-1] == "ok" and r.ec.rpm() == 15 * 75
    assert "mismatch" not in r.codes()


def test_table_is_written_before_the_switch(rig):
    r = rig()
    r.run(1)
    assert [k for k, _ in r.ec.ops[:2]] == ["table", "switch"]


def test_fan_that_ignores_the_table(rig):
    """Bryan's evening: the write sticks, 7,260 RPM at 38 degrees."""
    r = rig(ignores=7260, rpm=7260)
    seen = r.run(150, temp=38)
    assert "ok" not in seen
    first = next(i for i, (c, _) in enumerate(r.events) if c == "mismatch")
    assert r.events[first][1] == {"asked": 15, "rpm": 7260, "step": 9, "attempt": 1}
    assert seen.index("recovering") <= 30          # says so well within a minute
    assert seen[-1] == "gave_up" and r.fan.gave_up == "mismatch"
    assert r.codes().count("mismatch") == 3
    assert r.ec.switch() == 0 and r.ec.table() == FIRMWARE   # firmware has it back
    ops = len(r.ec.ops)
    r.run(600, temp=38)
    assert len(r.ec.ops) == ops                    # no endless loop


def test_fan_recovers_after_release_and_retake(rig):
    r = rig(ignores=7260, rpm=7260)
    r.run(30)
    r.ec.ignores = None
    assert r.run(60)[-1] == "ok"
    assert r.fan.gave_up is None


def test_retry_after_giving_up(rig):
    r = rig(ignores=7260, rpm=7260)
    r.run(150)
    r.ec.ignores = None
    r.fan.reset(r.now)
    assert r.run(60)[-1] == "ok"


def test_warm_board_after_a_game_is_not_a_fault(rig):
    r = rig(chip_step=6, rpm=6000)
    r.run(60, want=80, temp=80)
    seen = r.run(100, want=30, temp=50)
    assert "firmware_minimum" in seen and "mismatch" not in r.codes()
    r.ec.chip_step = 1
    assert r.run(60, want=30, temp=50)[-1] == "ok"
    assert "mismatch" not in r.codes()


def test_control_lost_after_mode_change_comes_back(rig):
    r = rig()
    r.run(40)
    r.ec._switch = 0
    r.run(1)
    assert r.ec.switch() == 1 and r.fan.reasserts == 1
    assert r.run(40)[-1] == "ok"


def test_constant_fight_ends(rig):
    r = rig()
    for _ in range(60):
        r.ec._switch = 0
        r.run(1)
    assert r.fan.gave_up == "contested" and r.ec.switch() == 0


@pytest.mark.parametrize("temp", [None, 90, 97])
def test_guard_runs_the_fan_flat_out(rig, temp):
    r = rig()
    r.run(30)
    assert r.run(1, want=20, temp=temp) == ["guard"]
    assert r.ec.table() == [100] * 10


def test_guard_works_even_after_giving_up(rig):
    r = rig(ignores=7260, rpm=7260)
    r.run(150)
    r.run(1, want=100, temp=91)
    assert r.ec.switch() == 1 and r.ec.table() == [100] * 10
    r.run(1, want=100, temp=88)
    assert r.ec.switch() == 1          # stays on until it has really cooled
    r.run(1, want=70, temp=80)
    assert r.ec.switch() == 0


def test_guard_never_lets_go_when_the_fan_is_slow(rig):
    r = rig(ignores=0, rpm=0)
    seen = r.run(200, temp=95)
    assert seen[-1] == "guard_slow" and r.ec.switch() == 1 and ("switch", 0) not in r.ec.ops


def test_hot_steps_keep_the_firmware_minimum(rig):
    r = rig()
    for want in range(0, 101, 5):
        r.run(1, want=want)
        assert all(v >= f for v, f in zip(r.ec.table(), HOT_FLOOR) if f)


def test_crash_leaves_nothing_behind(rig):
    r = rig()
    r.run(30)
    assert r.marker.exists() and r.ec.switch() == 1
    r.fan = r.controller()             # killed and restarted
    r.fan.startup()
    assert r.ec.switch() == 0 and r.ec.table() == FIRMWARE and not r.marker.exists()
    assert "crash_cleanup" in r.codes()


def test_broken_marker_still_releases(rig):
    r = rig()
    r.run(30)
    r.marker.write_text("{")
    r.fan = r.controller()
    r.fan.startup()
    assert r.ec.switch() == 0


def test_another_tools_table_is_left_alone(rig):
    r = rig()
    r.ec._switch = 1
    r.fan.startup()
    r.run(30, want=None)
    assert r.ec.ops == [] and r.fan.foreign_table


def test_sleep_and_wake(rig):
    r = rig()
    r.run(40)
    for _ in range(10):
        r.fan.suspend(r.now)
        assert r.ec.switch() == 0
        r.fan.reset(r.now)
        assert r.run(40)[-1] == "ok"
    r.fan.suspend(r.now)               # sleep that never happened
    assert r.run(60)[-1] == "ok"


def test_refused_writes(rig):
    r = rig()
    r.ec.writable = False
    assert "ok" not in r.run(60)
    assert r.fan.gave_up == "write_failed"


def test_unreadable_rpm_is_never_called_ok(rig):
    r = rig()
    r.ec.rpm = lambda: None
    seen = set(r.run(60))
    assert seen == {"unverified"}


@pytest.mark.parametrize("ec,verdict,step", [
    (dict(chip_step=1), "cool", 2),
    (dict(chip_step=8, rpm=7260), "hot", 9),
    (dict(ignores=7260, rpm=7260), "ignored", None),
])
def test_fan_check(rig, ec, verdict, step):
    r = rig(**ec)
    assert r.fan.start_probe(r.now, 40, r.ec.rpm()) == "started"
    r.run(120, want=None)
    assert r.fan.probe_result["verdict"] == verdict
    assert r.fan.probe_result.get("step") == step
    assert r.ec.switch() == 0 and r.ec.table() == FIRMWARE


def test_fan_check_stops_when_warm(rig):
    r = rig()
    assert r.fan.start_probe(r.now, 68, 3000) == "too_warm"
    r.fan.start_probe(r.now, 40, 3000)
    r.run(5, want=None)
    r.run(2, want=None, temp=70)
    assert r.fan.probe_result["verdict"] == "aborted" and r.ec.switch() == 0


def test_probe_tables_respect_the_minimums():
    for t in (PROBE_1, PROBE_2):
        assert all(v >= f for v, f in zip(t, HOT_FLOOR) if f) and max(t) <= 115


def test_curve():
    q = PRESETS["quiet"]
    assert (interp(q, 20), interp(q, 45), interp(q, 85), interp(q, 99)) == (15, 20, 100, 100)
    assert sanitize_steps([50, 20, "33"]) == [50, 50, 50, 100, 100, 100]
    assert all(sanitize_steps(p) == p for p in PRESETS.values())


def test_fan_check_does_not_restart_the_attempts(rig):
    """From the first real report: after giving up, the check started them again."""
    r = rig(ignores=7284, rpm=7284)
    r.run(150)
    r.fan.start_probe(r.now, 40, 7284)
    r.run(60)
    assert r.fan.probe_result["verdict"] == "ignored"
    assert r.fan.status == "gave_up" and r.codes().count("mismatch") == 3
    r.ec.ignores = None
    r.fan.start_probe(r.now, 40, 7284)
    r.run(100)
    assert r.fan.probe_result["verdict"] == "cool" and r.fan.status == "ok"


def test_override_bit_leaves_its_neighbours_alone():
    from steamy import hw
    mem = bytearray(hw.EC_SIZE)
    mem[hw.FULL_SPEED] = 0b10100101
    ec = hw.EC()
    ec._access = lambda fn, write=False: fn(mem)
    assert ec.full_speed() is True
    assert ec.set_full_speed(False) and mem[hw.FULL_SPEED] == 0b10100100
    assert ec.set_full_speed(True) and mem[hw.FULL_SPEED] == 0b10100101
    assert sum(1 for b in mem if b) == 1
