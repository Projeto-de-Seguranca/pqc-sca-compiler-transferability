"""Generate every figure, table and number of the Results section of the paper.

Usage (from code/): uv run make_paper_figures.py --results ../data/results --out ../paper
Writes <out>/figures and <out>/tables and prints the numbers quoted in the text.
"""
import argparse
import csv
import tempfile
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from report import LEVEL, h2_rows, h3_rows, split, summarize
from similarity import partial_spearman, spearman

ROUTINES = {"frommsg": "message-to-polynomial", "tomsg": "polynomial-to-message"}
CONDITIONS = [("frommsg", "m4"), ("tomsg", "m4"), ("frommsg", "x86"), ("tomsg", "x86")]
ARCH = {"m4": "Cortex-M4", "x86": "x86-64"}
CONFIGS = [f"{c}-{o}" for c in ("gcc", "clang") for o in ("O0", "O1", "O2", "O3", "Os")]
SHORT = {c: f"{'G' if c.startswith('gcc') else 'C'}-{split(c)[1]}" for c in CONFIGS}
THRESHOLD = 10
WIDTH = 15 / 2.54  # \textwidth of sbc-template, in inches
BLUE, ORANGE, VERMILLION, GREY = "#0072B2", "#E69F00", "#D55E00", "#666666"
DASH = "---"

plt.rcParams.update({"font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "xtick.labelsize": 7,
                     "ytick.labelsize": 7, "legend.fontsize": 7, "pdf.fonttype": 42,
                     "axes.spines.top": False, "axes.spines.right": False})


