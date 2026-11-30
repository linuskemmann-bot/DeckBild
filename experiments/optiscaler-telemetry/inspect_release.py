"""Read the exact released DeckBild source; no installation or writes to Steam."""
import ast, hashlib, io, pathlib, re, sys, zipfile

EXPECTED="de22b05403bf81600079cb4db6693d0906c0bb23fee6a9feed3e01540672dc79"
MAX_ARCHIVE=8*1024*1024
MAX_SOURCE=2*1024*1024

def inspect_archive(path):
    if path.stat().st_size>MAX_ARCHIVE:raise ValueError("unexpected archive size")
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=EXPECTED:raise ValueError("release hash mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if z.testzip() is not None:raise ValueError("invalid zip")
        print("Verified original release 0.3.57; contents:")
        for f in z.infolist():
            if f.filename.endswith((".py","package.json","plugin.json")):
                print(f.filename,f.file_size)
        print("\nLibrary layout and transaction contracts:")
        for name in ("py_modules/deckyscaler/domain/library.py","py_modules/deckyscaler/infrastructure/library_store.py","py_modules/deckyscaler/domain/bundle.py","py_modules/deckyscaler/domain/patch_record.py"):
            full="DeckBild/"+name
            print("=== "+full+" ===")
            print(z.read(full).decode("utf-8-sig"))
        print("\nActual patcher and existing fixture tests:")
        for name in ("py_modules/deckyscaler/application/patcher.py","py_modules/deckyscaler/domain/patch_plan.py","py_modules/deckyscaler/domain/version_placement.py","tests/test_transitions.py","tests/test_proxy_repair.py"):
            full="DeckBild/"+name
            print("=== "+full+" ===")
            print(z.read(full).decode("utf-8-sig"))
        print("\nFrontend callsites and backend operation contracts:")
        js=z.read("DeckBild/dist/index.js").decode("utf-8-sig")
        for key in ('"apply"','"installed_versions"','"remove_component"','"Anwenden"','"fsr4"','"finish"','changeProfile','rpc.apply','rpc.finish','setLaunch','setMessage','const dirty','const missing','const ready','profile.version','rpc.self_update','rpc.zip_update','ZIP','updatePlugin','rpc.plugin_version'):
            matches=list(re.finditer(re.escape(key),js))
            print("FRONTEND",key,"matches",len(matches))
            for m in matches[:8]:
                print(js[max(0,m.start()-900):m.end()+1400])
        main=z.read("DeckBild/main.py").decode("utf-8-sig")
        main_lines=main.splitlines()
        for node in ast.walk(ast.parse(main)):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and node.name in ('_run','_game','_transition_preflight','_patcher','_library','_reset','_finish','remove_component','_remove_component','_read','_file','_update_request','_zip_update','_self_update','self_update','zip_update','update_source','plugin_version','_plugin_version'):
                print("BACKEND",node.name)
                print("\n".join(main_lines[node.lineno-1:node.end_lineno]))
        print("\nRelevant integration points:")
        for f in z.infolist():
            if not f.filename.endswith(".py") or f.file_size>MAX_SOURCE or "/tests/" in f.filename:continue
            src=z.read(f).decode("utf-8-sig")
            tree=ast.parse(src)
            lines=src.splitlines()
            for node in ast.walk(tree):
                if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):continue
                name=node.name.lower()
                if not re.search(r'component|optiscaler|apply|rollback|restore|runtime|install|status|update|launch',name):continue
                print(f"{f.filename}:{node.lineno}-{node.end_lineno}: {node.name}")
                # Exact short context for design review; not an installation.
                if (f.filename.endswith('/main.py') and name in ('_apply','apply','install','installed_versions','_library','_patcher','_runtime')) or (f.filename.endswith(('/application/library.py','/infrastructure/library_store.py','/domain/bundle.py','/application/patcher.py','/domain/version_placement.py')) and name in ('install','reinstall','_install','_patch','patch','_game_status','installed','resolve','version','load','validate','place')):
                    print("\n".join(lines[node.lineno-1:node.end_lineno]))
    print("Release inspected; no game or release modifications.")

if __name__=="__main__":inspect_archive(pathlib.Path(sys.argv[1]))
