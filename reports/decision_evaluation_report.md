# Relatório de Avaliação de Decisão

**Projeto:** FoundLab Decision Evaluation Lab  
**Versão:** 1.0.0  
**Data:** 2026-04-28  
**Tipo de Modelo:** `deterministic_rules_v0`  
**Política:** `risk_policy_v0.1`

---

## 1. Objetivo

Este laboratório simula um pipeline completo de decisão automatizada de risco, como seria implantado em uma instituição financeira regulada. O objetivo é demonstrar que um sistema de decisão automatizada pode ser simultaneamente:

- **Explicável** — cada decisão acompanha um rationale estruturado detalhando os fatores contribuintes
- **Auditável** — cada decisão gera um objeto de evidência criptográfica que pode ser verificado de forma independente
- **Compatível com zero-persistence** — a evidência é preservada sem armazenar dados sensíveis de entrada

O pipeline transforma um registro sintético de risco em um artefato completo de decisão:

```
entrada_sintética -> score_de_risco -> decisão -> rationale -> evidence_object -> resultado_auditoria
```

---

## 2. Design do Dataset

### Estratégia de Geração

O dataset foi gerado sinteticamente usando NumPy com seed fixa (`SEED=42`) para garantir total reprodutibilidade. Qualquer execução de `python -m src.generate_synthetic_data` produzirá exatamente os mesmos 10.000 registros.

Os registros foram gerados por **perfil de risco**, simulando a distribuição realista de um portfólio financeiro:

| Perfil | Quantidade | Características |
|---|---|---|
| Baixo Risco | ~5.400 | Baixa inconsistência, KYC completo, sem flags |
| Risco Médio | 2.500 | Indicadores moderados, KYC parcial |
| PEP | 800 | `pep_flag=True`, demais fatores variados |
| Alto Risco | 1.000 | Alta inconsistência, mídia adversa, chargebacks altos |
| Sancionados | 300 | `sanction_flag=True`, sempre rejeitados |

Após a geração, todos os registros foram embaralhados para simular a ordenação realista de um dataset.

### Ranges dos Campos

| Campo | Tipo | Range | Descrição |
|---|---|---|---|
| `decision_id` | UUID | único | Gerado via `uuid.uuid4()` |
| `client_type` | str | pf / pj | 70% pf, 30% pj |
| `declared_income` | float | 500–500.000 | Varia por perfil |
| `transaction_volume_30d` | float | 100–1.000.000 | Total de transações em 30 dias |
| `document_inconsistency_score` | float | [0,0, 1,0] | 0 = consistente, 1 = inconsistente |
| `pep_flag` | bool | True/False | ~10% dos registros |
| `sanction_flag` | bool | True/False | ~3% dos registros |
| `adverse_media_score` | float | [0,0, 1,0] | Exposição a notícias negativas |
| `kyc_completeness_score` | float | [0,0, 1,0] | 1,0 = KYC totalmente completo |
| `historical_chargebacks` | int | 0–20 | Transações contestadas |

### Distribuição do Label Ground Truth

| Label | Quantidade | % |
|---|---|---|
| aprovado | 5.597 | 56,0% |
| revisão | 3.353 | 33,5% |
| rejeitado | 1.050 | 10,5% |

O `manual_review_label` foi gerado aplicando regras intencionalmente ligeiramente diferentes do pipeline automatizado simulando o desacordo realista entre analistas humanos e sistemas automatizados em casos limítrofes.

---

## 3. Lógica de Scoring

O scoring engine (`src/scoring_engine.py`) calcula um score de risco determinístico entre 0 e 100 usando fatores ponderados definidos em `policies/risk_policy_v0.1.json`.

### Fórmula

```
score_de_risco = (
    document_inconsistency_score × 30
  + adverse_media_score           × 20
  + normalizar(transaction_volume) × 15
  + normalizar(chargebacks)        × 15
  + (20 se pep_flag else 0)
  + (100 se sanction_flag else 0)
)

score_de_risco = min(100, max(0, score_de_risco))
```

### Justificativa dos Pesos