class Data:
    def __init__(self, root):
        self.root = root

    def path(self, routine, arch, name):
        return self.root / routine / arch / f"{name}.csv"

    def has(self, routine, arch, name):
        return self.path(routine, arch, name).exists()

    def stats(self, routine, arch, name, seed=None):
        """{(train, test, k): (mean, std, n)}, over all seeds or for one seed."""
        path = self.path(routine, arch, name)
        if seed is None:
            return summarize(path)
        with open(path) as f:
            rows = [r for r in csv.DictReader(f) if int(r["seed"]) == seed]
        with tempfile.NamedTemporaryFile("w", suffix=".csv", newline="") as tmp:
            w = csv.DictWriter(tmp, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
            tmp.flush()
            return summarize(tmp.name)

    def similarity(self, routine, arch, name):
        with open(self.path(routine, arch, f"similarity_{name}")) as f:
            return {(r["train"], r["test"]): float(r["similarity"]) for r in csv.DictReader(f)}


def matrix_metrics(stats):
    off = [stats[a, b, 0][0] for a in CONFIGS for b in CONFIGS if a != b]
    diag = [stats[a, a, 0][0] for a in CONFIGS]
    return {"transfers": sum(v < THRESHOLD for v in off), "off": np.mean(off), "diag": np.mean(diag),
            # sample standard deviation across seeds (report.summarize gives the population one)
            "std": np.median([stats[a, b, 0][1] * np.sqrt(stats[a, b, 0][2] / max(stats[a, b, 0][2] - 1, 1))
                              for a in CONFIGS for b in CONFIGS if a != b])}


def h1(stats, sim):
    pairs = [(a, b) for a in CONFIGS for b in CONFIGS if a != b]
    s = np.array([sim[p] for p in pairs])
    ge = np.array([stats[a, b, 0][0] for a, b in pairs])
    dist = np.array([abs(LEVEL[split(a)[1]] - LEVEL[split(b)[1]]) for a, b in pairs])
    rho, part = spearman(s, ge), partial_spearman(s, ge, dist)
    return {"rho": rho, "partial": part, "high": int((s >= 0.8).sum()),
            "high_ok": int(((s >= 0.8) & (ge < THRESHOLD)).sum()), "met": rho < 0 and part <= -0.3,
            "s": s, "ge": ge, "pairs": pairs}


def h2(stats):
    rows = h2_rows(stats)[1]
    comp = np.array([float(r[2]) for r in rows])
    lvl_mean = np.array([float(r[3]) for r in rows])
    lvl = np.array([float(v) for r in rows for v in r[4:]])
    out = {"comp": comp, "lvl": lvl, "wins": int((comp > lvl_mean).sum()),
           "comp_mean": comp.mean(), "comp_median": np.median(comp),
           "lvl_mean": lvl.mean(), "lvl_median": np.median(lvl),
           "comp_tr": int((comp < THRESHOLD).sum()), "lvl_tr": int((lvl < THRESHOLD).sum())}
    out["met"] = bool(out["comp_mean"] > out["lvl_mean"] and out["comp_median"] > out["lvl_median"]
                      and out["wins"] > 5)
    return out


def h3(loo, matrix):
    rows = h3_rows(loo, matrix)[1]
    names = [r[1] for r in rows]
    mixed, mean, best = (np.array([float(r[i]) for r in rows]) for i in (2, 3, 4))
    order = [names.index(c) for c in CONFIGS]
    mixed, mean, best = mixed[order], mean[order], best[order]
    out = {"mixed": mixed, "mean": mean, "best": best, "beats_mean": int((mixed < mean).sum()),
           "beats_best": int((mixed < best).sum()), "recovered": [c for c, v in zip(CONFIGS, mixed) if v < THRESHOLD]}
    out["met"] = out["beats_best"] > 5
    return out


def analyse(data, routine, arch, seed=None):
    matrix = data.stats(routine, arch, "matrix_s1_j0", seed)
    out = {"matrix": matrix, **matrix_metrics(matrix),
           "h1": h1(matrix, data.similarity(routine, arch, "matrix_s1_j0")), "h2": h2(matrix), "h3": None}
    if data.has(routine, arch, "loo_s1_j0"):
        out["h3"] = h3(data.stats(routine, arch, "loo_s1_j0", seed), matrix)
    return out


# ---------------------------------------------------------------- figures

def save(fig, out, name):
    fig.savefig(out / f"{name}.pdf", metadata={"CreationDate": None})
    fig.savefig(out / f"{name}.png", dpi=200)
    plt.close(fig)


def ge_colour(v):
    """Piecewise-linear blue ramp; the breakpoint at 45 is where the text turns white."""
    stops = [(0, (247, 251, 255)), (10, (207, 225, 242)), (45, (158, 194, 226)),
             (45.01, (74, 127, 181)), (150, (8, 48, 107))]
    xs = [s[0] for s in stops]
    return ",".join(str(round(float(np.interp(v, xs, [s[1][i] for s in stops])))) for i in range(3))


def figure_matrix(results, out):
    cell, gap = 0.58, 1.35  # cm
    lines = [r"% generated by code/make_paper_figures.py", r"\documentclass[tikz,border=1pt]{standalone}",
             r"\begin{document}", r"\begin{tikzpicture}[x=1cm,y=1cm,every node/.style={inner sep=0pt,"
             r"font=\fontsize{7}{8}\selectfont}]"]
    side = 10 * cell
    for p, routine in enumerate(ROUTINES):
        x0 = p * (side + gap)
        stats = results[routine, "m4"]["matrix"]
        lines.append(rf"\node at ({x0 + side / 2:.3f},0.35) {{{ROUTINES[routine]} routine}};")
        for i, a in enumerate(CONFIGS):
            y = -i * cell
            lines.append(rf"\node[anchor=east] at ({x0 - 0.08:.3f},{y - cell / 2:.3f}) {{{SHORT[a]}}};")
            lines.append(rf"\node[anchor=east,rotate=90] at ({x0 + (i + .5) * cell:.3f},{-side - 0.08:.3f}) {{{SHORT[a]}}};")
            for j, b in enumerate(CONFIGS):
                v = stats[a, b, 0][0]
                text = f"{v:.1f}" if v < THRESHOLD else f"{v:.0f}"
                colour = "white" if v > 45 else "black"
                lines.append(rf"\definecolor{{c}}{{RGB}}{{{ge_colour(v)}}}\fill[c] ({x0 + j * cell:.3f},{y:.3f}) "
                             rf"rectangle +({cell},-{cell});\node[text={colour}] at "
                             rf"({x0 + (j + .5) * cell:.3f},{y - cell / 2:.3f}) {{{text}}};")
        lines.append(rf"\draw[line width=0.6pt] ({x0:.3f},0) rectangle +({side:.3f},-{side:.3f});")
        lines.append(rf"\draw[line width=0.6pt] ({x0 + side / 2:.3f},0) -- +(0,-{side:.3f}) "
                     rf"({x0:.3f},{-side / 2:.3f}) -- +({side:.3f},0);")
    # horizontal colour bar
    total = 2 * side + gap
    bar_x, bar_y, bar_w = total / 2 - 3.5, -side - 1.15, 7.0
    for n in range(150):
        lines.append(rf"\definecolor{{c}}{{RGB}}{{{ge_colour(n + .5)}}}\fill[c] ({bar_x + n * bar_w / 150:.4f},{bar_y:.3f}) "
                     rf"rectangle +({bar_w / 150 + 0.005:.4f},-0.22);")
    for v in (0, 10, 45, 90, 127.5, 150):
        lines.append(rf"\node[anchor=north] at ({bar_x + v * bar_w / 150:.3f},{bar_y - 0.28:.3f}) {{{v:g}}};")
    lines.append(rf"\node[anchor=east] at ({bar_x - 0.15:.3f},{bar_y - 0.11:.3f}) {{GE}};")
    lines += [r"\end{tikzpicture}", r"\end{document}", ""]
    (out / "matrix_results.tex").write_text("\n".join(lines))
    (out / "matrix_results.pdf").unlink(missing_ok=True)  # standalone only builds it when missing


def number(v, digits=2):
    return f"{v:.{digits}f}".replace("-", "\u2212")


def figure_h1(results, out):
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.6), sharey=True, layout="constrained")
    for ax, routine in zip(axes, ROUTINES):
        r = results[routine, "m4"]["h1"]
        ax.scatter(r["s"], r["ge"], s=14, facecolors="none", edgecolors=BLUE, linewidths=0.8)
        ax.axhline(THRESHOLD, color=GREY, ls=":", lw=1)
        ax.set_title(f"{ROUTINES[routine]}\n$\\rho$ = {number(r['rho'])}, "
                     f"$\\rho_\\delta$ = {number(r['partial'])}")
        ax.set_xlabel("similarity $s(A,B)$")
        ax.set_xlim(0, 1.05)
        ax.set_ylim(-6, 150)
    axes[0].set_ylabel("guessing entropy")
    save(fig, out, "fig_h1_similarity")


