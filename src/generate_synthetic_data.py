# =============================================================================
# generate_synthetic_data.py
# FoundLab Decision Evaluation Lab
# =============================================================================

import uuid       # Para gerar UUIDs únicos como decision_id
import numpy as np  # Para geração de números aleatórios com distribuições
import pandas as pd  # Para criar e salvar o DataFrame como CSV
import os
import sys

# Adiciona o diretório raiz ao path para permitir imports relativos
# quando rodado como script standalone (python -m src.generate_synthetic_data)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# =============================================================================
# CONSTANTES DE GERAÇÃO
# =============================================================================

# Seed fixa para reprodutibilidade.
RANDOM_SEED = 42  

# Total de registros a gerar
N_RECORDS = 10_000  # 10.000 registros 

# Proporções aproximadas de cada perfil de cliente
PROP_HIGH_RISK    = 0.10  # 10% -> clientes de alto risco (candidatos a rejected)
PROP_SANCTIONED   = 0.03  # 3%  -> clientes com sanção (rejected obrigatório)
PROP_PEP          = 0.08  # 8%  -> Pessoas Politicamente Expostas
PROP_MEDIUM_RISK  = 0.25  # 25% -> risco médio (candidatos a review)
# O restante (~54%) será de baixo risco (aprovados)


# =============================================================================
# FUNÇÃO PRINCIPAL DE GERAÇÃO
# =============================================================================

