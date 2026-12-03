"""make_scenario.py --seed: same seed -> same fault, onset and data (floating-point digits can differ
by ~1e-14 between Windows and Linux, so data is compared with a tolerance), different seed -> different."""
import csv, io, json, os, subprocess, sys, tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GEN = os.path.join(REPO, "anomaly-scenario", "make_scenario.py")


def gen(seed, td):
    subprocess.run([sys.executable, GEN, "--seed", str(seed), "--stages-dir", os.path.join(td, "stages"),
                    "--key-dir", os.path.join(td, "key")], check=True, capture_output=True, cwd=REPO)
    return (open(os.path.join(td, "stages", "stage1.csv"), "rb").read(),
            json.load(open(os.path.join(td, "key", "key.json"))))


def _table(raw):
    return list(csv.reader(io.StringIO(raw.decode().replace("\r\n", "\n"))))


def _same_table(x, y):
    assert len(x) == len(y) and x[0] == y[0]
    for ra, rb in zip(x[1:], y[1:]):
        for u, v in zip(ra, rb):
            try:
                assert abs(float(u) - float(v)) < 1e-9
            except ValueError:
                assert u == v


def test_same_seed_same_scenario_other_seed_different():
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b, tempfile.TemporaryDirectory() as c:
        s1, k1 = gen(101, a)
        s2, k2 = gen(101, b)
        s3, k3 = gen(102, c)
        assert k1 == k2
        _same_table(_table(s1), _table(s2))
        assert _table(s1) != _table(s3)
        assert k1["fault_family"] == "ground_chain_fault" and k3["fault_family"] == "solar_attitude_fault"


def test_committed_golden_data_is_what_seed_101_produces():
    with tempfile.TemporaryDirectory() as a:
        s1, _ = gen(101, a)
        committed = open(os.path.join(REPO, "anomaly-assistant", "golden", "data", "seed101_stage1.csv"), "rb").read()
        _same_table(_table(s1), _table(committed))
