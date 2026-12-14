"""Reproduce the metadata-only DEX audit from private REA inputs using Android SDK dexdump."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "REFERENCE_ENTRY_POINTS.json"


def methods(raw, dump, dex):
    # Relative filenames allow dexdump builds without Unicode path support.
    proc = subprocess.Popen([dump, "-d", dex.name], cwd=raw, stdout=subprocess.PIPE)
    name, body = None, []
    for line in proc.stdout:
        if b"|[" in line and b"] " in line:
            if name:
                yield name, body
            name = line.split(b"] ", 1)[1].strip().decode("utf8", "replace")
            body = []
        elif name and b"|" in line:
            body.append(line.split(b"|", 1)[1].decode("utf8", "replace").strip())
    if name:
        yield name, body
    if proc.wait():
        raise RuntimeError(dex.name)


def inspect_one(method, lines, rows, factories, checks):
    owner, member = method.split(":")[0].rsplit(".", 1)
    text = "\n".join(lines)
    if "Lm6/H2;.X:(" in text:
        pairs = [l for l in lines if "Ld7/j;.<init>" in l or "Map;.put:(" in l]
        assert pairs and text.count("Lm6/H2;.X:(") == 1
        factories[owner] = [int(l.split(":")[0], 16) for l in pairs]
    if method.startswith("T5.D3.<clinit>:"):
        sizes = [len(l.split("{")[1].split("}")[0].split(",")) for l in lines
                 if "filled-new-array" in l and "[LT5/C3;" in l]
        assert sizes == [5, 4]
        checks["combine_inputs"] = sizes
    if method.startswith("m6.L2.o:"):
        assert "Lm6/L2;.n:I" in text and "#int 3" in text and "#int 2" in text
        checks["selector_thresholds_without_with_preview"] = [2, 3]
    if method.startswith("m6.L2.n:"):
        assert re.findall(r"iget-boolean .*?Lm6/Ra;\.(.):", text) == list("cfgh")
        checks["random_excludes"] = ["zero", "preview", "vetoRandomMode", "hidden"]
    if owner in ("C6.b0", "C6.g") and "Lm6/p0;.o:(" in text and "Lm6/p0;.m:(" in text:
        assert "LC6/a1;.<init>" in text
        checks.setdefault("list_consumers", []).append(owner + "." + member)
    if "Lm6/Ra;.<init>" not in text:
        return
    if owner == "m6.Ra":
        assert "const/4 v10, #int 0" in text
        checks["default_hidden"] = False
        return
    if owner.endswith(".PokerCard") and member == "r":
        assert "ZZZZZZ)V" in text and "Lm6/Ra;.h:Z" in text
        calls = [int(l.split(":")[0], 16) for l in lines if "PokerCard;.c:(" in l]
        assert len(calls) == 12
        checks["poker_copy_and_calls"] = calls
        return
    regs = {}
    for line in lines:
        match = re.match(r"\w+: (\S+) (v\d+), (.*)", line)
        if match:
            op, reg, val = match.groups()
            if op.startswith("const-string"):
                regs[reg] = val[1:val.rfind('"')]
            elif op.startswith("const") and "#int " in val:
                regs[reg] = int(val.split("#int ")[1].split()[0])
            elif op.startswith("move"):
                regs[reg] = regs.get(val)
            elif not op.startswith(("iput", "aput", "sput", "if-")):
                regs[reg] = None
        if "move-result" in line and re.match(r"\w+: move-result", line):
            regs[line.split()[2]] = None
        if "Lm6/Ra;.<init>" not in line:
            continue
        assert "ZZZI)V" in line
        pc = int(line.split(":")[0], 16)
        args = line.split("{")[1].split("}")[0].split(", ")
        label, _, _, _, _, mask = [regs.get(r) for r in args[1:]]
        assert isinstance(mask, int)
        mode = "named"
        if owner == "m6.H2":
            mode = "map"
        elif owner.endswith(".PokerCard"):
            mode = "poker"
        elif owner.endswith((".NoiseCombine", ".SweepCombine")):
            mode = "combine-" + re.search(r"sget-object .*?LT5/D3;\.(.):", text)[1]
        if mode != "named":
            label = None
        else:
            assert isinstance(label, str) and len(label) <= 120 and not label.startswith("("), (owner, pc)
        rows.append([owner, member, pc, label, mask, mode])


def scan(source, dump):
    raw = source / "raw"
    catalog = json.loads((HERE / "FEATURE_COVERAGE.json").read_text(encoding="utf8"))
    candidates = {(c["app"], c["class"]): c["id"] for c in catalog["class_candidates"] if c["task"]}
    hits = collections.defaultdict(set)
    group_calls = collections.defaultdict(set)
    roots = collections.defaultdict(set)
    rows, factories, checks, hashes = [], {}, {}, {}
    for dex in sorted(raw.glob("*-classes*.dex"), reverse=True):
        app = dex.name.split("-")[0]
        if app not in ("glitch", "onelab"):
            continue
        hashes[dex.name] = hashlib.sha256(dex.read_bytes()).hexdigest()
        for method, lines in methods(raw, dump, dex):
            owner = method.split(":")[0].rsplit(".", 1)[0]
            for line in lines:
                if app == "glitch" and "Lcom/ilixa/paplib/effect/groups/" in line and ";.<init>:" in line:
                    group = line.split("}, L")[-1].split(";")[0].replace("/", ".")
                    group_calls[group].add(method.split(":")[0])
                if app == "onelab" and re.search(r"Lm6/H2;\.[DEF]:\(", line):
                    if owner != "m6.H2":
                        assert '"Sparkle"' in "\n".join(lines)
                        before = lines[:lines.index(line)]
                        assert sum("aput-object" in l for l in before) == 13
                        sparkle = [m[1].replace("/", ".") for l in before
                                   if (m := re.search(r"sget-object .*?, L(com/ilixa/pap2/effects/[^;]+);", l))]
                        assert len(sparkle) == 13
                    roots[method.split(":")[0]].add(int(line.split(":")[0], 16))
                if "sget-object" not in line and "new-instance" not in line:
                    continue
                ref = re.match(r"\w+: (?:sget-object|new-instance) v\d+, L([^;]+);", line)
                if ref:
                    target = ref[1].replace("/", ".")
                    ident = candidates.get((app, target))
                    if ident and target != owner:
                        hits[ident].add(method.split(":")[0])
            if app == "onelab":
                inspect_one(method, lines, rows, factories, checks)
    assert len(hashes) == 5 and len(rows) == 1795 and len(factories) == 15
    assert len(checks) == 6
    return dict(dex_sha256=hashes, checks=checks, map_inputs=factories, sparkle=sparkle,
                one_root_calls={k: sorted(v) for k, v in sorted(roots.items())},
                glitch_group_calls={k: sorted(v) for k, v in sorted(group_calls.items())},
                external_class_refs={k: sorted(v) for k, v in sorted(hits.items())},
                columns=["owner", "method", "pc", "label", "mask", "source"], sites=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--dexdump", default="dexdump")
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    result = scan(args.archive.resolve(), args.dexdump)
    if args.write:
        sites = result.pop("sites")
        string = json.dumps(result, ensure_ascii=False, indent=2)[:-2] + ',\n  "sites": [\n'
        string += ",\n".join("    " + json.dumps(r, ensure_ascii=False) for r in sites)
        OUTPUT.write_text(string + "\n  ]\n}\n", encoding="utf8", newline="\n")
    elif result != json.loads(OUTPUT.read_text(encoding="utf8")):
        raise SystemExit("DEX metadata mismatch")
    print("Verified five DEX inputs.")
