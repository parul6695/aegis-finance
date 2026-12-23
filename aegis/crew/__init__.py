"""CrewAI multi-agent demo (runs in its own environment: see crew-requirements.txt).

Privacy: CrewAI phones home with usage telemetry by default. Aegis is local-first, so it is
turned off here, before any submodule imports crewai (which reads these at import time).
Users can still opt in by setting the variables themselves.
"""
import os

for _flag in ("CREWAI_DISABLE_TELEMETRY", "CREWAI_DISABLE_TRACKING"):
    os.environ.setdefault(_flag, "true")