def generate_synthetic_data(n: int = N_RECORDS, seed: int = RANDOM_SEED) -> pd.DataFrame:
    """
    Gera um DataFrame com n registros sintéticos de risco.

    Estratégia de geração:
    Em vez de gerar tudo de forma puramente aleatória (o que produziria
    uma distribuição uniforme pouco realista), fiz a geração por "perfis":

    - Perfil HIGH_RISK: inconsistência alta, mídia adversa alta, chargebacks altos;
    - Perfil SANCTIONED: sanction_flag=True, risco crítico;
    - Perfil PEP: pep_flag=True, com variação nos demais fatores;
    - Perfil MEDIUM_RISK: valores médios nos fatores;
    - Perfil LOW_RISK (maioria): valores baixos, KYC completo;

    Isso garante que o dataset tenha diversidade realista e que as métricas
    de avaliação sejam significativas.

    Parâmetros:
        n: número de registros a gerar
        seed: seed para reprodutibilidade

    Retorna:
        pd.DataFrame com os campos definidos no desafio
    """

    # Inicializa o gerador de números aleatórios com a seed fixa
    rng = np.random.default_rng(seed)

    # -------------------------------------------------------------------------
    # Determinar o perfil de cada registro
    # -------------------------------------------------------------------------

    # Calcula quantos registros de cada perfil gerar
    n_sanctioned  = int(n * PROP_SANCTIONED)   # ~300
    n_high_risk   = int(n * PROP_HIGH_RISK)    # ~1000
    n_pep         = int(n * PROP_PEP)          # ~800
    n_medium_risk = int(n * PROP_MEDIUM_RISK)  # ~2500
    # O restante é low risk
    n_low_risk = n - n_sanctioned - n_high_risk - n_pep - n_medium_risk

    # -------------------------------------------------------------------------
    # Gerar campos comuns para todos os registros
    # -------------------------------------------------------------------------

    # Lista de UUIDs únicos — decision_id de cada registro
    decision_ids = [str(uuid.uuid4()) for _ in range(n)]

    # client_type: 70% pessoa física (pf), 30% pessoa jurídica (pj)
    client_types = rng.choice(
        ['pf', 'pj'],
        size=n,
        p=[0.70, 0.30] 
    )

    # -------------------------------------------------------------------------
    # Gerar campos por perfil
    # -------------------------------------------------------------------------


    # SANCTIONED (sanção = rejected obrigatório)
    # Esses clientes têm sanction_flag=True.
    # Os outros campos variam, mas o resultado final sempre será rejected.
    s_income       = rng.uniform(1000, 50000, n_sanctioned)
    s_vol          = rng.uniform(5000, 200000, n_sanctioned)
    s_doc_incons   = rng.uniform(0.3, 0.9, n_sanctioned)
    s_pep          = rng.choice([True, False], n_sanctioned, p=[0.3, 0.7])
    s_sanction     = np.ones(n_sanctioned, dtype=bool) 
    s_adverse      = rng.uniform(0.4, 1.0, n_sanctioned)
    s_kyc          = rng.uniform(0.1, 0.7, n_sanctioned)
    s_chargebacks  = rng.integers(2, 15, n_sanctioned)  

    # HIGH RISK (alto risco, sem sanção necessariamente)
    h_income       = rng.uniform(500, 20000, n_high_risk)
    h_vol          = rng.uniform(100000, 1000000, n_high_risk)  
    h_doc_incons   = rng.uniform(0.6, 1.0, n_high_risk)         
    h_pep          = rng.choice([True, False], n_high_risk, p=[0.4, 0.6])
    h_sanction     = np.zeros(n_high_risk, dtype=bool)          
    h_adverse      = rng.uniform(0.5, 1.0, n_high_risk)         
    h_kyc          = rng.uniform(0.1, 0.5, n_high_risk)         
    h_chargebacks  = rng.integers(5, 20, n_high_risk)

    # PEP (pessoa politicamente exposta)
    p_income       = rng.uniform(10000, 500000, n_pep)  
    p_vol          = rng.uniform(20000, 300000, n_pep)
    p_doc_incons   = rng.uniform(0.1, 0.6, n_pep)       
    p_pep          = np.ones(n_pep, dtype=bool)          
    p_sanction     = rng.choice([True, False], n_pep, p=[0.05, 0.95])  
    p_adverse      = rng.uniform(0.2, 0.7, n_pep)
    p_kyc          = rng.uniform(0.5, 1.0, n_pep)        
    p_chargebacks  = rng.integers(0, 5, n_pep)

    # MEDIUM RISK 
    m_income       = rng.uniform(3000, 30000, n_medium_risk)
    m_vol          = rng.uniform(10000, 100000, n_medium_risk)
    m_doc_incons   = rng.uniform(0.3, 0.6, n_medium_risk)
    m_pep          = rng.choice([True, False], n_medium_risk, p=[0.05, 0.95])
    m_sanction     = np.zeros(n_medium_risk, dtype=bool)
    m_adverse      = rng.uniform(0.2, 0.5, n_medium_risk)
    m_kyc          = rng.uniform(0.4, 0.7, n_medium_risk)
    m_chargebacks  = rng.integers(1, 5, n_medium_risk)

    # LOW RISK (maioria dos clientes)
    l_income       = rng.uniform(2000, 20000, n_low_risk)
    l_vol          = rng.uniform(500, 30000, n_low_risk)
    l_doc_incons   = rng.uniform(0.0, 0.3, n_low_risk)   
    l_pep          = np.zeros(n_low_risk, dtype=bool)     
    l_sanction     = np.zeros(n_low_risk, dtype=bool)     
    l_adverse      = rng.uniform(0.0, 0.2, n_low_risk)   
    l_kyc          = rng.uniform(0.7, 1.0, n_low_risk)   
    l_chargebacks  = rng.integers(0, 2, n_low_risk)

    # -------------------------------------------------------------------------
    # Concatenar todos os perfis em arrays únicos
    # -------------------------------------------------------------------------
    all_income      = np.concatenate([s_income,      h_income,      p_income,      m_income,      l_income])
    all_vol         = np.concatenate([s_vol,         h_vol,         p_vol,         m_vol,         l_vol])
    all_doc_incons  = np.concatenate([s_doc_incons,  h_doc_incons,  p_doc_incons,  m_doc_incons,  l_doc_incons])
    all_pep         = np.concatenate([s_pep,         h_pep,         p_pep,         m_pep,         l_pep])
    all_sanction    = np.concatenate([s_sanction,    h_sanction,    p_sanction,    m_sanction,    l_sanction])
    all_adverse     = np.concatenate([s_adverse,     h_adverse,     p_adverse,     m_adverse,     l_adverse])
    all_kyc         = np.concatenate([s_kyc,         h_kyc,         p_kyc,         m_kyc,         l_kyc])
    all_chargebacks = np.concatenate([s_chargebacks, h_chargebacks, p_chargebacks, m_chargebacks, l_chargebacks])

    # -------------------------------------------------------------------------
    # Embaralhar os registros
    # -------------------------------------------------------------------------
    indices = np.arange(n)   
    rng.shuffle(indices)     

    # Aplica o embaralhamento a todos os arrays
    all_income      = all_income[indices]
    all_vol         = all_vol[indices]
    all_doc_incons  = all_doc_incons[indices]
    all_pep         = all_pep[indices]
    all_sanction    = all_sanction[indices]
    all_adverse     = all_adverse[indices]
    all_kyc         = all_kyc[indices]
    all_chargebacks = all_chargebacks[indices]
    # decision_ids e client_types também precisam ser embaralhados
    decision_ids_arr = np.array(decision_ids)[indices]
    client_types_arr = client_types[indices]

    # -------------------------------------------------------------------------
    # Clamp de valores para garantir ranges corretos
    # -------------------------------------------------------------------------
    all_doc_incons = np.clip(all_doc_incons, 0.0, 1.0)
    all_adverse    = np.clip(all_adverse,    0.0, 1.0)
    all_kyc        = np.clip(all_kyc,        0.0, 1.0)

    # -------------------------------------------------------------------------
    # Gerar manual_review_label
    # -------------------------------------------------------------------------
    labels = _generate_labels(
        sanction=all_sanction,
        pep=all_pep,
        doc_incons=all_doc_incons,
        adverse=all_adverse,
        kyc=all_kyc,
        chargebacks=all_chargebacks,
        vol=all_vol
    )

    # -------------------------------------------------------------------------
    # Montar o DataFrame
    # -------------------------------------------------------------------------
    df = pd.DataFrame({
        'decision_id':                  decision_ids_arr,
        'client_type':                  client_types_arr,
        'declared_income':              np.round(all_income, 2),         
        'transaction_volume_30d':       np.round(all_vol, 2),
        'document_inconsistency_score': np.round(all_doc_incons, 4),     
        'pep_flag':                     all_pep.astype(bool),
        'sanction_flag':                all_sanction.astype(bool),
        'adverse_media_score':          np.round(all_adverse, 4),
        'kyc_completeness_score':       np.round(all_kyc, 4),
        'historical_chargebacks':       all_chargebacks.astype(int),
        'manual_review_label':          labels
    })

    return df


