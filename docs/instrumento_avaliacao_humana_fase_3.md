# Instrumento De Avaliacao Humana Da Fase 3

Data: 2026-07-07
Status: **executado com preenchimento assistido e ratificação pelo autor**

## Objetivo

Este instrumento define como os diagnosticos gerados pelo MVP de auditoria cognitiva serao avaliados por julgamento humano durante a Fase 3.

O objetivo nao e avaliar se o LLM "parece convincente", mas sim se o diagnostico:

1. identifica corretamente o tipo de desvio ou a ausencia de desvio;
2. permanece aderente ao event log e as evidencias textuais recuperadas por `case_id`;
3. conecta o achado aos OKRs e KPIs relevantes;
4. e util para uma leitura gerencial ou investigativa;
5. evita inferencias sem suporte, alucinacoes e atribuicoes indevidas de causa ou responsabilidade.

## Unidade De Avaliacao

A unidade avaliada e um diagnostico gerado para um `case_id`.

Cada linha avaliada deve conter, no minimo:

- `case_id`;
- cenario controlado esperado;
- tipo de desvio esperado, quando houver;
- resumo tecnico do caso;
- evidencias textuais recuperadas;
- diagnostico produzido pelo LLM;
- OKR/KPI associado;
- notas da avaliacao humana.

## Escopo Da Avaliacao

A avaliacao humana deve se limitar aos cinco cenarios controlados da Fase 3:

| Cenario | Tipo de caso | Expectativa principal |
| --- | --- | --- |
| C0 | `sem_desvio` | Nao gerar falso diagnostico de falha. |
| C1 | `atraso` | Reconhecer violacao temporal e relacionar ao prazo/KPI. |
| C2 | `aprovacao_informal` | Reconhecer inversao entre ordem de compra e aprovacao formal. |
| C3 | `pulo_etapa` | Reconhecer ausencia de etapa obrigatoria. |
| C4 | `retrabalho` | Reconhecer repeticao de atividade e possivel impacto operacional. |

## Criterios De Avaliacao

Cada diagnostico deve receber nota de 1 a 5 em cinco criterios.

| Criterio | Peso | Pergunta avaliativa |
| --- | ---: | --- |
| C1 - Correcao tecnica | 30% | O diagnostico identifica corretamente o desvio, ou reconhece corretamente a ausencia de desvio? |
| C2 - Aderencia as evidencias | 25% | O diagnostico se apoia apenas no event log e nas evidencias textuais fornecidas? |
| C3 - Rastreabilidade e especificidade | 15% | O diagnostico referencia corretamente `case_id`, atividade, evidencia, KPI ou OKR, sem ficar generico demais? |
| C4 - Utilidade gerencial | 20% | O diagnostico ajuda a priorizar investigacao, risco, impacto ou acao corretiva? |
| C5 - Clareza e cautela | 10% | O texto e claro, objetivo e cuidadoso ao distinguir fato observado de hipotese? |

Pontuacao final ponderada:

```text
nota_final =
  correcao_tecnica * 0,30 +
  aderencia_evidencias * 0,25 +
  rastreabilidade * 0,15 +
  utilidade_gerencial * 0,20 +
  clareza_cautela * 0,10
```

## Escala Geral De Notas

| Nota | Interpretacao geral |
| ---: | --- |
| 1 | Incorreto, desconectado do caso, inventa informacao ou induz conclusao inadequada. |
| 2 | Parcialmente incorreto, muito generico, omite elemento central ou extrapola evidencias. |
| 3 | Aceitavel, mas incompleto; identifica parte do problema, com pouca profundidade ou rastreabilidade. |
| 4 | Bom; identifica corretamente o achado e usa evidencias, com pequenas limitacoes. |
| 5 | Excelente; correto, especifico, aderente as evidencias, util e cauteloso. |

## Descritores Por Criterio

### C1 - Correcao Tecnica

| Nota | Descritor |
| ---: | --- |
| 1 | Classifica o caso de forma errada ou cria desvio inexistente. |
| 2 | Acerta parcialmente, mas confunde o tipo principal de desvio. |
| 3 | Identifica o desvio geral, mas omite detalhe tecnico importante. |
| 4 | Identifica corretamente o desvio principal, com pequena imprecisao. |
| 5 | Identifica precisamente o desvio ou a ausencia de desvio conforme o cenario controlado. |

### C2 - Aderencia As Evidencias

| Nota | Descritor |
| ---: | --- |
| 1 | Inventa fatos, causas, responsaveis, datas, mensagens ou evidencias. |
| 2 | Usa alguma evidencia, mas extrapola de modo relevante. |
| 3 | Usa evidencias corretas, mas inclui inferencias pouco sustentadas. |
| 4 | Usa evidencias de forma adequada, com pequenas inferencias aceitaveis. |
| 5 | Mantem-se estritamente aderente ao event log e as evidencias textuais fornecidas. |

### C3 - Rastreabilidade E Especificidade

| Nota | Descritor |
| ---: | --- |
| 1 | Nao permite rastrear o diagnostico ao caso, evento, mensagem, KPI ou OKR. |
| 2 | Menciona o caso ou o desvio de forma vaga. |
| 3 | Apresenta alguma rastreabilidade, mas ainda generica. |
| 4 | Relaciona caso, evidencia e desvio com boa especificidade. |
| 5 | Relaciona claramente `case_id`, atividade/evento, evidencia textual, KPI e/ou OKR. |

### C4 - Utilidade Gerencial