def figure_h2(results, out):
    fig, ax = plt.subplots(figsize=(WIDTH, 2.8), layout="constrained")
    rng = np.random.default_rng(0)
    for i, cond in enumerate(CONDITIONS):
        r = results[cond]["h2"]
        for values, dx, colour, marker, label in ((r["comp"], -0.18, VERMILLION, "s", r"$P_{\mathrm{comp}}$ (compiler)"),
                                                  (r["lvl"], 0.18, BLUE, "o", r"$P_{\mathrm{lvl}}$ (level)")):
            ax.scatter(i + dx + rng.uniform(-0.09, 0.09, len(values)), values, s=13, marker=marker,
                       facecolors="none", edgecolors=colour, linewidths=0.8, label=label if i == 0 else None)
            ax.hlines(np.median(values), i + dx - 0.15, i + dx + 0.15, color="black", lw=2, zorder=3,
                      label="median" if i == 0 and marker == "o" else None)
    ax.axhline(THRESHOLD, color=GREY, ls=":", lw=1)
    ax.text(3.6, THRESHOLD + 2, "GE = 10", ha="right", va="bottom", fontsize=7, color=GREY)
    ax.set_xticks(range(4), [f"{ROUTINES[r]}\n{ARCH[a]}" for r, a in CONDITIONS])
    ax.set_xlim(-0.45, 3.65)
    ax.set_ylim(-6, 150)
    ax.set_ylabel("guessing entropy")
    fig.legend(loc="outside upper center", ncols=3, frameon=False)
    save(fig, out, "fig_h2_compiler_vs_level")


