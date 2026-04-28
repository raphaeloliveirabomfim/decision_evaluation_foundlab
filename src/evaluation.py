# =============================================================================
# evaluation.py
# FoundLab Decision Evaluation Lab
# =============================================================================

import os
import sys
import json
import pandas as pd
import numpy as np
from sklearn.metrics import (
    precision_score,      
    recall_score,        
    f1_score,             
    fbeta_score,          
    confusion_matrix,     
    classification_report 
)

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from .schemas import RiskRecord
from .decision_engine import make_decision
from .evidence_builder import build_evidence_object, save_evidence_sample

# =============================================================================
# FUNÇÃO: load_records_from_csv
# =============================================================================

def load_records_from_csv(csv_path: str) -> tuple[list[RiskRecord], list[str]]:
    """
    Carrega o dataset CSV e converte para lista de RiskRecord.

    Retorna:
        tuple com:
        - list[RiskRecord]: registros para processamento
        - list[str]: labels ground truth (manual_review_label)
    """
    df = pd.read_csv(csv_path)

    records = []
    labels = []

    for _, row in df.iterrows():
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
            manual_review_label=row['manual_review_label']
        )
        records.append(record)
        labels.append(row['manual_review_label'])

    return records, labels

# =============================================================================
# FUNÇÃO: compute_metrics
# =============================================================================

def compute_metrics(
    y_true: list[str],
    y_pred: list[str]
) -> dict:
    """
    Calcula todas as métricas de avaliação requeridas pelo desafio.
    
    Retorna:
        dict com todas as métricas calculadas
    """

    # Lista de classes na ordem canônica
    classes = ['approved', 'review', 'rejected']

    # Métricas clássicas de classificação
    # Precision weighted
    precision = precision_score(y_true, y_pred, labels=classes, average='weighted', zero_division=0)

    # Recall weighted
    recall = recall_score(y_true, y_pred, labels=classes, average='weighted', zero_division=0)

    # F1 weighted
    f1 = f1_score(y_true, y_pred, labels=classes, average='weighted', zero_division=0)

    # F2 (beta=2)
    f2 = fbeta_score(y_true, y_pred, beta=2, labels=classes, average='weighted', zero_division=0)

    # Métricas por classe 
    precision_per_class = precision_score(y_true, y_pred, labels=classes, average=None, zero_division=0)
    recall_per_class    = recall_score(y_true, y_pred, labels=classes, average=None, zero_division=0)
    f1_per_class        = f1_score(y_true, y_pred, labels=classes, average=None, zero_division=0)

    # Matriz de confusão
    cm = confusion_matrix(y_true, y_pred, labels=classes)

    # Converte para lista para serialização JSON
    cm_list = cm.tolist()

    # Taxas de decisão
    # Distribuição das decisões automáticas
    total = len(y_pred)
    approval_rate   = y_pred.count('approved') / total
    review_rate     = y_pred.count('review')   / total
    rejection_rate  = y_pred.count('rejected') / total

    # FALSE APPROVAL RATE e FALSE REJECTION RATE
    # Converte para arrays numpy para operações vetorizadas
    y_true_arr = np.array(y_true)
    y_pred_arr = np.array(y_pred)

    # Clientes que deveriam ser rejeitados
    should_be_rejected = (y_true_arr == 'rejected')
    n_should_reject = should_be_rejected.sum()

    if n_should_reject > 0:
        # Dos que deveriam ser rejeitados, quantos foram aprovados?
        false_approved = ((y_pred_arr == 'approved') & should_be_rejected).sum()
        false_approval_rate = false_approved / n_should_reject
    else:
        false_approval_rate = 0.0

    # Clientes que deveriam ser aprovados
    should_be_approved = (y_true_arr == 'approved')
    n_should_approve = should_be_approved.sum()

    if n_should_approve > 0:
        # Dos que deveriam ser aprovados, quantos foram rejeitados?
        false_rejected = ((y_pred_arr == 'rejected') & should_be_approved).sum()
        false_rejection_rate = false_rejected / n_should_approve
    else:
        false_rejection_rate = 0.0

    # Monta e retorna o dicionário de métricas
    return {
        # Métricas globais
        "precision_weighted": round(float(precision), 4),
        "recall_weighted":    round(float(recall),    4),
        "f1_weighted":        round(float(f1),        4),
        "f2_weighted":        round(float(f2),        4),

        # Métricas por classe
        "metrics_per_class": {
            cls: {
                "precision": round(float(precision_per_class[i]), 4),
                "recall":    round(float(recall_per_class[i]),    4),
                "f1":        round(float(f1_per_class[i]),        4),
            }
            for i, cls in enumerate(classes)
        },

        # Confusion matrix
        "confusion_matrix": {
            "labels": classes,
            "matrix": cm_list
        },

        # Taxas de decisão
        "approval_rate":   round(float(approval_rate),   4),
        "review_rate":     round(float(review_rate),     4),
        "rejection_rate":  round(float(rejection_rate),  4),

        # Taxas de erro do domínio
        "false_approval_rate":  round(float(false_approval_rate),  4),
        "false_rejection_rate": round(float(false_rejection_rate), 4),

        # Total de registros avaliados
        "total_records": total
    }

