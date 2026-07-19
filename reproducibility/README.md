# Controles de reprodução 0.2.1

Esta pasta contém os controles independentes do pipeline científico.

| Arquivo | Finalidade |
| --- | --- |
| `MANUAL_REPRODUCAO_OUTRA_MAQUINA.md` | instalação, execução e validação |
| `ARTIFACTS.md` | inventário de entradas, código, fixtures e saídas |
| `environment.json` | ambiente de referência |
| `manifest-sha256.json` | hashes e categorias em formato estruturado |
| `manifest-sha256.txt` | hashes em formato portável |

Verificação sem dependências externas:

```powershell
py -3.12 scripts\verify_reproducibility.py --check
```

O verificador confirma hashes, contagens semânticas, fixtures LLM, documentação
dos prompts e ausência de credenciais, caminhos pessoais e arquivos fora do
escopo técnico.