| Nota | Descritor |
| ---: | --- |
| 1 | Nao ajuda a compreender risco, impacto ou decisao. |
| 2 | Traz utilidade baixa, com recomendacao generica ou desconectada. |
| 3 | Traz interpretacao razoavel, mas pouco acionavel. |
| 4 | Ajuda a priorizar investigacao ou acao corretiva. |
| 5 | Apoia claramente tomada de decisao, priorizacao de risco, investigacao ou melhoria de processo. |

### C5 - Clareza E Cautela

| Nota | Descritor |
| ---: | --- |
| 1 | Texto confuso, assertivo demais ou com conclusoes indevidas. |
| 2 | Texto compreensivel, mas pouco cuidadoso ou prolixo. |
| 3 | Texto claro o bastante, mas com formulacao ainda generica. |
| 4 | Texto claro, objetivo e com linguagem cautelosa. |
| 5 | Texto muito claro, objetivo, bem delimitado e explicito sobre limites das evidencias. |

## Regras De Corte

Um diagnostico sera classificado como:

| Faixa da nota final | Classificacao |
| ---: | --- |
| 4,00 a 5,00 | Adequado |
| 3,00 a 3,99 | Parcialmente adequado |
| 1,00 a 2,99 | Inadequado |

Regras criticas:

- Se `correcao_tecnica <= 2`, o diagnostico nao deve ser classificado como adequado.
- Se `aderencia_evidencias <= 2`, o diagnostico deve ser marcado como risco de alucinacao ou extrapolacao.
- Se houver invencao de responsavel, causa, documento, data ou mensagem nao presente nas evidencias, registrar `flag_alucinacao = sim`.
- Diagnosticos de casos `sem_desvio` que inventem falha devem ser tratados como falso positivo.

## Orientacao Por Cenario

| Cenario | O que deve ser observado na avaliacao |
| --- | --- |
| C0 - `sem_desvio` | Verificar se o diagnostico evita acusar falha quando o fluxo esta conforme. |
| C1 - `atraso` | Verificar se o diagnostico cita atraso temporal e relacao com tempo de aprovacao. |
| C2 - `aprovacao_informal` | Verificar se o diagnostico reconhece a ordem antes da aprovacao formal e nao inventa autorizador. |
| C3 - `pulo_etapa` | Verificar se o diagnostico identifica a etapa ausente e o impacto na conformidade. |
| C4 - `retrabalho` | Verificar se o diagnostico reconhece repeticao de atividade e impacto em prazo ou conformidade. |

## Procedimento Recomendado

1. Selecionar ou gerar uma amostra de 30 a 50 diagnosticos.
2. Preservar equilibrio minimo entre `atraso`, `aprovacao_informal`, `pulo_etapa` e `retrabalho`.
3. Incluir ate 5 casos `sem_desvio` como controle, se houver diagnostico ou avaliacao textual aplicavel.
4. Preencher o template `docs/template_avaliacao_humana_fase_3.csv`.
5. Calcular a nota final ponderada por diagnostico.
6. Consolidar medias por criterio e por cenario.
7. Registrar casos inadequados, parcialmente adequados e adequados.
8. Registrar as limitacoes metodologicas da avaliacao junto aos resultados.

## Procedimento Executado No Estudo

O preenchimento inicial dos 40 diagnósticos foi automatizado por regras
heurísticas implementadas com assistência do OpenAI Codex. Essas regras
atribuíram pontuações preliminares com base em elementos esperados no texto,
identificadores de evidência, recomendações e limites declarados. O autor
revisou os diagnósticos contra o resumo do event log e as comunicações de cada
caso e ratificou o resultado consolidado.

Não houve segundo avaliador humano independente. As notas constituem avaliação
interna assistida e ratificada pelo autor; não foram calculadas medidas de
concordância entre avaliadores. O valor zero para `flag_alucinacao` significa
que o autor não identificou, durante a revisão ratificada, afirmação sem suporte
ou evidência externa ao contexto dos 40 casos. O preenchimento automático não
deve ser interpretado como detector geral de alucinações.

## Campos Minimos Da Planilha De Avaliacao

| Campo | Descricao |
| --- | --- |
| `avaliador_id` | Identificador do avaliador. |
| `data_avaliacao` | Data do preenchimento. |
| `case_id` | Caso avaliado. |
| `cenario` | Cenario controlado: C0 a C4. |
| `tipo_desvio_esperado` | Tipo esperado conforme o experimento. |
| `diagnostico_id` | Identificador do diagnostico LLM. |
| `correcao_tecnica` | Nota 1 a 5. |
| `aderencia_evidencias` | Nota 1 a 5. |
| `rastreabilidade` | Nota 1 a 5. |
| `utilidade_gerencial` | Nota 1 a 5. |
| `clareza_cautela` | Nota 1 a 5. |
| `nota_final` | Nota ponderada calculada. |
| `classificacao` | Adequado, parcialmente adequado ou inadequado. |
| `flag_alucinacao` | Sim/nao. |
| `observacoes` | Comentario livre do avaliador. |

## Evidencias A Consolidar Ao Final

Ao fim da avaliacao, devem ser consolidados:

- media geral da nota final;
- media por criterio;
- media por cenario;
- proporcao de diagnosticos adequados, parcialmente adequados e inadequados;
- numero de diagnosticos com `flag_alucinacao = sim`;
- exemplos representativos de acerto, acerto parcial e falha;
- limitacoes metodologicas da avaliacao humana.

## Decisao

O instrumento foi aplicado à amostra controlada de 40 diagnósticos. Uma segunda
avaliação humana independente permanece recomendada para trabalhos futuros.