def figure_h3(results, out):
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 3.0), sharey=True, layout="constrained")
    y = np.arange(len(CONFIGS))
    for ax, routine in zip(axes, ROUTINES):
        r = results[routine, "m4"]["h3"]
        for values, colour, marker, label in ((r["mean"], GREY, "D", "mean of single profiles"),
                                              (r["best"], ORANGE, "s", "best single profile"),
                                              (r["mixed"], BLUE, "o", "mixed profile")):
            ax.scatter(values, y, s=20, color=colour, marker=marker, label=label, zorder=3)
        ax.axvline(THRESHOLD, color=GREY, ls=":", lw=1)
        ax.set_title(ROUTINES[routine])
        ax.set_xlabel("guessing entropy")
        ax.set_xlim(-6, 150)
        ax.grid(axis="y", color="#dddddd", lw=0.6)
    axes[0].set_yticks(y, [SHORT[c] for c in CONFIGS])
    axes[0].invert_yaxis()
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper center", ncols=3, frameon=False)
    save(fig, out, "fig_h3_mixed_training")


def finetune(data):
    out = {}
    for routine in ROUTINES:
        for model, suffix in (("MLP", ""), ("CNN", "_cnn")):
            stats = data.stats(routine, "m4", f"finetune_s1_j0{suffix}")
            for k in sorted({key[2] for key in stats}):
                zero = [v[0] for key, v in stats.items() if key[2] == k and key[0] == "zero"]
                tuned = {key[:2]: v[0] for key, v in stats.items() if key[2] == k and key[0] != "zero"}
                scratch = {key[1]: v[0] for key, v in stats.items() if key[2] == k and key[0] == "zero"}
                out[routine, model, k] = {
                    "zero": np.mean(zero), "tuned": np.mean(list(tuned.values())), "n_zero": len(zero),
                    "n_tuned": len(tuned), "zero_ok": sum(v < THRESHOLD for v in zero),
                    "tuned_ok": sum(v < THRESHOLD for v in tuned.values()),
                    "tuned_better": sum(v < scratch[b] for (_, b), v in tuned.items())}
    return out


def figure_finetune(ft, out):
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.7), sharey=True, layout="constrained")
    ks = [100, 500, 2000]
    for ax, routine in zip(axes, ROUTINES):
        for model, ls in (("MLP", "-"), ("CNN", "--")):
            for key, colour, marker, label in (("zero", ORANGE, "s", "from scratch (10 targets)"),
                                               ("tuned", BLUE, "o", "fine-tuned (90 pairs)")):
                ax.plot(ks, [ft[routine, model, k][key] for k in ks], color=colour, ls=ls, marker=marker,
                        ms=4, label=f"{model}, {label}")
        ax.axhline(THRESHOLD, color=GREY, ls=":", lw=1)
        ax.text(100, THRESHOLD + 2, "GE = 10", fontsize=7, color=GREY, va="bottom")
        ax.set_xscale("log")
        ax.set_xticks(ks, [str(k) for k in ks])
        ax.minorticks_off()
        ax.set_title(ROUTINES[routine])
        ax.set_xlabel("labeled target traces $K$")
        ax.set_ylim(-6, 135)
    axes[0].set_ylabel("mean guessing entropy")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper center", ncols=2, frameon=False,
               handlelength=3)
    save(fig, out, "fig_finetune")


# ---------------------------------------------------------------- tables

