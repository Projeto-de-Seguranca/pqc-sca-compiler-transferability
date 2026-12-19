# PoC: transferência de DL-SCA entre compiladores (traços simulados)

Primeira versão da PoC das issues #11 e #12. Ainda não usa hardware: os traços vêm da emulação do binário.

```mermaid
flowchart LR
  A[src/poly_frommsg.c] -->|make: gcc/clang × O0..Os| B[build/*.elf]
  B -->|simulate.py: Unicorn + distância de Hamming| C[data/sim/*.npz]
  C -->|attack.py: MLP por configuração| D[data/results/transfer_*.csv]
```

## Como rodar

Requisitos: `gcc`, `clang`, `make` e [uv](https://docs.astral.sh/uv/).

```sh
cd code
make                          # 10 binários em build/
uv run simulate.py            # 20 000 traços por binário (~5 min em 16 núcleos)
uv run attack.py --sigma 1    # matriz de transferência
```

## Decisões e limites

- **Alvo:** `poly_frommsg` da referência do Kyber, na versão anterior ao patch `cmov_int16` de 2024. O código gerado muda muito com a flag: o clang -O2 e o gcc -O3 vetorizam com SSE, o -O0 não.
- **Arquitetura:** x86-64, porque é o que compila com gcc e clang nesta máquina. O passo natural é o Cortex-M4 (pqm4), que pede o `arm-none-eabi-gcc` e o modo ARM do Unicorn.
- **Modelo de vazamento:** uma amostra por instrução, igual à distância de Hamming entre os registradores (16 GPRs + 16 XMM) antes e depois dela. Sem efeitos de pipeline nem de memória.
- **Janela:** as primeiras 400 instruções, que cobrem o processamento de `msg[0]` em todas as configurações. Os traços não são realinhados: o desalinhamento entre binários faz parte do que se quer medir (PP3).
- **Ruído:** gaussiano, adicionado em `attack.py` (`--sigma`), para variar o SNR sem simular de novo.
- **Alvo do ataque:** o byte `msg[0]` (256 classes), com um traço por ataque.

## Primeiro resultado (σ = 1, 16 000 traços de treino, 4 000 de teste)

Matriz completa em `data/results/transfer_sigma1.csv`. Guessing entropy: 0 recupera o byte, ~127,5 é chute.

- **Na mesma configuração**, o ataque recupera `msg[0]` com um traço em todas as configurações escalares (GE ≈ 0, acurácia > 99%).
- **Entre configurações escalares** (O0, O1, Os, gcc-O2), a transferência quebra: GE de 100 a 135, nível de chute. Isso vale tanto mudando a flag quanto mudando o compilador (apoia PP1 e PP2).
- **clang-O2 e clang-O3** geram código praticamente igual, e o modelo de um funciona no outro (GE ≈ 2), o que é coerente com H1.
- **Código vetorizado** é bem mais difícil mesmo na própria configuração: clang-O2/O3 com GE ≈ 2 (acurácia ~40%) e gcc-O3 com GE ≈ 76. Os registradores XMM juntam os bits de vários coeficientes em uma só amostra.
- Alguns pares cruzados ficam entre 15 e 50 (transferência parcial). Ainda não foi investigado por quê.

Ainda falta: variar σ, testar realinhamento e treino com configurações misturadas (PP3, H3), e repetir com seeds diferentes para ter barras de erro.
