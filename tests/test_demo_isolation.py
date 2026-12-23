"""Demo mode keeps its feedback data and model apart from the real ones."""
import os
import subprocess
import sys


def _paths(env_extra):
    env = {**os.environ, **env_extra}
    code = ("from aegis import config; from aegis.feedback import store; from aegis.finetune import sklearn_model as m;"
            "print(config.PRIVATE_DIR.name, store.GOLDEN_REAL.parent.name, m._MODEL_FILE.parent.name)")
    out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True)
    return out.stdout.split()


def test_demo_mode_writes_feedback_and_model_to_demo_folders():
    assert _paths({"AEGIS_DEMO_SAMPLE": "1"}) == ["demo", "demo", "demo"]


def test_normal_mode_uses_the_real_folders():
    private, golden, model = _paths({"AEGIS_DEMO_SAMPLE": ""})
    assert private == golden == "private" and model == "artifacts"


def test_drift_monitor_compares_only_runs_on_the_same_data_source():
    from aegis.eval.drift_monitor import check_drift

    hist = [{"data_source": "aggregator", "categorization_accuracy": 0.9},
            {"data_source": "sample", "categorization_accuracy": 0.9}]
    assert check_drift(hist)["status"] == "skip"   # only one sample run: nothing to compare
