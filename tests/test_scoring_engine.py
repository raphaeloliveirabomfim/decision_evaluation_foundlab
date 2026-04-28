# =============================================================================
# test_scoring_engine.py
# FoundLab Decision Evaluation Lab
# =============================================================================

import pytest  
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.schemas import RiskRecord
from src.scoring_engine import calculate_risk_score, get_risk_score_bucket

# Fixtures
@pytest.fixture
def low_risk_record():
    """Registro de baixo risco, deve gerar score baixo e decisão 'approved'."""
    return RiskRecord(
        decision_id="test-low-001",
        client_type="pf",
        declared_income=5000.0,
        transaction_volume_30d=5000.0,
        document_inconsistency_score=0.05,  
        pep_flag=False,
        sanction_flag=False,
        adverse_media_score=0.02,           
        kyc_completeness_score=0.95,       
        historical_chargebacks=0,
        manual_review_label="approved"
    )


@pytest.fixture
def high_risk_record():
    """Registro de alto risco, deve gerar score alto e decisão 'rejected'."""
    return RiskRecord(
        decision_id="test-high-001",
        client_type="pj",
        declared_income=1000.0,
        transaction_volume_30d=800000.0,    
        document_inconsistency_score=0.90,  
        pep_flag=True,                      
        sanction_flag=False,
        adverse_media_score=0.85,           
        kyc_completeness_score=0.20,        
        historical_chargebacks=8,
        manual_review_label="rejected"
    )


@pytest.fixture
def sanctioned_record():
    """Registro com sanção — deve gerar score >= 100."""
    return RiskRecord(
        decision_id="test-sanction-001",
        client_type="pf",
        declared_income=10000.0,
        transaction_volume_30d=1000.0,
        document_inconsistency_score=0.10,  
        pep_flag=False,
        sanction_flag=True,                 
        adverse_media_score=0.10,
        kyc_completeness_score=0.90,
        historical_chargebacks=0,
        manual_review_label="rejected"
    )

# =============================================================================
# TESTES
# =============================================================================

# Teste 1: Score sempre entre 0 e 100
def test_score_always_between_0_and_100(low_risk_record, high_risk_record, sanctioned_record):
    """
    Score deve estar sempre no intervalo [0, 100].

    Teste com três perfis extremos:
    - Baixo risco (score esperado: baixo)
    - Alto risco (score esperado: alto)
    - Sancionado (sanction contribui 100 pts, score deve ser clamped em 100)
    """
    for record in [low_risk_record, high_risk_record, sanctioned_record]:
        score, _ = calculate_risk_score(record)

        assert 0.0 <= score <= 100.0, (
            f"Score fora do range [0, 100]: {score} para {record.decision_id}"
        )


# Tese 2: Score de sanção é sempre 100
def test_sanction_flag_produces_maximum_score(sanctioned_record):
    """
    sanction_flag=True contribui 100 pontos ao score.
    """
    score, rationale = calculate_risk_score(sanctioned_record)

    assert score == 100.0, f"Score de cliente sanctionado deveria ser 100, got {score}"

    # Verifica que o fator sanção está no rationale
    sanction_factors = [item for item in rationale if item.factor == "sanction_flag"]
    assert len(sanction_factors) > 0, "sanction_flag deve aparecer no rationale"
    assert sanction_factors[0].severity == "critical", "Severidade de sanção deve ser 'critical'"


# Teste 3: Score de baixo risco é realmente baixo
def test_low_risk_record_produces_low_score(low_risk_record):
    """
    Um registro com todos os indicadores de baixo risco deve gerar score < 40
    (threshold de 'approved').
    """
    score, _ = calculate_risk_score(low_risk_record)

    assert score < 40.0, (
        f"Score de baixo risco deveria ser < 40, got {score}"
    )


# Teste 4: Determinismo
def test_scoring_is_deterministic(high_risk_record):
    """
    O scoring engine é determinístico
    """
    score_1, _ = calculate_risk_score(high_risk_record)
    score_2, _ = calculate_risk_score(high_risk_record)
    score_3, _ = calculate_risk_score(high_risk_record)

    assert score_1 == score_2 == score_3, (
        f"Score não é determinístico: {score_1}, {score_2}, {score_3}"
    )


