# =============================================================================
# decision_engine.py
# FoundLab Decision Evaluation Lab
# =============================================================================

import json
import os
from typing import Optional

from .schemas import (
    RiskRecord,
    DecisionResult,
    RationaleItem,
    THRESHOLD_APPROVED_MAX,
    THRESHOLD_REJECTED_MIN
)
from .scoring_engine import calculate_risk_score, get_risk_score_bucket

def _load_policy() -> dict:
    """Carrega a política de risco do arquivo JSON."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    policy_path = os.path.join(base_dir, '..', 'policies', 'risk_policy_v0.1.json')
    with open(policy_path, 'r', encoding='utf-8') as f:
        return json.load(f)


_POLICY = _load_policy()

def make_decision(record: RiskRecord) -> DecisionResult:
    """
    Executa o pipeline completo de decisão para um RiskRecord.
    """
    risk_score, rationale_items = calculate_risk_score(record)

    override_applied = False
    override_reason: Optional[str] = None

    # Override 1: Sanção — rejeição imediata e incondicional
    if record.sanction_flag:
        final_decision = "rejected"
        override_applied = True
        override_reason = "sanction_flag"
        rationale_items.append(RationaleItem(
            factor="sanction_override",
            severity="critical",
            contribution=0.0,
            explanation=(
                "MANDATORY OVERRIDE: Client appears on a sanctions list. "
                "Decision is forced to rejected regardless of score."
            )
        ))

    # Override 2: KYC incompleto
    elif record.kyc_completeness_score < _POLICY['kyc_override_threshold']:
        if risk_score >= THRESHOLD_REJECTED_MIN:
            final_decision = "rejected"
        else:
            final_decision = "review"
        override_applied = True
        override_reason = "kyc_completeness_below_threshold"
        rationale_items.append(RationaleItem(
            factor="kyc_override",
            severity="medium",
            contribution=0.0,
            explanation=(
                f"KYC OVERRIDE: KYC completeness ({record.kyc_completeness_score:.2f}) "
                f"is below the minimum threshold. "
                f"Decision elevated to at least review."
            )
        ))

    # Sem override: aplica thresholds normais
    else:
        if risk_score <= THRESHOLD_APPROVED_MAX:
            final_decision = "approved"
        elif risk_score < THRESHOLD_REJECTED_MIN:
            final_decision = "review"
        else:
            final_decision = "rejected"

    return DecisionResult(
        decision_id=record.decision_id,
        decision=final_decision,
        risk_score=risk_score,
        rationale=rationale_items,
        override_applied=override_applied,
        override_reason=override_reason
    )

def process_batch(records: list[RiskRecord]) -> list[DecisionResult]:
    """
    Processa uma lista de RiskRecords e retorna uma lista de DecisionResults.
    """
    return [make_decision(record) for record in records]