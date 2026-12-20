/* poly_frommsg da implementação de referência do Kyber (CC0), na versão
 * anterior ao patch de 2024 (cmov_int16). É de propósito: essa é a versão
 * em que o código gerado muda muito com o compilador e a flag ("clangover"). */
#include <stdint.h>

#define KYBER_N 256
#define KYBER_Q 3329

typedef struct { int16_t coeffs[KYBER_N]; } poly;

void poly_frommsg(poly *r, const uint8_t msg[KYBER_N / 8])
{
  unsigned int i, j;
  int16_t mask;
  for (i = 0; i < KYBER_N / 8; i++) {
    for (j = 0; j < 8; j++) {
      mask = -(int16_t)((msg[i] >> j) & 1);
      r->coeffs[8 * i + j] = mask & ((KYBER_Q + 1) / 2);
    }
  }
}
