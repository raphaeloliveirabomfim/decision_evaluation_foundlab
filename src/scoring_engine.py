# =============================================================================
# scoring_engine.py
# FoundLab Decision Evaluation Lab
# =============================================================================

import json
import os
from .schemas import RiskRecord, RationaleItem

def _load_policy() -> dict:
    """Carrega o arquivo de política risk_policy_v0.1.json."""
    base_dir = os.path.dirname(os.path.abspath(__file__))
    policy_path = os.path.join(base_dir, '..', 'policies', 'risk_policy_v0.1.json')
    with open(policy_path, 'r', encoding='utf-8') as f:
        return json.load(f)


_POLICY = _load_policy()
_WEIGHTS = _POLICY['weights']
_NORM = _POLICY['normalization']


def _normalize_transaction_volume(volume: float) -> float:
    """
    Normaliza o volume transacional para o intervalo [0.0, 1.0].
    """
    cap = _NORM['transaction_volume_cap']
    return min(max(volume, 0), cap) / cap


def _normalize_chargebacks(chargebacks: int) -> float:
    """
    Normaliza o número de chargebacks para o intervalo [0.0, 1.0].
    """
    cap = _NORM['chargeback_cap']
    return min(max(chargebacks, 0), cap) / cap


def _get_severity(contribution: float) -> str:
    """
    Classifica a severidade de um fator com base na sua contribuição.
    """
    if contribution >= 20:
        return "critical"
    elif contribution >= 10:
        return "high"
    elif contribution >= 5:
        return "medium"
    else:
        return "low"


def calculate_risk_score(record: RiskRecord) -> tuple[float, list[RationaleItem]]:
    """
    Calcula o score de risco de um RiskRecord e gera o rationale.
    """
    rationale_items = []

    # Fator 1: Inconsistência Documental (peso 30)
    doc_contribution = record.document_inconsistency_score * _WEIGHTS['document_inconsistency_score']
    if doc_contribution > 0.1:
        rationale_items.append(RationaleItem(
            factor="document_inconsistency_score",
            severity=_get_severity(doc_contribution),
            contribution=round(doc_contribution, 2),
            explanation=(
                f"Document inconsistency score of {record.document_inconsistency_score:.2f} "
                f"materially increased the risk score."
            )
        ))

    # Fator 2: Mídia Adversa (peso 20)
    media_contribution = record.adverse_media_score * _WEIGHTS['adverse_media_score']
    if media_contribution > 0.1:
        rationale_items.append(RationaleItem(
            factor="adverse_media_score",
            severity=_get_severity(media_contribution),
            contribution=round(media_contribution, 2),
            explanation=(
                f"Adverse media score of {record.adverse_media_score:.2f} "
                f"indicates negative news exposure or reputational risk."
            )
        ))

    # Fator 3: Risco Transacional (peso 15)
    transaction_normalized = _normalize_transaction_volume(record.transaction_volume_30d)
    transaction_contribution = transaction_normalized * _WEIGHTS['transaction_risk']
    if transaction_contribution > 0.1:
        rationale_items.append(RationaleItem(
            factor="transaction_volume_30d",
            severity=_get_severity(transaction_contribution),
            contribution=round(transaction_contribution, 2),
            explanation=(
                f"Transaction volume of {record.transaction_volume_30d:,.2f} in 30 days "
                f"indicates elevated transactional activity."
            )
        ))

    # Fator 4: Chargebacks (peso 15)
    chargeback_normalized = _normalize_chargebacks(record.historical_chargebacks)
    chargeback_contribution = chargeback_normalized * _WEIGHTS['chargeback_risk']
    if chargeback_contribution > 0.1:
        rationale_items.append(RationaleItem(
            factor="historical_chargebacks",
            severity=_get_severity(chargeback_contribution),
            contribution=round(chargeback_contribution, 2),
            explanation=(
                f"{record.historical_chargebacks} historical chargeback(s) detected. "
                f"Chargebacks indicate fraudulent or disputed transactions."
            )
        ))

    # Fator 5: PEP (peso 20 fixo)
    pep_contribution = _WEIGHTS['pep_flag'] if record.pep_flag else 0
    if pep_contribution > 0:
        rationale_items.append(RationaleItem(
            factor="pep_flag",
            severity="medium",
            contribution=float(pep_contribution),
            explanation=(
                "Client is classified as a Politically Exposed Person (PEP). "
                "Regulations require enhanced due diligence."
            )
        ))

    # Fator 6: Sanção (peso 100 fixo)
    sanction_contribution = _WEIGHTS['sanction_flag'] if record.sanction_flag else 0
    if sanction_contribution > 0:
        rationale_items.append(RationaleItem(
            factor="sanction_flag",
            severity="critical",
            contribution=float(sanction_contribution),
            explanation=(
                "Client appears on a sanctions list. "
                "This is a mandatory rejection trigger."
            )
        ))

    # Fator 7: KYC
    kyc_threshold = _POLICY['kyc_override_threshold']
    if record.kyc_completeness_score < kyc_threshold:
        kyc_penalty = (kyc_threshold - record.kyc_completeness_score) * 10
        rationale_items.append(RationaleItem(
            factor="kyc_completeness_score",
            severity="medium",
            contribution=round(kyc_penalty, 2),
            explanation=(
                f"KYC completeness of {record.kyc_completeness_score:.2f} is below "
                f"the minimum threshold of {kyc_threshold}. "
                f"Incomplete KYC may trigger a mandatory override."
            )
        ))
    else:
        rationale_items.append(RationaleItem(
            factor="kyc_completeness_score",
            severity="low",
            contribution=0.0,
            explanation=(
                f"KYC completeness of {record.kyc_completeness_score:.2f} meets "
                f"the minimum threshold. No KYC override triggered."
            )
        ))

    # Cálculo final do score
    raw_score = (
        doc_contribution
        + media_contribution
        + transaction_contribution
        + chargeback_contribution
        + pep_contribution
        + sanction_contribution
    )

    final_score = min(100.0, max(0.0, raw_score))
    return round(final_score, 2), rationale_items


def get_risk_score_bucket(score: float) -> str:
    """
    Converte o score numérico em um bucket de risco textual.
    Usado no evidence object — não armazenamos o score exato.
    """
    if score >= 70:
        return "critical"
    elif score >= 40:
        return "high"
    elif score >= 20:
        return "medium"
    else:
        return "low"