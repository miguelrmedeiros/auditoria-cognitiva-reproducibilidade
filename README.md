# Auditoria Cognitiva de Processos — Pacote de Reprodução

Pacote técnico para reproduzir um experimento que combina Process Mining com
PM4Py, recuperação de evidências textuais por `case_id`, diagnósticos gerados
por modelo de linguagem e triangulação entre desvios, KPIs e OKRs.

Todos os casos, eventos, mensagens, fornecedores e valores são sintéticos.
Este repositório não contém texto acadêmico, versões editoriais, históricos de
produção de documentos ou dados corporativos reais.

## Versão reproduzível

- Pacote: `0.2.1`.
- Tag: `repro-v0.2.1`.
- Repositório: <https://github.com/miguelrmedeiros/auditoria-cognitiva-reproducibilidade>.
- Commit da tag: `git rev-list -n 1 repro-v0.2.1`.
- Python de referência: `3.12.13`.
- Modelo registrado: `gpt-4.1-mini`.

## Conteúdo

```text
data/synthetic/       event log e comunicações sintéticas
docs/                 cenários, prompts e instrumento de avaliação
fixtures/llm/         respostas LLM congeladas para reprodução sem API
src/                  código do pipeline científico
scripts/              verificador e atalho de execução
reproducibility/      manual, ambiente e manifestos SHA-256
```

A pasta `results/` é criada durante a execução e não é versionada.

## Instalação

```powershell
git clone https://github.com/miguelrmedeiros/auditoria-cognitiva-reproducibilidade.git
Set-Location auditoria-cognitiva-reproducibilidade
git checkout repro-v0.2.1
py -3.12 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install --upgrade pip
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
```

## Verificar o pacote

```powershell
& '.\.venv\Scripts\python.exe' scripts\verify_reproducibility.py --check
```

Resultado esperado: `REPRODUCIBILITY_OK`.

## Reproduzir sem chamadas de API

Pipeline principal:

```powershell
& '.\scripts\run_reproducibility.ps1' -Mode core-reuse
```

Fase 3:

```powershell
& '.\scripts\run_reproducibility.ps1' -Mode phase3-reuse
```

Os modos `reuse` materializam as respostas congeladas de `fixtures/llm/` e
regeneram os demais resultados. Assim, a validação não depende de credencial,
disponibilidade externa ou variação de uma nova resposta do modelo.

O modo da Fase 3 termina no pacote de avaliação assistida. O estudo original
utilizou revisão e ratificação pelo próprio autor, sem segundo avaliador
independente; esse pacote ratificado não integra o repositório. Gráficos só são
gerados quando o executor fornece localmente um arquivo de avaliação validado,
conforme o manual.

## Regenerar respostas pela API

Crie localmente `key.txt`, arquivo protegido pelo `.gitignore`:

```text
OPENAI_API_KEY=sua_chave_aqui
```

Depois execute:

```powershell
& '.\scripts\run_reproducibility.ps1' -Mode core-api
& '.\scripts\run_reproducibility.ps1' -Mode phase3-api
```

Novas respostas podem variar. A comparação deve considerar estrutura,
identificadores citados, aderência às evidências e métricas, não identidade
textual.

## Controles principais

- 2.995 eventos sintéticos e 500 casos;
- 150 casos com desvios controlados;
- 50 comunicações do experimento principal;
- 100 comunicações da Fase 3;
- 15 diagnósticos congelados no pipeline principal;
- 40 diagnósticos congelados na Fase 3;
- prompts distintos do pipeline principal e da Fase 3 documentados;
- validação de `case_id` e de identificadores de evidência;
- manifestos SHA-256 dos arquivos publicados;
- verificação automática contra credenciais, caminhos locais e materiais fora
  do escopo técnico.

O procedimento detalhado está em
[`reproducibility/MANUAL_REPRODUCAO_OUTRA_MAQUINA.md`](reproducibility/MANUAL_REPRODUCAO_OUTRA_MAQUINA.md).

## Licenças

- Código e scripts: MIT, conforme `LICENSE`.
- Dados sintéticos e documentação técnica: CC BY 4.0, conforme
  `LICENSE-DATA-DOCS.md`.
