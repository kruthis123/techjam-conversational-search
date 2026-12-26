from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from time import perf_counter

from starter.catalog import load_catalog
from starter.constraint_comparison import assess_candidate_constraints
from starter.dense_retrieval import DenseRetriever
from starter.dialogue import LIGHT_UNCERTAINTY, asked_attributes, select_question
from starter.eligibility import partition_candidate_eligibility
from starter.facet_retrieval import FacetRetriever
from starter.fusion import apply_candidate_budget, fuse_candidates
from starter.lexical_retrieval import LexicalRetriever
from starter.ranking import build_ranking_records, order_ranking_records
from starter.response import assemble_response
from starter.retrieval import build_retrieval_query
from starter.session_state import SessionStateStore


class Agent:
    """Fixed M1–M6 coordinator with label-free diagnostics[session_id].

    Stage timings include computation and diagnostic serialization overhead.
    """

    def __init__(self, catalog_path: str | Path = "data/catalog.jsonl") -> None:
        self.catalog = load_catalog(catalog_path)
        self.routes = {
            "lexical": LexicalRetriever(self.catalog),
            "facet": FacetRetriever(self.catalog),
            "svd_256": DenseRetriever(self.catalog, dimensions=256),
        }
        self.sessions = SessionStateStore()
        self.diagnostics: dict[str, list[dict]] = {}

    def reset(self, session_id: str, user_profile: dict) -> None:
        # Personalization is deferred; profile never enters intent or search.
        self.sessions.reset(session_id)
        self.diagnostics[session_id] = []

    def respond(
        self,
        session_id: str,
        user_message: str,
        turn: int,
        top_k: int,
    ) -> dict:
        if session_id not in self.diagnostics:
            raise RuntimeError("reset must be called before respond")
        history = self.diagnostics[session_id]
        diagnostic = {
            "turn": turn, "message": user_message, "timings": {},
            "error": None, "stagnation": False,
        }
        history.append(diagnostic)
        stage = "intent"
        started = perf_counter()

        def record(**evidence: object) -> None:
            nonlocal started
            diagnostic.update(evidence)
            diagnostic["timings"][stage] = perf_counter() - started
            started = perf_counter()

        try:
            state = self.sessions.receive(session_id, turn, user_message)
            record(
                active_claims=[asdict(claim) for claim in state.active_claims],
                unresolved=state.turns[-1].unresolved,
            )

            stage = "query"
            query = build_retrieval_query(state.active_claims)
            record(query=query)

            route_hits = {}
            diagnostic["route_hits"] = {}
            for name, retriever in self.routes.items():
                stage = name
                route_hits[name] = retriever.search(query, 100)
                diagnostic["route_hits"][name] = [asdict(hit) for hit in route_hits[name]]
                record()

            stage = "fusion"
            fused = fuse_candidates(route_hits)
            record(fused_ids=[candidate.parent_asin for candidate in fused])

            stage = "cutoff"
            candidates = apply_candidate_budget(fused, 300)
            record(cutoff_ids=[candidate.parent_asin for candidate in candidates])

            stage = "eligibility"
            assessed = tuple(
                assess_candidate_constraints(candidate, self.catalog[candidate.parent_asin], state.active_claims)
                for candidate in candidates
            )
            retained, excluded = partition_candidate_eligibility(assessed)
            record(
                eligibility=[asdict(result) for result in assessed],
                excluded_ids=[result.candidate.parent_asin for result in excluded],
            )

            stage = "ranking"
            ranked = order_ranking_records(build_ranking_records(
                retained, self.catalog, state.active_claims, LIGHT_UNCERTAINTY,
            ))
            record(ranking=[asdict(item) for item in ranked])

            stage = "question"
            decision = select_question(
                retained, self.catalog, state.active_claims, asked_attributes(state), turn,
            )
            record(question=asdict(decision))

            stage = "response"
            response = assemble_response(ranked, decision, self.catalog, turn)
            record(output=response, top_ten=[item["parent_asin"] for item in response["recommendations"]])

            stage = "pending_question"
            self.sessions.record_ask_attribute(session_id, response["ask_attribute"])
            record()
            diagnostic["stagnation"] = len(history) >= 3 and all(
                previous["error"] is None
                and previous.get("active_claims") == diagnostic["active_claims"]
                and previous.get("top_ten") == diagnostic["top_ten"]
                for previous in history[-3:]
            )
            return response
        except Exception as error:
            diagnostic["timings"][stage] = perf_counter() - started
            diagnostic["error"] = {
                "stage": stage, "type": type(error).__name__, "message": str(error),
            }
            raise