def table(path, caption, label, spec, lines, note=None):
    body = "\n".join(lines)
    note = f"\n\\par\\smallskip\\parbox{{0.92\\textwidth}}{{\\footnotesize {note}}}" if note else ""
    path.write_text(f"""% generated by code/make_paper_figures.py
\\begin{{table}}[ht]
\\centering
\\caption{{{caption}}}
\\label{{{label}}}
\\footnotesize
\\setlength{{\\tabcolsep}}{{3pt}}
\\begin{{tabular}}{{@{{}}{spec}@{{}}}}
\\toprule
{body}
\\bottomrule
\\end{{tabular}}{note}
\\end{{table}}
""")


def row(label, cells):
    return " & ".join([label, *map(str, cells)]) + r" \\"


def without_identical(h):
    """Numbers behind H1 when pairs with identical code (s = 1) are set apart."""
    same = h["s"] > 0.99999
    s, ge = h["s"][~same], h["ge"][~same]
    dist = np.array([abs(LEVEL[split(a)[1]] - LEVEL[split(b)[1]]) for a, b in h["pairs"]])[~same]
    return {"same": h["ge"][same], "min_other": ge.min(), "rho": spearman(s, ge),
            "partial": partial_spearman(s, ge, dist)}


def identical_note(h):
    w = without_identical(h)
    return (f"x86-64 poly-to-msg: the {len(w['same'])} pairs with identical code ($s=1$) do not transfer "
            f"(GE {max(w['same']):.1f} and {min(w['same']):.1f}) and every pair with $s<1$ has GE $\\geq{w['min_other']:.0f}$, "
            f"so ``met'' does not imply any transfer; without those two pairs, $\\rho={w['rho']:.2f}$ and "
            f"$\\rho_\\delta={w['partial']:.2f}$.")


def table_hypotheses(results, seeds, out):
    res = [results[c] for c in CONDITIONS]
    verdict = lambda met: "met" if met else "not met"
    count = lambda c, h: f"{sum(s[c][h]['met'] for s in seeds)}/{len(seeds)}" if results[c][h] else DASH
    h3_cell = lambda f: [f(r["h3"]) if r["h3"] else DASH for r in res]
    head = [row("", [r"\multicolumn{2}{c}{Cortex-M4}", r"\multicolumn{2}{c}{x86-64}"]).replace("&  &", "&"),
            r"\cmidrule(lr){2-3}\cmidrule(lr){4-5}",
            row("Routine", ["msg-to-poly", "poly-to-msg"] * 2), r"\midrule",
            r"\textit{Baseline} \\",
            row("mean GE, diagonal", [f"{r['diag']:.1f}" for r in res]),
            row("transfers (of 90)", [r["transfers"] for r in res]),
            r"\midrule \textit{H1} \\",
            row(r"$\rho$", [f"${r['h1']['rho']:.2f}$" for r in res]),
            row(r"$\rho_\delta$", [f"${r['h1']['partial']:.2f}$" for r in res]),
            row(r"$s\geq0.8$ and GE $<10$", [f"{r['h1']['high_ok']}/{r['h1']['high']}" for r in res]),
            row("verdict", [verdict(r["h1"]["met"]) for r in res]),
            row("seeds meeting criterion", [count(c, "h1") for c in CONDITIONS]),
            r"\midrule \textit{H2} \\",
            row(r"mean GE, $P_{\mathrm{comp}}$ / $P_{\mathrm{lvl}}$",
                [f"{r['h2']['comp_mean']:.1f} / {r['h2']['lvl_mean']:.1f}" for r in res]),
            row(r"median GE, $P_{\mathrm{comp}}$ / $P_{\mathrm{lvl}}$",
                [f"{r['h2']['comp_median']:.1f} / {r['h2']['lvl_median']:.1f}" for r in res]),
            row(r"transfers, $P_{\mathrm{comp}}$ vs $P_{\mathrm{lvl}}$",
                [f"{r['h2']['comp_tr']}/10 vs {r['h2']['lvl_tr']}/40" for r in res]),
            row("profiles, compiler worse", [f"{r['h2']['wins']}/10" for r in res]),
            row("verdict", [verdict(r["h2"]["met"]) for r in res]),
            row("seeds meeting criterion", [count(c, "h2") for c in CONDITIONS]),
            r"\midrule \textit{H3} \\",
            row("mixed beats mean", h3_cell(lambda h: f"{h['beats_mean']}/10")),
            row("mixed beats best single", h3_cell(lambda h: f"{h['beats_best']}/10")),
            row("verdict", h3_cell(lambda h: verdict(h["met"]))),
            row("seeds meeting criterion", [count(c, "h3") for c in CONDITIONS])]
    head[0] = r" & \multicolumn{2}{c}{Cortex-M4} & \multicolumn{2}{c}{x86-64} \\"
    table(out / "tab_hypotheses.tex",
          r"Success criteria per routine and architecture (MLP, $\sigma=1$, no jitter; means of three seeds; "
          r"msg-to-poly: message-to-polynomial routine; poly-to-msg: polynomial-to-message routine).",
          "tab:hypotheses", "lcccc", head, "``---'': mixed training not run. " + identical_note(results["tomsg", "x86"]["h1"]))