# =============================================================================
# FUNÇÃO PRINCIPAL: run_evaluation
# =============================================================================

def run_evaluation(
    csv_path: str,
    output_metrics_path: str,
    output_jsonl_path: str
) -> dict:
    """
    Executa o pipeline completo e calcula todas as métricas.

    Retorna:
        dict com todas as métricas calculadas
    """
    print("Carregando dataset...")
    records, y_true = load_records_from_csv(csv_path)
    print(f"  {len(records):,} registros carregados.")

    print("Executando pipeline de decisão...")
    y_pred = []
    evidences = []

    for i, record in enumerate(records):
        # Roda o pipeline de decisão
        result = make_decision(record)

        # Constrói o evidence object
        evidence = build_evidence_object(record, result)

        y_pred.append(result.decision)
        evidences.append(evidence)

        # Exibe progresso a cada 1000 registros
        if (i + 1) % 1000 == 0:
            print(f"  Processados: {i+1:,}/{len(records):,}")

    print("Calculando métricas...")
    metrics = compute_metrics(y_true, y_pred)

    # Salva métricas em JSON
    os.makedirs(os.path.dirname(output_metrics_path), exist_ok=True)
    with open(output_metrics_path, 'w', encoding='utf-8') as f:
        json.dump(metrics, f, indent=2, ensure_ascii=False)
    print(f"  Métricas salvas em: {output_metrics_path}")

    # Salva amostra de evidências em JSONL
    save_evidence_sample(evidences, output_jsonl_path, sample_size=100)
    print(f"  Evidências salvas em: {output_jsonl_path}")

    return metrics


# =============================================================================
# EXECUÇÃO COMO SCRIPT PRINCIPAL
# =============================================================================

def main():
    """
    Ponto de entrada: python -m src.evaluation
    """
    print("=" * 60)
    print("FoundLab Decision Evaluation Lab — Avaliação")
    print("=" * 60)

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    csv_path      = os.path.join(base_dir, 'data',    'synthetic_decisions.csv')
    metrics_path  = os.path.join(base_dir, 'reports', 'metrics.json')
    jsonl_path    = os.path.join(base_dir, 'reports', 'sample_evidence_objects.jsonl')

    if not os.path.exists(csv_path):
        print(f"\nERRO: Dataset não encontrado em {csv_path}")
        print("Execute primeiro: python -m src.generate_synthetic_data")
        return

    metrics = run_evaluation(csv_path, metrics_path, jsonl_path)

    # Exibe resumo no terminal
    print(f"\n{'='*60}")
    print("RESUMO DE MÉTRICAS")
    print(f"{'='*60}")
    print(f"  Precision (weighted): {metrics['precision_weighted']:.4f}")
    print(f"  Recall    (weighted): {metrics['recall_weighted']:.4f}")
    print(f"  F1        (weighted): {metrics['f1_weighted']:.4f}")
    print(f"  F2        (weighted): {metrics['f2_weighted']:.4f}")
    print(f"\n  Approval Rate  : {metrics['approval_rate']*100:.1f}%")
    print(f"  Review Rate    : {metrics['review_rate']*100:.1f}%")
    print(f"  Rejection Rate : {metrics['rejection_rate']*100:.1f}%")
    print(f"\n  False Approval Rate  : {metrics['false_approval_rate']*100:.2f}%")
    print(f"  False Rejection Rate : {metrics['false_rejection_rate']*100:.2f}%")

    print(f"\n  Confusion Matrix ({metrics['confusion_matrix']['labels']}):")
    for row in metrics['confusion_matrix']['matrix']:
        print(f"    {row}")

    print(f"\n Avaliação completa.")
    print("=" * 60)

    return metrics


if __name__ == '__main__':
    main()
