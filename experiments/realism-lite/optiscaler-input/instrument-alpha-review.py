"""Add an intentionally non-shippable active test export to the review DLL."""
from pathlib import Path
import shutil,sys
root=Path(sys.argv[1])/"OptiScaler"
here=Path(__file__).resolve().parent
for n in ("alpha-native-review-abi.h","alpha-native-review-implementation.inc"):
    shutil.copyfile(here/n,root/"inputs"/n)
p=root/"inputs/FfxApi_Dx12.cpp"
s=p.read_text(encoding="utf-8-sig")
assert '#include "proxies/FfxApi_Proxy.h"' in s
assert 'alpha-native-review-implementation.inc' not in s
p.write_text(s+'\n// REVIEW ONLY; must never ship in a game package.\n#include "alpha-native-review-implementation.inc"\n',encoding="utf-8")
print("REVIEW ONLY: active owned fixture export compiled, not production activation")
