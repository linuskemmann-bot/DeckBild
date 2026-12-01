"""Inspect the published current release, never modify it."""
import sys,zipfile,ast
with zipfile.ZipFile(sys.argv[1]) as z:
    for name in ("main.py","py_modules/deckyscaler/domain/library.py","py_modules/deckyscaler/application/patcher.py"):
        text=z.read("DeckBild/"+name).decode("utf-8-sig");ast.parse(text)
        print("\n--- "+name+" ---")
        lines=text.splitlines()
        keys=("def _apply(","def apply(","def telemetry_apply(","def _reset(","def parse_entry(","def latest(","def patch_directory(","launch_options","telemetry_version","entry.channel","library.newest_first")
        marked=set()
        for i,line in enumerate(lines):
            if any(k in line for k in keys):marked.update(range(max(0,i-2),min(len(lines),i+5)))
        for i in sorted(marked):print(f"{i+1}: {lines[i]}")
