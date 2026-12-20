# PoC: transferência de DL-SCA entre compiladores (traços simulados)

PoC das issues #11 e #12. A equipe não tem hardware de medição, então os traços vêm da emulação do binário compilado. As perguntas (PP1 a PP4) e as hipóteses (H1 a H3) estão em `docs/lacuna-perguntas-hipoteses.md` (issue #8). A justificativa da simulação e as ameaças à validade estão no fim deste README.

```mermaid
flowchart LR
  S[src/poly_*.c] -->|make: gcc/clang × O0..Os × M4/x86| B[build/alvo/arch/*.elf]
  B -->|simulate.py: Unicorn + modelo de Hamming| T[data/sim/alvo/arch/*.npz]
  T -->|attack.py: MLP/CNN, ruído, jitter, pré-processamento| R[data/results/alvo/arch/*.csv]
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
uv run attack.py --target frommsg --arch m4 --mode loo       # treino misturado (PP4, H3)
uv run attack.py --target frommsg --arch m4 --mode finetune  # fine-tuning com K traços (custo, PP4)
uv run attack.py ... --sigma 2 --jitter 10 [--align]         # mais ruído, desalinhamento, realinhamento (PP4)
uv run attack.py ... --prep dft|pca|mvn                      # pré-processamento (PP4)
uv run report.py ../data/results/frommsg/m4/matrix_s1_j0.csv # tabela, heatmap PNG e teste da H2
uv run report.py ../data/results/frommsg/m4/loo_s1_j0.csv    # teste da H3 (compara com a matriz)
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

### 1. A transferência quebra entre "famílias" de código (PP1, PP2, H2)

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

**H2** (`report.py` na matriz). Compara o GE de trocar só o compilador (gcc-Ox ↔ clang-Ox, 10 pares) com o de trocar só o nível (mesmo compilador, 40 pares). A última coluna conta, por configuração de treino, quantas vezes trocar o compilador degrada mais que a média de trocar o nível.

| alvo / arch / condição | trocar compilador: GE médio (mediana) | trocar nível: GE médio (mediana) | compilador pior |
|---|---|---|---|
| frommsg / M4 / σ 1 | 95,8 (98,2) | 91,4 (116,4) | 5 de 10 |
| frommsg / M4 / σ 1, jitter 10 | 55,6 (56,3) | 82,5 (101,6) | 3 de 10 |
| frommsg / M4 / σ 2 | 96,1 (104,2) | 86,9 (111,8) | 6 de 10 |
| frommsg / M4 / σ 4 | 108,6 (111,2) | 86,7 (111,5) | 7 de 10 |
| frommsg / M4 / CNN | 89,1 (85,4) | 93,2 (116,8) | 4 de 10 |
| tomsg / M4 / σ 1 | 92,3 (96,2) | 83,4 (90,2) | 6 de 10 |
| tomsg / M4 / σ 1, jitter 10 | 117,2 (123,3) | 104,2 (121,9) | 9 de 10 |
| tomsg / M4 / CNN | 126,4 (126,1) | 115,9 (127,5) | 7 de 10 |
| frommsg / x86 / σ 1 | 110,5 (125,4) | 112,1 (127,2) | 8 de 10 |
| tomsg / x86 / σ 1 | 125,9 (126,6) | 124,0 (127,5) | 4 de 10 |

- **A H2 não se confirma de forma consistente.** As duas trocas quebram o ataque quase sempre, e a diferença entre elas é pequena e muda de sinal conforme o alvo e a condição. A média do "trocar o nível" é puxada para baixo pelas famílias de código igual (por exemplo, clang-O2 ↔ clang-O3), enquanto a mediana fica perto do chute.
- **No `tomsg`/M4 a tendência é a favor da H2** (6, 9 e 7 de 10), mas com GE alto dos dois lados.
- O que decide a transferência é o código gerado (seção 2), não o tipo de troca.

### 2. A similaridade do código executado explica a transferência (PP3, H1)

`similarity.py` compara os mnemônicos das 400 instruções executadas de cada par de binários (razão do `difflib`) e correlaciona com o GE. A H1 pede que a relação se mantenha controlando pela distância entre os níveis de otimização (|nível A − nível B|, com -Os no nível 2, porque é o -O2 sem as otimizações que aumentam o código). Por isso a tabela também traz o Spearman parcial, que tira dos postos o efeito dessa distância.

| alvo / arch / condição | Spearman(similaridade, GE) | parcial (controla a distância entre níveis) | pares com similaridade ≥ 0,8 e GE < 10 |
|---|---|---|---|
| frommsg / M4 / σ 1 | −0,65 | −0,54 | 6 de 6 |
| frommsg / M4 / σ 1, jitter 10 | −0,71 | −0,62 | 6 de 6 |
| frommsg / M4 / σ 2 | −0,68 | −0,58 | 6 de 6 |
| frommsg / M4 / σ 4 | −0,63 | −0,52 | 6 de 6 |
| tomsg / M4 / σ 1 | −0,17 | −0,13 | 2 de 5 |
| frommsg / M4 / CNN | −0,69 | −0,60 | 6 de 6 |
| frommsg / M4 / CNN, jitter 10 | −0,74 | −0,65 | 6 de 6 |
| tomsg / M4 / σ 1, jitter 10 | −0,33 | −0,33 | 0 de 5 |
| tomsg / M4 / CNN | −0,48 | −0,42 | 2 de 5 |
| frommsg / x86 / σ 1 | −0,67 | −0,67 | 2 de 6 |
| tomsg / x86 / σ 1 | −0,42 | −0,35 | 0 de 4 |

- **`frommsg`:** a H1 se confirma no M4 e também no x86. Controlar pela distância entre níveis enfraquece pouco a correlação (de −0,65 para −0,54 no caso base), então a similaridade explica a transferência além do nível de otimização.
- **`tomsg`:** a correlação é mais fraca e só vale a forma forte: código praticamente idêntico.
- **Similaridade alta não basta.** No `tomsg`/x86, clang-O1 e clang-Os têm 99% dos mnemônicos iguais (93% com operandos) e mesmo assim não transferem. Provavelmente a diferença está na alocação de registradores e nos endereços, que mudam a distância de Hamming.
- **Mnemônicos explicam melhor que mnemônicos com operandos** (`--operands`). No frommsg/M4, o Spearman fica entre −0,40 e −0,53 com operandos (registradores e imediatos), contra −0,63 a −0,74 sem eles. A transferência parece depender mais da sequência de operações que dos registradores e constantes exatos.

### 3. Treinar com várias configurações misturadas (PP4, H3, `--mode loo`)

O modelo treina com as outras 9 configurações (16 000 traços no total) e ataca a que ficou de fora.

Cada uma das 9 contribui com um bloco diferente de mensagens, para que nenhuma mensagem apareça em mais de uma configuração.

- **`frommsg` no M4:** funciona quando a configuração tem uma "gêmea" no treino (clang-O1/Os/O2/O3, gcc-O2/Os: GE ≤ 1,1; gcc-O1: 35). Falha nas que não têm (clang-O0: 133, gcc-O0: 125, gcc-O3: 140).
- **`tomsg` no M4:** os clang ficam com GE de 26 a 47 e nenhum gcc é atacado (GE 125 a 129).
- **`frommsg` no x86:** só clang-O2/O3 (GE ≈ 15) e, em parte, gcc-Os (45) e gcc-O1 (70). O resto fica acima de 89.
**H3** (`report.py` no loo). Compara o modelo misturado com os 9 perfis de uma só configuração que atacam a mesma configuração de fora, com o mesmo total de 16 000 traços de treino. O "melhor" perfil único é escolhido olhando o resultado, coisa que o atacante não pode fazer. A média representa um perfil escolhido sem essa informação.

| alvo / arch / modelo | misturado vence a média dos perfis únicos | misturado vence o melhor perfil único |
|---|---|---|
| frommsg / M4 / MLP | 7 de 10 | 4 de 10 |
| frommsg / M4 / CNN | 8 de 10 | 2 de 10 |
| tomsg / M4 / MLP | 4 de 10 | 0 de 10 |
| frommsg / x86 / MLP | 9 de 10 | 1 de 10 |

- **Conclusão:** a H3 só vale em parte. No `frommsg`, o misturado é melhor que um perfil único escolhido sem saber o resultado, mas só porque cobre a "gêmea" da configuração de fora. Não generaliza para código *novo* (clang-O0, gcc-O0 e gcc-O3 continuam perto do chute) e quase nunca vence o melhor perfil único. No `tomsg`, nem isso: os gcc ficam em GE ≈ 126 misturados, contra 16 a 45 com o melhor perfil único.

### 4. Ruído e desalinhamento

- **Mais ruído** (σ = 2, 4) degrada principalmente as configurações vetorizadas e deixa o padrão de famílias igual.
- **Jitter** (atraso aleatório de 0 a 10 amostras) **melhora** a transferência entre famílias. Por exemplo, clang-O1 → gcc-O2 vai de 115 para 26. O jitter funciona como data augmentation e impede o modelo de decorar posições exatas.
- **O realinhamento por correlação com o traço médio (`--align`) piorou o resultado** em relação ao jitter sem realinhar. Com código diferente entre configurações, não existe uma referência comum para alinhar. É um resultado negativo, mas útil para a PP4.

### 4b. Pré-processamento (PP4, `--prep`)

As três técnicas de pré-processamento avaliadas por Ninan et al. (2024) na portabilidade entre dispositivos, aplicadas à matriz do M4 (σ 1, sem jitter, MLP, 3 seeds):

- `dft`: módulo da DFT de cada traço, que não muda quando o traço é deslocado;
- `pca`: 50 componentes principais, ajustadas nos traços de perfil;
- `mvn`: normaliza os traços de teste com a média e o desvio deles mesmos, em vez da normalização do perfil. Não precisa de rótulos, só de traços do alvo.

| alvo | técnica | GE na diagonal | GE fora da diagonal: média (mediana) | pares fora com GE < 10 |
|---|---|---|---|---|
| frommsg | nenhuma | 0,0 | 99,9 (114,8) | 8 de 90 |
| | jitter 10 | 0,6 | 81,7 (84,4) | 10 de 90 |
| | jitter 10 + `--align` | 1,8 | 91,3 (99,5) | 6 de 90 |
| | `dft` | 8,5 | 118,5 (125,2) | 2 de 90 |
| | `pca` | 0,3 | 95,7 (111,1) | 8 de 90 |
| | `mvn` | 0,0 | 81,1 (85,0) | 10 de 90 |
| tomsg | nenhuma | 6,2 | 88,6 (94,1) | 2 de 90 |
| | jitter 10 | 36,7 | 110,6 (122,8) | 0 de 90 |
| | `dft` | 31,7 | 123,4 (126,8) | 0 de 90 |
| | `pca` | 10,7 | 121,8 (126,5) | 2 de 90 |
| | `mvn` | 6,3 | 115,8 (122,7) | 2 de 90 |

- **Nenhum pré-processamento resolve a troca de código.** O melhor caso é o `mvn` no `frommsg`, que baixa a média fora da diagonal de 100 para 81. Ele completa a família {gcc-O1, gcc-O2, gcc-Os}: os sentidos para gcc-O1, que ficavam em 62 a 65, chegam a GE ≈ 0,3. Essa falha era de escala dos traços, não de código. Entre famílias, há ganhos de até 60 pontos (clang-O1/Os → gcc-O2/Os), mas nenhum par chega a GE < 10.
- **No `tomsg`, todos pioram a transferência.** As transferências parciais do MLP (por exemplo, gcc-Os → gcc-O3) se perdem.
- **A DFT piora até na própria configuração.** Ela joga fora a posição das amostras, e no nosso modelo de vazamento a posição diz qual instrução vazou.
- Isso concorda com Ninan et al., em que DFT e PCA quase sempre falharam e a normalização (MVN) foi a técnica mais útil, sem vencer em todos os casos.

### 4c. Custo de cada técnica para o atacante (PP4)

| técnica | traços rotulados do alvo | traços sem rótulo do alvo | perfis extras | resultado |
|---|---|---|---|---|
| jitter (augmentation) | 0 | 0 | 0 | ajuda o `frommsg`, piora o `tomsg` |
| realinhamento (`--align`) | 0 | alguns (entram na referência) | 0 | pior que só o jitter |
| `dft`, `pca` | 0 | 0 | 0 | pioram ou não mudam |
| `mvn` | 0 | os traços atacados (aqui 4 000) | 0 | ajuda o `frommsg`, piora o `tomsg` |
| treino misturado | 0 | 0 | compilar e perfilar 9 configurações | só cobre código que já estava no treino |
| fine-tuning (seção 5) | K (500 a 2 000) | 0 | 0 | único que recupera o `frommsg` (GE ≤ 1,2 com K = 2 000); no `tomsg`, só ~1 em 4 pares |

As técnicas sem custo extra (jitter, realinhamento, DFT, PCA, MVN) não recuperam o ataque entre famílias de código. Só o fine-tuning recupera, e ele exige traços rotulados do alvo, que é justamente o que o ataque de perfil tenta evitar. O fine-tuning não está na lista da PP4, mas fica aqui como referência de custo.

### 5. Fine-tuning com poucos traços do alvo (custo para a PP4, `--mode finetune`)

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

- Os traços são simulados (ver ameaças à validade abaixo). Os resultados valem como **comparação entre configurações**, não como número absoluto de traços em hardware.
- O x86 usa SSE com um modelo de vazamento sem validação nessa plataforma. Serve só como comparação exploratória.
- A CNN é pequena e não foi otimizada (sem busca de hiperparâmetros).
- A anomalia "do zero com K = 500 pior que K = 100" era um artefato da métrica (empates entre classes ausentes no treino) e já foi corrigida.

## Justificativa da simulação e ameaças à validade

Esta seção saiu do documento da #8 na revisão e fica aqui até a metodologia (card #9) ser escrita.

### Por que simulação é defensável

- Simular vazamento a partir do código executado é um método estabelecido. O ELMO (McCann, Oswald e Whitnall, USENIX Security 2017) ajustou um modelo em nível de instrução que reproduz o vazamento medido em um Cortex-M0. Esse modelo é mais rico que o nosso: é uma regressão que inclui os operandos e a interação com as instruções vizinhas. Ferramentas como o Rainbow (Ledger Donjon) usam a abordagem mais simples desta PoC: emulação com Unicorn e distância/peso de Hamming.
- A pergunta do projeto é sobre **mudanças no código gerado**. A simulação isola exatamente esse fator: o mesmo dispositivo, o mesmo ruído, e só o binário muda. Em hardware real, separar o efeito do compilador do efeito de outras variações exigiria muito mais controle.
- Também dá para fazer o que hardware não permite em um semestre: 20 configurações, 20 000 traços cada, várias seeds e níveis de ruído controlados.

### Ameaças à validade

- O modelo de Hamming é uma aproximação. Não captura pipeline, efeitos entre instruções vizinhas nem acoplamento analógico, que em traços reais espalham o vazamento por vários ciclos.
- Uma amostra por instrução é uma resolução idealizada. Traços reais têm várias amostras por ciclo e filtragem.
- O modelo de Hamming usado aqui **não foi validado** em Cortex-M4 nem em x86-64. A validação do ELMO é de outro modelo (mais rico) e de outro núcleo (M0).
- Por isso, os resultados devem ser lidos como **comparativos** (qual configuração transfere melhor para qual) e não como números absolutos de traços necessários em um dispositivo real.
- Mitigações no estudo: ruído e jitter controlados, várias seeds e duas arquiteturas.
