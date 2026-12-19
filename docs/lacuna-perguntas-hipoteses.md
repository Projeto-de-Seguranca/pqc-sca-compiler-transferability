# Lacuna, perguntas de pesquisa e hipóteses (issue #8)

> Rascunho para a equipe revisar. Baseado no fichamento dos 5 artigos (issue #5).

## O que a literatura já cobre

| Trabalho | O que varia | O que mostra |
|---|---|---|
| Kuo et al. (2026) | chip (mesmo modelo) | DL-SCA de traço único recupera a mensagem do ML-KEM e transfere entre chips |
| Ninan et al. (2024) | dispositivo | portabilidade entre dispositivos cai; pré-processamento e adaptação de domínio ajudam (CrossEM) |
| Durfors et al. (2026) | flags do GCC | o nível de otimização muda o vazamento da NTT inversa do ML-KEM |
| Wang et al. | — | MLP + pós-processamento algébrico quebra o Dilithium-2 com um traço |
| Ravi et al. (2024) | — | ataque cego ao Kyber com ML, sem conhecer os ciphertexts |

## Lacuna

Os trabalhos de portabilidade (Kuo, Ninan) mudam o **hardware** e mantêm o binário. Durfors muda o **binário** (flags), mas mede o vazamento, não se um modelo treinado continua funcionando. Ninguém, entre os artigos lidos, mede se um **modelo de DL-SCA treinado em um binário transfere para o mesmo código compilado com outro compilador ou outro nível de otimização**.

Na prática, o atacante raramente sabe com que compilador e flags o alvo foi construído. Se o modelo não transfere, o atacante precisa de mais perfis (ou de traços do próprio alvo) do que os trabalhos de traço único sugerem. Se transfere, um único perfil serve para muitos firmwares. Como o estudo é simulado, a resposta vale dentro do modelo de vazamento usado (ver ameaças à validade). A confirmação em hardware fica como trabalho futuro.

Há também um caso concreto de que o compilador importa para PQC: em 2024, o clang foi mostrado gerando um desvio dependente do segredo em `poly_frommsg` da referência do Kyber ("clangover"), o que levou a mudar a implementação de referência.

## Perguntas de pesquisa

- **PP1.** Um modelo treinado em uma configuração (compilador, nível de otimização) mantém o desempenho ao atacar o mesmo código compilado com **outro nível de otimização** do mesmo compilador?
- **PP2.** E com **outro compilador** (GCC ↔ Clang) no mesmo nível?
- **PP3.** Quais técnicas recuperam o desempenho perdido: alinhamento dos traços, pré-processamento, treino com várias configurações misturadas, ou fine-tuning com poucos traços da configuração alvo?

## Hipóteses

- **H1.** A transferência entre duas configurações depende de quão parecido é o código que elas executam, e não do nível de otimização em si. A similaridade é medida pela sequência de instruções executadas na janela do traço (razão do `difflib` entre os mnemônicos), e a H1 prevê correlação negativa entre essa similaridade e a guessing entropy.
- **H2.** Trocar o compilador no mesmo nível degrada mais que trocar o nível no mesmo compilador, porque o escalonamento de instruções e o uso de registradores mudam mais.
- **H3.** Treinar com traços de várias configurações dá um modelo que transfere para uma configuração não vista melhor do que qualquer modelo treinado em uma só.

## Métricas

- Acurácia top-1 e **guessing entropy** (posição média do valor correto no ranking) com um traço.
- Número de traços até o sucesso, quando um traço não basta.
- Resultado principal: matriz de transferência N×N (linha = configuração de treino, coluna = configuração de teste).

## Escopo da PoC

A equipe **não tem acesso a hardware de medição**. O estudo inteiro é feito com traços simulados, e essa é uma decisão de projeto, não uma etapa provisória.

- **Alvo:** `poly_frommsg` do ML-KEM (Kyber), na versão de referência anterior ao patch de 2024. Essa versão foi escolhida pela sensibilidade ao compilador, e não para reproduzir o clangover. Conferimos o disassembly: no x86-64, o clang 23 em -O1 e -Os ainda gera o desvio dependente do bit da mensagem (`bt` + `jae`). No Cortex-M4, nenhuma configuração tem desvio dependente do segredo, só os desvios do laço.
- **Plataforma principal:** ARM Cortex-M4 (Thumb-2), a mesma do pqm4 e dos trabalhos de Kuo e Durfors. O x86-64 entra como plataforma **exploratória**: não existe modelo de vazamento validado para ele, e seus resultados servem só de contraste.
- **Configurações:** {arm-none-eabi-gcc 14, clang 23} × {-O0, -O1, -O2, -O3, -Os}.
- **Traços:** emulação do binário compilado (Unicorn). Cada instrução vira uma amostra, igual à distância de Hamming dos registradores mais o peso de Hamming dos dados no barramento de memória.
- **Janela (baseline):** as primeiras 400 instruções executadas, que cobrem o processamento de `msg[0]` em todas as configurações, sem realinhamento. O tamanho fixo é necessário para usar um modelo de entrada fixa. Por isso, parte da perda de transferência pode vir do deslocamento das operações dentro da janela, e o realinhamento é avaliado separadamente na PP3.
- **Fatores de realismo controlados:** ruído gaussiano (σ), jitter (atraso aleatório no início do traço) e realinhamento.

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
