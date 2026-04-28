# =============================================================================
# evidence_builder.py
# FoundLab Decision Evaluation Lab
# =============================================================================

import hashlib
import json
import os
from datetime import datetime, timezone

from .schemas import RiskRecord, DecisionResult, EvidenceObject
from .schemas import SCHEMA_VERSION, MODEL_TYPE, LEDGER_STATUS
from .scoring_engine import get_risk_score_bucket

def _canonical_json(obj: dict) -> str:
    """
    Serializa um dicionário para JSON canônico.
    Chaves ordenadas e sem espaços extras.
    """
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(',', ':'),
        ensure_ascii=False
    )


def _sha256(text: str) -> str:
    """
    Calcula o hash SHA-256 de uma string.
    """
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _sha256_file(filepath: str) -> str:
    """
    Calcula o hash SHA-256 do conteúdo de um arquivo.
    """
    with open(filepath, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def _record_to_canonical_dict(record: RiskRecord) -> dict:
    """
    Converte um RiskRecord em dicionário para hashing.
    manual_review_label é intencionalmente omitido.
    """
    return {
        "decision_id": record.decision_id,
        "client_type": record.client_type,
        "declared_income": record.declared_income,
        "transaction_volume_30d": record.transaction_volume_30d,
        "document_inconsistency_score": record.document_inconsistency_score,
        "pep_flag": record.pep_flag,
        "sanction_flag": record.sanction_flag,
        "adverse_media_score": record.adverse_media_score,
        "kyc_completeness_score": record.kyc_completeness_score,
        "historical_chargebacks": record.historical_chargebacks
    }


def _decision_result_to_canonical_dict(result: DecisionResult) -> dict:
    """
    Converte um DecisionResult em dicionário para hashing.
    """
    return {
        "decision_id": result.decision_id,
        "decision": result.decision,
        "risk_score": result.risk_score,
        "override_applied": result.override_applied,
        "override_reason": result.override_reason,
        "rationale": [
            {
                "factor": item.factor,
                "severity": item.severity,
                "contribution": item.contribution,
                "explanation": item.explanation
            }
            for item in result.rationale
        ]
    }


_SENSITIVE_FIELD_NAMES = {
    "declared_income",
    "transaction_volume_30d",
    "document_inconsistency_score",
    "adverse_media_score",
    "kyc_completeness_score",
    "historical_chargebacks",
    "pep_flag",
    "sanction_flag",
    "client_type",
    "manual_review_label"
}


def _has_raw_payload(evidence_dict: dict) -> bool:
    """
    Verifica se um evidence object contém campos de payload bruto.
    Retorna True se contiver (problema), False se estiver limpo (correto).
    """
    return bool(set(evidence_dict.keys()) & _SENSITIVE_FIELD_NAMES)


def build_evidence_object(
    record: RiskRecord,
    result: DecisionResult
) -> EvidenceObject:
    """
    Constrói o EvidenceObject para uma decisão.
    """
    input_dict = _record_to_canonical_dict(record)
    input_canonical = _canonical_json(input_dict)

    output_dict = _decision_result_to_canonical_dict(result)
    output_canonical = _canonical_json(output_dict)

    input_hash = _sha256(input_canonical)
    output_hash = _sha256(output_canonical)

    base_dir = os.path.dirname(os.path.abspath(__file__))
    policy_path = os.path.join(base_dir, '..', 'policies', 'risk_policy_v0.1.json')
    policy_hash = _sha256_file(policy_path)

    combined = f"{input_hash}|{output_hash}|{policy_hash}"
    final_hash = _sha256(combined)

    timestamp = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')

    return EvidenceObject(
        schema_version=SCHEMA_VERSION,
        decision_id=record.decision_id,
        timestamp_utc=timestamp,
        input_hash_sha256=input_hash,
        output_hash_sha256=output_hash,
        policy_snapshot_hash=policy_hash,
        final_hash=final_hash,
        decision=result.decision,
        risk_score_bucket=get_risk_score_bucket(result.risk_score),
        model_type=MODEL_TYPE,
        ledger_status=LEDGER_STATUS
    )


def evidence_to_dict(evidence: EvidenceObject) -> dict:
    """
    Converte um EvidenceObject em dicionário Python.
    """
    return {
        "schema_version": evidence.schema_version,
        "decision_id": evidence.decision_id,
        "timestamp_utc": evidence.timestamp_utc,
        "input_hash_sha256": evidence.input_hash_sha256,
        "output_hash_sha256": evidence.output_hash_sha256,
        "policy_snapshot_hash": evidence.policy_snapshot_hash,
        "final_hash": evidence.final_hash,
        "decision": evidence.decision,
        "risk_score_bucket": evidence.risk_score_bucket,
        "model_type": evidence.model_type,
        "ledger_status": evidence.ledger_status
    }


def save_evidence_sample(
    evidences: list[EvidenceObject],
    filepath: str,
    sample_size: int = 100
) -> None:
    """
    Salva uma amostra de evidence objects em formato JSONL.
    """
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    sample = evidences[:sample_size]
    with open(filepath, 'w', encoding='utf-8') as f:
        for evidence in sample:
            line = json.dumps(evidence_to_dict(evidence), ensure_ascii=False)
            f.write(line + '\n')


def load_evidence_from_dict(data: dict) -> EvidenceObject:
    """
    Reconstrói um EvidenceObject a partir de um dicionário.
    """
    return EvidenceObject(
        schema_version=data["schema_version"],
        decision_id=data["decision_id"],
        timestamp_utc=data["timestamp_utc"],
        input_hash_sha256=data["input_hash_sha256"],
        output_hash_sha256=data["output_hash_sha256"],
        policy_snapshot_hash=data["policy_snapshot_hash"],
        final_hash=data["final_hash"],
        decision=data["decision"],
        risk_score_bucket=data["risk_score_bucket"],
        model_type=data["model_type"],
        ledger_status=data["ledger_status"]
    )


compute_input_hash = lambda record: _sha256(_canonical_json(_record_to_canonical_dict(record)))
compute_output_hash = lambda result: _sha256(_canonical_json(_decision_result_to_canonical_dict(result)))
compute_policy_hash = lambda: _sha256_file(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'policies', 'risk_policy_v0.1.json')
)
compute_final_hash = lambda ih, oh, ph: _sha256(f"{ih}|{oh}|{ph}")
has_raw_payload = _has_raw_payload