def _generate_labels(
    sanction, pep, doc_incons, adverse, kyc, chargebacks, vol
) -> list:
    """
    Gera o manual_review_label para cada registro.

    LÓGICA DE LABELS:
    Apliquei regras simplificadas que simulam o julgamento de um analista humano.
    Estas regras são ligeiramente diferentes do scoring engine
    para que o sistema tenha margem de erro realista a ser medida nas métricas.
    """
    labels = []

    for i in range(len(sanction)):
        # Sanção -> rejected imediato 
        if sanction[i]:
            labels.append('rejected')

        # Alto risco em múltiplos fatores -> rejected
        elif (doc_incons[i] > 0.7 and adverse[i] > 0.6 and chargebacks[i] >= 5):
            labels.append('rejected')

        # KYC muito baixo -> rejected
        elif kyc[i] < 0.2:
            labels.append('rejected')

        # PEP com fatores de risco -> review
        elif pep[i] and (doc_incons[i] > 0.3 or adverse[i] > 0.3):
            labels.append('review')

        # Risco médio -> review
        elif (doc_incons[i] > 0.4 or adverse[i] > 0.4 or chargebacks[i] >= 3
              or kyc[i] < 0.5):
            labels.append('review')

        # Baixo risco -> approved
        else:
            labels.append('approved')

    return labels


# =============================================================================
# EXECUÇÃO COMO SCRIPT PRINCIPAL
# =============================================================================

def main():
    """
    Ponto de entrada quando executado como:
    python -m src.generate_synthetic_data
    """
    print("=" * 60)
    print("FoundLab Decision Evaluation Lab")
    print("Gerando dataset sintético...")
    print("=" * 60)

    # Gera o dataset
    df = generate_synthetic_data(n=N_RECORDS, seed=RANDOM_SEED)

    # Caminho de saída
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    output_path = os.path.join(base_dir, 'data', 'synthetic_decisions.csv')

    # Cria o diretório data/ se não existir
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    # Salva como CSV
    df.to_csv(output_path, index=False, encoding='utf-8')

    print(f"\n✓ Dataset gerado: {output_path}")
    print(f"  Total de registros: {len(df):,}")
    print(f"\nDistribuição do manual_review_label:")

    dist = df['manual_review_label'].value_counts()
    for label, count in dist.items():
        pct = count / len(df) * 100
        print(f"  {label:12s}: {count:5,} ({pct:.1f}%)")

    print(f"\n✓ Seed utilizada: {RANDOM_SEED} (reprodutível)")
    print("=" * 60)

    return df


if __name__ == '__main__':
    main()
