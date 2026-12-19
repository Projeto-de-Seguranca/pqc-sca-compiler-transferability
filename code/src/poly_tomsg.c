/* poly_tomsg da implementação de referência do Kyber (CC0), na versão anterior
 * ao patch do KyberSlash (2024): a divisão por KYBER_Q vira udiv ou
 * multiplicação por constante, conforme o compilador e a flag. */
#include <stdint.h>

#define KYBER_N 256
#define KYBER_Q 3329

typedef struct { int16_t coeffs[KYBER_N]; } poly;

void poly_tomsg(uint8_t msg[KYBER_N / 8], const poly *a)
{
  unsigned int i, j;
  uint16_t t;
  for (i = 0; i < KYBER_N / 8; i++) {
    msg[i] = 0;
    for (j = 0; j < 8; j++) {
      t = a->coeffs[8 * i + j];
      t += ((int16_t)t >> 15) & KYBER_Q;
      t = (((t << 1) + KYBER_Q / 2) / KYBER_Q) & 1;
      msg[i] |= t << j;
    }
  }
}
