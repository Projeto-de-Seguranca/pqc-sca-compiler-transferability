"""Similaridade entre os binários e sua relação com a transferência (H1).

Para cada binário, emula uma vez e pega os mnemônicos das primeiras N instruções
executadas (a mesma janela que vira o traço). A similaridade entre dois binários é
a razão do difflib.SequenceMatcher entre essas sequências (1 = iguais).
Depois correlaciona (Spearman) a similaridade com o GE da matriz de transferência,
nos pares fora da diagonal. A H1 pede o controle pela distância entre os níveis de
otimização, então também calcula a correlação parcial de Spearman com essa distância
(|nível(A) − nível(B)|, com -Os no nível 2; ver LEVEL em report.py).

Uso: uv run similarity.py --target frommsg --arch m4 data/results/frommsg/m4/matrix_s1_j0.csv
Grava similarity_<matriz>.csv ao lado da matriz
"""
import argparse
import csv
import re
import subprocess
from difflib import SequenceMatcher
from glob import glob
from pathlib import Path

import numpy as np
from unicorn import UC_HOOK_CODE

import simulate
from report import LEVEL, split, summarize

ROOT = Path(__file__).resolve().parent
OPERANDS = False
COMMENT = {"x86": "[#;]", "m4": "[@;]"}
OBJDUMP = {"x86": "objdump",
           "m4": (sorted(glob(str(Path.home() / ".local/opt/armgcc/*/bin/arm-none-eabi-objdump"))) or
                  ["arm-none-eabi-objdump"])[0]}


def mnemonics(arch, elf):
    """{endereço: mnemônico}, sem sufixos de largura do Thumb (.w/.n)."""
    out = subprocess.run([OBJDUMP[arch], "-d", str(elf)],
                         capture_output=True, text=True, check=True).stdout
    table = {}
    for line in out.splitlines():
        parts = line.split("\t")  # "  endereço:\tbytes\tmnemônico operandos"
        if len(parts) >= 3 and parts[0].strip().endswith(":") and parts[2].strip():
            addr = int(parts[0].strip()[:-1], 16)
            # x86 separa mnemônico e operandos com espaço; ARM com tab
            mnem, _, ops = " ".join(parts[2:]).partition(" ")
            mnem = re.sub(r"\.(w|n)$", "", mnem)
            # com --operands, entram os registradores e imediatos (sem endereços e comentários);
            # o comentário do objdump é '#' no x86 e '@' no ARM, onde '#' marca o imediato
            ops = re.sub(COMMENT[arch] + r".*|<.*|0x[0-9a-f]+", "", ops).replace(" ", "") if OPERANDS else ""
            table[addr] = f"{mnem} {ops}".strip()
    return table


def executed(arch, target, elf, n):
    table = mnemonics(arch, elf)
    uc, regs, prepare, start = simulate.make_emulator(elf)
    seq = []

    def hook(uc, addr, _size, _):
        seq.append(table[addr])
        if len(seq) == n:
            uc.emu_stop()

    uc.hook_add(UC_HOOK_CODE, hook)
    in_addr, out_addr, _, make_inputs, _ = simulate.TARGETS[target]
    msg = np.arange(0, 64, 2, dtype=np.uint8)[None]
    uc.mem_write(in_addr, make_inputs(msg, np.random.default_rng(0))[0].tobytes())
    prepare(out_addr, in_addr)
    uc.emu_start(start, simulate.RET)
    return seq


def avg_rank(a):
    """Postos com empates pelo posto médio (como scipy.stats.rankdata)."""
    a = np.asarray(a)
    r = np.empty(len(a))
    r[a.argsort(kind="stable")] = np.arange(len(a))
    _, inv, counts = np.unique(a, return_inverse=True, return_counts=True)
    return (np.bincount(inv, weights=r) / counts)[inv]


def spearman(a, b):
    return float(np.corrcoef(avg_rank(a), avg_rank(b))[0, 1])


def partial_spearman(a, b, c):
    """Spearman entre a e b controlando por c: correlação dos resíduos dos postos após regredir em c."""
    ra, rb, rc = avg_rank(a), avg_rank(b), avg_rank(c)
    design = np.column_stack([np.ones_like(rc), rc])
    res = lambda r: r - design @ np.linalg.lstsq(design, r, rcond=None)[0]
    return float(np.corrcoef(res(ra), res(rb))[0, 1])


# autoteste: a e b só dependem de c, então a correlação simples é alta e a parcial some
_g = np.random.default_rng(0); _c = np.arange(200.0)
_a, _b = _c + _g.normal(0, 10, 200), _c + _g.normal(0, 10, 200)
assert spearman(_a, _b) > 0.9 and abs(partial_spearman(_a, _b, _c)) < 0.2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=list(simulate.TARGETS), default="frommsg")
    ap.add_argument("--arch", choices=["m4", "x86"], default="m4")
    ap.add_argument("--samples", type=int, default=400)
    ap.add_argument("--operands", action="store_true", help="compara também os operandos")
    ap.add_argument("matrix_csv")
    args = ap.parse_args()
    global OPERANDS
    OPERANDS = args.operands

    elfs = sorted((ROOT / "build" / args.target / args.arch).glob("*.elf"))
    seqs = {e.stem: executed(args.arch, args.target, e, args.samples) for e in elfs}
    stats = summarize(args.matrix_csv)
    rows = []
    for a in seqs:
        for b in seqs:
            if a != b:
                sim = SequenceMatcher(None, seqs[a], seqs[b], autojunk=False).ratio()
                rows.append({"train": a, "test": b, "similarity": round(sim, 4),
                             "level_dist": abs(LEVEL[split(a)[1]] - LEVEL[split(b)[1]]),
                             "ge": round(stats[a, b, 0][0], 2)})

    suffix = "_ops" if args.operands else ""
    out = Path(args.matrix_csv).with_name(f"similarity{suffix}_{Path(args.matrix_csv).stem}.csv")
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    sim = np.array([r["similarity"] for r in rows])
    ge = np.array([r["ge"] for r in rows])
    dist = np.array([r["level_dist"] for r in rows])
    print(f"Spearman(similaridade, GE) = {spearman(sim, ge):.3f}  (n = {len(rows)} pares)")
    print(f"Spearman parcial, controlando pela distância entre níveis = {partial_spearman(sim, ge, dist):.3f}")
    for lo, hi in [(0.0, 0.5), (0.5, 0.8), (0.8, 0.95), (0.95, 1.01)]:
        sel = (sim >= lo) & (sim < hi)
        if sel.any():
            print(f"  similaridade [{lo:.2f}, {min(hi, 1):.2f}): {sel.sum():3d} pares, "
                  f"GE médio {ge[sel].mean():6.1f}, GE < 10 em {(ge[sel] < 10).mean():.0%}")
    print(f"salvo em {out}")


if __name__ == "__main__":
    main()
