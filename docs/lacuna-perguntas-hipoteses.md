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

Na prática, o atacante raramente sabe com que compilador e flags o alvo foi construído. Se o modelo não transfere, o custo real do ataque é maior do que os trabalhos de traço único sugerem. Se transfere, um único perfil serve para muitos firmwares.

Há também um caso concreto de que o compilador importa para PQC: em 2024, o clang foi mostrado gerando um desvio dependente do segredo em `poly_frommsg` da referência do Kyber ("clangover"), o que levou a mudar a implementação de referência.

## Perguntas de pesquisa

- **PP1.** Um modelo treinado em uma configuração (compilador, nível de otimização) mantém o desempenho ao atacar o mesmo código compilado com **outro nível de otimização** do mesmo compilador?
- **PP2.** E com **outro compilador** (GCC ↔ Clang) no mesmo nível?
- **PP3.** Quais técnicas recuperam o desempenho perdido: alinhamento dos traços, pré-processamento, treino com várias configurações misturadas, ou fine-tuning com poucos traços da configuração alvo?

## Hipóteses

- **H1.** A transferência é boa entre configurações com código gerado parecido (por exemplo, -O1, -O2 e -Os sem vetorização) e cai entre configurações com código estruturalmente diferente (-O0 contra código vetorizado com SIMD).
- **H2.** Trocar o compilador no mesmo nível degrada mais que trocar o nível no mesmo compilador, porque o escalonamento de instruções e o uso de registradores mudam mais.
- **H3.** Treinar com traços de várias configurações dá um modelo que transfere para uma configuração não vista melhor do que qualquer modelo treinado em uma só.

## Métricas

- Acurácia top-1 e **guessing entropy** (posição média do valor correto no ranking) com um traço.
- Número de traços até o sucesso, quando um traço não basta.
- Resultado principal: matriz de transferência N×N (linha = configuração de treino, coluna = configuração de teste).

## Escopo da primeira PoC

- Alvo: `poly_frommsg` do ML-KEM (Kyber), na versão de referência anterior ao patch de 2024.
- Configurações: {gcc, clang} × {-O0, -O1, -O2, -O3, -Os}.
- Traços **simulados** (emulação com Unicorn + modelo de vazamento por distância de Hamming dos registradores), porque a equipe ainda não tem hardware de medição. Ver `code/README.md`.
- Ameaça à validade: traços simulados não têm o ruído, o desalinhamento nem os efeitos de microarquitetura de traços reais. Se houver acesso a ChipWhisperer, repetir no Cortex-M4.