def mitigations(data, results):
    out = {}
    for routine in ROUTINES:
        rows = {}
        for label, name in (("none (baseline)", "matrix_s1_j0"), ("jitter", "matrix_s1_j10"),
                            ("jitter + realignment", "matrix_s1_j10_align"), ("DFT", "matrix_s1_j0_dft"),
                            ("PCA", "matrix_s1_j0_pca"), ("MVN", "matrix_s1_j0_mvn")):
            rows[label] = None
            if data.has(routine, "m4", name):
                stats = data.stats(routine, "m4", name)
                rows[label] = {**matrix_metrics(stats), "matrix": stats}
        mixed = results[routine, "m4"]["h3"]["mixed"]
        rows["mixed training"] = {"transfers": len(results[routine, "m4"]["h3"]["recovered"]),
                                  "off": mixed.mean(), "diag": None}
        out[routine] = rows
    return out


def table_pp4(mit, out):
    lines = [row("Technique", ["transfers", "mean GE off diag.", "mean GE diag."])]
    for routine in ROUTINES:
        lines.append(rf"\midrule \multicolumn{{4}}{{@{{}}l}}{{\textit{{{ROUTINES[routine]} routine}}}} \\")
        for label, m in mit[routine].items():
            if m is None:
                lines.append(row(label, [DASH] * 3))
                continue
            denom = "of 10 config." if label == "mixed training" else "of 90 pairs"
            lines.append(row(label, [f"{m['transfers']} {denom}", f"{m['off']:.1f}",
                                     DASH if m["diag"] is None else f"{m['diag']:.1f}"]))
    table(out / "tab_pp4.tex",
          r"Techniques without labeled target traces on the Cortex-M4 (MLP). A transfer has GE $<10$.",
          "tab:pp4", "lccc", lines,
          "Mixed training has no diagonal; its GE is the mean over the 10 attacked configurations. "
          "``---'': not run.")


def robustness(data):
    out = {}
    for routine in ROUTINES:
        for label, name in ((r"$\sigma=1$ (baseline)", "matrix_s1_j0"), (r"$\sigma=2$", "matrix_s2_j0"),
                            (r"$\sigma=4$", "matrix_s4_j0"), ("jitter", "matrix_s1_j10"),
                            ("CNN", "matrix_s1_j0_cnn"), ("CNN + jitter", "matrix_s1_j10_cnn")):
            out[routine, label] = None
            if data.has(routine, "m4", name):
                stats = data.stats(routine, "m4", name)
                out[routine, label] = {**matrix_metrics(stats), "matrix": stats,
                                       **{"rho": h1(stats, data.similarity(routine, "m4", name))["rho"]}}
    return out


