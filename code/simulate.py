"""Gera traços de potência simulados de poly_frommsg para cada binário em build/.

Modelo de vazamento: em cada instrução, a amostra é a distância de Hamming
entre o estado dos registradores (GPRs + XMM) antes e depois dela.
Os traços saem sem ruído; o ruído gaussiano entra em attack.py.

Uso: uv run simulate.py [--n 20000] [--samples 400] [--seed 0]
"""
import argparse
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from elftools.elf.elffile import ELFFile
from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_64, Uc
from unicorn import x86_const as X

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT.parent / "data" / "sim"
PAGE = 0x1000
STACK_TOP, MSG, POLY, RET = 0x7F0000, 0x800000, 0x801000, 0x900000

GPRS = [getattr(X, f"UC_X86_REG_{r}") for r in
        "RAX RBX RCX RDX RSI RDI RBP RSP R8 R9 R10 R11 R12 R13 R14 R15".split()]
XMMS = [getattr(X, f"UC_X86_REG_XMM{i}") for i in range(16)]
REGS = GPRS + XMMS


def make_emulator(elf_path):
    uc = Uc(UC_ARCH_X86, UC_MODE_64)
    mapped = set()

    def map_range(lo, hi):
        for page in range(lo & ~(PAGE - 1), hi, PAGE):
            if page not in mapped:
                uc.mem_map(page, PAGE)
                mapped.add(page)

    with open(elf_path, "rb") as f:
        elf = ELFFile(f)
        entry = elf.header.e_entry
        for seg in elf.iter_segments("PT_LOAD"):
            map_range(seg["p_vaddr"], seg["p_vaddr"] + seg["p_memsz"])
            uc.mem_write(seg["p_vaddr"], seg.data())
    map_range(STACK_TOP - 0x10000, STACK_TOP)
    map_range(MSG, POLY + 512)
    map_range(RET, RET + PAGE)
    return uc, entry


def simulate(job):
    elf_path, msgs, n_samples = job
    uc, entry = make_emulator(elf_path)
    traces = np.zeros((len(msgs), n_samples), dtype=np.float32)
    state = {}

    def on_insn(uc, _addr, _size, _):
        cur = uc.reg_read_batch(REGS)
        row = state["row"]
        if state["t"] < n_samples:
            row[state["t"]] = sum((a ^ b).bit_count() for a, b in zip(cur, state["prev"]))
        state["prev"] = cur
        state["t"] += 1
        if state["t"] == state["stop"]:
            uc.emu_stop()  # mais rápido que emu_start(count=...), que limpa o cache de tradução

    uc.hook_add(UC_HOOK_CODE, on_insn)
    def run(msg, row, stop):
        uc.mem_write(POLY, b"\0" * 512)
        uc.mem_write(MSG, bytes(msg))
        for r in REGS:
            uc.reg_write(r, 0)
        rsp = STACK_TOP - 0x100
        uc.mem_write(rsp, RET.to_bytes(8, "little"))  # endereço de retorno
        uc.reg_write(X.UC_X86_REG_RSP, rsp)
        uc.reg_write(X.UC_X86_REG_RDI, POLY)
        uc.reg_write(X.UC_X86_REG_RSI, MSG)
        state.update(row=row, t=0, stop=stop, prev=uc.reg_read_batch(REGS))
        uc.emu_start(entry, RET)

    # uma execução completa para conferir que o binário emulado está correto
    run(msgs[0], np.zeros(n_samples, dtype=np.float32), -1)
    out = np.frombuffer(bytes(uc.mem_read(POLY, 512)), dtype=np.int16)
    bits = np.unpackbits(msgs[0], bitorder="little").astype(np.int16)
    assert np.array_equal(out, bits * 1665), elf_path

    for k, msg in enumerate(msgs):
        run(msg, traces[k], n_samples)
    return traces


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--samples", type=int, default=400)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(args.seed)
    msgs = rng.integers(0, 256, size=(args.n, 32), dtype=np.uint8)
    chunks = np.array_split(msgs, 32)
    with Pool() as pool:
        for elf in sorted((ROOT / "build").glob("*.elf")):
            traces = np.concatenate(pool.map(simulate, [(elf, c, args.samples) for c in chunks]))
            np.savez_compressed(OUT_DIR / f"{elf.stem}.npz", traces=traces, msgs=msgs)
            print(f"{elf.stem}: {traces.shape}")


if __name__ == "__main__":
    main()
