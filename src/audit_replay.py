# =============================================================================
# audit_replay.py
# FoundLab Decision Evaluation Lab
# =============================================================================

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from .schemas import RiskRecord, DecisionResult, EvidenceObject, AuditResult
from .evidence_builder import (
    compute_input_hash,
    compute_output_hash,
    compute_policy_hash,
    compute_final_hash,
    has_raw_payload,
    evidence_to_dict,
    load_evidence_from_dict
)

# =============================================================================
# FUNÇÃO PRINCIPAL: audit_decision
# =============================================================================

def audit_decision(
    record: RiskRecord,
    result: DecisionResult,
    evidence: EvidenceObject
) -> AuditResult:
    """
    Audita a integridade de uma decisão verificando os hashes criptográficos.
    """
   # Dicionário que acumula o resultado
    checks = {}

    # Lista de razão da falha
    failure_reasons = []

    # Check 1: input_hash_sha256
    # Recalcula o hash do input e compara com o armazenado no evidence
    recalculated_input_hash = compute_input_hash(record)

    # Compara as duas strings de 64 chars
    checks['input_hash_valid'] = (recalculated_input_hash == evidence.input_hash_sha256)

    if not checks['input_hash_valid']:
        failure_reasons.append(
            f"INPUT HASH MISMATCH: "
            f"Expected {evidence.input_hash_sha256[:16]}... "
            f"Got {recalculated_input_hash[:16]}... "
            f"— Input data may have been tampered with."
        )

    # Check 2: output_hash_sha256
    # Recalcula o hash do output (decisão + rationale) e compara
    recalculated_output_hash = compute_output_hash(result)

    checks['output_hash_valid'] = (recalculated_output_hash == evidence.output_hash_sha256)

    if not checks['output_hash_valid']:
        failure_reasons.append(
            f"OUTPUT HASH MISMATCH: "
            f"Expected {evidence.output_hash_sha256[:16]}... "
            f"Got {recalculated_output_hash[:16]}... "
            f" Decision or rationale may have been tampered with."
        )

    # Check 3: final_hash
    # Recalcula o hash final combinando input_hash + output_hash + policy_hash
    recalculated_policy_hash = compute_policy_hash()
    recalculated_final_hash  = compute_final_hash(
        recalculated_input_hash,
        recalculated_output_hash,
        recalculated_policy_hash
    )

    checks['final_hash_valid'] = (recalculated_final_hash == evidence.final_hash)

    if not checks['final_hash_valid']:
        failure_reasons.append(
            f"FINAL HASH MISMATCH: "
            f"Expected {evidence.final_hash[:16]}... "
            f"Got {recalculated_final_hash[:16]}... "
            f" One or more components of the evidence chain are invalid."
        )

    # Check 4: Ausência de payload bruto no evidence object
    evidence_dict = evidence_to_dict(evidence)

    checks['no_raw_payload'] = not has_raw_payload(evidence_dict)

    if not checks['no_raw_payload']:
        failure_reasons.append(
            "RAW PAYLOAD DETECTED: Evidence object contains raw input fields. "
            "This violates the zero-persistence principle. "
            "Evidence objects must contain only hashes, never raw data."
        )

    # Check 5: Override de sanção
    # Se o cliente tem sanction_flag=True, a decisão deve ser "rejected".
    # Verifica tanto no record quanto no result.
    if record.sanction_flag:
        sanction_override_valid = (result.decision == "rejected")
        checks['sanction_override_valid'] = sanction_override_valid

        if not sanction_override_valid:
            failure_reasons.append(
                f"SANCTION OVERRIDE VIOLATION: "
                f"Client has sanction_flag=True but decision is '{result.decision}'. "
                f"Sanctioned clients MUST be rejected — this is a mandatory regulatory override."
            )
    else:
        checks['sanction_override_valid'] = True

    # Determinação do status final
    # "passed" somente se todos os checks passaram
    # "failed" se qualquer check falhou
    # all() retorna Ture se todos os valores são True
    all_passed = all(checks.values())
    audit_status = "passed" if all_passed else "failed"

    return AuditResult(
        decision_id=evidence.decision_id,
        audit_status=audit_status,
        checks=checks,
        failure_reasons=failure_reasons
    )

# =============================================================================
# Função: audit_from_files
# Carrega dados de arquivos e executa a auditoria 
# =============================================================================

