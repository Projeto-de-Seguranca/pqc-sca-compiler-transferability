# PoC: transferência de DL-SCA entre compiladores (traços simulados)

Primeira versão da PoC das issues #11 e #12. Ainda não usa hardware: os traços vêm da emulação do binário. As perguntas (PP1 a PP4) e as hipóteses (H1 a H3) estão em `docs/lacuna-perguntas-hipoteses.md` (issue #8).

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

### Mais ruído (σ = 2 e 4)

`data/results/transfer_sigma{2,4}.csv`. O desempenho na própria configuração cai, primeiro nas configurações com menos instruções vazando o byte (clang-O1/Os em σ = 4: GE ≈ 18), e o padrão de transferência continua o mesmo. Uma exceção: **gcc-O1 → gcc-Os** passa a transferir com mais ruído (GE 47 em σ = 1, ≈ 13 em σ = 2 e 4). O ruído parece funcionar como regularização. Vale investigar.

### Treino misturado, leave-one-out (PP4, H3, `--loo`)

`data/results/loo_sigma1.csv`. Para cada configuração, o modelo treina com as outras 9 (16 000 traços no total) e ataca a configuração deixada de fora.

- As escalares que não têm "gêmea" continuam no nível de chute: clang-O0/O1/Os com GE ≈ 120 e gcc-O0 com 137. **Só misturar não basta**, o que contraria H3 nesta configuração.
- Há ganho parcial em gcc-O1 (57), gcc-O2 (84) e gcc-Os (95), que têm código parecido entre si.
- gcc-O3 sai melhor no leave-one-out (27) do que com o próprio perfil (76). Isso sugere que o problema do gcc-O3 é falta de dados/modelo, não falta de vazamento.
- clang-O2/O3 (≈ 21) não contam, porque a gêmea está no treino.

Ainda falta: realinhamento e pré-processamento dos traços (PP4), fine-tuning com poucos traços da configuração alvo, e repetir com seeds diferentes para ter barras de erro. Todos os números acima vêm de uma única seed.
