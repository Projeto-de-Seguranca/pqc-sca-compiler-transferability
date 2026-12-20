# Lacuna, perguntas de pesquisa e hipóteses (issue #8)

> Rascunho para a equipe revisar. Baseado no fichamento dos 5 artigos (issue #5).

## Lacuna

Estudos de portabilidade avaliam a transferência de modelos entre dispositivos mantendo o mesmo binário: Kuo et al. (2026), com ML-KEM, e Ninan et al. (2024), com AES-128. O efeito das flags do GCC sobre o vazamento do ML-KEM foi examinado por Durfors et al. (2026), sem avaliar modelos treinados. Para o AES, há evidência de que trocar o nível de otimização degrada o ataque (Wang C. et al., 2023). Permanece em aberto se isso vale para o ML-KEM e se trocar de compilador (GCC ou Clang) tem efeito comparável ou maior.

Na prática, o atacante raramente sabe com que compilador e flags o alvo foi construído. Se o modelo não transfere, o atacante precisa de mais perfis (ou de traços do próprio alvo) do que os trabalhos de traço único sugerem. Se transfere, um único perfil serve para muitos firmwares.

Há também um caso concreto de que o compilador importa para PQC: em 2024, o clang foi mostrado gerando um desvio dependente do segredo em `poly_frommsg` da referência do Kyber ("clangover"), o que levou a mudar a implementação de referência.

## Perguntas de pesquisa

- **PP1.** Em que medida o desempenho de um modelo de DL-SCA treinado em uma configuração se degrada ao atacar traços do mesmo código do ML-KEM compilado com **outro nível de otimização** do mesmo compilador?
- **PP2.** Em que medida o desempenho é afetado pela mudança de compilador, mantendo-se constante o nível de otimização?
- **PP3.** Entre os pares de configurações (treino e teste), qual a relação entre a similaridade das sequências de instruções executadas e a degradação do desempenho na transferência?
- **PP4.** Em que medida cada técnica (alinhamento dos traços, pré-processamento e treino com configurações mistas) recupera o desempenho perdido, considerando o custo adicional para o atacante?

## Hipóteses

- **H1.** Em ataques sobre o ML-KEM, a guessing entropy na transferência entre duas configurações **aumenta** à medida que **diminui** a similaridade entre as sequências de instruções que elas executam, mesmo controlando pela distância entre os níveis de otimização.
- **H2.** Em ataques sobre o ML-KEM, trocar o compilador (GCC ↔ Clang) no mesmo nível de otimização **eleva a guessing entropy mais** do que trocar o nível de otimização dentro do mesmo compilador.
- **H3.** Em ataques sobre o ML-KEM, um modelo treinado com traços de várias configurações atinge **guessing entropy menor** em uma configuração não vista do que modelos treinados em uma única configuração, com o mesmo número total de traços de treino.

Cada hipótese responde a uma pergunta de pesquisa: a H1 à PP3, a H2 à PP1 e à PP2, e a H3 à PP4.