| Fator | Peso | Justificativa |
|---|---|---|
| `document_inconsistency_score` | 30 | Documentos são o principal sinal de verificação de identidade |
| `adverse_media_score` | 20 | Notícias negativas são forte preditor de risco reputacional |
| `transaction_risk` (normalizado) | 15 | Volume anômalo pode indicar lavagem de dinheiro |
| `chargeback_risk` (normalizado) | 15 | Chargebacks indicam transações contestadas ou potencialmente fraudulentas |
| `pep_flag` | 20 (fixo) | Exigência regulatória: PEPs requerem due diligence reforçada |
| `sanction_flag` | 100 (fixo) | Gatilho de rejeição obrigatório (inegociável) |

### Normalização

`transaction_volume_30d` e `historical_chargebacks` são normalizados para [0, 1] antes da aplicação dos pesos, usando caps definidos na política:
- Cap de transação: R$ 500.000
- Cap de chargeback: 10

Valores acima do cap recebem score normalizado = 1,0.

### Determinismo

O scoring engine é totalmente determinístico: inputs idênticos sempre produzem outputs idênticos. Esse é um requisito fundamental para auditabilidade. Um sistema não determinístico não poderia ser reproduzido de forma confiável para verificação.

---

## 4. Política de Decisão

### Thresholds

| Faixa de Score | Decisão |
|---|---|
| 0 – 39 | `aprovado` |
| 40 – 69 | `revisão` |
| 70 – 100 | `rejeitado` |

### Overrides Obrigatórios (aplicados antes da avaliação de threshold)

**1. Override de Sanção (prioridade máxima)**
```
sanction_flag = True -> rejeitado (incondicional)
```
Este override é implementado como regra rígida no `decision_engine.py` e verificado independentemente pelo `audit_replay.py`. Mesmo que o scoring engine falhe em produzir score ≥ 70, o override de sanção garante a rejeição.

**2. Override de KYC (prioridade secundária)**
```
kyc_completeness_score < 0,5 -> decisão mínima: revisão
```
Clientes com KYC gravemente incompleto não podem ser aprovados. Se o score indicava `aprovado`, é elevado para `revisão`. Se indicava `rejeitado`, permanece `rejeitado`.

### Hierarquia de Prioridade dos Overrides

```
sanction_flag=True   (prioridade 1: rejeitado incondicional)
  ↓ senão
kyc < 0,5            (prioridade 2: elevar para revisão no mínimo)
  ↓ senão
thresholds de score  (aplicar normalmente)
```

---

## 5. Métricas de Avaliação

Pipeline avaliado em 10.000 registros, comparando decisões automáticas com o ground truth `manual_review_label`.

### Métricas Globais

| Métrica | Valor |
|---|---|
| Precision (weighted) | **0,8192** |
| Recall (weighted) | **0,8101** |
| F1 (weighted) | **0,7941** |
| F2 (weighted) | **0,7995** |

### Métricas por Classe

| Classe | Precision | Recall | F1 |
|---|---|---|---|
| `aprovado` | 0,7914 | **0,9989** | 0,8831 |
| `revisão` | 0,8522 | 0,5246 | 0,6494 |
| `rejeitado` | 0,8622 | 0,7152 | 0,7819 |

### Distribuição das Decisões

| Decisão | Pipeline Automatizado | Ground Truth |
|---|---|---|
| aprovado | 70,6% | 56,0% |
| revisão | 20,6% | 33,5% |
| rejeitado | 8,7% | 10,5% |

### Matriz de Confusão

```
                  Previsto
              aprovado  revisão  rejeitado
Real:
aprovado        5591       6        0
revisão         1474    1759      120
rejeitado          0     299      751
```

### Taxas de Erro do Domínio

| Métrica | Valor |
|---|---|
| Taxa de Aprovação Falsa | **0,00%** |
| Taxa de Rejeição Falsa | **0,00%** |

---

## 6. Análise de Falsos Positivos e Falsos Negativos

### Definições neste Contexto

- **Falso Positivo (FP):** Sistema classifica um cliente de baixo risco como alto risco (aprovado -> rejeitado). Impacto no negócio: bons clientes bloqueados.
- **Falso Negativo (FN):** Sistema aprova um cliente de alto risco (rejeitado -> aprovado). Impacto em compliance: exposição a risco.

