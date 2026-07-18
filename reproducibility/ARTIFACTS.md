# Inventário dos artefatos reproduzíveis

## Entradas versionadas

| Grupo | Caminho | Uso |
| --- | --- | --- |
| Event log | `data/synthetic/event_log_v0_1.csv` | descoberta e conformidade |
| Comunicações | `data/synthetic/comunicacoes_v0_1.json` | recuperação textual por caso |
| Comunicações Fase 3 | `data/synthetic/comunicacoes_fase_3_v0_1.json` | amostra controlada |
| Casos de teste | `data/synthetic/smoke_cases.json` | validação estrutural rápida |
| Respostas LLM principais | `fixtures/llm/llm_diagnostics_v0_1.jsonl` | reprodução sem API |
| Respostas LLM Fase 3 | `fixtures/llm/fase_3_llm_diagnostics_v0_1.jsonl` | reprodução sem API |

## Código

| Etapa | Script principal |
| --- | --- |
| Geração de dados | `src/generate_event_log.py` |
| Descoberta PM4Py | `src/discover_process.py` |
| Conformidade | `src/analyze_conformance.py` |
| Recuperação textual | `src/rag_minimal.py` |
| Diagnósticos LLM | `src/generate_llm_diagnostics.py` |
| Triangulação | `src/triangulate_okr_kpi_diagnostics.py` |
| Orquestração | `src/run_pipeline.py` |
| Amostra Fase 3 | `src/prepare_phase3_sample.py` |
| Diagnósticos Fase 3 | `src/generate_phase3_llm_diagnostics.py` |
| Avaliação assistida | `src/fill_phase3_assisted_evaluation.py` |
| Gráficos da avaliação | `src/generate_phase3_evaluation_charts.py` |

## Saídas

As saídas são regeneradas em `results/` e não são versionadas. Entre elas:

- modelo de processo, variantes e DFG;
- tabelas de conformidade e desvios;
- contextos e vínculos de evidência;
- diagnósticos materializados;
- triangulação OKR × KPI × diagnóstico;
- relatórios de execução e gráficos da Fase 3.

Os manifestos cobrem apenas entradas, código, documentação e fixtures
necessários para produzir essas saídas.
