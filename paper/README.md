# Paper

Source in `main.tex`, bibliography in `../refs/refs.bib`, SBC layout from `sbc-template.sty` and `sbc.bst`.

## Figures and tables

The files in `figures/` and `tables/tab_*.tex` are generated from `../data/results/`. Do not edit them by hand.

```sh
cd code
uv run make_paper_figures.py --results ../data/results --out ../paper
```

`tables/related_works.tex` and `diagrams/` are written by hand.

## Build

Needs `latexmk` with `-shell-escape` (`standalone` builds the diagrams and the matrix figure when their PDF is missing).

```sh
cd paper
latexmk -pdf -shell-escape main.tex
```

After editing a file in `diagrams/`, delete its PDF so that it is built again.

`tectonic -X compile main.tex` also works; it typesets the diagrams inline.

Without a local TeX installation, from the repository root:

```sh
printf 'FROM texlive/texlive:latest-medium\nRUN tlmgr install standalone pgfplots placeins currfile gincltex filemod preview titlesec caption etoolbox times helvetic courier psnfss\n' | docker build -t paper-tex -
docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD":/w -w /w/paper paper-tex latexmk -pdf -shell-escape main.tex
```