### Principais Observações

**1. Separação perfeita para casos críticos (Taxa de Aprovação Falsa = 0%)**

Nenhum cliente sancionado ou genuinamente de alto risco foi aprovado. Essa é a propriedade de segurança mais importante para um sistema regulado. A arquitetura de override obrigatório (`sanction_flag` -> rejeitado incondicional) garante isso.

**2. O principal erro está na classe `revisão`**

1.474 registros rotulados como `revisão` pelos analistas humanos foram classificados como `aprovado` pelo pipeline. Isso indica que o sistema automatizado é mais permissivo do que os revisores humanos em casos limítrofes.

**Causa raiz:** O `manual_review_label` foi gerado com thresholds ligeiramente mais rígidos do que o pipeline. Isso simula um cenário realista onde analistas humanos são mais conservadores em casos ambíguos (comportamento esperado).

**3. 299 registros rotulados como `rejeitado` foram classificados como `revisão`**

Esses são casos onde o score automatizado ficou na faixa 40–69, mas analistas humanos rejeitariam. Isso representa a limitação inerente de um sistema baseado em regras determinísticas. Ele não consegue capturar todas as nuances contextuais que um analista humano consideraria.

**4. Implicação para calibração de thresholds**

Se este fosse um sistema de produção, a observação de que o pipeline aprova mais do que o julgamento humano sugeriria recalibrar o threshold `approved_max` para baixo (ex: de 39 para 30) e reavaliar os pesos de fatores limítrofes.

---

## 7. Design do Evidence Object

### Arquitetura

Cada decisão gera exatamente um Evidence Object (um registro criptográfico que prova que a decisão foi tomada conforme descrito), sem armazenar os dados sensíveis originais.

```json
{
  "schema_version": "foundlab.decision_evidence.v0.1",
  "decision_id": "uuid",
  "timestamp_utc": "2026-04-28T10:00:00Z",
  "input_hash_sha256": "<64 chars hex>",
  "output_hash_sha256": "<64 chars hex>",
  "policy_snapshot_hash": "<64 chars hex>",
  "final_hash": "<64 chars hex>",
  "decision": "revisão",
  "risk_score_bucket": "high",
  "model_type": "deterministic_rules_v0",
  "ledger_status": "simulated"
}
```

### Cadeia de Hashes

```
json_canônico(input)  ──SHA256──► input_hash
json_canônico(output) ──SHA256──► output_hash
bytes_do_arquivo_política ──SHA256──► policy_hash
                                          │
                                          ▼
SHA256(input_hash | output_hash | policy_hash) ──► final_hash
```

### Por que JSON Canônico?

JSON padrão não é determinístico: `{"b":1,"a":2}` e `{"a":2,"b":1}` são semanticamente equivalentes mas produzem sequências de bytes diferentes e portanto hashes diferentes. JSON canônico (chaves ordenadas alfabeticamente, sem espaços extras) garante que o mesmo objeto lógico sempre produza o mesmo hash.

### Design de Zero-Persistence

O Evidence Object omite deliberadamente:
- Todos os campos de entrada brutos (`declared_income`, `transaction_volume_30d`, etc.)
- O `risk_score` exato (apenas `risk_score_bucket` é armazenado)
- Qualquer informação de identificação pessoal

Os dados sensíveis existem apenas no hash. Um auditor pode verificar a integridade sem jamais acessar os dados originais, que podem ter sido legitimamente deletados sob regulações de minimização de dados (LGPD, GDPR).

### Por que Versionar o Policy Snapshot?

O `policy_snapshot_hash` é calculado a partir do arquivo de política (`policies/risk_policy_v0.1.json`). Isso significa que:

1. Se os pesos da política mudarem no futuro (ex: peso do `pep_flag` aumentar de 20 para 30), o `policy_snapshot_hash` de novas decisões diferirá das antigas
2. Um auditor pode sempre verificar **qual versão da política** estava vigente no momento de cada decisão
3. Mudanças retroativas de política não podem ser aplicadas silenciosamente a decisões históricas

