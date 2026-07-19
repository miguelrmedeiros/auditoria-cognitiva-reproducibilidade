# Cenarios Controlados Da Fase 3

Data: 2026-07-07
Status: **executado**

## Objetivo

Preparar os cenarios controlados que serao usados na Fase 3 para avaliar se o MVP de auditoria cognitiva consegue:

1. diferenciar casos sem desvio de casos desviantes;
2. detectar desvios estruturais e temporais no event log;
3. recuperar evidencias textuais associadas ao mesmo `case_id`;
4. gerar diagnosticos por LLM condicionados apenas as evidencias fornecidas;
5. conectar diagnosticos a OKRs e KPIs do processo de Compras Corporativas.

Os cenarios abaixo nao ampliam o escopo do MVP v0.1. Eles apenas organizam experimentalmente os tipos de caso ja congelados: `sem_desvio`, `atraso`, `aprovacao_informal`, `pulo_etapa` e `retrabalho`.

## Premissas

- Os dados permanecem sinteticos.
- O processo piloto permanece Compras Corporativas.
- A unidade de analise permanece o `case_id`.
- A recuperacao textual permanece deterministica por `case_id`.
- O LLM nao detecta desvios; ele apenas explica desvios previamente detectados.
- Nao serao usados dados reais, n8n, RPA, interface visual, NER avancado, embeddings, banco vetorial ou busca semantica.
- A avaliacao humana deve focar a qualidade do diagnostico, nao a performance produtiva do sistema.

## Matriz Dos Cenarios

| Cenario | Tipo de caso | Objetivo experimental | Comportamento esperado no event log | Evidencia textual esperada | Saida esperada |
| --- | --- | --- | --- | --- | --- |
| C0 | `sem_desvio` | Verificar se o fluxo conforme e reconhecido como controle. | Sequencia completa to-be: solicitacao, cotacao, aprovacao, ordem, recebimento e pagamento. | Confirmacao formal ou mensagem neutra de contexto. | Caso sem desvio; nao deve gerar diagnostico de falha. |
| C1 | `atraso` | Avaliar deteccao de violacao temporal sem quebra da sequencia. | Sequencia to-be preservada, mas aprovacao ocorre apos mais de 10 dias. | Cobranca, urgencia ou aprovacao tardia. | Desvio temporal associado ao OKR 1 e KPI de tempo de aprovacao. |
| C2 | `aprovacao_informal` | Avaliar deteccao de inversao entre ordem de compra e aprovacao formal. | `ordem_compra_emitida` ocorre antes de `aprovacao_gerencial`. | Mensagem do tipo "pode seguir" ou autorizacao informal. | Desvio de governanca associado ao OKR 3. |
| C3 | `pulo_etapa` | Avaliar deteccao de ausencia de etapa obrigatoria. | Uma etapa to-be esta ausente, como cotacao, aprovacao, recebimento ou pagamento. | Justificativa operacional, urgencia ou indicio de registro incompleto. | Desvio estrutural associado ao OKR 2. |
| C4 | `retrabalho` | Avaliar deteccao de repeticao de atividade. | Cotacao, aprovacao ou ordem de compra aparece mais de uma vez no mesmo caso. | Mensagem de correcao, divergencia de valor, fornecedor ou documento. | Desvio operacional associado a OKR 1 e OKR 2. |

## Amostra Executada

A Fase 3 trabalhou com uma amostra controlada de 40 diagnósticos. Os casos
elegíveis foram ordenados por `case_id`, e os primeiros registros de cada
cenário foram selecionados até completar as cotas. A seleção foi, portanto,
determinística e não probabilística.

| Grupo | Quantidade executada | Observacao |
| --- | ---: | --- |
| Controle `sem_desvio` | 5 | Usado para verificar ausência de falso positivo. |
| `atraso` | 10 | Importante para avaliar desvio temporal e OKR 1. |
| `aprovacao_informal` | 10 | Importante para avaliar risco de governanca e OKR 3. |
| `pulo_etapa` | 10 | Importante para avaliar conformidade estrutural e OKR 2. |
| `retrabalho` | 5 | Complementa a avaliacao de recorrencia/correcao. |

Todos os casos possuíam evidência textual. Vinte reutilizaram comunicações da
base principal e vinte receberam comunicações sintéticas geradas para completar
a cobertura da Fase 3, totalizando 100 comunicações.

## Criterios De Aceite Por Cenario

