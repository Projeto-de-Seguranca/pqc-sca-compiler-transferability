"""Experimentos de transferência de perfis DL-SCA entre configurações de compilação.

Alvo: o byte msg[0] (256 classes), um traço por ataque.
Métricas: acc (acurácia top-1) e ge (guessing entropy: posição média do byte
correto no ranking; 0 = recupera, ~127.5 = chute).

Modos:
  matrix    (padrão) treina em cada configuração A e ataca todas as B   -> PP1, PP2
  loo       treina com todas menos B misturadas e ataca B               -> H3
  finetune  treina em A, ajusta com K traços de B e ataca B; compara com
            treinar do zero só com os K traços de B                     -> PP4 (custo)

Realismo (aplicado a treino e teste, com sorteios independentes):
  --sigma  ruído gaussiano      --jitter J  atraso aleatório de 0..J amostras no início
  --align  realinha cada traço pela correlação com o traço médio do treino (PP4)
  --prep   pré-processamento (PP4), como em Ninan et al. (2024):
           dft  módulo da DFT de cada traço (invariante a deslocamento)
           pca  50 componentes principais, ajustadas no treino
           mvn  normaliza o teste com a média e o desvio dos próprios traços de teste
                (sem rótulos; o atacante só precisa de traços do alvo)

Modelo: --model mlp (padrão, MLP do sklearn) ou cnn (CNN 1D em PyTorch, cnn.py).

Uso: uv run attack.py [--target frommsg] [--arch m4] [--mode matrix] [--model mlp] [--sigma 1] [--jitter 0] [--align] [--prep dft]
                      [--seeds 1] [--k 100,500,2000]
Grava data/results/<alvo>/<arch>/<mode>_s<sigma>_j<jitter>[_align][_<prep>][_cnn].csv
"""
import argparse
import copy
import csv
from pathlib import Path

import numpy as np
from sklearn.decomposition import PCA
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

DATA = Path(__file__).resolve().parent.parent / "data"
N_TRAIN = 16000  # o resto (4000) é sempre teste, nunca visto no treino
MODEL = "mlp"  # definido por --model em main()
PREP = "none"  # definido por --prep em main()


def load(rel, sigma, jitter, seed):
    rng = np.random.default_rng(seed)
    sets = {}
    for f in sorted((DATA / "sim" / rel).glob("*.npz")):
        d = np.load(f)
        x = d["traces"] + rng.normal(0, sigma, d["traces"].shape).astype(np.float32)
        if jitter:
            x = shift_right(x, rng.integers(0, jitter + 1, len(x)))
        if PREP == "dft":
            x = np.abs(np.fft.rfft(x, axis=1)).astype(np.float32)
        sets[f.stem] = (x, d["msgs"][:, 0])
    if not sets:
        raise SystemExit(f"data/sim/{rel} está vazio: rode simulate.py antes")
    return sets


def shift_right(x, d):
    """Atrasa cada traço i em d[i] amostras (d negativo adianta); o que sobra vira zero."""
    n = x.shape[1]
    cols = np.arange(n)[None, :] - d[:, None]
    out = np.take_along_axis(x, np.clip(cols, 0, n - 1), axis=1)
    out[(cols < 0) | (cols >= n)] = 0
    return out


def align(x, ref, max_lag):
    """Desloca cada traço para a esquerda pelo atraso 0..max_lag de maior correlação com ref."""
    w = x.shape[1] - max_lag
    r = ref[:w] - ref[:w].mean()
    score = np.stack([(x[:, lag:lag + w] * r).sum(axis=1) for lag in range(max_lag + 1)], axis=1)
    return shift_right(x, -score.argmax(axis=1))


def val_loss(model, scaler, x, y):
    proba = model.predict_proba(scaler.transform(x))
    p = proba[np.arange(len(y)), np.searchsorted(model.classes_, y)]
    return float(-np.log(np.clip(p, 1e-12, None)).mean())


