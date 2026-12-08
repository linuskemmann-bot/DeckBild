"""Isolated replay of the bounded padded allocation adapter."""
import json
from pathlib import Path
import prepare_warm_fixture as warm
from padded_adapter import apply_padded
ROOT=Path(__file__).resolve().parent
def main():
    warm.PLAN=ROOT/"padded-build-plan.json";warm.main()
    e=apply_padded(Path("warm-build/candidate"))
    (Path("warm-build")/"padded-input.json").write_text(json.dumps(e,sort_keys=True,indent=2)+"\n")
    print("V2_PADDED_FIXTURE_PREPARED",flush=True)
if __name__=="__main__":main()