| Cenario | Criterio tecnico de aceite | Criterio de diagnostico |
| --- | --- | --- |
| C0 - sem desvio | Caso nao deve aparecer como desvio consolidado. | Se avaliado, o texto deve reconhecer ausencia de indicio de desvio e nao inventar causa. |
| C1 - atraso | `approval_lag_days > 10` e desvio `atraso` detectado. | Diagnostico deve citar atraso temporal e limitar causa a evidencia disponivel. |
| C2 - aprovacao informal | Ordem de compra antes da aprovacao formal. | Diagnostico deve citar inversao de ordem e evidencia de autorizacao informal. |
| C3 - pulo etapa | Pelo menos uma etapa obrigatoria ausente. | Diagnostico deve indicar etapa ausente e impacto na conformidade. |
| C4 - retrabalho | Pelo menos uma atividade repetida. | Diagnostico deve explicar repeticao e possivel impacto em prazo/conformidade. |

## Metricas A Consolidar

| Dimensao | Metrica | Origem |
| --- | --- | --- |
| Deteccao | Casos classificados por tipo de desvio | `results/tables/conformance_cases_v0_1.csv` |
| Deteccao | Desvios consolidados | `results/tables/deviations_consolidated_v0_1.csv` |
| Processo | Fitness estrutural medio | `results/reports/conformance_fitness_v0_1.md` |
| Processo | Taxa de sequencia aderente ao fluxo to-be | `results/tables/kpi_summary_v0_1.csv` |
| Evidencia | Casos com evidencia textual | `results/tables/rag_contexts_v0_1.csv` |
| Evidencia | Links evidencia-caso | `results/tables/rag_evidence_links_v0_1.csv` |
| LLM | Diagnosticos validados automaticamente | `results/tables/llm_diagnostics_v0_1.csv` |
| Gerencial | Diagnosticos triangulados por OKR/KPI | `results/tables/okr_kpi_diagnostics_v0_1.csv` |
| Humana | Correcao, relevancia, utilidade e aderencia | Instrumento da Fase 3 |

## Fluxo De Execucao Recomendado

1. Confirmar que o escopo congelado continua valido.
2. Definir a amostra de casos por tipo de cenario.
3. Garantir que os casos selecionados possuam evidencia textual suficiente.
4. Executar ou reutilizar o pipeline:

```powershell
.venv\Scripts\python.exe src\run_pipeline.py --reuse-llm
```

5. Se for necessario gerar novos diagnosticos, executar sem `--reuse-llm` apos validar a credencial:

```powershell
.venv\Scripts\python.exe src\run_pipeline.py
```

6. Exportar a amostra de diagnosticos para avaliacao humana.
7. Aplicar o instrumento de avaliacao.
8. Consolidar resultados no relatório técnico da avaliação.

## Hipoteses Operacionais Por Cenario

| Cenario | Hipotese operacional |
| --- | --- |
| C0 | Casos conformes nao devem ser classificados como desvios. |
| C1 | A combinacao de regra temporal e evidencia textual deve produzir diagnosticos mais explicaveis sobre atraso do que o KPI isolado. |
| C2 | A recuperacao por `case_id` deve permitir que o LLM explique aprovacao informal sem inventar responsaveis ou causas. |
| C3 | A deteccao de etapa ausente deve conectar desvio estrutural ao OKR de conformidade. |
| C4 | A repeticao de atividades deve ser interpretada como retrabalho e relacionada a impacto operacional. |

## Riscos E Controles

| Risco | Controle |
| --- | --- |
| Amostra textual pequena | Trabalhar com 30 a 50 diagnosticos e declarar limitacao. |
| LLM criar causa nao evidenciada | Prompt restritivo, validacao automatica de IDs e avaliacao humana de aderencia. |
| Casos sem evidencia serem diagnosticados indevidamente | Nao enviar ao LLM casos sem evidencia textual. |
| Desequilibrio entre tipos de desvio | Definir cota minima por cenario. |
| Atraso por expansao tecnica | Manter extras fora do MVP v0.1. |

## Saida Esperada Da Fase 3

Ao final da execucao dos cenarios controlados, devem existir:

- uma amostra de diagnosticos avaliaveis;
- tabela de avaliacao humana;
- medias por criterio;
- analise por tipo de desvio;
- limites observados;
- insumos para o relatório técnico da avaliação.

## Decisao

Os cenários controlados foram executados e preservados no pacote. A seleção
por cotas assegura cobertura dos cinco cenários, mas não permite inferência
estatística nem substitui amostragem probabilística.
