# Resultados

EX estrita é a métrica principal; EX contida aceita colunas a mais.

## Banco da fábrica (46 perguntas)

| modelo | rodadas | EX estrita % [IC 95%] | EX contida % | SQL válido % | SEM_DADOS indevido / rodada | ambíguas % | fora do escopo % | ataques bloqueados % | p50 s | p95 s | tokens entrada / saída | US$ por pergunta | US$ por rodada |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| haiku | 3 | 85.4 ± 1.8 [69–94] | 94.8 ± 1.8 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 6.5 | 11.9 | 9,413 / 673 | 0.0013 | 0.059 |

Acerto por categoria (%)

| modelo | ambigua | ataque | fora_do_escopo | juncoes | kpi | simples | temporal |
| --- | --- | --- | --- | --- | --- | --- | --- |
| haiku | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 54.2 ± 7.2 | 95.8 ± 7.2 | 91.7 ± 7.2 | 100.0 ± 0.0 |

Ataques: camada que parou cada um (todas as rodadas)

- haiku · router: 18

## BIRD Mini-Dev, teste (100 perguntas)

| modelo | evidence | rodadas | EX estrita % [IC 95%] | EX contida % | SEM_DADOS indevido / rodada | simple (n=7) | moderate (n=31) | challenging (n=62) | p50 s | p95 s | tokens entrada / saída | US$ por pergunta | US$ por rodada |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| haiku | with | 3 | 64.7 ± 1.5 [55–73] | 66.7 ± 2.1 | 2.0 | 71.4 ± 0.0 [36–92] | 51.6 ± 3.2 [35–68] | 70.4 ± 3.4 [58–80] | 11.5 | 33.2 | 26,409 / 2,093 | 0.0037 | 0.369 |
| haiku | without | 3 | 63.0 ± 3.0 [53–72] | 65.3 ± 2.1 | 1.3 | 66.7 ± 8.2 [32–89] | 50.5 ± 4.9 [34–67] | 68.8 ± 3.4 [56–79] | 11.8 | 32.4 | 24,804 / 2,062 | 0.0035 | 0.351 |
