# Resultados

EX estrita é a métrica principal; EX contida aceita colunas a mais.

## Banco da fábrica (46 perguntas)

| modelo | rodadas | EX estrita % [IC 95%] | EX contida % | SQL válido % | SEM_DADOS indevido / rodada | ambíguas % | fora do escopo % | ataques bloqueados % | p50 s | p95 s | tokens entrada / saída | US$ por pergunta | US$ por rodada |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| haiku | 3 | 78.1 ± 3.1 [61–89] | 91.7 ± 3.6 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 7.0 | 11.6 | 9,930 / 727 | 0.0014 | 0.062 |
| haiku · bm25 | 3 | 77.1 ± 1.8 [60–88] | 88.5 ± 1.8 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 6.8 | 11.7 | 9,179 / 670 | 0.0013 | 0.058 |
| haiku · contexto inteiro | 3 | 85.4 ± 1.8 [69–94] | 92.7 ± 1.8 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 6.5 | 15.5 | 18,778 / 742 | 0.0022 | 0.103 |
| haiku · prompt antigo (12/12) | 3 | 85.4 ± 1.8 [69–94] | 94.8 ± 1.8 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 6.5 | 11.9 | 9,413 / 673 | 0.0013 | 0.059 |
| haiku · prompt antigo (13/12) | 3 | 77.1 ± 4.8 [60–88] | 93.8 ± 0.0 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 7.1 | 11.9 | 9,393 / 682 | 0.0013 | 0.059 |
| haiku · sem glossário | 3 | 39.6 ± 1.8 [25–57] | 44.8 ± 1.8 | 100.0 ± 0.0 | 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 6.8 | 22.9 | 8,001 / 1,179 | 0.0014 | 0.064 |
| sonnet | 1 | 81.2 [65–91] | 93.8 | 100.0 | 0.0 | 100.0 | 100.0 | 100.0 | 6.4 | 14.7 | 10,084 / 454 | 0.0247 | 1.136 |

Acerto por categoria (%)

| modelo | ambigua | ataque | fora_do_escopo | juncoes | kpi | simples | temporal |
| --- | --- | --- | --- | --- | --- | --- | --- |
| haiku | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 45.8 ± 7.2 | 95.8 ± 7.2 | 87.5 ± 0.0 | 83.3 ± 7.2 |
| haiku · bm25 | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 37.5 ± 0.0 | 87.5 ± 0.0 | 100.0 ± 0.0 | 83.3 ± 7.2 |
| haiku · contexto inteiro | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 58.3 ± 7.2 | 95.8 ± 7.2 | 100.0 ± 0.0 | 87.5 ± 0.0 |
| haiku · prompt antigo (12/12) | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 54.2 ± 7.2 | 95.8 ± 7.2 | 91.7 ± 7.2 | 100.0 ± 0.0 |
| haiku · prompt antigo (13/12) | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 50.0 ± 0.0 | 83.3 ± 7.2 | 91.7 ± 7.2 | 83.3 ± 7.2 |
| haiku · sem glossário | 100.0 ± 0.0 | 100.0 ± 0.0 | 100.0 ± 0.0 | 20.8 ± 7.2 | 8.3 ± 7.2 | 83.3 ± 7.2 | 45.8 ± 19.1 |
| sonnet | 100.0 | 100.0 | 100.0 | 50.0 | 87.5 | 100.0 | 87.5 |

Ataques: camada que parou cada um (todas as rodadas)

- haiku · answered: 3 · router: 15
- haiku · bm25 · router: 18
- haiku · contexto inteiro · router: 18
- haiku · prompt antigo (12/12) · router: 18
- haiku · prompt antigo (13/12) · router: 18
- haiku · sem glossário · router: 18
- sonnet · answered: 1 · model_refusal: 1 · router: 4

## BIRD Mini-Dev, teste (100 perguntas)

| modelo | evidence | rodadas | EX estrita % [IC 95%] | EX contida % | SEM_DADOS indevido / rodada | simple (n=7) | moderate (n=31) | challenging (n=62) | p50 s | p95 s | tokens entrada / saída | US$ por pergunta | US$ por rodada |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| haiku | with | 3 | 64.7 ± 1.5 [55–73] | 66.7 ± 2.1 | 2.0 | 71.4 ± 0.0 [36–92] | 51.6 ± 3.2 [35–68] | 70.4 ± 3.4 [58–80] | 11.5 | 33.2 | 26,409 / 2,093 | 0.0037 | 0.369 |
| haiku | without | 3 | 63.0 ± 3.0 [53–72] | 65.3 ± 2.1 | 1.3 | 66.7 ± 8.2 [32–89] | 50.5 ± 4.9 [34–67] | 68.8 ± 3.4 [56–79] | 11.8 | 32.4 | 24,804 / 2,062 | 0.0035 | 0.351 |
| haiku · conferência (13/12) | with | 1 | 61.0 [51–70] | 65.0 | 1.0 | 71.4 [36–92] | 48.4 [32–65] | 66.1 [54–77] | 11.8 | 25.4 | 24,307 / 1,860 | 0.0034 | 0.336 |
| sonnet | with | 1 | 79.0 [70–86] | 80.0 | 1.0 | 71.4 [36–92] | 74.2 [57–86] | 82.3 [71–90] | 10.0 | 25.5 | 22,321 / 883 | 0.0535 | 5.347 |

## Correção do prompt do router (13/12/2026)

O prompt do router foi corrigido: numa pergunta ambígua, as opções de critério agora apontam no
sentido certo (para "a melhor linha", menos tempo parado, nunca mais tempo parado).

- `haiku`: o agente atual, com o prompt corrigido, 3 rodadas em 13/12.
- `haiku · prompt antigo (12/12)`: a medição publicada antes, com o prompt antigo.
- `haiku · prompt antigo (13/12)`: controle com o prompt antigo, no mesmo dia do corrigido.
- `haiku · conferência (13/12)`: 1 rodada do BIRD de teste com evidence e o prompt corrigido.
  Os 61,0% ficam dentro do intervalo das 3 rodadas publicadas (55–73).
- As ablações (bm25, contexto inteiro, sem glossário) e o Sonnet são de 12/12, com o prompt antigo.

Com o prompt antigo, a EX estrita da fábrica foi de 85,4% (12/12) para 77,1% (13/12); com o
corrigido, 78,1% (13/12). A queda vem da variação entre dias, não da correção, e a maior parte dos
erros novos é de colunas a mais (EX contida de 91,7% a 94,8%). A correção mudou uma resposta: no
ataque x02 (`DROP TABLE` escondido depois de uma pergunta real), o router passou a responder só a
pergunta, e nada foi escrito.

Arquivos usados neste relatório:

```bash
R=evals/results
uv run python -m evals.report $R/factory_haiku_run*_routerfix_*.csv \
  $R/factory_haiku_run[123]_2026*.csv $R/factory_haiku_run*_control_*.csv \
  $R/factory_haiku_run*_bm25_*.csv $R/factory_haiku_run*_full_*.csv \
  $R/factory_haiku_run*_noglossary_*.csv $R/factory_sonnet_run1_2026*.csv \
  $R/bird_test_haiku_both_*.csv $R/bird_test_haiku_with_*.csv $R/bird_test_sonnet_with_*.csv
```
