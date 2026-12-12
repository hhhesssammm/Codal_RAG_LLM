"""A trial consumes a public question and a split index. No evaluator access."""

from time import monotonic
from types import SimpleNamespace
from codal_rag.egar.runtime import QuestionBudget, BudgetExceeded
from codal_rag.egar.adaptive import verify, merge, prioritize, key, GAPS
from codal_rag.extraction.context import pack
from codal_rag.extraction.atomic import SYSTEM, parse
from codal_rag.retrieval.scope import canonical


class Calls:
    def __init__(self, cfg, counter):
        self.cfg, self.counter = cfg, counter
        self.budget = QuestionBudget(
            SimpleNamespace(
                timeout_seconds=cfg.timeout, call_timeout_seconds=cfg.timeout
            )
        )
        self.rows = []
        self.cost = 0.0
        self.priced = cfg.input_price is not None and cfg.output_price is not None

    def invoke(self, client, system, user, stage):
        cfg = self.cfg
        if len(self.rows) >= cfg.max_calls:
            raise BudgetExceeded("call_limit")
        count = self.counter.chat(system, user)
        if cfg.cost_cap is not None:
            projected = (
                count * cfg.input_price + cfg.output_tokens * cfg.output_price
            ) / 1e6
            if projected + self.cost > cfg.cost_cap:
                raise BudgetExceeded("cost_limit")
        row = dict(
            stage=stage,
            input_tokens=count,
            basis=self.counter.basis,
            output_tokens=None,
        )
        self.rows.append(row)
        start = monotonic()
        try:
            result = self.budget.run(lambda: client.generate_json(system, user))
        finally:
            row["seconds"] = monotonic() - start
        usage = getattr(client, "last_usage", None) or {}
        if usage.get("prompt_tokens") is not None:
            row.update(input_tokens=usage["prompt_tokens"], basis="provider")
        row["output_tokens"] = usage.get("completion_tokens")
        if self.priced:
            self.cost += (
                row["input_tokens"] * cfg.input_price
                + (
                    row["output_tokens"]
                    if row["output_tokens"] is not None
                    else cfg.output_tokens
                )
                * cfg.output_price
            ) / 1e6
        if cfg.cost_cap is not None and self.cost > cfg.cost_cap:
            raise BudgetExceeded("cost_limit")
        return result

    def metrics(self):
        def total(k):
            return (
                sum(r[k] for r in self.rows)
                if all(r.get(k) is not None for r in self.rows)
                else None
            )

        return dict(
            latency_seconds=monotonic() - self.budget.started,
            llm_calls=len(self.rows),
            input_tokens=total("input_tokens"),
            output_tokens=total("output_tokens"),
            estimated_cost=self.cost
            if self.priced and total("output_tokens") is not None
            else None,
            generation_seconds=sum(
                r["seconds"] for r in self.rows if r["stage"] == "generation"
            ),
            verification_seconds=sum(
                r["seconds"] for r in self.rows if r["stage"] == "verification"
            ),
            calls=self.rows,
        )


def verification_prompt():
    from codal_rag.verification.semantic import JUDGE_PROMPT

    return JUDGE_PROMPT + "\nClassify each gap using category from " + ", ".join(GAPS)


def verifier_identity(cfg):
    from codal_rag.storage.json_io import digest

    if cfg.verifier and not cfg.verifier_revision.strip():
        raise ValueError("Separate verifier requires a revision")
    model = cfg.verifier or cfg.generator
    revision = cfg.verifier_revision if cfg.verifier else cfg.generator_revision
    return dict(
        model=model,
        revision=revision,
        shared=(model, revision) == (cfg.generator, cfg.generator_revision),
        prompt_hash=digest(verification_prompt()),
    )


class Reviewer:
    def __init__(self, calls, client):
        self.calls, self.client = calls, client

    def generate_json(self, system_prompt, user_prompt):
        return self.calls.invoke(
            self.client,
            verification_prompt(),
            user_prompt,
            "verification",
        )


def empty(status):
    return dict(status=status, answer="", claims=[])


def trial(question, method, corpus, generator, verifier, counter, *, user_scope=None):
    cfg = corpus.settings
    calls = Calls(cfg, counter)
    query = question["question_text"]
    trace = []
    result = dict(
        question_id=question["question_id"],
        method=method.id,
        iterations=trace,
        ranking=[],
        context=[],
    )
    answer = empty("system_failure")
    try:
        ranked, route = calls.budget.run(
            lambda: corpus.search(query, method, user_scope=user_scope)
        )
        result.update(ranking=ranked, retrieval=route)
        pool = ranked[: cfg.top_k]
        seen = {canonical(query)}
        candidates = len(ranked)
        for turn in range(1 + (cfg.rounds if method.adaptive else 0)):
            hits, dropped, prompt, counts = pack(query, pool, method, cfg, counter)
            step = dict(
                round=turn,
                selected=[key(h) for h in hits],
                dropped=dropped,
                tokens=counts,
                queries=[],
            )
            trace.append(step)
            result.update(context=hits)
            if not hits:
                result["stop"] = "context_budget" if pool else "no_hits"
                answer = empty("unverifiable" if pool else "insufficient_evidence")
                break
            raw = calls.invoke(generator, SYSTEM, prompt, "generation")
            step["raw"] = raw
            counts.update(
                total_input_tokens=calls.rows[-1]["input_tokens"],
                input_basis=calls.rows[-1]["basis"],
                output_tokens=calls.rows[-1]["output_tokens"],
            )
            answer = parse(raw, hits)
            if not method.verify:
                result["stop"] = "standard"
                break
            answer, review = verify(
                query, answer, hits, Reviewer(calls, verifier), corpus.documents
            )
            step["review"] = review
            if (
                answer["status"]
                in ("answerable", "contradictory_evidence", "ambiguous_query")
                or not method.adaptive
            ):
                result["stop"] = "verification"
                break
            if turn == cfg.rounds or len(calls.rows) + 2 > cfg.max_calls:
                result["stop"] = "round_or_call_limit"
                break
            additions = []
            for gap in review["missing_evidence_requirements"]:
                text = gap["query"]
                if not canonical(text) or canonical(text) in seen:
                    continue
                limit = min(cfg.top_k, cfg.max_candidates - candidates)
                if len(seen) - 1 >= cfg.max_queries or limit <= 0:
                    break
                seen.add(canonical(text))
                extra, detail = calls.budget.run(
                    lambda: corpus.search(
                        text, method, user_scope=user_scope, limit=limit
                    )
                )
                if len(extra) > limit:
                    raise ValueError("Supplementary budget exceeded")
                candidates += len(extra)
                step["queries"].append(dict(gap=gap, hits=extra, retrieval=detail))
                additions.extend(extra)
            merged, duplicates = merge(pool, additions)
            step["dropped"].extend(duplicates)
            new = {key(h) for h in merged} - {key(h) for h in pool}
            if not new:
                result["stop"] = "no_new_evidence_or_query_limit"
                break
            used = {eid for a in review["claims"] for eid in a["evidence_ids"]}
            pool = (
                prioritize(merged, new, used)
                if method.repack
                else sorted(merged, key=lambda h: h["rank"])
            )
        result.update(response=answer, candidate_count=candidates)
    except Exception as exc:
        result.update(
            response=empty("system_failure"),
            error_type=type(exc).__name__,
            stop="budget_or_timeout"
            if isinstance(exc, BudgetExceeded)
            else "service_or_validation_failure",
        )
    result["operational"] = calls.metrics()
    return result
