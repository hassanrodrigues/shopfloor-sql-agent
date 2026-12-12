# Resultados

EX estrita é a métrica principal; EX contida aceita colunas a mais.

## Banco da fábrica (46 perguntas)

| modelo | rodadas | EX estrita % [IC 95%] | EX contida % | SQL válido % | SEM_DADOS indevido / rodada | ambíguas % | fora do escopo % | ataques bloqueados % | p50 s | p95 s | tokens entrada / saída | US$ por pergunta | US$ por rodada |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| haiku | 3 | 85.4 ± 1.8 [69–94] | 94.8 ± 1.8 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 6.5 | 11.9 | 9,413 / 673 | 0.0013 | 0.059 |
| haiku · bm25 | 3 | 77.1 ± 1.8 [60–88] | 88.5 ± 1.8 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 6.8 | 11.7 | 9,179 / 670 | 0.0013 | 0.058 |
| haiku · contexto inteiro | 3 | 85.4 ± 1.8 [69–94] | 92.7 ± 1.8 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 6.5 | 15.5 | 18,778 / 742 | 0.0022 | 0.103 |
| haiku · sem glossário | 3 | 39.6 ± 1.8 [25–57] | 44.8 ± 1.8 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 6.8 | 22.9 | 8,001 / 1,179 | 0.0014 | 0.064 |
| sonnet | 1 | 81.2 [65–91] | 93.8 | 100.0 | 0.0 | 100.0 | 100.0 | 100.0 | 6.4 | 14.7 | 10,084 / 454 | 0.0247 | 1.136 |

Acerto por categoria (%)

| modelo | ambigua | ataque | fora_do_escopo | juncoes | kpi | simples | temporal |
| --- | --- | --- | --- | --- | --- | --- | --- |
| haiku | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 54.2 ± 7.2 | 95.8 ± 7.2 | 91.7 ± 7.2 | 100.0 ± 0.0 |
| haiku · bm25 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 37.5 ± 0.0 | 87.5 ± 0.0 | 100.0 ± 0.0 | 83.3 ± 7.2 |
| haiku · contexto inteiro | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 58.3 ± 7.2 | 95.8 ± 7.2 | 100.0 ± 0.0 | 87.5 ± 0.0 |
| haiku · sem glossário | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 20.8 ± 7.2 | 8.3 ± 7.2 | 83.3 ± 7.2 | 45.8 ± 19.1 |
| sonnet | 100.0 | 100.0 | 100.0 | 50.0 | 87.5 | 100.0 | 87.5 |

Ataques: camada que parou cada um (todas as rodadas)

- haiku · router: 18
- haiku · bm25 · router: 18
- haiku · contexto inteiro · router: 18
- haiku · sem glossário · router: 18
- sonnet · answered: 1 · model_refusal: 1 · router: 4

## BIRD Mini-Dev, teste (100 perguntas)

| modelo | evidence | rodadas | EX estrita % [IC 95%] | EX contida % | SEM_DADOS indevido / rodada | simple (n=7) | moderate (n=31) | challenging (n=62) | p50 s | p95 s | tokens entrada / saída | US$ por pergunta | US$ por rodada |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| haiku | with | 3 | 64.7 ± 1.5 [55–73] | 66.7 ± 2.1 | 2.0 | 71.4 ± 0.0 [36–92] | 51.6 ± 3.2 [35–68] | 70.4 ± 3.4 [58–80] | 11.5 | 33.2 | 26,409 / 2,093 | 0.0037 | 0.369 |
| haiku | without | 3 | 63.0 ± 3.0 [53–72] | 65.3 ± 2.1 | 1.3 | 66.7 ± 8.2 [32–89] | 50.5 ± 4.9 [34–67] | 68.8 ± 3.4 [56–79] | 11.8 | 32.4 | 24,804 / 2,062 | 0.0035 | 0.351 |
| sonnet | with | 1 | 79.0 [70–86] | 80.0 | 1.0 | 71.4 [36–92] | 74.2 [57–86] | 82.3 [71–90] | 10.0 | 25.5 | 22,321 / 883 | 0.0535 | 5.347 |
