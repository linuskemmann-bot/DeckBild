"""Run exact existing D3D12 detour fixture with the emitted host environment.
Refresh only the ephemeral lease expiry after transferring CI runners.
No synthetic env assignments inside the C++ fixture.
"""
import json,os,sys,time,subprocess,re
from pathlib import Path
def main():
    c=json.loads(Path("host-contract/contract.json").read_text())
    e=c["environment"];assert set(e)=={"SteamAppId","DECKBILD_REALISM_INSPECT","DECKBILD_REALISM_SUBMIT_OBSERVE"}
    assert e["SteamAppId"]=="292030" and e["DECKBILD_REALISM_INSPECT"]==e["DECKBILD_REALISM_SUBMIT_OBSERVE"]=="1"
    m=re.fullmatch(r"DBLIVE1 ([a-f0-9]{32}) ([0-9]{11})\n",c["lease"])
    assert m and m[1]==c["run"]=="a"*32
    marker=Path("DeckBildLiveMeasurement.lease");assert not marker.exists()
    env={**os.environ,**e,"DECKBILD_PROVIDER_VERSION":"3.1.6"}
    marker.write_bytes((c["lease"][:41]+f"{int(time.time())+12:011d}\n").encode())
    try:
        p=subprocess.run(["live-readback-fixture.exe",r"lab\experiments\native-render-probe\PairedDepthMotion.hlsl",r"ffx-sdk\Kits\FidelityFX\signedbin\amd_fidelityfx_loader_dx12.dll"],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=180)
        Path("fixture.log").write_bytes(p.stdout);print(p.stdout.decode(errors="replace"))
        assert p.returncode==0
        assert b"PASS actual host-emitted lease and environment" in p.stdout
        assert b"PASS actual Detours Reset/Barrier/Close/Execute" in p.stdout
    finally:marker.unlink(missing_ok=True)
if __name__=="__main__":main()
