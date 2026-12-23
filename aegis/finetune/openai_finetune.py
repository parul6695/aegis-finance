"""OpenAI fine-tuning pipeline (managed / closed-source path).

Uploads the chat-format dataset, creates a supervised fine-tuning job, polls until
done, and saves the resulting model id to artifacts/ft_model.json. The fine-tuned
model is then callable exactly like any other model (just a different model name).

    uv run python scripts/run_finetune_openai.py
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from aegis.llm import chat_completion
from aegis.config import ARTIFACTS_DIR, CHEAP_MODEL, DATA_DIR, get_client
from aegis.finetune.dataset import SYSTEM_PROMPT, build

_FT_INFO_FILE = ARTIFACTS_DIR / "ft_model.json"
# Base model to fine-tune. A dated snapshot is required for fine-tuning.
BASE_FT_MODEL = "gpt-4o-mini-2024-07-18"


def _ensure_dataset() -> None:
    if not (DATA_DIR / "finetune_train.jsonl").exists():
        build()


def _upload(client, path: Path) -> str:
    with path.open("rb") as f:
        return client.files.create(file=f, purpose="fine-tune").id


def launch(poll: bool = True, poll_seconds: int = 30) -> dict:
    """Upload data, start the job, and (optionally) poll to completion."""
    client = get_client()
    if client is None:
        raise RuntimeError("OPENAI_API_KEY not set — cannot fine-tune.")

    _ensure_dataset()
    print("Uploading training + validation files ...")
    train_id = _upload(client, DATA_DIR / "finetune_train.jsonl")
    val_id = _upload(client, DATA_DIR / "finetune_val.jsonl")

    print(f"Creating fine-tune job on {BASE_FT_MODEL} ...")
    try:
        job = client.fine_tuning.jobs.create(
            training_file=train_id, validation_file=val_id, model=BASE_FT_MODEL,
        )
    except Exception as exc:  # noqa: BLE001 - surface deprecation/access errors clearly
        msg = str(exc)
        info = {"job_id": None, "base_model": BASE_FT_MODEL, "status": "unavailable",
                "model": None, "error": msg}
        _save(info)
        print("\n[!] Could not create the fine-tuning job:")
        print(f"    {msg}")
        print("\nNote: OpenAI has wound down self-serve fine-tuning for many orgs. The\n"
              "dataset + upload code still works; use the QLoRA (open-model) path in\n"
              "aegis/finetune/qlora_colab.py, or the classical-ML path, for a runnable\n"
              "trained model + bake-off.")
        return info
    info = {"job_id": job.id, "base_model": BASE_FT_MODEL, "status": job.status, "model": None}
    _save(info)
    print(f"  job_id={job.id}  status={job.status}")

    if not poll:
        return info

    print("Polling (Ctrl-C to stop; resume with check_job) ...")
    while True:
        job = client.fine_tuning.jobs.retrieve(job.id)
        info["status"] = job.status
        info["model"] = job.fine_tuned_model
        _save(info)
        print(f"  status={job.status}"
              + (f"  model={job.fine_tuned_model}" if job.fine_tuned_model else ""))
        if job.status in ("succeeded", "failed", "cancelled"):
            break
        time.sleep(poll_seconds)
    return info


def check_job() -> dict:
    """Refresh the saved job's status (for resuming after a background launch)."""
    client = get_client()
    info = load_info()
    if client is None or not info.get("job_id"):
        return info
    job = client.fine_tuning.jobs.retrieve(info["job_id"])
    info["status"] = job.status
    info["model"] = job.fine_tuned_model
    _save(info)
    return info


def _save(info: dict) -> None:
    _FT_INFO_FILE.write_text(json.dumps(info, indent=2))


def load_info() -> dict:
    if not _FT_INFO_FILE.exists():
        return {}
    return json.loads(_FT_INFO_FILE.read_text())


def ft_model_id() -> str | None:
    return load_info().get("model")


def classify(description: str, model: str | None = None) -> tuple[str, object]:
    """Classify one description with the given model (defaults to fine-tuned, else base).
    Returns (category, usage)."""
    client = get_client()
    model = model or ft_model_id() or CHEAP_MODEL
    resp = chat_completion(client, 
        model=model,
        temperature=0,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": description},
        ],
    )
    return resp.choices[0].message.content.strip(), resp.usage
