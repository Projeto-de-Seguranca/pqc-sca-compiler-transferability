# PoC: transferência de DL-SCA entre compiladores (traços simulados)

PoC das issues #11 e #12. A equipe não tem hardware de medição, então os traços vêm da emulação do binário compilado. A justificativa e as ameaças à validade estão em `docs/lacuna-perguntas-hipoteses.md`.

```mermaid
flowchart LR
  S[src/poly_*.c] -->|make: gcc/clang × O0..Os × M4/x86| B[build/alvo/arch/*.elf]
  B -->|simulate.py: Unicorn + modelo de Hamming| T[data/sim/alvo/arch/*.npz]
  T -->|attack.py: MLP, ruído, jitter| R[data/results/alvo/arch/*.csv]
  R -->|report.py| H[tabelas e heatmaps]
  B -->|similarity.py: instruções executadas| R
```

## Como rodar

Requisitos: `gcc`, `clang`, `make`, [uv](https://docs.astral.sh/uv/) e o [Arm GNU Toolchain](https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads) (`arm-none-eabi`). O Makefile procura o toolchain em `~/.local/opt/armgcc/*/bin/`; para outro lugar, passe `make ARMGCC=/caminho/bin/`. Não precisa de sudo: é só extrair o `.tar.xz`.

```sh
cd code
make                                                         # 40 binários: 2 alvos × 2 arch × 2 compiladores × 5 flags
uv run simulate.py --target frommsg --arch m4                # 20 000 traços por binário (~1 min em 16 núcleos)
uv run attack.py --target frommsg --arch m4 --seeds 3        # matriz de transferência 10×10
uv run attack.py --target frommsg --arch m4 --mode loo       # treino misturado (H3)
uv run attack.py --target frommsg --arch m4 --mode finetune  # fine-tuning com K traços (PP3)
uv run attack.py ... --sigma 2 --jitter 10 [--align]         # mais ruído, desalinhamento, realinhamento
uv run report.py ../data/results/frommsg/m4/matrix_s1_j0.csv # tabela média ± desvio e heatmap PNG
uv run similarity.py --target frommsg --arch m4 ../data/results/frommsg/m4/matrix_s1_j0.csv
```

## Desenho

- **Alvos** (`src/`), ambos da referência do Kyber, nas versões anteriores às correções de 2024:
  - `poly_frommsg`: codifica a mensagem. É a versão afetada pelo "clangover".
  - `poly_tomsg`: decodifica a mensagem. Usa a divisão por q do KyberSlash. No M4, o gcc-Os gera `udiv` e as outras configurações geram multiplicação por constante.
- **Plataformas:** Cortex-M4 (Thumb-2, a principal) e x86-64 (com SSE, para comparar).
- **Configurações:** {arm-none-eabi-gcc 14.2 ou gcc 16, clang 23} × {-O0, -O1, -O2, -O3, -Os}.
- **Modelo de vazamento:** uma amostra por instrução, igual à distância de Hamming dos registradores antes/depois da instrução mais o peso de Hamming dos dados lidos ou escritos na memória.
- **Janela:** as primeiras 400 instruções, que cobrem o processamento de `msg[0]` em todas as configurações.
- **Ataque:** um MLP (200, 200), ou com `--model cnn` uma CNN 1D pequena (`cnn.py`, no estilo de Zaid et al.), recupera `msg[0]` (256 classes) com um traço. Usa 16 000 traços de perfil e 4 000 de teste, nunca vistos no treino.
- **Métricas:** guessing entropy (GE) é a posição média do byte correto no ranking: 0 recupera o byte e 127,5 é chute. Empates (por exemplo, classes que não apareceram no treino) contam pelo posto médio. Também a acurácia top-1. Média ± desvio entre 3 seeds (ruído, jitter e inicialização da rede).

## Resultados

Todos os CSVs e heatmaps estão em `data/results/<alvo>/<arch>/`. Os números abaixo são a média de 3 seeds com σ = 1, salvo indicação.

### 1. A transferência quebra entre "famílias" de código (PP1, PP2)

![frommsg M4](../data/results/frommsg/m4/matrix_s1_j0.png)

- **`frommsg` no M4:** na própria configuração, todas chegam a GE ≈ 0. Fora dela, a transferência só funciona dentro de grupos que geram código quase igual:
  - {gcc-O1, gcc-O2, gcc-Os}: GE 0,5 a 6;
  - {clang-O1, clang-Os}: idênticos;
  - {clang-O2, clang-O3}: idênticos.
  - Entre grupos, o GE fica de 60 a 133. Trocar a flag no mesmo compilador quebra tanto quanto trocar de compilador.
- **`tomsg` no M4** é mais severo: só os pares de código idêntico transferem. O **gcc-Os, único com `udiv`, não é atacado por nenhum perfil de outra configuração** (GE 105 a 128).
- **x86:** o mesmo padrão, mas com muito mais variância. O código vetorizado com SSE (clang-O2/O3) é atacado em parte (GE 20 a 60) por quase qualquer perfil, porque o registrador XMM junta os 8 bits e vaza o peso de Hamming do byte de forma "genérica".

### 2. A similaridade do código executado explica a transferência (H1)

`similarity.py` compara os mnemônicos das 400 instruções executadas de cada par de binários (razão do `difflib`) e correlaciona com o GE.

| alvo / arch / condição | Spearman(similaridade, GE) | pares com similaridade ≥ 0,8 e GE < 10 |
|---|---|---|
| frommsg / M4 / σ 1 | −0,65 | 6 de 6 |
| frommsg / M4 / σ 1, jitter 10 | −0,71 | 6 de 6 |
| frommsg / M4 / σ 2 | −0,68 | 6 de 6 |
| frommsg / M4 / σ 4 | −0,63 | 6 de 6 |
| tomsg / M4 / σ 1 | −0,17 | 2 de 5 |
| frommsg / x86 / σ 1 | +0,41 (com operandos: +0,13) | 2 de 6 |

- No M4, a H1 se confirma para o `frommsg`.
- No `tomsg`, só vale a forma forte: código praticamente idêntico.
- No x86, a métrica não explica a transferência, e o efeito do SIMD acima domina.

### 3. Treinar com várias configurações misturadas (H3, `--mode loo`)

O modelo treina com as outras 9 configurações (16 000 traços no total) e ataca a que ficou de fora.

- **`frommsg` no M4:** funciona quando a configuração tem uma "gêmea" no treino (clang-O1/Os/O2/O3, gcc-O2/Os: GE ≤ 1,4; gcc-O1: 30). Falha nas que não têm (clang-O0: 134, gcc-O0: 125, gcc-O3: 132).
- **`tomsg` no M4:** GE de 27 a 127, ou seja, ganho parcial no máximo.
- **Conclusão:** misturar configurações não generaliza para código *novo*. Só cobre código que já estava no treino. A H3, como formulada, não se confirma.

### 4. Ruído e desalinhamento

- **Mais ruído** (σ = 2, 4) degrada principalmente as configurações vetorizadas e deixa o padrão de famílias igual.
- **Jitter** (atraso aleatório de 0 a 10 amostras) **melhora** a transferência entre famílias. Por exemplo, clang-O1 → gcc-O2 vai de 115 para 26. O jitter funciona como data augmentation e impede o modelo de decorar posições exatas.
- **O realinhamento por correlação com o traço médio (`--align`) piorou o resultado** em relação ao jitter sem realinhar. Com código diferente entre configurações, não existe uma referência comum para alinhar. É um resultado negativo, mas útil para a PP3.

### 5. Fine-tuning com poucos traços do alvo (PP3, `--mode finetune`)

Partir do perfil de outra configuração e ajustar com K traços do alvo (20 épocas), comparado com treinar do zero só com esses K traços:

| alvo / modelo | K | do zero (GE médio) | fine-tuning (GE médio, 90 pares) | pares com GE < 10 |
|---|---|---|---|---|
| frommsg / MLP (3 seeds) | 100 | 126,3 | 48,8 | 6% |
| | 500 | 112,1 | 17,4 | 49% |
| | 2000 | 5,7 | 0,5 | 100% |
| frommsg / CNN (1 seed) | 500 | 122,7 | 11,2 | 60% |
| | 2000 | 1,6 | 0,2 | 100% |
| tomsg / MLP (3 seeds) | 500 | 125,4 | 111,0 | 2% |
| | 2000 | 58,3 | 98,5 | 3% |

- No `frommsg`, algumas centenas de traços do alvo bastam. O atacante não precisa de um perfil completo por configuração.
- No `tomsg`, o fine-tuning **falha** e, com K = 2000, fica pior que treinar do zero (transferência negativa). Ressalva: o fine-tuning usa 20 épocas fixas, enquanto o treino do zero vai até o early stopping.

### 6. CNN no lugar do MLP (`--model cnn`)

Os mesmos experimentos com a CNN (3 seeds) levam às mesmas conclusões:

- **`frommsg`:** as mesmas famílias transferem e as outras não. Spearman(similaridade, GE) = −0,69 (−0,74 com jitter).
- **`tomsg`:** ainda mais rígido que o MLP. Fora dos pares de código idêntico, o GE fica entre 123 e 130, e a CNN não aproveita nem a transferência parcial que o MLP conseguia. Spearman = −0,48.
- **Leave-one-out:** o mesmo padrão. Funciona com uma gêmea no treino (GE ≤ 1) e falha em código único (clang-O0: 129, gcc-O0: 131, gcc-O3: 127).

O pooling da CNN, que em tese dá invariância a deslocamento, não resolve a mudança de código. O problema não é desalinhamento, é que a sequência de operações muda.

## Limites conhecidos

- Os traços são simulados (ver ameaças à validade no documento da #8). Os resultados valem como **comparação entre configurações**, não como número absoluto de traços em hardware.
- O fine-tuning da CNN tem uma seed só. Todo o resto tem 3.
- A CNN é pequena e não foi otimizada (sem busca de hiperparâmetros).
- A anomalia "do zero com K = 500 pior que K = 100" era um artefato da métrica (empates entre classes ausentes no treino) e já foi corrigida.
