# Protocolo de avaliação dos diagnósticos

Status: executado na Fase 3.

## Objetivo

Avaliar a correção técnica, a aderência às evidências, a rastreabilidade, a
utilidade gerencial e a clareza/cautela dos diagnósticos produzidos pelo LLM.

## Amostra executada

A amostra controlada reuniu 40 casos: cinco sem desvio, dez de atraso, dez de
aprovação informal, dez de pulo de etapa e cinco de retrabalho. Os candidatos
elegíveis foram ordenados por `case_id`, e os primeiros casos de cada cenário
foram selecionados até completar as cotas. Portanto, a seleção foi
determinística e não probabilística.

Todos os casos possuíam evidência textual. Vinte reutilizaram comunicações da
base principal e vinte receberam comunicações sintéticas geradas para completar
a cobertura da Fase 3. O conjunto da Fase 3 contém 100 comunicações.

## Critérios e pesos

Cada diagnóstico recebeu nota de 1 a 5 em cinco critérios:

1. correção técnica, peso 30%;
2. aderência às evidências, peso 25%;
3. rastreabilidade, peso 15%;
4. utilidade gerencial, peso 20%;
5. clareza e cautela, peso 10%.

## Procedimento efetivamente realizado

O preenchimento inicial foi automatizado por regras heurísticas implementadas
com assistência do OpenAI Codex. As regras atribuíram pontuações preliminares
com base em elementos esperados no diagnóstico, identificadores de evidência,
recomendações e limites declarados. O autor revisou os 40 diagnósticos contra o
resumo do event log e as comunicações dos respectivos casos e ratificou o
resultado consolidado.

Não houve segundo avaliador humano independente. Consequentemente, as notas
representam avaliação interna assistida e ratificada pelo autor. Não foram
calculadas medidas de concordância entre avaliadores, e os resultados não devem
ser interpretados como validação externa.

O `flag_alucinacao` do preenchimento automático não constitui detector geral
de alucinações. O resultado igual a zero significa que, na revisão ratificada
dos 40 casos, o autor não identificou afirmação sem suporte ou evidência externa
ao contexto fornecido.

## Classificação

- 4,00 a 5,00: adequado;
- 3,00 a 3,99: parcialmente adequado;
- 1,00 a 2,99: inadequado.

As descrições completas dos critérios e as regras críticas estão em
`docs/instrumento_avaliacao_humana_fase_3.md`.
