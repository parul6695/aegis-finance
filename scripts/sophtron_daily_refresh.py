"""Old name for `aegis-daily`, kept so a daily check turned on before 0.3.4 keeps working.

Use `aegis-daily on`, `aegis-daily off` or `aegis-daily run` instead (aegis/monitor/daily.py).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from aegis.monitor.daily import main  # noqa: E402

if __name__ == "__main__":
    args = [{"--install": "on", "--uninstall": "off"}.get(a, a) for a in sys.argv[1:]]
    raise SystemExit(main(args or ["run"]))
