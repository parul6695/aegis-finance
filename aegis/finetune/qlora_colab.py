"""QLoRA fine-tuning of an OPEN model (self-hosted path) — Colab-ready.

This is NOT run in the sandbox (no GPU). Copy it into a Colab/GPU notebook. It
fine-tunes a small open instruct model on the SAME dataset the OpenAI path uses
(data/finetune_train.jsonl), using 4-bit quantization (QLoRA) + LoRA adapters, so
it fits on a single consumer/Colab GPU.

Mechanics recap:
- Load the base model in 4-bit (quantization = the "Q" in QLoRA) -> ~4x less VRAM.
- Freeze the base; attach small trainable LoRA adapters (~0.1-1% of params).
- Train with TRL's SFTTrainer; save just the adapter (a few MB).

Colab setup:
    !pip install -U transformers peft bitsandbytes trl datasets accelerate

Then upload data/finetune_train.jsonl and run this file, or paste its __main__.
"""
from __future__ import annotations

# Small, permissive instruct model that trains well under QLoRA on a Colab T4.
BASE_MODEL = "meta-llama/Llama-3.2-1B-Instruct"
TRAIN_FILE = "finetune_train.jsonl"   # OpenAI chat format works directly
OUTPUT_DIR = "aegis-categorizer-qlora"


def main() -> None:  # pragma: no cover - runs only on a GPU box
    import torch
    from datasets import load_dataset
    from peft import LoraConfig
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    from trl import SFTConfig, SFTTrainer

    # 1) Data — the same chat-format JSONL the OpenAI path uses.
    dataset = load_dataset("json", data_files=TRAIN_FILE, split="train")

    # 2) 4-bit quantization config (this is the "Q" in QLoRA).
    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    )

    tokenizer = AutoTokenizer.from_pretrained(BASE_MODEL)
    tokenizer.pad_token = tokenizer.pad_token or tokenizer.eos_token

    model = AutoModelForCausalLM.from_pretrained(
        BASE_MODEL, quantization_config=bnb_config, device_map="auto",
    )

    # 3) LoRA adapters — only these are trained; the 4-bit base stays frozen.
    peft_config = LoraConfig(
        r=16, lora_alpha=32, lora_dropout=0.05, bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )

    # 4) Supervised fine-tuning. SFTTrainer applies the chat template automatically.
    sft_config = SFTConfig(
        output_dir=OUTPUT_DIR,
        num_train_epochs=3,
        per_device_train_batch_size=8,
        gradient_accumulation_steps=2,
        learning_rate=2e-4,
        logging_steps=10,
        bf16=True,
    )

    trainer = SFTTrainer(
        model=model,
        args=sft_config,
        train_dataset=dataset,
        peft_config=peft_config,
        processing_class=tokenizer,
    )
    trainer.train()

    # 5) Save just the LoRA adapter (a few MB). Optionally merge for a standalone model.
    trainer.save_model(OUTPUT_DIR)
    print(f"Saved LoRA adapter to {OUTPUT_DIR}/")
    print("Inference: load BASE_MODEL + this adapter with peft, or serve via vLLM/Ollama.")
    print("Then score it with the SAME held-out test set (data/finetune_test.jsonl) to")
    print("compare against the OpenAI fine-tune in the bake-off.")


if __name__ == "__main__":
    main()
