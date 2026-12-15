"""Solve every test instance in plugin/skills/optimization-model-catalog/tests and
check status and objective against the known answer."""
import importlib.util, json, pathlib, pytest

TPLDIR = pathlib.Path(__file__).resolve().parents[1] / "templates"
ROOT = pathlib.Path(__file__).resolve().parents[1] / "plugin" / "skills" / "optimization-model-catalog"
CASES = sorted((ROOT / "tests").glob("*.json"))


def load(model_id):
    path = TPLDIR / f"{model_id.replace('-', '_')}.py"
    spec = importlib.util.spec_from_file_location(model_id, path)
    mod = importlib.util.module_from_spec(spec)
    import sys
    sys.path.insert(0, str(TPLDIR))
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("case", CASES, ids=[c.stem for c in CASES])
def test_known_answer(case):
    spec = json.loads(case.read_text())
    out = load(spec["model"]).solve(spec["data"])
    exp = spec["expected"]
    assert out["status"] == exp["status"], out
    if exp.get("objective") is not None:
        assert abs(out["objective"] - exp["objective"]) <= exp.get("tol", 1e-6) * max(1, abs(exp["objective"])), out
    for k in ("status", "objective", "solution", "binding", "duals", "warnings", "assumptions"):
        assert k in out
