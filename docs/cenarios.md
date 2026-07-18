# Cenarios Sinteticos - Compras Corporativas

Status: escopo congelado em 2026-05-29 apos validacao do orientador e organizacao do desenho de pesquisa.

Este arquivo registra o escopo congelado do MVP laboratorial.

## Escopo Do Processo Piloto

Processo: Compras Corporativas.

Unidade de analise: caso de compra identificado por `case_id`.

Inicio do caso: registro da solicitacao de compra.

Fim do caso: pagamento registrado.

Premissas:

- Os dados serao sinteticos e nao representarao uma empresa real.
- O fluxo sera simples o bastante para gerar, minerar e explicar desvios dentro do prazo do TCC.
- O pagamento entra como evento de fechamento do caso, mas nao sera o principal foco analitico.
- Validacao financeira nao sera uma etapa obrigatoria do fluxo v0.1; se necessario, podera aparecer como atributo sintetico auxiliar.

## Fluxo To-Be

| Ordem | Evento | Descricao |
| --- | --- | --- |
| 1 | `solicitacao_criada` | Solicitante registra a necessidade de compra. |
| 2 | `cotacao_realizada` | Cotacao com fornecedor ou fornecedores e registrada. |
| 3 | `aprovacao_gerencial` | Gestor aprova formalmente a compra no sistema. |
| 4 | `ordem_compra_emitida` | Ordem de compra e emitida apos aprovacao. |
| 5 | `recebimento_registrado` | Produto ou servico e recebido. |
| 6 | `pagamento_registrado` | Pagamento e registrado apos recebimento. |

## OKRs Do MVP

OKR 1 - Reduzir tempo de ciclo de aprovacao.

- Meta sintetica: reduzir o tempo medio de aprovacao de 15 para 10 dias.
- KPI: media de dias entre `solicitacao_criada` e `aprovacao_gerencial`.
- Desvios relacionados: `atraso`, `retrabalho`.

OKR 2 - Aumentar conformidade do processo de compras.

- Meta sintetica: manter conformidade/fitness acima de 0,85.
- KPI: percentual de casos aderentes ao fluxo to-be.
- Desvios relacionados: `pulo_etapa`, `aprovacao_informal`, `retrabalho`.

OKR 3 - Reduzir aprovacoes informais.

- Meta sintetica: manter casos com aprovacao informal abaixo de 10%.
- KPI: percentual de casos com `deviation_type = aprovacao_informal`.
- Desvios relacionados: `aprovacao_informal`.

## Tipos De Caso E Desvios

`sem_desvio`:

- Caso controle.
- Segue todas as etapas do fluxo to-be na ordem esperada.
- Serve como referencia de conformidade para diagnosticos e avaliacao humana.

`atraso`:

- O caso segue a ordem correta, mas apresenta tempo excessivo entre solicitacao e aprovacao.
- Regra inicial: mais de 10 dias entre `solicitacao_criada` e `aprovacao_gerencial`.
- Evidencias textuais esperadas: e-mail de urgencia, cobranca ou ausencia de justificativa formal.

`aprovacao_informal`:

- A ordem de compra avanca antes da aprovacao formal no sistema.
- Regra inicial: `ordem_compra_emitida` ocorre antes de `aprovacao_gerencial`, com evidencia textual de autorizacao informal.
- Evidencias textuais esperadas: e-mail ou mensagem com "pode seguir", "autorizado" ou equivalente.

`pulo_etapa`:

- Uma etapa obrigatoria do fluxo to-be nao aparece no event log.
- Regra inicial: ausencia de cotacao, aprovacao, recebimento ou pagamento.
- Evidencias textuais esperadas: justificativa operacional, urgencia ou ausencia de registro.

`retrabalho`:

- Uma etapa retorna ou se repete por erro, divergencia ou ajuste.
- Regra inicial: repeticao de cotacao, aprovacao ou ordem de compra no mesmo `case_id`.
- Evidencias textuais esperadas: solicitacao de correcao, troca de fornecedor, ajuste de valor ou documento incompleto.

## Hipotese Do TCC

Em um ambiente laboratorial com dados sinteticos, a combinacao de Process Mining, recuperacao de evidencias textuais por `case_id` e diagnostico por LLM permite produzir explicacoes mais rastreaveis sobre desvios operacionais do que a analise isolada do event log, conectando cada desvio a OKRs e KPIs do processo.

## Decisoes Para Congelamento

- OKRs mantidos: tempo de aprovacao, conformidade do fluxo e aprovacoes informais.
- Desvios mantidos: atraso, aprovacao informal, pulo de etapa e retrabalho.
- Escopo mantido em um unico processo: Compras Corporativas.
- Validacao financeira fica fora do fluxo obrigatorio v0.1.
- Pagamento fica dentro do fluxo como fechamento do caso.

## Registro De Congelamento

- Escopo validado pelo orientador em 26/05/2026.
- Desenho de pesquisa validado pelo orientador em 26/05/2026.
- Metodologia organizada conforme o fluxo aprovado.
- A descrição dos cenários foi consolidada neste documento técnico.
- Escopo congelado documentalmente em 29/05/2026.
