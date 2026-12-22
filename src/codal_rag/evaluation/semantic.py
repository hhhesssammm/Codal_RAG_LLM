"""Optional embedding similarity, never a factual entailment judgment."""

import numpy as np


class SemanticEvaluator:
    def __init__(
        self,
        model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        *,
        enabled: bool = False,
        model=None,
    ):
        self.model_name = model_name
        self.model = model
        self.reason = None
        if model is None and enabled:
            try:
                from sentence_transformers import SentenceTransformer

                self.model = SentenceTransformer(model_name)
            except Exception:
                self.reason = "Semantic model unavailable; install models extra and cache the specified model"
        elif model is None:
            self.reason = "Semantic evaluation disabled"
        self.available = self.model is not None

    def similarity(self, text_a: str, text_b: str) -> float | None:
        if not self.available:
            return None
        vectors = np.asarray(
            self.model.encode([text_a, text_b], normalize_embeddings=True)
        )
        score = float(np.dot(vectors[0], vectors[1]))
        if not np.isfinite(score):
            raise ValueError("Semantic model returned a non-finite score")
        return float(np.clip(score, -1, 1))

    def best_similarity(
        self, expected_answer: str, candidate_answers: list[str]
    ) -> dict:
        if not self.available:
            return {"score": None, "best_answer": None}
        if not candidate_answers:
            return {"score": 0.0, "best_answer": None}
        scored = [
            (self.similarity(expected_answer, answer), answer)
            for answer in candidate_answers
        ]
        score, answer = max(scored, key=lambda item: item[0])
        return {"score": score, "best_answer": answer}

    @classmethod
    def pinned_local(cls):
        """Optional research interface. Never called by the Phase 04 commands or UI."""
        from codal_rag.evaluation.standard import policy
        from sentence_transformers import SentenceTransformer

        cfg = policy()["semantic"]
        model = SentenceTransformer(
            cfg["model"],
            revision=cfg["revision"],
            local_files_only=True,
            trust_remote_code=False,
            device="cpu",
        )
        evaluator = cls(cfg["model"], model=model)
        evaluator.revision = cfg["revision"]
        return evaluator

    def untruncated_similarity(self, reference, prediction):
        """Use a pinned local model only. Long or empty answers are unavailable."""
        from codal_rag.evaluation.standard import policy

        cfg = policy()["semantic"]
        if not self.available or not reference.strip() or not prediction.strip():
            return None
        if (
            self.model_name != cfg["model"]
            or getattr(self, "revision", None) != cfg["revision"]
        ):
            raise ValueError("Semantic evaluator revision mismatch")
        if any(
            len(
                self.model.tokenizer.encode(
                    x, add_special_tokens=True, truncation=False
                )
            )
            > self.model.max_seq_length
            for x in (reference, prediction)
        ):
            return None
        return self.similarity(reference, prediction)
