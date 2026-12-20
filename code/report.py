"""Resume um CSV de attack.py: média ± desvio do GE entre seeds, em tabela Markdown,
e para o modo matrix também um heatmap PNG ao lado do CSV.
Também testa as hipóteses: H2 no modo matrix e H3 no modo loo (compara com a matriz
de mesmo ruído, jitter e modelo, que precisa estar na mesma pasta).

Uso: uv run report.py data/results/<alvo>/<arch>/matrix_s1_j0.csv [...]
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

CHANCE = 127.5
# -Os é o -O2 sem as otimizações que aumentam o código (gcc e clang), por isso fica no nível 2
LEVEL = {"O0": 0, "O1": 1, "O2": 2, "Os": 2, "O3": 3}


def split(name):
    """'gcc-O2' -> ('gcc', 'O2')"""
    comp, flag = name.split("-")
    return comp, flag


def h2(stats):
    """H2: trocar o compilador no mesmo nível eleva o GE mais que trocar o nível no mesmo compilador."""
    names = sorted({k[1] for k in stats})
    ge = lambda a, b: stats[a, b, 0][0]
    comp = [ge(a, b) for a in names for b in names if split(a)[0] != split(b)[0] and split(a)[1] == split(b)[1]]
    flag = [ge(a, b) for a in names for b in names if split(a)[0] == split(b)[0] and a != b]
    # por configuração de treino: GE ao trocar só o compilador vs GE médio ao trocar só o nível
    wins = sum(ge(a, b) > np.mean([ge(a, c) for c in names if split(c)[0] == split(a)[0] and c != a])
               for a in names for b in names if split(a)[0] != split(b)[0] and split(a)[1] == split(b)[1])
    return (f"H2: trocar o compilador (mesmo nível, {len(comp)} pares) GE médio {np.mean(comp):.1f}, "
            f"mediana {np.median(comp):.1f}; trocar o nível (mesmo compilador, {len(flag)} pares) "
            f"GE médio {np.mean(flag):.1f}, mediana {np.median(flag):.1f}. Trocar o compilador "
            f"degrada mais em {wins} de {len(comp)} configurações de treino.")


def h3(loo, matrix):
    """H3: o treino misturado (mesmo total de traços) vence os perfis de uma só configuração."""
    lines = ["| teste | misturado | uma config. (média) | uma config. (melhor) |", "|---|---|---|---|"]
    mean_wins = best_wins = 0
    names = sorted({k[1] for k in loo})
    for b in names:
        single = [matrix[a, b, 0][0] for a in names if a != b]
        m = loo["outras", b, 0][0]
        mean_wins += m < np.mean(single)
        best_wins += m < min(single)
        lines.append(f"| {b} | {m:.1f} | {np.mean(single):.1f} | {min(single):.1f} |")
    lines.append(f"\nH3: o misturado vence a média dos perfis únicos em {mean_wins} de {len(names)} "
                 f"configurações e o melhor perfil único em {best_wins} de {len(names)}.")
    return "\n".join(lines)


def summarize(path):
    groups = defaultdict(list)
    with open(path) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        key = (r["train"], r["test"], int(r.get("k") or 0))
        groups[key].append(float(r["ge"]))
    return {k: (np.mean(v), np.std(v), len(v)) for k, v in groups.items()}


def matrix_table(stats):
    names = sorted({k[1] for k in stats})
    lines = ["| treino \\ teste | " + " | ".join(names) + " |", "|---" * (len(names) + 1) + "|"]
    for a in names:
        cells = [f"{stats[a, b, 0][0]:.1f} ± {stats[a, b, 0][1]:.1f}" for b in names]
        lines.append(f"| **{a}** | " + " | ".join(cells) + " |")
    return names, "\n".join(lines)


def list_table(stats):
    lines = ["| treino | teste | K | GE |", "|---|---|---|---|"]
    for (a, b, k), (m, s, _) in sorted(stats.items(), key=lambda kv: (kv[0][2], kv[0][1], kv[0][0])):
        lines.append(f"| {a} | {b} | {k or '-'} | {m:.1f} ± {s:.1f} |")
    return "\n".join(lines)


def heatmap(stats, names, title, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    # sucesso do ataque (GE baixo) = escuro; chute = claro. Rampa azul de um só matiz.
    cmap = LinearSegmentedColormap.from_list("ge", ["#0e3d7e", "#2370cd", "#6aabf1", "#cce3fd"])
    ge = np.array([[stats[a, b, 0][0] for b in names] for a in names])
    fig, ax = plt.subplots(figsize=(8.5, 7))
    mesh = ax.pcolormesh(ge, cmap=cmap, vmin=0, vmax=CHANCE, edgecolors="white", linewidth=2)
    for i in range(len(names)):
        for j in range(len(names)):
            v = ge[i, j]
            ax.text(j + 0.5, i + 0.5, f"{v:.0f}", ha="center", va="center", fontsize=9,
                    color="white" if v < 55 else "#1f1f1f")
    ax.set_xticks(np.arange(len(names)) + 0.5, names, rotation=45, ha="right")
    ax.set_yticks(np.arange(len(names)) + 0.5, names)
    ax.invert_yaxis()
    ax.set_xlabel("configuração de teste (ataque)")
    ax.set_ylabel("configuração de treino (perfil)")
    ax.set_title(title, loc="left", fontsize=11)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    cb = fig.colorbar(mesh, ax=ax, shrink=0.8)
    cb.set_label("guessing entropy (0 = recupera o byte, 127,5 = chute)")
    cb.outline.set_visible(False)
    fig.tight_layout()
    fig.savefig(out, dpi=150)
    plt.close(fig)


def main():
    for p in map(Path, sys.argv[1:]):
        stats = summarize(p)
        n = max(v[2] for v in stats.values())
        where = f"{p.parent.parent.name}/{p.parent.name}"
        print(f"\n### {where}/{p.stem} ({n} seed{'s' if n > 1 else ''})\n")
        if p.stem.startswith("matrix"):
            names, table = matrix_table(stats)
            print(table)
            png = p.with_suffix(".png")
            heatmap(stats, names, f"{where} · {p.stem} · média de {n} seed(s)", png)
            print(f"\nheatmap: {png}")
            print("\n" + h2(stats))
        elif p.stem.startswith("loo"):
            print(h3(stats, summarize(p.with_name(p.name.replace("loo", "matrix", 1)))))
        else:
            print(list_table(stats))


if __name__ == "__main__":
    main()