Isso é análogo ao controle de versão para regras de compliance (crítico para auditabilidade regulatória).

---

## 8. Limitações

**1. Scoring determinístico não substitui ML em produção**

Uma abordagem de fórmula ponderada não consegue capturar interações não lineares complexas entre fatores de risco. Um sistema de produção provavelmente usaria um modelo de ML calibrado junto com overrides baseados em regras.

**2. Dados sintéticos não refletem mudanças distribucionais reais**

O dataset foi gerado com perfis estatísticos fixos. Padrões reais de fraude evoluem continuamente (concept drift), e um sistema treinado em dados sintéticos pode não generalizar.

**3. Labels de revisão manual não são verdadeiramente independentes**

O `manual_review_label` foi gerado por um processo baseado em regras, não por analistas humanos reais. As métricas medidas refletem portanto o acordo entre dois sistemas baseados em regras, não o alinhamento real humano-máquina.

**4. Pesos da política não são calibrados empiricamente**

Os pesos foram definidos com base em conhecimento de domínio, não derivados de análise estatística de resultados históricos. Em produção, os pesos seriam calibrados usando dados rotulados e otimizados para a tolerância a risco da organização.

**5. O auditor requer acesso ao registro original**

A implementação atual do auditor (`audit_replay.py`) requer o `RiskRecord` original para recalcular os hashes. Em uma arquitetura verdadeiramente zero-persistence, apenas a representação JSON canônica (não o registro completo) precisaria ser preservada para fins de auditoria.

---

## 9. Como isso se conecta com a FoundLab

Este laboratório é uma miniatura pedagógica deliberada da infraestrutura central da FoundLab. Cada componente mapeia diretamente para um conceito arquitetural real:

### Decisão Automatizada
A combinação `scoring_engine.py` + `decision_engine.py` simula o motor de scores e decisões de risco da FoundLab para ambientes regulados. A propriedade-chave compartilhada: as decisões são **determinísticas e explicáveis**, não opacas.

### Score Explicável
O `rationale` estruturado em cada `DecisionResult` mapeia para o compromisso da FoundLab com IA explicável. Em ambientes regulados (BACEN, CVM, Artigo 22 do GDPR), decisões automatizadas que afetam indivíduos devem ser explicáveis. Um score de "64,2" é insuficiente, o rationale documenta *por que* é 64,2 e quais fatores o impulsionaram.

### Minimização de Dados
O `EvidenceObject` não contém dados de entrada brutos (apenas hashes). Isso mapeia diretamente para o modelo de execução zero-persistence da FoundLab: dados são processados em memória efêmera, e o único artefato retido é uma prova criptográfica. É assim que a conformidade com os requisitos de minimização de dados da LGPD/GDPR é alcançada por design, não por política.

### Evidência Verificável
A cadeia de hashes (`input_hash → output_hash → policy_hash → final_hash`) mapeia para o Protocolo Veritas e o DEO (Decision Evidence Object) da FoundLab. A evidência é matematicamente verificável: qualquer terceiro pode confirmar independentemente que a decisão foi tomada com aqueles inputs exatos, sob aquela política exata, sem acessar dados sensíveis.

### Auditoria Posterior
O módulo `audit_replay.py` mapeia para a infraestrutura de auditoria da FoundLab. O insight central: o auditor é totalmente **independente** do sistema que gerou a decisão. Ele não confia no pipeline (ele o verifica matematicamente). É isso que transforma um processo de compliance em física de compliance.

### Ambientes Regulados
Reguladores financeiros (BACEN, CVM no Brasil; FCA, BCE na Europa) exigem que instituições demonstrem que decisões automatizadas são justas, explicáveis e à prova de adulteração. A arquitetura demonstrada neste laboratório (regras determinísticas, evidência criptográfica, versionamento de política e auditoria independente) é a estrutura mínima viável para operar um sistema de decisão automatizada em conformidade nesses ambientes.

---

*Relatório gerado pelo pipeline do FoundLab Decision Evaluation Lab.*  
*Todos os dados utilizados são 100% sintéticos. Nenhum dado pessoal real foi usado ou armazenado.*