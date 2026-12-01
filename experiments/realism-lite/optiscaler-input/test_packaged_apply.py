"""Exercise the actual packaged _apply and realism_apply methods on a disposable game.
Only Decky/Steam discovery, UI completion and user-switch subprocess are fixtures.
No launch, no real Steam configuration, no actual user's home is accessed.
"""
import asyncio,hashlib,importlib.util,json,logging,os,sys,tempfile,types
from pathlib import Path
from unittest.mock import patch
ROOT=Path(sys.argv[1]).resolve()
STABLE=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(ROOT/"py_modules"))
from realism_pin import ID,DLL_SHA,SUPPORT_SHA
from realism_install_component import install,manifest,installed_entry,STABLE_SHA
from deckyscaler.infrastructure.library_store import LibraryStore
from deckyscaler.domain import library
from deckyscaler.application.patcher import Patcher
from realism_profile_policy import FLAGS
NATIVE_TEST="--native" in sys.argv[3:]
AUTO_TEST="--auto-color" in sys.argv[3:]
AXIAL_TEST="--axial" in sys.argv[3:]
AXIAL_FLAG="DECKBILD_REALISM_AXIAL_SDR="
DUAL_TEST="--dual-model" in sys.argv[3:]
DUAL_FLAG="DECKBILD_REALISM_AUTO_MODEL="
assert sum((AXIAL_TEST,AUTO_TEST,DUAL_TEST))<=1
import shutil
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def check(condition,msg):
    if not condition:raise AssertionError(msg)
