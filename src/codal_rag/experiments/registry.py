from dataclasses import dataclass, asdict
from codal_rag.storage.json_io import digest


@dataclass(frozen=True)
class Method:
    id: str
    boundary: str = "fixed"
    retrieval: str = "hybrid"
    metadata: str = "none"
    rerank: bool = False
    route: bool = False
    verify: bool = False
    adaptive: bool = False
    repack: bool = False
    heading: bool = True
    version: str = "1.0"

    def manifest(self, settings):
        stages = [self.boundary, self.metadata, self.retrieval]
        if self.route:
            stages.insert(2, "route")
        stages.extend(
            k for k in ("rerank", "verify", "adaptive", "repack") if getattr(self, k)
        )
        return dict(
            method=asdict(self),
            stages=stages,
            settings=asdict(settings),
            settings_hash=digest(asdict(settings)),
        )


PROFILES = {
    "intfloat/multilingual-e5-base": ("query: ", "passage: ", 512),
    "BAAI/bge-m3": ("", "", 8192),
}


@dataclass(frozen=True)
class Settings:
    version: str = "v4.0"
    embedding: str = "intfloat/multilingual-e5-base"
    embedding_revision: str = ""
    device: str = "cpu"
    generator: str = "Qwen/Qwen2.5-7B-Instruct"
    generator_revision: str = ""
    tokenizer: str = ""
    tokenizer_revision: str = ""
    reranker: str = "jinaai/jina-reranker-v2-base-multilingual"
    reranker_revision: str = ""
    trust_reviewed_reranker_code: bool = False
    verifier: str = ""
    verifier_revision: str = ""
    judge: str = ""
    judge_revision: str = ""
    chunk_tokens: int = 480
    metadata_reserve: int = 96
    overlap: int = 64
    top_k: int = 5
    candidate_k: int = 50
    rrf_k: int = 60
    evidence_tokens: int = 4096
    input_tokens: int = 8192
    output_tokens: int = 1500
    repeats: int = 1
    seed: int = 42
    retries: int = 0
    rounds: int = 2
    max_queries: int = 4
    max_candidates: int = 40
    max_calls: int = 6
    timeout: float = 120
    cost_cap: float | None = None
    input_price: float | None = None
    output_price: float | None = None
    estimate_tokens: bool = False
    smoke: bool = False

    def __post_init__(self):
        import math

        for key, value in asdict(self).items():
            default = self.__dataclass_fields__[key].default
            if default is None or type(default) is float:
                if value is None and default is None:
                    continue
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise ValueError("Non-finite or invalid " + key)
            elif type(value) is not type(default):
                raise ValueError("Invalid type for " + key)
        if self.verifier and not self.verifier_revision.strip():
            raise ValueError("Explicit verifier needs a pinned revision")
        fixture = self.smoke and self.embedding == "smoke-hash-v1"
        if not fixture and self.embedding not in PROFILES:
            raise ValueError("Unknown embedding profile")
        if (
            not 0 <= self.overlap < self.chunk_tokens - self.metadata_reserve
            or self.metadata_reserve < 0
            or self.chunk_tokens > (512 if fixture else PROFILES[self.embedding][2])
        ):
            raise ValueError("Invalid shared chunk limit")
        if (
            not 0 < self.top_k <= 30
            or self.candidate_k < max(10, self.top_k)
            or self.max_candidates < max(10, self.top_k)
        ):
            raise ValueError("Invalid retrieval budget")
        if (
            min(
                self.repeats,
                self.rrf_k,
                self.input_tokens,
                self.evidence_tokens,
                self.timeout,
                self.output_tokens,
                self.max_calls,
            )
            < 1
            or min(self.retries, self.rounds, self.max_queries) < 0
        ):
            raise ValueError("Invalid experiment limits")
        if self.cost_cap is not None and (
            self.input_price is None or self.output_price is None or self.cost_cap < 0
        ):
            raise ValueError("Cost limit requires prices")
        if any(v is not None and v < 0 for v in (self.input_price, self.output_price)):
            raise ValueError("Negative price")

    @property
    def effective_tokenizer(self) -> tuple[str, str]:
        return (
            self.tokenizer or self.generator,
            self.tokenizer_revision or self.generator_revision,
        )

    def profile(self):
        q, p, limit = (
            ("", "", 512)
            if self.smoke and self.embedding == "smoke-hash-v1"
            else PROFILES[self.embedding]
        )
        return dict(
            model=self.embedding,
            tokenizer=self.embedding,
            revision=self.embedding_revision,
            device=self.device,
            query_prefix=q,
            passage_prefix=p,
            normalize=True,
            maximum_sequence_length=limit,
        )


def proposed(name, **changes):
    return Method(name, boundary="structure", metadata="structural", **changes)


REGISTRY = {
    m.id: m
    for m in [
        Method("B1", retrieval="dense"),
        Method("B2"),
        Method("B3", rerank=True),
        Method("B4", rerank=True, route=True),
        Method("B5", metadata="semantic"),
        Method("B6", metadata="structural"),
        proposed("P1", retrieval="dense"),
        proposed("P2"),
        proposed("A1", heading=False),
        proposed("E0"),
        proposed("E1", verify=True),
        proposed("E2", verify=True, adaptive=True),
        proposed("E3", verify=True, adaptive=True, repack=True),
    ]
}
PRIMARY = tuple(k for k in REGISTRY if not k.startswith("E"))
COMPARISONS = (
    ("B2", "P2"),
    ("B1", "B2"),
    ("B2", "B3"),
    ("B3", "B4"),
    ("B2", "B5"),
    ("B2", "B6"),
    ("P1", "P2"),
    ("B6", "P2"),
    ("A1", "P2"),
    ("B3", "P2"),
    ("B4", "P2"),
    ("B5", "P2"),
    ("E0", "E1"),
    ("E1", "E2"),
    ("E2", "E3"),
)
