"""Matriz de transferência: treina um perfil em cada configuração e ataca todas.

Alvo: o byte msg[0] (256 classes), um traço por ataque.
Métricas por par (treino A, teste B):
  acc: acurácia top-1
  ge:  guessing entropy, posição média do byte correto no ranking (0 = melhor, ~127.5 = chute)

Com --loo (H3): para cada configuração B, treina com as outras 9 misturadas
e ataca B, que o modelo nunca viu.

Uso: uv run attack.py [--sigma 1.0] [--train 16000] [--loo]
Lê data/sim/*.npz e grava data/results/{transfer,loo}_sigma<sigma>.csv
"""
import argparse
import csv
from pathlib import Path

import numpy as np
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler

DATA = Path(__file__).resolve().parent.parent / "data"


def load(sigma, seed):
    rng = np.random.default_rng(seed)
    sets = {}
    for f in sorted((DATA / "sim").glob("*.npz")):
        d = np.load(f)
        x = d["traces"] + rng.normal(0, sigma, d["traces"].shape).astype(np.float32)
        sets[f.stem] = (x, d["msgs"][:, 0])
    if not sets:
        raise SystemExit("data/sim está vazio: rode simulate.py antes")
    return sets


def scores(model, scaler, x, y):
    proba = model.predict_proba(scaler.transform(x))
    full = np.zeros((len(x), 256))
    full[:, model.classes_] = proba  # classes ausentes no treino ficam com prob. 0
    true = full[np.arange(len(y)), y]
    rank = (full > true[:, None]).sum(axis=1)
    return float((rank == 0).mean()), float(rank.mean())


def fit(x, y, seed):
    scaler = StandardScaler().fit(x)
    model = MLPClassifier(hidden_layer_sizes=(200, 200), early_stopping=True,
                          max_iter=200, random_state=seed)
    model.fit(scaler.transform(x), y)
    return model, scaler


def leave_one_out(sets, args):
    # mesmo total de traços de treino do modo normal, dividido entre as outras configurações
    names = list(sets)
    per = args.train // (len(names) - 1)
    rows = []
    for b in names:
        others = [a for a in names if a != b]
        x = np.concatenate([sets[a][0][:per] for a in others])
        y = np.concatenate([sets[a][1][:per] for a in others])
        model, scaler = fit(x, y, args.seed)
        xb, yb = sets[b]
        acc, ge = scores(model, scaler, xb[args.train:], yb[args.train:])
        rows.append({"test": b, "acc": acc, "ge": ge})
        print(f"sem {b}: acc={acc:.3f} ge={ge:.1f}", flush=True)
    out = DATA / "results" / f"loo_sigma{args.sigma:g}.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["test", "acc", "ge"])
        w.writeheader()
        w.writerows(rows)
    print(f"salvo em {out}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sigma", type=float, default=1.0)
    ap.add_argument("--train", type=int, default=16000)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--loo", action="store_true", help="leave-one-out: treina com as outras configurações")
    args = ap.parse_args()

    sets = load(args.sigma, args.seed)
    names = list(sets)
    if args.loo:
        return leave_one_out(sets, args)
    rows = []
    for a in names:
        x, y = sets[a]
        model, scaler = fit(x[: args.train], y[: args.train], args.seed)
        for b in names:
            xb, yb = sets[b]
            # o teste sempre usa os traços que nenhum perfil viu
            acc, ge = scores(model, scaler, xb[args.train:], yb[args.train:])
            rows.append({"train": a, "test": b, "acc": acc, "ge": ge})
        print(f"treino {a}: " + " ".join(f"{r['test']}={r['ge']:.1f}" for r in rows[-len(names):]),
              flush=True)

    out = DATA / "results" / f"transfer_sigma{args.sigma:g}.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["train", "test", "acc", "ge"])
        w.writeheader()
        w.writerows(rows)

    print("\nGE (linhas = treino, colunas = teste; 0 = recupera, 127.5 = chute)")
    print(" " * 10 + "".join(f"{n:>10}" for n in names))
    ge = {(r["train"], r["test"]): r["ge"] for r in rows}
    for a in names:
        print(f"{a:>10}" + "".join(f"{ge[a, b]:>10.1f}" for b in names))
    print(f"\nsalvo em {out}")


if __name__ == "__main__":
    main()