def fit(x, y, seed, model=None, scaler=None):
    if model is None:
        scaler = (make_pipeline(StandardScaler(), PCA(50, random_state=seed)) if PREP == "pca"
                  else StandardScaler()).fit(x)
        if MODEL == "cnn":
            from cnn import CNN  # importa o torch só quando precisa
            model = CNN(seed=seed)
        else:
            model = MLPClassifier(hidden_layer_sizes=(200, 200), early_stopping=True,
                                  max_iter=200, random_state=seed)
        model.fit(scaler.transform(x), y)
    else:  # fine-tuning: continua o treino do modelo já ajustado
        # mesmo critério do treino do zero: early stopping em 10% dos K traços, com o mesmo
        # máximo de épocas e a mesma paciência do modelo (MLP: 200/10, CNN: 30/4)
        if isinstance(model, MLPClassifier):
            model.early_stopping = False  # partial_fit não aceita o early stopping do sklearn
            if model.best_loss_ is None:  # o fit com early stopping deixa None; partial_fit precisa de um número
                model.best_loss_ = np.inf
            max_epochs, patience = model.max_iter, model.n_iter_no_change
        else:
            max_epochs, patience = model.epochs, model.patience
        n_val = max(1, len(x) // 10)
        xt, yt, xv, yv = x[n_val:], y[n_val:], x[:n_val], y[:n_val]
        best, best_model, bad = val_loss(model, scaler, xv, yv), copy.deepcopy(model), 0
        for _ in range(max_epochs):
            model.partial_fit(scaler.transform(xt), yt)
            loss = val_loss(model, scaler, xv, yv)
            if loss < best - 1e-4:
                best, best_model, bad = loss, copy.deepcopy(model), 0
            else:
                bad += 1
                if bad >= patience:
                    break
        model = best_model
    return model, scaler


def scores(model, scaler, x, y):
    proba = model.predict_proba(scaler.transform(x))
    full = np.zeros((len(x), 256))
    full[:, model.classes_] = proba  # classes ausentes no treino ficam com prob. 0
    true = full[np.arange(len(y)), y]
    # empates (ex.: classes que não apareceram no treino, todas com prob. 0) contam pelo posto médio
    rank = (full > true[:, None]).sum(axis=1) + ((full == true[:, None]).sum(axis=1) - 1) / 2
    return float((full.argmax(axis=1) == y).mean()), float(rank.mean())


def prep(sets, names, args):
    """Aplica o realinhamento, com referência no traço médio de treino de cada config."""
    if not args.align:
        return sets
    ref = np.mean([sets[n][0][:1000].mean(axis=0) for n in names], axis=0)
    return {n: (align(x, ref, args.jitter or 20), y) for n, (x, y) in sets.items()}


def run_matrix(sets, names, seed, args):
    for a in names:
        x, y = sets[a]
        model, scaler = fit(x[:N_TRAIN], y[:N_TRAIN], seed)
        for b in names:
            xb, yb = sets[b]
            # mvn: a normalização usa os traços de teste de B, sem os rótulos
            s = StandardScaler().fit(xb[N_TRAIN:]) if PREP == "mvn" else scaler
            acc, ge = scores(model, s, xb[N_TRAIN:], yb[N_TRAIN:])
            yield {"train": a, "test": b, "acc": acc, "ge": ge}


def run_loo(sets, names, seed, args):
    per = N_TRAIN // (len(names) - 1)  # mesmo total de traços de treino do modo matrix
    for b in names:
        others = [a for a in names if a != b]
        # cada configuração contribui com um bloco diferente de mensagens (todos dentro do
        # bloco de treino), para o treino misturado ter tantas mensagens distintas quanto o normal
        x = np.concatenate([sets[a][0][i * per:(i + 1) * per] for i, a in enumerate(others)])
        y = np.concatenate([sets[a][1][i * per:(i + 1) * per] for i, a in enumerate(others)])
        model, scaler = fit(x, y, seed)
        xb, yb = sets[b]
        acc, ge = scores(model, scaler, xb[N_TRAIN:], yb[N_TRAIN:])
        yield {"train": "outras", "test": b, "acc": acc, "ge": ge}


def run_finetune(sets, names, seed, args):
    pairs = [(a, b) for a in names for b in names if a != b]
    base = {a: fit(sets[a][0][:N_TRAIN], sets[a][1][:N_TRAIN], seed) for a in names}
    for k in args.k:
        for b in names:
            xb, yb = sets[b]
            # os K traços de ajuste saem do bloco de treino de B; o teste continua intocado
            xk, yk = xb[:k], yb[:k]
            m, s = fit(xk, yk, seed)
            acc, ge = scores(m, s, xb[N_TRAIN:], yb[N_TRAIN:])
            yield {"train": "zero", "test": b, "k": k, "acc": acc, "ge": ge}
        for a, b in pairs:
            xb, yb = sets[b]
            model, _ = base[a]
            # normalização reajustada nos K traços de B: a do binário A distorce traços de outro código
            scaler = StandardScaler().fit(xb[:k])
            m, _ = fit(xb[:k], yb[:k], seed, model=copy.deepcopy(model), scaler=scaler)
            acc, ge = scores(m, scaler, xb[N_TRAIN:], yb[N_TRAIN:])
            yield {"train": a, "test": b, "k": k, "acc": acc, "ge": ge}


MODES = {"matrix": run_matrix, "loo": run_loo, "finetune": run_finetune}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["frommsg", "tomsg"], default="frommsg")
    ap.add_argument("--arch", choices=["m4", "x86"], default="m4")
    ap.add_argument("--mode", choices=list(MODES), default="matrix")
    ap.add_argument("--model", choices=["mlp", "cnn"], default="mlp")
    ap.add_argument("--sigma", type=float, default=1.0)
    ap.add_argument("--jitter", type=int, default=0)
    ap.add_argument("--align", action="store_true")
    ap.add_argument("--prep", choices=["none", "dft", "pca", "mvn"], default="none")
    ap.add_argument("--seeds", type=int, default=1, help="repetições (ruído, jitter e init da rede)")
    ap.add_argument("--k", type=lambda s: [int(v) for v in s.split(",")], default=[100, 500, 2000])
    args = ap.parse_args()
    global MODEL, PREP
    MODEL, PREP = args.model, args.prep
    if PREP != "none" and (args.mode != "matrix" or args.model != "mlp"):
        raise SystemExit("--prep só é usado com --mode matrix e o MLP")

    rows = []
    for seed in range(args.seeds):
        rel = Path(args.target) / args.arch
        sets = load(rel, args.sigma, args.jitter, seed)
        names = list(sets)
        sets = prep(sets, names, args)
        for r in MODES[args.mode](sets, names, seed, args):
            r["seed"] = seed
            rows.append(r)
            print(" ".join(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}"
                           for k, v in r.items()), flush=True)

    tag = (f"{args.mode}_s{args.sigma:g}_j{args.jitter}" + ("_align" if args.align else "")
           + (f"_{args.prep}" if args.prep != "none" else "") + ("_cnn" if args.model == "cnn" else ""))
    out = DATA / "results" / rel / f"{tag}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"salvo em {out}")


if __name__ == "__main__":
    main()
