# FoundLab Decision Evaluation Lab

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Pytest](https://img.shields.io/badge/testes-22%20passando-brightgreen)
![Dados](https://img.shields.io/badge/dados-100%25%20sintéticos-orange)

Um mini laboratório de decisão auditável que demonstra como decisões automatizadas de risco podem ser **explicáveis**, **criptograficamente verificáveis** e **auditáveis de forma independente** sem armazenar dados sensíveis.

> *"Decisão sem explicação não serve. Explicação sem prova também não serve."*  
>  Especificação do Desafio FoundLab

---

## O que este projeto faz?

Este laboratório simula a arquitetura central de uma infraestrutura de confiança auditável para ambientes financeiros regulados. Dado um registro sintético de risco (perfil de cliente), o pipeline:

1. **Calcula** um score de risco determinístico (0–100) usando fatores ponderados;
2. **Decide** se o cliente é aprovado, enviado para revisão ou rejeitado;
3. **Explica** a decisão com um rationale estruturado por fator;
4. **Prova** a decisão com um objeto de evidência SHA-256 (sem armazenar dados brutos);
5. **Audita** a evidência de forma independente, verificando todos os hashes do zero;
6. **Avalia** a qualidade do pipeline com precisão, recall, F1, F2 e taxas de erro do domínio;

---

## Estrutura do Repositório

```text
foundlab-decision-evaluation-lab/
├── README.md
├── requirements.txt
├── .gitignore
├── data/
│   └── synthetic_decisions.csv        ← 10.000 registros sintéticos
├── notebooks/
│   └── 01_exploration.ipynb           ← Notebook de exploração (EDA)
├── policies/
│   └── risk_policy_v0.1.json          ← Política de risco versionada (BÔNUS)
├── src/
│   ├── __init__.py
│   ├── schemas.py                     ← Estruturas de dados (dataclasses)
│   ├── generate_synthetic_data.py     ← Geração do dataset
│   ├── scoring_engine.py              ← Calculador de score de risco
│   ├── decision_engine.py             ← Lógica de decisão e overrides
│   ├── evidence_builder.py            ← Construtor de evidência SHA-256
│   ├── audit_replay.py                ← Auditor independente
│   └── evaluation.py                  ← Métricas e executor do pipeline
├── tests/
│   ├── __init__.py
│   ├── test_scoring_engine.py         ← 8 testes
│   ├── test_decision_engine.py        ← 6 testes
│   └── test_evidence_builder.py       ← 8 testes
└── reports/
    ├── decision_evaluation_report.md  ← Relatório técnico completo
    ├── sample_evidence_objects.jsonl  ← 100 amostras de evidence objects
    ├── metrics.json                   ← Métricas calculadas
    └── audit_results.json             ← Resultados da auditoria
```

---

## Como Rodar?

### 1. Instalar dependências

```bash
pip install -r requirements.txt
```

### 2. Gerar o dataset sintético

```bash
python -m src.generate_synthetic_data
```

Gera `data/synthetic_decisions.csv` com 10.000 registros reproduzíveis (`SEED=42`).

### 3. Rodar o pipeline completo e calcular métricas

```bash
python -m src.evaluation
```

Gera métricas em `reports/metrics.json` e amostra de evidências em `reports/sample_evidence_objects.jsonl`.

### 4. Rodar o auditor independente

```bash
python -m src.audit_replay
```

Gera `reports/audit_results.json` — verifica a integridade dos hashes de todos os evidence objects amostrados.

### 5. Rodar os testes unitários

```bash
pytest
```

Resultado esperado: **22 testes passando**.

---

## Pipeline de Decisão

```
RiskRecord (entrada)
    │
    ▼
scoring_engine.py
    │  document_inconsistency × 30
    │  adverse_media           × 20
    │  transaction_risk        × 15
    │  chargeback_risk         × 15
    │  pep_flag               + 20 (se True)
    │  sanction_flag          +100 (se True)
    │
    ▼
risk_score ∈ [0, 100]
    │
    ▼
decision_engine.py
    │  OVERRIDE: sanction_flag=True   → rejected (incondicional)
    │  OVERRIDE: kyc < 0.5            → mínimo review
    │  0–39  → approved
    │  40–69 → review
    │  70–100 → rejected
    │
    ▼
DecisionResult (decisão + rationale)
    │
    ▼
evidence_builder.py
    │  input_hash  = SHA256(json_canônico(record))
    │  output_hash = SHA256(json_canônico(result))
    │  policy_hash = SHA256(bytes_do_arquivo_de_política)
    │  final_hash  = SHA256(input|output|policy)
    │
    ▼
EvidenceObject (apenas hashes, sem dados brutos)
    │
    ▼
audit_replay.py
    │  ✓ input_hash válido
    │  ✓ output_hash válido
    │  ✓ final_hash válido
    │  ✓ sem payload bruto
    │  ✓ override de sanção válido
    │
    ▼
AuditResult: passed | failed
```

---

## Resultados da Avaliação

| Métrica | Valor |
|---|---|
| Precision (weighted) | 0.8192 |
| Recall (weighted) | 0.8101 |
| F1 (weighted) | 0.7941 |
| **F2 (weighted)** | **0.7995** |
| False Approval Rate | **0,00%** |
| False Rejection Rate | **0,00%** |

**O False Approval Rate é 0%**: nenhum cliente de alto risco foi aprovado erroneamente. Essa é a propriedade de segurança mais crítica para um sistema regulado.

### Matriz de Confusão

```
                  Previsto
              aprovado  revisão  rejeitado
Real:
aprovado        5591       6        0
revisão         1474    1759      120
rejeitado          0     299      751
```

---

## Design do Evidence Object

Cada decisão gera exatamente um Evidence Object. Ele contém **apenas hashes**, nunca dados brutos:

```json
{
  "schema_version": "foundlab.decision_evidence.v0.1",
  "decision_id": "3f7a2c1d-...",
  "timestamp_utc": "2026-04-28T10:00:00Z",
  "input_hash_sha256": "a3f2...",
  "output_hash_sha256": "b8c1...",
  "policy_snapshot_hash": "d4e9...",
  "final_hash": "f1a2...",
  "decision": "review",
  "risk_score_bucket": "high",
  "model_type": "deterministic_rules_v0",
  "ledger_status": "simulated"
}
```

O `policy_snapshot_hash` é calculado a partir do arquivo `policies/risk_policy_v0.1.json`. Se a política mudar, o hash muda, tornando qualquer alteração detectável na trilha de auditoria.

---

## Política Versionada (Bônus)

`policies/risk_policy_v0.1.json` contém todos os pesos, thresholds e overrides. Seu hash SHA-256 é incluído em cada evidence object, provando qual versão da política estava ativa no momento de cada decisão.

**Por que isso importa?:** Reguladores podem auditar decisões tomadas meses ou anos atrás. O versionamento de política garante que decisões históricas possam ser reproduzidas sob a política original, não uma versão modificada posteriormente.

---

## Testes Unitários

```
tests/test_scoring_engine.py    (8 testes)
  ✓ Score sempre em [0, 100]
  ✓ Sanção produz score máximo (100)
  ✓ Registro de baixo risco produz score baixo
  ✓ Scoring é determinístico
  ✓ Rationale contém fatores ativos
  ✓ Classificação de bucket de risco
  ✓ PEP contribui exatamente 20 pontos
  ✓ Comportamento de clamp com valores extremos

tests/test_decision_engine.py   (6 testes)
  ✓ Sanção sempre produz rejected
  ✓ Score baixo produz approved
  ✓ Score alto produz rejected
  ✓ KYC baixo aciona override de review
  ✓ DecisionResult tem todos os campos obrigatórios
  ✓ Decisão é determinística

tests/test_evidence_builder.py  (8 testes)
  ✓ Evidence tem todos os campos obrigatórios
  ✓ Evidence não contém payload bruto
  ✓ Hashes têm formato SHA-256 correto
  ✓ Hashes são determinísticos
  ✓ Mudança no input invalida o input hash
  ✓ Composição do final hash está correta
  ✓ Policy snapshot hash corresponde ao arquivo de política
  ✓ Schema version está correto
```

---

## Principais Decisões Técnicas

**Por que regras determinísticas em vez de ML?**
Modelos de ML são "caixas pretas" (difíceis de explicar e impossíveis de reproduzir deterministicamente). Uma fórmula ponderada é totalmente transparente: dado o mesmo input e a mesma política, qualquer pessoa pode verificar o cálculo manualmente. Isso é o que "compliance como física" exige.

**Por que SHA-256?**
SHA-256 é criptograficamente seguro: é computacionalmente inviável encontrar duas entradas diferentes que produzam o mesmo hash. Um checksum simples (CRC32, MD5) poderia ser manipulado. SHA-256 é o padrão da indústria para evidência verificável.

**Por que JSON canônico?**
A serialização JSON padrão não é determinística (a ordem das chaves pode variar). JSON canônico (chaves ordenadas, sem espaços extras) garante que o mesmo objeto lógico sempre produza a mesma sequência de bytes, e portanto o mesmo hash.

**Por que separar o auditor do pipeline?**
O auditor (`audit_replay.py`) é projetado para ser independente: ele não confia no pipeline. Recalcula todos os hashes do zero e verifica. Essa separação é a base arquitetural da conformidade verificável.

---

## Requisitos

```
pandas>=2.0.0
numpy>=1.24.0
scikit-learn>=1.3.0
pytest>=7.0.0
```

---

## Restrições de Segurança

- ✅ 100% dados sintéticos (nenhum dado real usado ou armazenado);
- ✅ Sem chamadas a APIs externas;
- ✅ Sem credenciais no código ou repositório;
- ✅ Sem payload bruto nos evidence objects;
- ✅ Sem dependências de serviços cloud;
- ✅ Totalmente reproduzível com seed fixa;

---

*Desenvolvido para o desafio técnico FoundLab Decision Evaluation Lab.*