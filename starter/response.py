from __future__ import annotations

from typing import Mapping, Sequence

from starter.dialogue import DialogueDecision
from starter.ranking import RankingRecord


ALLOWED_ATTRIBUTES = (
    "category", "material", "color", "size", "style", "brand", "budget",
    "feature", "use_case", "other", None,
)


def validate_response(
    response: object,
    ranked: Sequence[RankingRecord],
    decision: DialogueDecision,
    catalog: Mapping[str, dict[str, object]],
    turn: int,
) -> None:
    """Validate the emitted baseline, raising for investigation without repair."""
    def invalid(reason: str) -> None:
        raise ValueError(f"Invalid response: {reason}; investigate and rerun.")

    if not isinstance(response, dict) or set(response) != {
        "message", "ask_attribute", "recommendations"
    }:
        invalid("expected exactly message, ask_attribute and recommendations")
    if not isinstance(response["message"], str):
        invalid("message must be a string")

    attribute = response["ask_attribute"]
    if attribute not in ALLOWED_ATTRIBUTES:
        invalid("ask_attribute must be an allowed attribute or null")
    if turn == 10 and attribute is not None:
        invalid("ask_attribute must be null on turn ten")
    expected_attribute = decision.ask_attribute if ranked else None
    if attribute != expected_attribute:
        invalid("ask_attribute does not preserve the dialogue decision")

    recommendations = response["recommendations"]
    if not isinstance(recommendations, list) or len(recommendations) > 10:
        invalid("recommendations must be a list of at most ten items")
    identities = []
    for item in recommendations:
        if not isinstance(item, dict) or set(item) != {"parent_asin"}:
            invalid("each recommendation must contain exactly parent_asin")
        asin = item["parent_asin"]
        if not isinstance(asin, str) or not asin or asin not in catalog:
            invalid("parent_asin must be a nonempty catalog identity")
        if asin in identities:
            invalid("duplicate parent_asin")
        identities.append(asin)
    if identities != [record.parent_asin for record in ranked[:10]]:
        invalid("recommendations must preserve the first ten ranked identities in order")


def assemble_response(
    ranked: Sequence[RankingRecord],
    decision: DialogueDecision,
    catalog: Mapping[str, dict[str, object]],
    turn: int,
) -> dict[str, object]:
    """Emit ordered plausible candidates without product claims or model usage."""
    response = {
        "message": "Here are some possible options." if ranked else "No suitable match found.",
        "ask_attribute": decision.ask_attribute if ranked else None,
        "recommendations": [
            {"parent_asin": record.parent_asin} for record in ranked[:10]
        ],
    }
    validate_response(response, ranked, decision, catalog, turn)
    return response