# Teste 5: Rationale
def test_rationale_contains_active_factors(high_risk_record):
    """
    O rationale deve conter os fatores que contribuíram para o score.
    """
    _, rationale = calculate_risk_score(high_risk_record)

    # Deve haver pelo menos um fator no rationale
    assert len(rationale) > 0, "Rationale não deve ser vazio para registro de alto risco"

    # Cada item de rationale deve ter campos preenchidos
    for item in rationale:
        assert item.factor, "factor não pode ser vazio"
        assert item.severity in ("low", "medium", "high", "critical"), (
            f"Severidade inválida: {item.severity}"
        )
        assert item.contribution >= 0.0, "contribution não pode ser negativa"
        assert item.explanation, "explanation não pode ser vazia"


# Teste 6: Risk score bucket
def test_risk_score_bucket_classification():
    """
    Verifica que get_risk_score_bucket() retorna os buckets corretos
    para scores em diferentes faixas.
    """
    # Cada tuple é (score, bucket_esperado)
    test_cases = [
        (5.0,   "low"),       # Baixo risco
        (25.0,  "medium"),    # Médio-baixo
        (50.0,  "high"),      # Médio-alto (faixa review)
        (80.0,  "critical"),  # Alto risco (faixa rejected)
        (100.0, "critical"),  # Score máximo
        (0.0,   "low"),       # Score mínimo
        (39.0,  "medium"),    # Limite superior de approved
        (70.0,  "critical"),  # Limite inferior de rejected
    ]

    for score, expected_bucket in test_cases:
        bucket = get_risk_score_bucket(score)
        assert bucket == expected_bucket, (
            f"Score {score}: esperado bucket '{expected_bucket}', got '{bucket}'"
        )


# Teste 7: PEP contribui exatamente 20 pontos
def test_pep_flag_contribution():
    """
    pep_flag=True deve contribuir exatamente 20 pontos ao score
    (conforme definido na política: pep_flag weight = 20).
    """
    # Registro sem PEP
    base_record = RiskRecord(
        decision_id="test-pep-base",
        client_type="pf",
        declared_income=5000.0,
        transaction_volume_30d=5000.0,
        document_inconsistency_score=0.0,
        pep_flag=False,                    # Sem PEP
        sanction_flag=False,
        adverse_media_score=0.0,
        kyc_completeness_score=0.8,
        historical_chargebacks=0,
    )

    # Registro idêntico mas com PEP
    pep_record = RiskRecord(
        decision_id="test-pep-active",
        client_type="pf",
        declared_income=5000.0,
        transaction_volume_30d=5000.0,
        document_inconsistency_score=0.0,
        pep_flag=True,                     # Com PEP
        sanction_flag=False,
        adverse_media_score=0.0,
        kyc_completeness_score=0.8,
        historical_chargebacks=0,
    )

    score_base, _ = calculate_risk_score(base_record)
    score_pep,  _ = calculate_risk_score(pep_record)

    # A diferença deve ser exatamente 20 pontos (o peso de pep_flag)
    diff = round(score_pep - score_base, 2)
    assert diff == 20.0, f"PEP deveria adicionar 20 pts, adicionou {diff}"


# Teste 8: Input inválido (score entre 0 e 1 nos campos normalizados)
def test_clamp_behavior_with_extreme_values():
    """
    Mesmo com valores extremos nos campos, o score deve permanecer em [0, 100].
    Testa o comportamento do clamp min(100, max(0, raw_score)).
    """
    extreme_record = RiskRecord(
        decision_id="test-extreme",
        client_type="pf",
        declared_income=999999.0,
        transaction_volume_30d=9999999.0,  # Muito acima do cap
        document_inconsistency_score=1.0,  # Máximo
        pep_flag=True,
        sanction_flag=True,                # Máximo (força score para 100)
        adverse_media_score=1.0,           # Máximo
        kyc_completeness_score=0.0,        # Mínimo
        historical_chargebacks=100,        # Muito acima do cap
    )

    score, _ = calculate_risk_score(extreme_record)

    # Com tudo no máximo, o score raw seria > 100.
    # O clamp deve garantir que o resultado seja exatamente 100.
    assert score == 100.0, f"Score com valores extremos deveria ser 100, got {score}"
    assert 0.0 <= score <= 100.0  # Redundante mas explícito
