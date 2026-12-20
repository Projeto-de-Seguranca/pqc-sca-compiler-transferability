"""Gera traços de potência simulados para cada binário em build/<alvo>/<arch>/.

Alvos (as duas funções têm a assinatura f(saída, entrada)):
  frommsg  poly_frommsg(poly *r, const uint8_t msg[32])   entrada = msg
  tomsg    poly_tomsg(uint8_t msg[32], const poly *a)     entrada = polinômio cujos
           coeficientes codificam os bits de msg (bit·1665 + ruído uniforme em ±400, mod q),
           como na decodificação do ML-KEM
Em ambos, o rótulo do ataque é msg[0].

Modelo de vazamento, uma amostra por instrução:
  distância de Hamming dos registradores antes/depois da instrução
  + peso de Hamming dos dados que ela lê ou escreve na memória.
Registradores: x86-64 usa 16 GPRs + 16 XMM; Cortex-M4 usa r0-r12, sp, lr.
Os traços saem sem ruído; ruído e jitter entram em attack.py.

Uso: uv run simulate.py [--target frommsg|tomsg] [--arch m4|x86] [--n 20000] [--samples 400] [--seed 0]
Grava data/sim/<alvo>/<arch>/<compilador>-<flag>.npz
"""
import argparse
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from elftools.elf.elffile import ELFFile
from unicorn import (UC_ARCH_ARM, UC_ARCH_X86, UC_HOOK_CODE, UC_HOOK_MEM_READ,
                     UC_HOOK_MEM_WRITE, UC_MEM_WRITE, UC_MODE_64, UC_MODE_MCLASS,
                     UC_MODE_THUMB, Uc)
from unicorn import arm_const as A
from unicorn import x86_const as X

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data" / "sim"
PAGE = 0x1000
STACK_TOP, MSG, POLY, RET = 0x7F0000, 0x800000, 0x801000, 0x900000

X86_REGS = ([getattr(X, f"UC_X86_REG_{r}") for r in
             "RAX RBX RCX RDX RSI RDI RBP RSP R8 R9 R10 R11 R12 R13 R14 R15".split()]
            + [getattr(X, f"UC_X86_REG_XMM{i}") for i in range(16)])
ARM_REGS = [getattr(A, f"UC_ARM_REG_R{i}") for i in range(13)] + [A.UC_ARM_REG_SP, A.UC_ARM_REG_LR]
Q = 3329


def frommsg_inputs(msgs, rng):
    return msgs


def tomsg_inputs(msgs, rng):
    bits = np.unpackbits(msgs, axis=1, bitorder="little").astype(np.int32)
    coeffs = (bits * 1665 + rng.integers(-400, 401, bits.shape)) % Q
    return coeffs.astype("<i2").view(np.uint8)


def frommsg_expected(msg):
    return (np.unpackbits(msg, bitorder="little").astype("<i2") * 1665).tobytes()


# alvo: (endereço da entrada, endereço da saída, tamanho da saída, gera entradas, saída esperada)
TARGETS = {
    "frommsg": (MSG, POLY, 512, frommsg_inputs, frommsg_expected),
    "tomsg": (POLY, MSG, 32, tomsg_inputs, lambda msg: msg.tobytes()),
}


def make_emulator(elf_path):
    """Devolve (uc, regs, prepare, start); prepare(saída, entrada) põe os argumentos e a pilha."""
    with open(elf_path, "rb") as f:
        elf = ELFFile(f)
        machine = elf.header.e_machine
        entry = elf.header.e_entry
        segs = [(s["p_vaddr"], s["p_memsz"], s.data()) for s in elf.iter_segments("PT_LOAD")]

    if machine == "EM_X86_64":
        uc, regs = Uc(UC_ARCH_X86, UC_MODE_64), X86_REGS

        def prepare(out, inp):
            rsp = STACK_TOP - 0x108  # SysV: na entrada, rsp + 8 é múltiplo de 16
            uc.mem_write(rsp, RET.to_bytes(8, "little"))  # endereço de retorno
            uc.reg_write(X.UC_X86_REG_RSP, rsp)
            uc.reg_write(X.UC_X86_REG_RDI, out)
            uc.reg_write(X.UC_X86_REG_RSI, inp)
        start = entry
    elif machine == "EM_ARM":
        uc, regs = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS), ARM_REGS

        def prepare(out, inp):
            uc.reg_write(A.UC_ARM_REG_SP, STACK_TOP - 0x100)
            uc.reg_write(A.UC_ARM_REG_LR, RET | 1)  # bit 0 = Thumb
            uc.reg_write(A.UC_ARM_REG_R0, out)
            uc.reg_write(A.UC_ARM_REG_R1, inp)
        start = entry | 1
    else:
        raise ValueError(f"{elf_path}: arquitetura não suportada ({machine})")

    mapped = set()

    def map_range(lo, hi):
        for page in range(lo & ~(PAGE - 1), hi, PAGE):
            if page not in mapped:
                uc.mem_map(page, PAGE)
                mapped.add(page)

    for vaddr, memsz, data in segs:
        map_range(vaddr, vaddr + memsz)
        uc.mem_write(vaddr, data)
    map_range(STACK_TOP - 0x10000, STACK_TOP)
    map_range(MSG, POLY + 512)
    map_range(RET, RET + PAGE)
    return uc, regs, prepare, start


