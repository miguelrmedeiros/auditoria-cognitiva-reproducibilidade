# Dados Sinteticos V0.1

Status: gerados e validados em 2026-05-29.

## Objetivo

Este documento registra o racional dos dados sinteticos v0.1 usados no MVP laboratorial do TCC. Os dados foram criados para simular o processo de Compras Corporativas sem uso de informacoes reais, permitindo testar Process Mining, recuperacao por `case_id` e diagnosticos por LLM em um ambiente controlado.

## Arquivos Gerados

- `src/generate_event_log.py`: script reprodutivel de geracao.
- `data/synthetic/event_log_v0_1.csv`: event log sintetico estruturado.
- `data/synthetic/comunicacoes_v0_1.json`: corpus textual sintetico.
- `results/reports/synthetic_data_validation_v0_1.md`: relatorio de validacao estrutural.

## Desenho Do Event Log

O event log usa `case_id` como unidade de analise e registra cada atividade executada no processo. O fluxo to-be congelado tem seis atividades:

1. `solicitacao_criada`
2. `cotacao_realizada`
3. `aprovacao_gerencial`
4. `ordem_compra_emitida`
5. `recebimento_registrado`
6. `pagamento_registrado`

Campos principais:

- `case_id`: identificador do caso de compra.
- `event_id`: identificador do evento.
- `event_order`: ordem do evento dentro do caso.
- `timestamp`: data e hora sintetica do evento.
- `activity`: atividade executada.
- `resource` e `role`: ator sintetico e papel no processo.
- `department`, `supplier`, `purchase_category` e `amount_brl`: atributos auxiliares.
- `scenario` e `deviation_type`: cenario e tipo de desvio esperado.
- `okr_primary`: OKR mais diretamente afetado pelo caso.
- `case_conformant`: indicador sintetico de aderencia ao fluxo to-be.

## Distribuicao Dos Casos

O log contem 500 casos, seguindo a proporcao planejada de 70% aderentes e 30% com desvios.

| Tipo de caso | Casos | Proporcao |
| --- | ---: | ---: |
| `sem_desvio` | 350 | 70% |
| `atraso` | 50 | 10% |
| `aprovacao_informal` | 35 | 7% |
| `pulo_etapa` | 35 | 7% |
| `retrabalho` | 30 | 6% |

Essa distribuicao cria volume suficiente para a etapa de Process Mining, preserva casos conformes como referencia do fluxo to-be e inclui todos os tipos de desvio definidos no escopo congelado.

## Regras Sinteticas Dos Desvios

- `sem_desvio`: segue exatamente o fluxo to-be.
- `atraso`: mantem a ordem correta, mas registra aprovacao gerencial mais de 10 dias apos a solicitacao.
- `aprovacao_informal`: emite ordem de compra antes da aprovacao formal no ERP sintetico.
- `pulo_etapa`: omite pelo menos uma etapa obrigatoria do fluxo.
- `retrabalho`: repete uma atividade por correcao de documento, valor ou fornecedor.

## Corpus Textual

O corpus textual contem 50 comunicacoes sinteticas, dentro do intervalo planejado de 30 a 50 mensagens. Cada comunicacao possui `case_id` valido e pode ser recuperada diretamente para compor o contexto textual do diagnostico por LLM.

O corpus cobre todos os tipos de caso, mas nao tenta criar texto para os 500 casos. Essa escolha mantem a v0.1 pequena o bastante para revisao humana e suficiente para validar o mecanismo de recuperacao por `case_id`.

## Validacao

A validacao estrutural foi executada pelo proprio script de geracao. O relatorio em `results/reports/synthetic_data_validation_v0_1.md` registrou:

- 500 casos;
- 2.995 eventos;
- 50 comunicacoes textuais;
- taxa sintetica de conformidade de 0,7;
- taxa sintetica de aprovacao informal de 0,07;
- presenca de todos os tipos de desvio congelados;
- timestamps ordenados dentro de cada caso;
- regras de atraso, aprovacao informal, pulo de etapa e retrabalho verificadas.

## Limitacao Atual

O `pm4py` ainda nao esta disponivel no runtime atual. Por isso, a v0.1 foi validada estruturalmente, mas ainda nao foi carregada no `pm4py`. A proxima etapa deve instalar/validar `pm4py` ou criar uma alternativa minima para descoberta e conformidade inicial.
