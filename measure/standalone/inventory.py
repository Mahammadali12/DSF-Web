"""Static upstream binary survey only. No generator invocation or PE execution."""
import hashlib
import re
import subprocess
import sys
import textwrap
from collections import Counter
from pathlib import Path

import pefile

PIN = "24f3eda454a45b0df7ff3a2badd0077efe6cea28"
TREE = "2d73a551c4110b1b9ea9a313059fd5d59277cec6"
LIFT = "9dd75a004caf01ce49ef1abc856b31cbb62893a07895254c12015acb47b5dd78"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_pin():
    tree = subprocess.check_output(["git", "rev-parse", PIN + ":measure/full"], text=True).strip()
    if tree != TREE or sha(Path(".bench/mit/tools/lift.py")) != LIFT:
        raise SystemExit("generator or external lift.py pin mismatch")
    subprocess.run(["git", "diff", "--exit-code", PIN, "--", "measure/full"], check=True)
    print("commit", PIN, "measure/full", tree, "external lift.py sha256", LIFT)


def inspect(path):
    pe = pefile.PE(str(path), fast_load=True)
    h = pe.OPTIONAL_HEADER
    if pe.FILE_HEADER.Machine != 0x14c or h.Magic != 0x10b:
        raise ValueError(f"{path}: expected i386 PE32")
    pe.parse_data_directories(directories=[1, 13])
    print("\n", path.name, "i386 PE32 sha256", sha(path))
    print("directories excluded by blindpe:",
          [pefile.DIRECTORY_ENTRY[i] for i in (0, 5, 6, 9, 13) if h.DATA_DIRECTORY[i].Size])
    for kind in ("IMPORT", "DELAY_IMPORT"):
        groups = getattr(pe, "DIRECTORY_ENTRY_" + kind, [])
        count = sum(len(lib.imports) for lib in groups)
        print(kind, len(groups), "DLLs", count, "slots")
        for lib in groups:
            names = [sym.name.decode() if sym.name else f"#{sym.ordinal}" for sym in lib.imports]
            print(lib.dll.decode(), len(names))
            print(textwrap.fill(" ".join(names), width=100, initial_indent="  ",
                                subsequent_indent="  ", break_long_words=False))

    # Linear sweep only. Data, runtime and linked library code can all contribute.
    ops = Counter()
    with subprocess.Popen(["llvm-objdump", "-d", "--no-show-raw-insn", str(path)],
                          stdout=subprocess.PIPE, text=True, errors="replace") as proc:
        for line in proc.stdout:
            fields = line.split()
            if len(fields) >= 2 and fields[0].endswith(":"):
                ops[fields[1]] += 1
        if proc.wait():
            raise RuntimeError("disassembler failed")
    for name, pattern in [("x87", r"f(?:(?:add|subr?|mul|divr?)[slp]?|sqrt)"),
                          ("SSE", r"(?:add|sub|mul|div|sqrt)[ps][sd]")]:
        counts = {k: ops[k] for k in sorted(ops) if re.fullmatch(pattern, k)}
        print(name, sum(counts.values()), counts)


if __name__ == "__main__":
    verify_pin()
    if len(sys.argv) > 1:
        print(subprocess.check_output(["llvm-objdump", "--version"], text=True).splitlines()[1].strip())
        print("pefile", pefile.__version__)
        for arg in sys.argv[1:]:
            inspect(Path(arg))
