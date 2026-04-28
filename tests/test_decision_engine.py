# =============================================================================
# test_decision_engine.py
# FoundLab Decision Evaluation Lab
# =============================================================================

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.schemas import RiskRecord
from src.decision_engine import make_decision


def _make_record(**kwargs) -> RiskRecord:
    """Helper: cria um RiskRecord com valores padrão baixo-risco, substituindo os campos passados."""
    defaults = dict(
        decision_id="test-default",
        client_type="pf",
        declared_income=5000.0,
        transaction_volume_30d=5000.0,
        document_inconsistency_score=0.05,
        pep_flag=False,
        sanction_flag=False,
        adverse_media_score=0.05,
        kyc_completeness_score=0.90,
        historical_chargebacks=0,
    )
    defaults.update(kwargs)
    return RiskRecord(**defaults)


# Teste 1: Sanção força rejected independentemente do score
def test_sanction_always_rejected():
    """
    Override obrigatório: sanction_flag=True -> decisão DEVE ser 'rejected'.
    Teste com um cliente que teria score baixíssimo sem a sanção.
    """
    record = _make_record(
        decision_id="test-sanction-override",
        document_inconsistency_score=0.01,
        adverse_media_score=0.01,
        kyc_completeness_score=0.99,
        sanction_flag=True   # Sanção com todos os outros fatores ótimos
    )
    result = make_decision(record)

    assert result.decision == "rejected", (
        "Sanção deve forçar 'rejected' independente do score"
    )
    assert result.override_applied is True
    assert result.override_reason == "sanction_flag"


# Teste 2: Threshold approved (score 0–39)
def test_low_score_produces_approved():
    """Score no range 0–39 deve resultar em 'approved' (sem overrides)."""
    record = _make_record(
        decision_id="test-threshold-approved",
        document_inconsistency_score=0.0,
        adverse_media_score=0.0,
        transaction_volume_30d=100.0,
        historical_chargebacks=0,
        pep_flag=False,
        kyc_completeness_score=0.99,
    )
    result = make_decision(record)
    assert result.decision == "approved", f"Score {result.risk_score} deveria ser 'approved'"


# Teste 3: Threshold rejected (score 70–100)
def test_high_score_produces_rejected():
    """Score no range 70–100 deve resultar em 'rejected'."""
    record = _make_record(
        decision_id="test-threshold-rejected",
        document_inconsistency_score=0.90,
        adverse_media_score=0.85,
        transaction_volume_30d=600000.0,
        historical_chargebacks=9,
        pep_flag=True,
        kyc_completeness_score=0.80,
        sanction_flag=False
    )
    result = make_decision(record)
    assert result.decision == "rejected", f"Score {result.risk_score} deveria ser 'rejected'"


# Teste 4: KYC baixo eleva decisão para review no mínimo
def test_low_kyc_triggers_review_override():
    """
    kyc_completeness_score < 0.5 deve elevar a decisão para pelo menos 'review',
    mesmo que o score indicasse 'approved'.
    """
    record = _make_record(
        decision_id="test-kyc-override",
        document_inconsistency_score=0.01,
        adverse_media_score=0.01,
        kyc_completeness_score=0.30,  # Abaixo de 0.5 (deve acionar override)
    )
    result = make_decision(record)

    # Não pode ser 'approved' com KYC tão baixo
    assert result.decision in ("review", "rejected"), (
        f"KYC < 0.5 deve resultar em 'review' ou 'rejected', got '{result.decision}'"
    )
    assert result.override_applied is True


# Teste 5: DecisionResult tem todos os campos obrigatórios
def test_decision_result_has_required_fields():
    """O DecisionResult retornado deve ter todos os campos esperados."""
    record = _make_record(decision_id="test-fields")
    result = make_decision(record)

    assert result.decision_id == "test-fields"
    assert result.decision in ("approved", "review", "rejected")
    assert isinstance(result.risk_score, float)
    assert 0.0 <= result.risk_score <= 100.0
    assert isinstance(result.rationale, list)
    assert isinstance(result.override_applied, bool)


# Teste 6: Decisão é determinística
def test_decision_is_deterministic():
    """O mesmo RiskRecord deve sempre produzir a mesma decisão."""
    record = _make_record(
        decision_id="test-determinism",
        document_inconsistency_score=0.50,
        adverse_media_score=0.40,
    )
    results = [make_decision(record) for _ in range(5)]
    decisions = [r.decision for r in results]

    assert len(set(decisions)) == 1, (
        f"Decisão não é determinística: {decisions}"
    )