def fixture(tmp):
    tmp=Path(tmp);home=tmp/"home";home.mkdir()
    os.environ["HOME"]=str(home)
    decky=types.ModuleType("decky")
    decky.logger=logging.getLogger("fixture")
    decky.DECKY_USER=os.environ.get("USER","runner")
    decky.DECKY_USER_HOME=str(home)
    for k in ("PLUGIN_DIR","PLUGIN_SETTINGS_DIR","PLUGIN_RUNTIME_DIR","PLUGIN_LOG_DIR","HOME"):
        setattr(decky,"DECKY_"+k,str(tmp/("decky-"+k.lower())))
        Path(getattr(decky,"DECKY_"+k)).mkdir(exist_ok=True)
    decky.DECKY_PLUGIN_DIR=str(ROOT)
    sys.modules["decky"]=decky
    spec=importlib.util.spec_from_file_location("deckbild_preview_fixture",ROOT/"main.py")
    main=importlib.util.module_from_spec(spec);sys.modules[spec.name]=main;spec.loader.exec_module(main)
    store=LibraryStore(tmp/"library")
    stable=library.Installed("stable-0.9.5","stable","0.9.5","20261116","0.9",
        "https://github.com/optiscaler/OptiScaler/releases/download/v0.9.5/Optiscaler_0.9.5-final.20261116.7z",STABLE_SHA,"fixture")
    stage=store.staging(stable.id);shutil.copytree(STABLE,stage/"files");store.commit(stage,stable)
    expected_raw=(ROOT/"realism/support-manifest.json").read_bytes()
    check(hashlib.sha256(expected_raw).hexdigest()==SUPPORT_SHA,"support pin")
    expected=json.loads(expected_raw)
    check(manifest(STABLE)==expected,"stable fixture differs")
    patcher=Patcher(home);patcher.library=store
    target=tmp/"game";target.mkdir();(target/"witcher3.exe").write_bytes(b"fixture executable")
    (target/"libxess.dll").write_bytes(b"fixture original runtime")
    original_files={p.name:p.read_bytes() for p in target.iterdir()}
    state_file=tmp/"state.json";addons=tmp/"addons";addons.mkdir()
    class Harness:
        _apply=main.Plugin._apply
        realism_apply=main.Plugin.realism_apply
        if AUTO_TEST:realism_auto_apply=main.Plugin.realism_auto_apply
        apply=main.Plugin.apply
        _reset=main.Plugin._reset
        reset=main.Plugin.reset
        def _file(self,appid):return state_file
        def _read(self,appid):return json.loads(state_file.read_text()) if state_file.exists() else {}
        def _game(self,appid,allow_native=False):
            check(appid=="292030","wrong app");return patcher,types.SimpleNamespace(name="The Witcher 3",install_path=target),target
        def _transition_preflight(self,*args):return []
        def _menu_preferences(self,*args):return {}
        def _addons_root(self):return addons
        def _mako_root(self):return addons
        async def _run(self,fn,*args):return fn(*args)
    h=Harness()
    def ensure(user_home,user):
        check(Path(user_home)==home,"incorrect fixture home")
        return install(store,ROOT/"realism/OptiScaler.dll",expected,confirmed=True)
    original="PROTON_LOG=1 %command% -fixture"
    stable_sha=sha(store.version_dir(stable.id)/"files/OptiScaler.dll")
    async def run():
        consent="auto_color" if DUAL_TEST else "sdr"
        for kwargs in ({},{"confirmed":True,consent:True,"external_fg_off":False,"hud_accepted":True}):
            denied=await h.realism_apply("292030","auto","off",original,**kwargs)
            check("error" in denied and not state_file.exists(),"unconfirmed apply allowed")
        if AXIAL_TEST:
            check(not hasattr(main.Plugin,"realism_auto_apply"),"unexpected HDR RPC")
            denied=await h.realism_apply("292030","auto","off",AXIAL_FLAG+"1 "+original,True,True,True,True)
            check("error" in denied and not state_file.exists(),"conflicting axial launch accepted")
            denied=await h.realism_apply("292030","auto","off",original,True,False,True,True)
            check("error" in denied and not state_file.exists(),"unconfirmed SDR accepted")
        if DUAL_TEST:
            check(not hasattr(main.Plugin,"realism_auto_apply"),"additional RPC not needed")
            denied=await h.realism_apply("292030","auto","off",DUAL_FLAG+"1 "+original,True,True,True,True)
            check("error" in denied and not state_file.exists(),"conflicting dual launch accepted")
            denied=await h.realism_apply("292030","auto","off",original,True,False,True,True)
            check("error" in denied and not state_file.exists(),"unconfirmed automatic color accepted")
        normal=await h.apply("292030","auto","off",original)
        check(normal.get("files_ready") is True and normal["opti_version"]==stable.id,repr(normal))
        check(not any(k+"=" in normal["launch"] for k in FLAGS) and AXIAL_FLAG not in normal["launch"] and DUAL_FLAG not in normal["launch"],"normal leaked flags")
        normal["phase"]="done";state_file.write_text(json.dumps(normal))
        on=await h.realism_apply("292030","auto","off",normal["launch"],True,True,True,True)
        check(on.get("files_ready") is True and on["opti_version"]==ID,repr(on))
        check(on["original"]==original,"launch original")
        if DUAL_TEST:
            check(on["launch"].count(DUAL_FLAG+"1")==1 and on["launch"].count("DECKBILD_REALISM_INSPECT=1")==1,"managed dual flags")
            check("DECKBILD_REALISM_PREVIEW_SDR=" not in on["launch"] and "DECKBILD_REALISM_NATIVE_PROBE=" not in on["launch"],"managed mixed route")
        else:check(on["launch"].count("DECKBILD_REALISM_PREVIEW_SDR=1")==1,"launch contract")
        check(sha((target/"dxgi.dll").resolve())==DLL_SHA,"wrong test proxy")
        if AXIAL_TEST:check(on["launch"].count(AXIAL_FLAG+"1")==1,"managed axial flag")
        on["phase"]="done";state_file.write_text(json.dumps(on))
        off=await h.apply("292030","auto","off",on["launch"])
        check(off.get("files_ready") is True and off["opti_version"]==stable.id,repr(off))
        check(off["original"]==original and off["launch"]==normal["launch"],"original launch options not restored")
        check(sha((target/"dxgi.dll").resolve())==stable_sha,"wrong restored proxy")
        check(sha(store.version_dir(stable.id)/"files/OptiScaler.dll")==stable_sha,"stable library modified")
        if NATIVE_TEST:
            from realism_profile_policy import NATIVE_FLAGS
            off["phase"]="done";state_file.write_text(json.dumps(off))
            native=await h.realism_apply("292030","stock","off",off["launch"],True,True,True,True)
            check(native.get("files_ready") is True and native.get("native_realism") is True,repr(native))
            check(native["scale"]=="stock" and native["fg"]=="off" and native["original"]==original,"native state")
            check(native["opti_version"]==ID and sha((target/"dxgi.dll").resolve())==DLL_SHA,"native proxy pin")
            if DUAL_TEST:
                from realism_profile_policy import NATIVE_AUTO_FLAGS
                check(native["launch"].count(NATIVE_FLAGS[0]+"=1")==1 and native["launch"].count(NATIVE_AUTO_FLAGS[0]+"=1")==1 and native["launch"].count(DUAL_FLAG+"1")==1,"native dual flags")
                check(NATIVE_FLAGS[1]+"=" not in native["launch"] and AXIAL_FLAG not in native["launch"],"native mixed dual flags")
            else:check(all(native["launch"].count(k+"=1")==1 for k in NATIVE_FLAGS),"native flags")
            check(not any(k+"=" in native["launch"] for k in FLAGS),"mixed route")
            if AXIAL_TEST:check(native["launch"].count(AXIAL_FLAG+"1")==1,"native axial flag")
            check("SteamDeck=" not in native["launch"] and "PROTON_FSR4_UPGRADE" not in native["launch"],"stock spoof")
            native["phase"]="done";state_file.write_text(json.dumps(native))
            off=await h.apply("292030","auto","off",native["launch"])
            check(off.get("files_ready") is True and off["opti_version"]==stable.id,repr(off))
            check(off["original"]==original and off["launch"]==normal["launch"],"native rollback launch")
            check(not any(k+"=" in off["launch"] for k in NATIVE_FLAGS),"native flags leaked")
            check(sha((target/"dxgi.dll").resolve())==stable_sha,"native rollback DLL")
            off["phase"]="done";state_file.write_text(json.dumps(off))
            native=await h.realism_apply("292030","stock","off",off["launch"],True,True,True,True)
            check(native.get("files_ready") is True and native.get("native_realism") is True,repr(native))
            native["phase"]="done";state_file.write_text(json.dumps(native))
            if AUTO_TEST:
                from realism_profile_policy import NATIVE_AUTO_FLAGS
                for kwargs in ({},{"confirmed":True,"auto_color":True,"external_fg_off":False,"hud_accepted":True}):
                    denied=await h.realism_auto_apply("292030","stock","off",native["launch"],**kwargs)
                    check("error" in denied,"unconfirmed auto color accepted")
                auto=await h.realism_auto_apply("292030","stock","off",native["launch"],True,True,True,True)
                check(auto.get("files_ready") is True and auto.get("realism_auto_color") is True,repr(auto))
                check(auto["original"]==original and auto["opti_version"]==ID,"auto profile state")
                check(NATIVE_AUTO_FLAGS[0]+"=1" in auto["launch"] and NATIVE_FLAGS[1]+"=" not in auto["launch"],"auto launch exclusivity")
                check(sha((target/"dxgi.dll").resolve())==DLL_SHA,"auto proxy hash")
                auto["phase"]="done";state_file.write_text(json.dumps(auto))
                native=auto
                print("actual_native_auto_color_apply=passed")
            restored=await h.reset("292030",native["launch"])
            check("error" not in restored and restored.get("files_ready") is True,repr(restored))
            check(restored.get("restore_to",restored.get("launch"))==original,"native reset lost original options: "+repr(restored))
            check({p.name:p.read_bytes() for p in target.iterdir() if p.is_file()}==original_files,"native reset left game files")
            check(set(p.name for p in target.iterdir())==set(original_files),"native reset left paths")
            print("actual_native_stock_reset=passed")
            if AXIAL_TEST:print("actual_axial_managed_native_rollback=passed SDR_only=1")
            if DUAL_TEST:print("actual_dual_managed_native_rollback=passed one_rpc=1")
            return
        result=patcher.unpatch_directory(target)
        check(result.get("status")=="success",repr(result))
        check({p.name:p.read_bytes() for p in target.iterdir() if p.is_file()}==original_files,"stock files not restored")
        print("actual_packaged_apply_roundtrip=passed")
    with patch("realism_install.ensure",ensure),patch.object(main.helix,"unlink_profile",lambda *a:None):
        asyncio.run(run())
with tempfile.TemporaryDirectory(prefix="realism-apply-") as tmp:fixture(tmp)
