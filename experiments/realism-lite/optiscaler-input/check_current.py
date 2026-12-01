"""Verify exact v0.3.62 source overlay without changing the source archive."""
import ast,sys,zipfile,hashlib
from instrument_current import instrument
p=sys.argv[1]
with open(p,"rb") as f:
    assert hashlib.file_digest(f,"sha256").hexdigest()=="9bbc39113f45d908ba4c407d2493bf289603050c1f295db4ff8ddbb34cb0fe1f"
with zipfile.ZipFile(p) as z:
    s=z.read("DeckBild/main.py").decode("utf-8-sig")
    result=instrument(s)
    tree=ast.parse(result)
    assert any(isinstance(n,ast.AsyncFunctionDef) and n.name=="realism_apply" for n in ast.walk(tree))
    assert "async def telemetry_apply" in result
    assert "async def apply(self, appid, scale, fg, options):" in result
    print("current_backend_overlay_validated=1")
    lines=s.splitlines()
    for i in range(602,min(811,len(lines))):print(f"{i+1}: {lines[i]}")
    js=z.read("DeckBild/dist/index.js").decode("utf-8-sig")
    lines=js.splitlines()
    for i,line in enumerate(lines):
        if "changeProfile(" in line or "feedback(statusHint" in line or '"telemetry_apply"' in line:
            for j in range(max(0,i-3),min(len(lines),i+5)):print(f"UI {j+1}: {lines[j]}")
