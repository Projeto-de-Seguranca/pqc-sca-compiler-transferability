# Proposta de projeto
 
## Tema
Transferibilidade de modelos de deep learning em ataques de canal lateral (SCA) contra criptografia pós-quântica (ML-KEM), sob diferentes compiladores e níveis de otimização.
 
## Problema
Como as transformações introduzidas por diferentes compiladores e níveis de otimização afetam a transferibilidade de modelos de deep learning utilizados em ataques de canal lateral contra implementações de criptografia pós-quântica?
 
## Objetivo
**Geral:** investigar como diferentes compiladores e níveis de otimização influenciam a transferibilidade de modelos de *deep learning* utilizados em ataques de canal lateral contra implementações do ML-KEM.
 
**Específicos:**
1. Compilar o ML-KEM com GCC e Clang, nos níveis de otimização `-O0`, `-O1`, `-O2`, `-O3` e `-Os`, e obter os *traces* de cada configuração.
2. Avaliar a transferência de uma CNN treinada em uma configuração e testada em outra, por meio de *guessing entropy* e acurácia.
3. Comparar o efeito da troca de compilador com o da troca de nível de otimização sobre a transferência.
4. Investigar o impacto de alinhamento, pré-processamento e treino com múltiplas configurações na redução da perda de desempenho.
 
## Escopo
- **Algoritmo:** ML-KEM (ML-KEM-768).
- **Compiladores:** GCC e Clang/LLVM.
- **Otimização:** `-O0` a `-O3` e `-Os`.
- **Alvo:** ARM Cortex-M4.
- **Modelo:** CNN.
 
## Riscos
| Risco | Mitigação |
|---|---|
| Sem equipamento de aquisição | Usar dataset público ou traces simulados |
| Hardware interfere nos resultados | Manter hardware e condições fixos |
| Custo de treino | Modelos menores, experimentos iniciais limitados |
| Modelos não generalizam | Resultado negativo também é resultado; testar treino misto |
 
