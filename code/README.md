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
  - {gcc-O1, gcc-O2, gcc-Os}: GE 0,5 a 6 em 4 dos 6 sentidos. Na direção de gcc-O2 ou gcc-Os para gcc-O1, o GE fica em 62 a 65;
  - {clang-O1, clang-Os}: idênticos;
  - {clang-O2, clang-O3}: idênticos.
  - Entre grupos, o GE fica de 60 a 133. Fora desses grupos, trocar a flag no mesmo compilador quebra o ataque tanto quanto trocar de compilador.
- **`tomsg` no M4** é mais severo. Fora dos pares de código idêntico, o MLP consegue só transferências parciais: gcc-Os → gcc-O3 (16) e → gcc-O2 (21), clang-O0 → gcc-O1/O2 (29 e 33). O **gcc-Os, único com `udiv`, não é atacado por nenhum perfil de outra configuração** (GE 105 a 128).
- **x86** (exploratório): o mesmo padrão de famílias, com outras famílias.
  - **`frommsg`:** clang-O0 → gcc-O0 transfere (GE 2), mas o contrário não (114). {clang-O2, clang-O3} transferem entre si (GE ≈ 2). Também há transferência parcial de gcc-O1 → gcc-Os (23) e de gcc-Os → gcc-O2 (22). Os demais pares entre configurações ficam com GE de 100 a 134. O gcc-O3 vetorizado é difícil até na própria configuração (GE 26).
  - **`tomsg`:** fora de clang-O2 ↔ clang-O3, nenhum perfil transfere para outra configuração (GE ≥ 117). Os dois têm código idêntico e ficam em GE ≈ 70, o mesmo valor da própria configuração. Na própria configuração, gcc-O3 fica em 105.
  - Uma versão anterior deste README falava de uma transferência "genérica" do código SSE. Era um artefato da pilha desalinhada na emulação x86, já corrigida.

### 2. A similaridade do código executado explica a transferência (H1)

`similarity.py` compara os mnemônicos das 400 instruções executadas de cada par de binários (razão do `difflib`) e correlaciona com o GE.

| alvo / arch / condição | Spearman(similaridade, GE) | pares com similaridade ≥ 0,8 e GE < 10 |
|---|---|---|
| frommsg / M4 / σ 1 | −0,65 | 6 de 6 |
| frommsg / M4 / σ 1, jitter 10 | −0,71 | 6 de 6 |
| frommsg / M4 / σ 2 | −0,68 | 6 de 6 |
| frommsg / M4 / σ 4 | −0,63 | 6 de 6 |
| tomsg / M4 / σ 1 | −0,17 | 2 de 5 |
| frommsg / M4 / CNN | −0,69 | 6 de 6 |
| frommsg / M4 / CNN, jitter 10 | −0,74 | 6 de 6 |
| tomsg / M4 / σ 1, jitter 10 | −0,33 | 0 de 5 |
| tomsg / M4 / CNN | −0,48 | 2 de 5 |
| frommsg / x86 / σ 1 | −0,67 | 2 de 6 |
| tomsg / x86 / σ 1 | −0,42 | 0 de 4 |

- **`frommsg`:** a H1 se confirma no M4 e também no x86.
- **`tomsg`:** a correlação é mais fraca e só vale a forma forte: código praticamente idêntico.
- **Similaridade alta não basta.** No `tomsg`/x86, clang-O1 e clang-Os têm 99% dos mnemônicos iguais (93% com operandos) e mesmo assim não transferem. Provavelmente a diferença está na alocação de registradores e nos endereços, que mudam a distância de Hamming.
- **Mnemônicos explicam melhor que mnemônicos com operandos** (`--operands`). No frommsg/M4, o Spearman fica entre −0,40 e −0,53 com operandos (registradores e imediatos), contra −0,63 a −0,74 sem eles. A transferência parece depender mais da sequência de operações que dos registradores e constantes exatos.

### 3. Treinar com várias configurações misturadas (H3, `--mode loo`)

O modelo treina com as outras 9 configurações (16 000 traços no total) e ataca a que ficou de fora.

Cada uma das 9 contribui com um bloco diferente de mensagens, para que nenhuma mensagem apareça em mais de uma configuração.

- **`frommsg` no M4:** funciona quando a configuração tem uma "gêmea" no treino (clang-O1/Os/O2/O3, gcc-O2/Os: GE ≤ 1,1; gcc-O1: 35). Falha nas que não têm (clang-O0: 133, gcc-O0: 125, gcc-O3: 140).
- **`tomsg` no M4:** os clang ficam com GE de 26 a 47 e nenhum gcc é atacado (GE 125 a 129).
- **`frommsg` no x86:** só clang-O2/O3 (GE ≈ 15) e, em parte, gcc-Os (45) e gcc-O1 (70). O resto fica acima de 89.
- **Conclusão:** misturar configurações não generaliza para código *novo*. Só cobre código que já estava no treino. A H3, como formulada, não se confirma.

