"""Measure rendered messages separately from provider billing."""

from typing import Protocol


class TokenCounter(Protocol):
    basis: str

    def __call__(self, text: str) -> int: ...
    def chat(self, system: str, user: str) -> int: ...


class Estimate:
    basis = "estimated_utf8_bytes"

    def __call__(self, text):
        return len(text.encode("utf-8"))

    def chat(self, system, user):
        return self(system + user)


class ModelCounter:
    basis = "model_tokenizer"

    def __init__(self, tokenizer):
        self.tokenizer = tokenizer

    def __call__(self, text):
        return len(self.tokenizer.encode(text, add_special_tokens=False))

    def chat(self, system, user):
        return len(
            self.tokenizer.apply_chat_template(
                [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                tokenize=True,
                add_generation_prompt=True,
            )
        )


def measure(
    counter: TokenCounter, system, question, evidence, metadata, user, usage=None
):
    usage = usage or {}
    return {
        "counter": counter.basis,
        "system_prompt_tokens": counter(system),
        "question_tokens": counter(question),
        "evidence_tokens": counter(evidence),
        "metadata_tokens": counter(metadata),
        "rendered_input_tokens": counter.chat(system, user),
        "total_input_tokens": usage.get("prompt_tokens")
        if usage.get("prompt_tokens") is not None
        else counter.chat(system, user),
        "input_basis": "provider"
        if usage.get("prompt_tokens") is not None
        else counter.basis,
        "output_tokens": usage.get("completion_tokens"),
    }
