# Transferibilidade de modelos de Deep Learning em ataques de canal lateral contra implementações de criptografia pós-quântica sob diferentes configurações de compilação

**Disciplina:** Segurança da Informação, 2026.2, UFAPE
**Professor:** Sérgio Mendonça

## Equipe
| Nome | Papel | GitHub |
|---|---|---|
| Analice | Product Owner / Scrum Master / Desenvolvimento | @analicecs |
| Nathan | Desenvolvimento | @nathanedhuardo |
| Otávio | Desenvolvimento | @JOTdS |
| Raylandson | Desenvolvimento | @Raylandson |
| Saymon | Desenvolvimento | @DavidSaymmon |

## Pergunta de pesquisa
Como as transformações introduzidas por diferentes compiladores e níveis de otimização afetam a transferibilidade de modelos de deep learning usados em ataques de canal lateral contra implementações de criptografia pós-quântica?

## Estrutura
```text
pqc-sca-compiler-transferability/
├── code/
├── data/
├── docs/
│   └── diagrams/
├── paper/
├── refs/
└── slides/
```

## Como executar
A PoC (traços simulados, sem hardware) fica em `code/`. Requisitos, comandos e resultados estão em [`code/README.md`](code/README.md). O artigo fica em `paper/` ([`paper/README.md`](paper/README.md)).

## Fluxo de trabalho
Branch padrão: `develop`
Branch para versões estáveis: `main`

```mermaid
flowchart LR
    F["feature/nome"] -- "Pull Request" --> D["develop (padrão)"]
    D -- "fim da sprint (tag)" --> M["main (estável)"]
```

## Tags
sprint-1, sprint-2, sprint-3, sprint-4, v1.0