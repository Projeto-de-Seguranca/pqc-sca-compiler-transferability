# Artigo (issue #13)

Rascunho em `main.tex`, com as referências em `../refs/refs.bib`. As figuras vêm direto de `../data/results/`.

## Formato SBC

O template oficial é distribuído pelo Overleaf ("SBC Conferences Template"). Para o formato final, copie `sbc-template.sty` e `sbc.bst` para esta pasta. Sem eles, o `main.tex` compila com um formato simples, só para revisar o conteúdo.

## Compilar

```sh
cd paper
pdflatex main && bibtex main && pdflatex main && pdflatex main
```

Também dá para subir as pastas `paper/`, `refs/` e `data/results/` no Overleaf.

## Pendências marcadas com TODO no texto

- Trabalhos relacionados completos e dados das referências `TODO-*` (issue #7).
- Modelo de ameaça na metodologia (issue #9).
- Resultados com CNN e tabela de ajuste fino com 3 sementes.