### 4. Ruído e desalinhamento

- **Mais ruído** (σ = 2, 4) degrada principalmente as configurações vetorizadas e deixa o padrão de famílias igual.
- **Jitter** (atraso aleatório de 0 a 10 amostras) **melhora** a transferência entre famílias. Por exemplo, clang-O1 → gcc-O2 vai de 115 para 26. O jitter funciona como data augmentation e impede o modelo de decorar posições exatas.
- **O realinhamento por correlação com o traço médio (`--align`) piorou o resultado** em relação ao jitter sem realinhar. Com código diferente entre configurações, não existe uma referência comum para alinhar. É um resultado negativo, mas útil para a PP3.

### 5. Fine-tuning com poucos traços do alvo (PP3, `--mode finetune`)

O experimento parte do perfil de outra configuração e o ajusta com K traços do alvo. Compara com treinar do zero só com esses K traços.
- O fine-tuning usa um critério análogo ao do treino do zero: early stopping em 10% dos K traços, com o mesmo máximo de épocas e a mesma paciência. A diferença é que no MLP ele mede a log-loss nos primeiros 10% dos traços, enquanto o sklearn mede a acurácia num sorteio estratificado. O fine-tuning também pode devolver o perfil sem ajuste, se nenhuma época melhorar a validação.
- A normalização é reajustada nos K traços do alvo.

| alvo / modelo (3 seeds) | K | do zero (GE médio) | fine-tuning (GE médio, 90 pares) | pares com GE < 10 |
|---|---|---|---|---|
| frommsg / MLP | 100 | 126,3 | 63,6 | 11% |
| | 500 | 112,1 | 15,9 | 27% |
| | 2000 | 5,7 | 0,1 | 100% |
| frommsg / CNN | 100 | 124,6 | 68,0 | 11% |
| | 500 | 123,1 | 19,5 | 28% |
| | 2000 | 1,4 | 0,2 | 100% |
| tomsg / MLP | 100 | 126,5 | 94,8 | 2% |
| | 500 | 125,4 | 54,1 | 2% |
| | 2000 | 58,3 | 26,7 | 22% |
| tomsg / CNN | 100 | 125,9 | 89,3 | 2% |
| | 500 | 126,3 | 77,1 | 2% |
| | 2000 | 83,9 | 35,3 | 24% |

- **O fine-tuning ganha do treino do zero em praticamente todos os pares** (98 a 100% pela média das 3 seeds, nos dois alvos e nos dois modelos).
- **`frommsg`:** com 500 traços do alvo, o GE médio cai de 112 para 16. Com 2000, todos os pares chegam a GE ≤ 1,2.
- **`tomsg`:** ajuda, mas não basta. Com 2000 traços, o GE médio cai pela metade (58 → 27), mas só cerca de 1 em 4 pares chega a GE < 10.
- **Correção:** versões anteriores deste README falavam em "transferência negativa" no `tomsg`. Era um artefato. O fine-tuning reusava a normalização do binário de origem, que distorce os traços de outro código.

### 6. CNN no lugar do MLP (`--model cnn`)

Os mesmos experimentos com a CNN (3 seeds) levam às mesmas conclusões:

- **`frommsg`:** as mesmas famílias transferem e as outras não. Spearman(similaridade, GE) = −0,69 (−0,74 com jitter).
- **`tomsg`:** ainda mais rígido que o MLP. Fora dos pares de código idêntico, o GE fica entre 123 e 130, e a CNN não aproveita nem a transferência parcial que o MLP conseguia. Spearman = −0,48.
- **Leave-one-out:** o mesmo padrão. Funciona com uma gêmea no treino (GE ≤ 0,4), fica no meio em gcc-O1 (50) e falha em código único (clang-O0: 129, gcc-O0: 131, gcc-O3: 124).

O pooling da CNN, que em tese dá invariância a deslocamento, não resolve a mudança de código. O problema não é desalinhamento, é que a sequência de operações muda.

## Limites conhecidos

- Os traços são simulados (ver ameaças à validade no documento da #8). Os resultados valem como **comparação entre configurações**, não como número absoluto de traços em hardware.
- O x86 usa SSE com um modelo de vazamento sem validação nessa plataforma. Serve só como comparação exploratória.
- A CNN é pequena e não foi otimizada (sem busca de hiperparâmetros).
- A anomalia "do zero com K = 500 pior que K = 100" era um artefato da métrica (empates entre classes ausentes no treino) e já foi corrigida.
