

| Característica | Kuo et al. (2026) | Durfors et al. (2026) | Wang et al. (2023) | Ravi et al. (2024) | Ninan et al. (2024) |
|---|:---:|:---:|:---:|:---:|:---:|
| **Ano e veículo** | PLoS One, 2026 | ACTIVE '26 (*workshop*), 2026 | IACR ePrint (confirmar ano) | IACR ePrint, 2024 | RAID, 2024 |
| **Tipo de ataque** | Perfilado, traço único | Não é ataque (detecção de vazamento, TVLA) | Perfilado, traço único (e multi-traço) | Cego (*blind*) | Perfilado, com adaptação de domínio |
| **Algoritmo criptográfico** | ML-KEM | ML-KEM | Dilithium-2 | Kyber | AES-128 |
| **Arquitetura de hardware** | Cortex-M4 | Cortex-M4 | Cortex-M4 | Cortex-M4 | AVR XMEGA e STM32F3 |
| **Canal de potência** | X | X | X | X | — |
| **Canal eletromagnético (EM)** | — | — | — | — | X |
| **Tipo de modelo de ML** | MLP | — | MLP | *Random Forest* | CNN e MLP |
| **Nível de otimização usado** | -O3 | -O0 a -Os | -O3 | O0 e O3 | O0 |
| **Compilador analisado** | — | GCC | — | — | — |
| **Níveis de otimização analisados** | — | X | — | Parcial (O0, O3) | — |
| **Transformações do compilador** | — | X | — | — | — |
| **Avaliação de transferibilidade** | X | — | Parcial | — | X |
| **Transferência entre dispositivos** | X | — | Parcial | — | X |
| **Transferência entre implementações** | — | — | — | — | — |
| **Transferência entre compiladores** | — | — | — | — | — |
| **Transferência entre níveis de otimização** | — | — | — | — | — |
| **Adaptação ou retreinamento** | — | — | — | — | X |