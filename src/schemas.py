# =============================================================================
# schemas.py
# FoundLab Decision Evaluation Lab
# =============================================================================

# Este arquivo define as estruturas de dados usadas em todo o projeto.
from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime

@dataclass
class RiskRecord:
    """
    Representa os dados de entrada de um cliente.
    É o que entra no pipeline de decisão.
    """
    decision_id: str
    client_type: str
    declared_income: float
    transaction_volume_30d: float
    document_inconsistency_score: float
    pep_flag: bool
    sanction_flag: bool
    adverse_media_score: float
    kyc_completeness_score: float
    historical_chargebacks: int
    manual_review_label: Optional[str] = None

@dataclass
class RationaleItem:
    """
    Um fator individual dentro da explicação de uma decisão.
    """
    factor: str
    severity: str
    contribution: float
    explanation: str

@dataclass
class DecisionResult:
    """
    O resultado completo de uma decisão.
    Contém o score, a decisão final e a lista de fatores explicativos.
    """
    decision_id: str
    decision: str
    risk_score: float
    rationale: List[RationaleItem] = field(default_factory=list)
    override_applied: bool = False
    override_reason: Optional[str] = None

@dataclass
class EvidenceObject:
    """
    O objeto de evidência criptográfica de uma decisão.
    Prova que a decisão aconteceu daquele jeito, naquele momento,
    sem armazenar os dados sensíveis originais.
    """
    schema_version: str
    decision_id: str
    timestamp_utc: str
    input_hash_sha256: str
    output_hash_sha256: str
    policy_snapshot_hash: str
    final_hash: str
    decision: str
    risk_score_bucket: str
    model_type: str
    ledger_status: str

@dataclass
class AuditResult:
    """
    O resultado da auditoria independente de uma decisão.
    """
    decision_id: str
    audit_status: str
    checks: dict
    failure_reasons: List[str] = field(default_factory=list)

# Constantes do projeto
SCHEMA_VERSION = "foundlab.decision_evidence.v0.1"
MODEL_TYPE = "deterministic_rules_v0"
LEDGER_STATUS = "simulated"

THRESHOLD_APPROVED_MAX = 39
THRESHOLD_REVIEW_MIN   = 40
THRESHOLD_REVIEW_MAX   = 69
THRESHOLD_REJECTED_MIN = 70
    