def simulate(job):
    elf_path, target, msgs, inputs, n_samples = job
    in_addr, out_addr, out_size, _, expected = TARGETS[target]
    uc, regs, prepare, start = make_emulator(elf_path)
    traces = np.zeros((len(msgs), n_samples), dtype=np.float32)
    st = {}

    def on_insn(uc, _addr, _size, _):
        # roda antes da instrução t; o efeito nos registradores é o da instrução t-1
        t = st["t"]
        cur = uc.reg_read_batch(regs)
        if 0 < t <= n_samples:
            st["row"][t - 1] += sum((a ^ b).bit_count() for a, b in zip(cur, st["prev"]))
        st["prev"] = cur
        if t == st["stop"]:
            uc.emu_stop()  # mais rápido que emu_start(count=...), que limpa o cache de tradução
            return
        st["t"] = t + 1

    def on_mem(uc, access, address, size, value, _):
        i = st["t"] - 1  # instrução em execução
        if 0 <= i < n_samples:
            if access != UC_MEM_WRITE:  # em leituras o Unicorn não passa o valor
                value = int.from_bytes(uc.mem_read(address, size), "little")
            st["row"][i] += (value & ((1 << (8 * size)) - 1)).bit_count()

    uc.hook_add(UC_HOOK_CODE, on_insn)
    uc.hook_add(UC_HOOK_MEM_READ | UC_HOOK_MEM_WRITE, on_mem)

    def run(inp, row, stop):
        uc.mem_write(POLY, b"\0" * 512)
        uc.mem_write(MSG, b"\0" * 32)
        uc.mem_write(in_addr, inp.tobytes())
        for r in regs:
            uc.reg_write(r, 0)
        prepare(out_addr, in_addr)
        st.update(row=row, t=0, stop=stop, prev=uc.reg_read_batch(regs))
        uc.emu_start(start, RET)

    # uma execução completa para conferir que o binário emulado está correto
    run(inputs[0], np.zeros(n_samples, dtype=np.float32), -1)
    assert bytes(uc.mem_read(out_addr, out_size)) == expected(msgs[0]), elf_path

    for k, inp in enumerate(inputs):
        run(inp, traces[k], n_samples)
    return traces


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=list(TARGETS), default="frommsg")
    ap.add_argument("--arch", choices=["m4", "x86"], default="m4")
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--samples", type=int, default=400)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    rel = Path(args.target) / args.arch
    out_dir = DATA / rel
    out_dir.mkdir(parents=True, exist_ok=True)
    elfs = sorted((ROOT / "build" / rel).glob("*.elf"))
    if not elfs:
        raise SystemExit(f"build/{rel} está vazio: rode make antes")
    rng = np.random.default_rng(args.seed)
    msgs = rng.integers(0, 256, size=(args.n, 32), dtype=np.uint8)
    inputs = TARGETS[args.target][3](msgs, rng)
    idx = np.array_split(np.arange(args.n), min(32, args.n))
    with Pool() as pool:
        for elf in elfs:
            jobs = [(elf, args.target, msgs[i], inputs[i], args.samples) for i in idx]
            traces = np.concatenate(pool.map(simulate, jobs))
            np.savez_compressed(out_dir / f"{elf.stem}.npz", traces=traces, msgs=msgs)
            print(f"{rel}/{elf.stem}: {traces.shape}", flush=True)


if __name__ == "__main__":
    main()