def audit_from_files(
    csv_path: str,
    jsonl_path: str,
    decision_id: str = None
) -> list[AuditResult]:
    """
    Carrega o dataset CSV e o arquivo JSONL de evidências,
    e executa a auditoria para um ou todos os registros.

    Esta é a interface de alto nível do auditor — permite rodar
    diretamente do terminal:
        python -m src.audit_replay

    Parâmetros:
        csv_path:    caminho para synthetic_decisions.csv
        jsonl_path:  caminho para sample_evidence_objects.jsonl
        decision_id: se fornecido, audita apenas esse registro;
                     se None, audita todos os registros do JSONL

    Retorna:
        lista de AuditResult
    """
    import pandas as pd

    # Import local para evitar dependência circular
    from .scoring_engine import calculate_risk_score
    from .decision_engine import make_decision
    from .schemas import RiskRecord

    # Carrega o dataset CSV
    print(f"Carregando dataset: {csv_path}")
    df = pd.read_csv(csv_path)

    # Converte para dicionário indexado por decision_id para acesso rápido
    records_by_id = {row['decision_id']: row for _, row in df.iterrows()}

    # Carrega os evidence objects do JSONL
    print(f"Carregando evidências: {jsonl_path}")
    evidences = []
    with open(jsonl_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()  # Remove espaços/newlines
            if line:             # Ignora linhas vazias
                evidence_dict = json.loads(line)  # json.loads() = string -> dict
                evidences.append(load_evidence_from_dict(evidence_dict))

    # Filtra por decision_id se fornecido
    if decision_id:
        evidences = [e for e in evidences if e.decision_id == decision_id]
        if not evidences:
            print(f"AVISO: decision_id '{decision_id}' não encontrado no JSONL.")
            return []

    # Executa a auditoria para cada evidence
    results = []
    for evidence in evidences:
        # Busca os dados originais do registro pelo decision_id
        if evidence.decision_id not in records_by_id:
            print(f"AVISO: {evidence.decision_id} não encontrado no CSV. Pulando.")
            continue

        row = records_by_id[evidence.decision_id]

        # Reconstrói o RiskRecord a partir da linha do CSV
        record = RiskRecord(
            decision_id=row['decision_id'],
            client_type=row['client_type'],
            declared_income=float(row['declared_income']),
            transaction_volume_30d=float(row['transaction_volume_30d']),
            document_inconsistency_score=float(row['document_inconsistency_score']),
            pep_flag=bool(row['pep_flag']),
            sanction_flag=bool(row['sanction_flag']),
            adverse_media_score=float(row['adverse_media_score']),
            kyc_completeness_score=float(row['kyc_completeness_score']),
            historical_chargebacks=int(row['historical_chargebacks']),
            manual_review_label=row.get('manual_review_label')
        )

        # Recria o DecisionResult rodando o pipeline novamente
        decision_result = make_decision(record)

        # Executa a auditoria
        audit_result = audit_decision(record, decision_result, evidence)
        results.append(audit_result)

    return results

# =============================================================================
# EXECUÇÃO COMO SCRIPT PRINCIPAL
# =============================================================================

def main():
    """
    Ponto de entrada: python -m src.audit_replay
    """
    print("=" * 60)
    print("FoundLab Decision Evaluation Lab — Auditor Independente")
    print("=" * 60)

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    csv_path  = os.path.join(base_dir, 'data',    'synthetic_decisions.csv')
    jsonl_path = os.path.join(base_dir, 'reports', 'sample_evidence_objects.jsonl')

    # Verifica se os arquivos existem
    if not os.path.exists(csv_path):
        print(f"\nERRO: Dataset não encontrado em {csv_path}")
        print("Execute primeiro: python -m src.evaluation")
        return

    if not os.path.exists(jsonl_path):
        print(f"\nERRO: Evidências não encontradas em {jsonl_path}")
        print("Execute primeiro: python -m src.evaluation")
        return

    # Executa auditoria em todos os registros do JSONL
    results = audit_from_files(csv_path, jsonl_path)

    if not results:
        print("Nenhum resultado de auditoria gerado.")
        return

    # Exibe resultados
    passed = sum(1 for r in results if r.audit_status == "passed")
    failed = sum(1 for r in results if r.audit_status == "failed")

    print(f"\n{'='*60}")
    print(f"RESULTADO DA AUDITORIA")
    print(f"{'='*60}")
    print(f"Total auditado : {len(results)}")
    print(f"Passed         : {passed} ({passed/len(results)*100:.1f}%)")
    print(f"Failed         : {failed} ({failed/len(results)*100:.1f}%)")

    # Exibe detalhes dos primeiros 3 resultados
    print(f"\nAmostra de resultados:")
    for r in results[:3]:
        print(f"\n  decision_id  : {r.decision_id}")
        print(f"  audit_status : {r.audit_status.upper()}")
        print(f"  checks       : {r.checks}")
        if r.failure_reasons:
            for reason in r.failure_reasons:
                print(f"  FALHA: {reason}")

    # Exporta resultado completo como JSON
    output_path = os.path.join(base_dir, 'reports', 'audit_results.json')
    audit_output = [
        {
            "decision_id": r.decision_id,
            "audit_status": r.audit_status,
            "checks": r.checks,
            "failure_reasons": r.failure_reasons
        }
        for r in results
    ]

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(audit_output, f, indent=2, ensure_ascii=False)

    print(f"\n Resultados salvos em: {output_path}")
    print("=" * 60)


if __name__ == '__main__':
    main()