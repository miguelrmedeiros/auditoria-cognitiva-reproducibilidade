# Manual de reprodução em outra máquina

## 1. Objetivo

Este manual descreve como verificar e executar o pacote 0.2.0 em uma instalação
limpa. O procedimento recomendado usa respostas LLM congeladas e, portanto,
não exige credencial nem nova chamada à API.

## 2. Identificação obrigatória

Use a tag `repro-v0.2.0`:

```powershell
git describe --tags --exact-match
git rev-parse HEAD
```

O primeiro comando deve retornar `repro-v0.2.0`. Registre o segundo valor no
relatório de reprodução.

## 3. Requisitos

- Windows 10 ou 11;
- PowerShell 5.1 ou 7;
- Git;
- Python 3.12, preferencialmente 3.12.13;
- acesso à internet para instalar dependências;
- credencial OpenAI somente para os modos que regeneram respostas.

## 4. Obter o pacote

```powershell
git clone https://github.com/miguelrmedeiros/auditoria-cognitiva-reproducibilidade.git tcc-reproducao
Set-Location tcc-reproducao
git checkout repro-v0.2.0
```

## 5. Verificar antes de instalar

O verificador utiliza apenas a biblioteca padrão do Python:

```powershell
py -3.12 scripts\verify_reproducibility.py --check
```

Resultado esperado:

```text
REPRODUCIBILITY_OK
package_version=0.2.0
```

Essa etapa valida:

- hashes SHA-256;
- 2.995 eventos e 500 casos;
- 150 casos desviantes;
- 50 comunicações principais e 100 da Fase 3;
- 15 respostas LLM principais e 40 da Fase 3;
- identificadores de casos e evidências;
- documentação dos prompts;
- ausência de credenciais, caminhos pessoais e formatos fora do escopo.

## 6. Criar o ambiente

```powershell
py -3.12 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install --upgrade pip
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
```

## 7. Reproduzir o pipeline principal sem API

```powershell
& '.\scripts\run_reproducibility.ps1' -Mode core-reuse
```

O procedimento:

1. verifica o pacote;
2. regenera os dados sintéticos com semente controlada;
3. descobre o processo com PM4Py;
4. calcula conformidade, desvios e KPIs;
5. recupera evidências por `case_id`;
6. materializa as 15 respostas LLM congeladas;
7. executa a triangulação com OKRs e KPIs;
8. produz relatórios e tabelas em `results/`.

O status final esperado é `ok`.

## 8. Reproduzir a Fase 3 sem API

```powershell
& '.\scripts\run_reproducibility.ps1' -Mode phase3-reuse
```

Esse modo prepara a amostra controlada, materializa 40 respostas congeladas,
aplica deterministicamente o instrumento assistido e gera as tabelas para
revisão humana. Ele não gera os gráficos finais, pois isso exigiria tratar a
avaliação assistida como validação humana independente.

Depois da revisão por avaliador humano, salve o pacote validado como
`results/tables/fase_3_avaliacao_validacao_humana_pacote_v0_1.csv` e execute:

```powershell
& '.\.venv\Scripts\python.exe' '.\src\generate_phase3_evaluation_charts.py'
```

## 9. Regenerar respostas pela API

Crie `key.txt` somente na máquina de execução:

```text
OPENAI_API_KEY=sua_chave_aqui
```

O arquivo está protegido pelo `.gitignore`. Execute:

```powershell
& '.\scripts\run_reproducibility.ps1' -Mode core-api
& '.\scripts\run_reproducibility.ps1' -Mode phase3-api
```

As respostas novas podem variar em redação, tokens e latência. A validação deve
comparar estrutura, aderência às evidências e métricas semânticas.

## 10. Inspecionar as saídas

Principais caminhos gerados:

```text
results/figures/
results/reports/
results/tables/
```

O arquivo `results/reports/pipeline_execution_v0_1.json` registra status,
versões, etapas, métricas e hashes da execução local. Como contém horários e
caminhos da máquina do avaliador, ele não integra o pacote publicado.

## 11. Registrar evidências

Recomenda-se registrar fora do repositório:

```powershell
git describe --tags --exact-match
git rev-parse HEAD
py -3.12 --version
& '.\.venv\Scripts\python.exe' scripts\verify_reproducibility.py --check
```

Também registre o status do pipeline, as contagens obtidas e qualquer diferença
de versão ou plataforma.

## 12. Critério de conclusão

A reprodução é considerada aprovada quando:

- a tag e o commit foram registrados;
- o manifesto retorna `REPRODUCIBILITY_OK`;
- o pipeline principal termina com status `ok`;
- as contagens semânticas esperadas são preservadas;
- diferenças de respostas novas são explicadas quando a API é utilizada;
- nenhuma credencial é incorporada às evidências.