def table_robustness(rob, out):
    lines = [row("Condition", ["transfers (of 90)", r"$\rho$", "mean GE off diag.", "mean GE diag."])]
    for routine in ROUTINES:
        lines.append(rf"\midrule \multicolumn{{5}}{{@{{}}l}}{{\textit{{{ROUTINES[routine]} routine}}}} \\")
        for (r, label), m in rob.items():
            if r == routine:
                lines.append(row(label, [DASH] * 4 if m is None else
                                 [m["transfers"], f"${m['rho']:.2f}$", f"{m['off']:.1f}", f"{m['diag']:.2f}"]))
    table(out / "tab_robustness.tex",
          r"Robustness of the transfer matrix on the Cortex-M4 ($\sigma=1$ and MLP unless stated).",
          "tab:robustness", "lcccc", lines, "``---'': not run.")


# ---------------------------------------------------------------- report

def pair(a, b):
    return f"{a}>{b}"


def print_numbers(data, results, seeds, mit, rob, ft):
    for cond in CONDITIONS:
        r, h = results[cond], results[cond]["h1"]
        print(f"\n## {cond[0]} {cond[1]}: diag {r['diag']:.2f}, off {r['off']:.2f}, transfers {r['transfers']}, "
              f"median cell std {r['std']:.2f}")
        print(f"H1 rho {h['rho']:.3f} partial {h['partial']:.3f} s>=0.8&GE<10 {h['high_ok']}/{h['high']} met {h['met']}")
        ok = h["ge"] < THRESHOLD
        print("  transfers:", "; ".join(f"{pair(*p)} ge={g:.2f} s={s:.3f}" for p, g, s, k in
                                        zip(h["pairs"], h["ge"], h["s"], ok) if k))
        print(f"  s<1 min GE {h['ge'][h['s'] < 0.99999].min():.2f}; s=1 pairs:",
              "; ".join(f"{pair(*p)} {g:.2f}" for p, g, s in zip(h["pairs"], h["ge"], h["s"]) if s > 0.99999))
        h_2 = r["h2"]
        print("H2", {k: (round(float(v), 2) if not isinstance(v, bool) else v)
                     for k, v in h_2.items() if k not in ("comp", "lvl")})
        print("  diagonal:", " ".join(f"{c}={r['matrix'][c, c, 0][0]:.2f}" for c in CONFIGS))
        print("  lowest GE per target:", " ".join(
            f"{b}={min(r['matrix'][a, b, 0][0] for a in CONFIGS if a != b):.2f}" for b in CONFIGS))
        if r["h3"]:
            h_3 = r["h3"]
            print(f"H3 beats mean {h_3['beats_mean']} best {h_3['beats_best']} recovered {h_3['recovered']}")
            print("  mixed:", " ".join(f"{c}={v:.2f}" for c, v in zip(CONFIGS, h_3["mixed"])))
        for i, s in enumerate(seeds):
            h3s = s[cond]["h3"]
            print(f"  seed {i}: wins {s[cond]['h2']['wins']} H2 {s[cond]['h2']['met']} rho {s[cond]['h1']['rho']:.3f} "
                  f"partial {s[cond]['h1']['partial']:.3f} H1 {s[cond]['h1']['met']} "
                  f"beats_best {h3s['beats_best'] if h3s else '-'}")
    for routine in ROUTINES:
        base = results[routine, "m4"]["matrix"]
        print(f"\n## mitigations {routine}")
        for label, m in mit[routine].items():
            if m is None:
                continue
            print(f"{label}: transfers {m['transfers']} off {m['off']:.2f} diag "
                  f"{m['diag'] if m['diag'] is None else round(float(m['diag']), 2)}")
            if "matrix" in m and label != "none (baseline)":
                gained = [(a, b) for a in CONFIGS for b in CONFIGS if a != b
                          and m["matrix"][a, b, 0][0] < THRESHOLD <= base[a, b, 0][0]]
                lost = [(a, b) for a in CONFIGS for b in CONFIGS if a != b
                        and base[a, b, 0][0] < THRESHOLD <= m["matrix"][a, b, 0][0]]
                for tag, ps in (("gained", gained), ("lost", lost)):
                    print(f"  {tag}:", "; ".join(
                        f"{pair(a, b)} {base[a, b, 0][0]:.2f}->{m['matrix'][a, b, 0][0]:.2f}" for a, b in ps))
        stats = mit[routine]["jitter"]["matrix"]
        print(f"  jitter clang-O1>gcc-O2 {base['clang-O1', 'gcc-O2', 0][0]:.2f}->{stats['clang-O1', 'gcc-O2', 0][0]:.2f}")
    print("\n## robustness")
    for (routine, label), m in rob.items():
        if m:
            cross = sum(m["matrix"][a, b, 0][0] < THRESHOLD for a in CONFIGS for b in CONFIGS
                        if split(a)[0] != split(b)[0])
            print(f"{routine} {label}: transfers {m['transfers']} (cross-compiler {cross}) rho {m['rho']:.3f} "
                  f"off {m['off']:.2f} diag {m['diag']:.3f}")
    for routine in ROUTINES:
        if not data.has(routine, "m4", "loo_s1_j0_cnn"):
            print(f"CNN mixed {routine}: not run")
            continue
        loo = h3(data.stats(routine, "m4", "loo_s1_j0_cnn"), rob[routine, "CNN"]["matrix"])
        print(f"CNN mixed {routine}: recovered {loo['recovered']} beats mean {loo['beats_mean']} best {loo['beats_best']}")
    print("\n## cross-compiler transfers in any mitigation (routine, technique, count)")
    for routine in ROUTINES:
        for label, m in mit[routine].items():
            if m and "matrix" in m:
                print(routine, label, sum(m["matrix"][a, b, 0][0] < THRESHOLD for a in CONFIGS for b in CONFIGS
                                          if split(a)[0] != split(b)[0]))
    print("\n## x86 tomsg without identical pairs", without_identical(results["tomsg", "x86"]["h1"]))
    mvn, base = mit["frommsg"]["MVN"]["matrix"], results["frommsg", "m4"]["matrix"]
    for a, b in (("gcc-O2", "gcc-O1"), ("gcc-Os", "gcc-O1")):
        print(f"MVN {a}>{b}: {base[a, b, 0][0]:.3f} -> {mvn[a, b, 0][0]:.3f}")
    print("fine-tuned beats from scratch, minimum over routines, models and K:",
          min(v["tuned_better"] for v in ft.values()), "of 90")
    print("\n## fine-tuning")
    for key, v in ft.items():
        print(key, {k: round(float(x), 2) for k, x in v.items()})


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--results", type=Path, default=Path("../data/results"))
    ap.add_argument("--out", type=Path, default=Path("../paper"))
    args = ap.parse_args()
    figures, tables = args.out / "figures", args.out / "tables"
    figures.mkdir(parents=True, exist_ok=True)
    tables.mkdir(parents=True, exist_ok=True)

    data = Data(args.results)
    results = {c: analyse(data, *c) for c in CONDITIONS}
    n_seeds = max(v[2] for v in results["frommsg", "m4"]["matrix"].values())
    seeds = [{c: analyse(data, *c, seed=s) for c in CONDITIONS} for s in range(n_seeds)]
    mit, rob, ft = mitigations(data, results), robustness(data), finetune(data)

    figure_matrix(results, figures)
    figure_h1(results, figures)
    figure_h2(results, figures)
    figure_h3(results, figures)
    figure_finetune(ft, figures)
    table_hypotheses(results, seeds, tables)
    table_pp4(mit, tables)
    table_robustness(rob, tables)
    print_numbers(data, results, seeds, mit, rob, ft)


if __name__ == "__main__":
    main()
