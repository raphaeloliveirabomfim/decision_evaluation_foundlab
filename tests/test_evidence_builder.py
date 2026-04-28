# =============================================================================
# test_evidence_builder.py
# FoundLab Decision Evaluation Lab
# =============================================================================

import pytest
import sys
import os
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.schemas import RiskRecord, EvidenceObject
from src.decision_engine import make_decision
from src.evidence_builder import (
    build_evidence_object,
    evidence_to_dict,
    compute_input_hash,
    compute_output_hash,
    compute_policy_hash,
    compute_final_hash,
    has_raw_payload,
    _SENSITIVE_FIELD_NAMES
)


def _make_record(**kwargs) -> RiskRecord:
    defaults = dict(
        decision_id="test-ev-001",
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


@pytest.fixture
def sample_record_and_result():
    """Fixture: retorna um par (RiskRecord, DecisionResult) para os testes."""
    record = _make_record()
    result = make_decision(record)
    return record, result


@pytest.fixture
def sample_evidence(sample_record_and_result):
    """Fixture: retorna um EvidenceObject gerado a partir do par record/result."""
    record, result = sample_record_and_result
    return build_evidence_object(record, result)


# Teste 1: Evidence object tem todos os campos obrigatórios do schema
def test_evidence_has_required_fields(sample_evidence):
    """
    O evidence object deve conter exatamente os campos definidos no desafio.
    Campos faltando comprometem a auditabilidade.
    """
    required_fields = [
        "schema_version", "decision_id", "timestamp_utc",
        "input_hash_sha256", "output_hash_sha256", "policy_snapshot_hash",
        "final_hash", "decision", "risk_score_bucket",
        "model_type", "ledger_status"
    ]
    evidence_dict = evidence_to_dict(sample_evidence)

    for field in required_fields:
        assert field in evidence_dict, f"Campo obrigatório ausente: '{field}'"
        assert evidence_dict[field] is not None, f"Campo '{field}' não pode ser None"
        assert evidence_dict[field] != "", f"Campo '{field}' não pode ser string vazia"


# Teste 2: Evidence object não contém payload sensível (raw data)
def test_evidence_has_no_raw_payload(sample_evidence):
    """
    Regra crítica: o evidence object não pode conter dados brutos de entrada.
    Isso violaria o princípio de zero-persistence.
    """
    evidence_dict = evidence_to_dict(sample_evidence)

    # has_raw_payload retorna True se encontrar campos sensíveis
    assert not has_raw_payload(evidence_dict), (
        f"Evidence object contém payload bruto. "
        f"Campos encontrados: {set(evidence_dict.keys()) & _SENSITIVE_FIELD_NAMES}"
    )

    # Verifica explicitamente que nenhum campo sensível está presente
    for sensitive_field in _SENSITIVE_FIELD_NAMES:
        assert sensitive_field not in evidence_dict, (
            f"Campo sensível '{sensitive_field}' não deveria estar no evidence object"
        )


# Teste 3: Hashes SHA-256 têm o formato correto (64 chars hexadecimais)
def test_hashes_have_correct_format(sample_evidence):
    """
    SHA-256 sempre produz exatamente 64 caracteres hexadecimais.
    Se o formato estiver errado, o hash foi calculado incorretamente.
    """
    hash_fields = [
        "input_hash_sha256",
        "output_hash_sha256",
        "policy_snapshot_hash",
        "final_hash"
    ]
    evidence_dict = evidence_to_dict(sample_evidence)

    for field in hash_fields:
        hash_value = evidence_dict[field]
        assert len(hash_value) == 64, (
            f"Hash '{field}' deveria ter 64 chars, tem {len(hash_value)}"
        )
        # Verifica que é hexadecimal válido (só 0-9 e a-f)
        assert all(c in "0123456789abcdef" for c in hash_value), (
            f"Hash '{field}' contém caracteres não-hexadecimais: {hash_value}"
        )


# Teste 4: Hashes são determinísticos
def test_hashes_are_deterministic(sample_record_and_result):
    """
    O mesmo input deve sempre produzir os mesmos hashes.
    Fundamental para auditabilidade.
    """
    record, result = sample_record_and_result

    evidence_1 = build_evidence_object(record, result)
    evidence_2 = build_evidence_object(record, result)

    assert evidence_1.input_hash_sha256  == evidence_2.input_hash_sha256
    assert evidence_1.output_hash_sha256 == evidence_2.output_hash_sha256
    assert evidence_1.policy_snapshot_hash == evidence_2.policy_snapshot_hash
    assert evidence_1.final_hash         == evidence_2.final_hash


# Teste 5: Mudança no input muda o input_hash
def test_input_change_invalidates_input_hash():
    """
    Se qualquer campo do RiskRecord mudar, o input_hash deve mudar.
    Isso é a propriedade "avalanche" do SHA-256.
    """
    record_original = _make_record(decision_id="test-hash-001", declared_income=5000.0)
    record_modified = _make_record(decision_id="test-hash-001", declared_income=5000.1)  # Mudança mínima

    hash_original = compute_input_hash(record_original)
    hash_modified = compute_input_hash(record_modified)

    assert hash_original != hash_modified, (
        "Mudança no input deve produzir hash diferente"
    )


# Teste 6: final_hash combina corretamente os três hashes
def test_final_hash_composition(sample_record_and_result):
    """
    O final_hash deve ser SHA-256(input_hash | output_hash | policy_hash).
    Verificamos que o cálculo está sendo feito corretamente.
    """
    record, result = sample_record_and_result
    evidence = build_evidence_object(record, result)

    # Recalcula o final_hash manualmente
    expected_final = compute_final_hash(
        evidence.input_hash_sha256,
        evidence.output_hash_sha256,
        evidence.policy_snapshot_hash
    )

    assert evidence.final_hash == expected_final, (
        "final_hash não corresponde ao SHA-256(input|output|policy)"
    )


# Teste 7: Policy snapshot hash é consistente com o arquivo de política
def test_policy_snapshot_hash_matches_policy_file():
    """
    O policy_snapshot_hash deve ser calculado a partir do arquivo
    policies/risk_policy_v0.1.json.
    Verifica que o hash é o mesmo em duas chamadas.
    """
    hash_1 = compute_policy_hash()
    hash_2 = compute_policy_hash()

    assert hash_1 == hash_2, "Policy hash deve ser determinístico"
    assert len(hash_1) == 64, "Policy hash deve ter 64 chars (SHA-256)"


# Teste 8: schema_version está correto
def test_evidence_schema_version(sample_evidence):
    """O schema_version deve corresponder ao valor definido em schemas.py."""
    from src.schemas import SCHEMA_VERSION
    assert sample_evidence.schema_version == SCHEMA_VERSION
