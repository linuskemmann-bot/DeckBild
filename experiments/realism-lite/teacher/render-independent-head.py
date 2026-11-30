"""Independent Artec head evaluation asset, CC BY 4.0, not for fitting.
Downloads a version-addressed official archive, records hashes and validates archive paths.
"""
import hashlib,json,math,runpy,sys,urllib.request,zipfile,stat
from pathlib import Path,PurePosixPath
import bpy
from mathutils import Vector,Matrix
URL='https://cdn.artec3d.com/content-hub-3dmodels/man_bust_obj.zip?VersionId=1N60ZswVFe5Bmp4zFOXRqJ_TJsEypvfr'
SOURCE='https://www.artec3d.com/3d-models/head'
CREDIT='Head scan by Artec 3D, CC BY 4.0; DeckBild: normalized geometry, studio lighting and Blender render pairs. https://www.artec3d.com/3d-models/head https://creativecommons.org/licenses/by/4.0/'
def fetch(root):
    root.mkdir(exist_ok=False)
    req=urllib.request.Request(URL,headers={'User-Agent':'DeckBild-Research/0.8.0'})
    with urllib.request.urlopen(req,timeout=60) as r: data=r.read(32*1024*1024+1)
    if len(data)>32*1024*1024:raise ValueError('archive exceeds limit')
    archive=root/'source.zip';archive.write_bytes(data)
    dst=root/'asset';dst.mkdir()
    with zipfile.ZipFile(archive) as z:
        if sum(i.file_size for i in z.infolist())>128*1024*1024:raise ValueError('expanded archive exceeds limit')
        for i in z.infolist():
            p=PurePosixPath(i.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in i.filename or stat.S_ISLNK(i.external_attr>>16):raise ValueError('unsafe archive member')
            if i.is_dir():continue
            if p.suffix.lower() not in {'.obj','.mtl','.jpg','.jpeg','.png','.tif','.tiff','.bmp','.txt'}:continue
            out=dst.joinpath(*p.parts);out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(z.read(i))
    models=list(dst.rglob('*.obj'))+list(dst.rglob('*.OBJ'))
    if len(models)!=1:raise ValueError('expected one OBJ, got '+str(models))
    model=models[0]
    geometry_only=not any(p.suffix.lower()=='.mtl' for p in dst.rglob('*') if p.is_file())
    if geometry_only and any(p.suffix.lower() in {'.jpg','.jpeg','.png','.tif','.tiff','.bmp'} for p in dst.rglob('*') if p.is_file()):raise ValueError('unexpected texture without material library')
    if hashlib.sha256(data).hexdigest()!='56f4ca5e7da8fd7cbaa10c6d0c46f76b56599d8578b78a71926e752f171b0843':raise ValueError('archive hash changed since initial acquisition')
    inventory={'archive_sha256':hashlib.sha256(data).hexdigest(),'archive_members':[{'name':i.filename,'bytes':i.file_size} for i in zipfile.ZipFile(archive).infolist()],'extracted_files':[str(p.relative_to(dst)) for p in dst.rglob('*') if p.is_file()]}
    (root/'source-provenance.json').write_text(json.dumps(inventory,indent=2))
    print('Archive inventory:',json.dumps(inventory),flush=True)
    # Resolve archived exporter references only to unique files inside our extracted tree.
    # Never open an absolute path or a path outside the extraction directory.
    import re
    def resolve_local(owner,raw,extensions):
        raw=raw.strip().strip('"').replace(chr(92),'/')
        name=PurePosixPath(raw).name
        if not name and extensions=={'.mtl'}:
            candidates=[p for p in dst.rglob('*') if p.is_file() and p.suffix.lower()=='.mtl']
            if len(candidates)==1:return candidates[0]
            raise ValueError('empty mtllib with no unique archived MTL')
        if not name or Path(name).suffix.lower() not in extensions:raise ValueError('unsupported reference: '+raw)
        rel=PurePosixPath(raw)
        direct=owner.parent.joinpath(*rel.parts)
        if not rel.is_absolute() and '..' not in rel.parts and ':' not in raw and direct.is_file() and direct.resolve().is_relative_to(dst.resolve()):return direct
        matches=[p for p in dst.rglob('*') if p.is_file() and p.name.casefold()==name.casefold()]
        if len(matches)==1:return matches[0]
        # Some official exporters rename the material library when packaging.
        if extensions=={'.mtl'}:
            candidates=[p for p in dst.rglob('*') if p.is_file() and p.suffix.lower()=='.mtl']
            if len(candidates)==1:return candidates[0]
        raise ValueError('unresolved or ambiguous local reference: '+raw+' candidates='+str([str(p.relative_to(dst)) for p in matches]))
    original_hashes={str(p.relative_to(dst)):hashlib.sha256(p.read_bytes()).hexdigest() for p in dst.rglob('*') if p.is_file()}
    repairs=[]
    def rewrite(owner,kind,raw,extensions):
        import os
        target=resolve_local(owner,raw,extensions)
        rel=os.path.relpath(target,owner.parent).replace(chr(92),'/')
        repairs.append({'owner':str(owner.relative_to(dst)),'directive':kind,'original':raw,'resolved':str(target.relative_to(dst))})
        return kind+' '+rel
    obj_lines=[]
    for line in model.read_text(errors='replace').splitlines():
        if line.lstrip().split(maxsplit=1)[:1]==['mtllib']:
            if geometry_only:
                if line.strip()!='mtllib':raise ValueError('nonempty missing material reference')
                repairs.append({'owner':str(model.relative_to(dst)),'directive':'mtllib','original':'','resolved':None})
                continue
            line=rewrite(model,'mtllib',line.lstrip()[7:],{'.mtl'})
        obj_lines.append(line)
    model.write_text('\n'.join(obj_lines)+'\n')
    for mtl in dst.rglob('*'):
        if mtl.suffix.lower()!='.mtl':continue
        lines=[]
        for line in mtl.read_text(errors='replace').splitlines():
            tokens=line.strip().split(maxsplit=1)
            if tokens and (tokens[0].lower().startswith('map_') or tokens[0].lower() in ('bump','disp','decal','refl')):
                if len(tokens)!=2 or tokens[1].startswith('-'):raise ValueError('unsupported material options: '+line)
                line=rewrite(mtl,tokens[0],tokens[1],{'.jpg','.jpeg','.png','.tif','.tiff','.bmp'})
            lines.append(line)
        mtl.write_text('\n'.join(lines)+'\n')
    manifest={'url':URL,'source':SOURCE,'license':'CC-BY-4.0','credit':CREDIT,'archive_sha256':hashlib.sha256(data).hexdigest(),'archive_bytes':len(data),'geometry_only':geometry_only,'original_files':original_hashes,'reference_repairs':repairs,'normalized_files':{str(p.relative_to(dst)):hashlib.sha256(p.read_bytes()).hexdigest() for p in dst.rglob('*') if p.is_file()}}
    (root/'source-provenance.json').write_text(json.dumps(manifest,indent=2))
    return model,geometry_only
def look(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
def main():
    root=Path(sys.argv[1]).resolve();model,geometry_only=fetch(root);out=root/'renders';out.mkdir()
    (out/'CREDITS.txt').write_text(CREDIT+'\n')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene;s.view_layers[0].name='ViewLayer'
    bpy.ops.wm.obj_import(filepath=str(model))
    meshes=[o for o in s.objects if o.type=='MESH']
    if not meshes:raise ValueError('no mesh imported')
    bpy.context.view_layer.update()
    corners=[o.matrix_world@Vector(c) for o in meshes for c in o.bound_box]
    lo=Vector(tuple(min(v[i] for v in corners) for i in range(3)));hi=Vector(tuple(max(v[i] for v in corners) for i in range(3)))
    center=(lo+hi)/2;extent=max(hi-lo)
    if not math.isfinite(extent) or extent<=0:raise ValueError('invalid bounds')
    for o,m in [(o,o.matrix_world.copy()) for o in meshes]:
        o.parent=None;o.matrix_world=Matrix.Scale(2/extent,4)@Matrix.Translation(-center)@m;o.pass_index=1
    textured=[n for m in bpy.data.materials if m.use_nodes for n in m.node_tree.nodes if n.type=='TEX_IMAGE' and n.image]
    if geometry_only:
        # Archive contains only geometry and license; explicitly label neutral skin proxy.
        # Do not claim original albedo or facial appearance.
        mat=bpy.data.materials.new('Independent neutral skin-color proxy');mat.use_nodes=True
        p=mat.node_tree.nodes.get('Principled BSDF')
        p.inputs['Base Color'].default_value=(.48,.27,.18,1)
        p.inputs['Roughness'].default_value=.48
        for o in meshes:
            o.data.materials.clear();o.data.materials.append(mat)
    elif not textured:raise ValueError('texture missing: not a textured head evaluation')
    for n in textured:
        if not n.image.has_data and not Path(bpy.path.abspath(n.image.filepath)).is_file():raise ValueError('missing image')
    s.world=bpy.data.worlds.new('Studio');s.world.use_nodes=True;s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.12
    bpy.ops.object.camera_add();cam=bpy.context.object;cam.data.lens=48;s.camera=cam
    bpy.ops.object.light_add(type='AREA');key=bpy.context.object;key.data.energy=330;key.data.size=1.6
    bpy.ops.object.light_add(type='AREA');fill=bpy.context.object;fill.data.energy=85;fill.data.size=2
    renderer=Path(__file__).with_name('render-blender-pair.py')
    for i,angle in enumerate([0,90,180,270]):
        theta=math.radians(angle);direction=Vector((math.sin(theta),-math.cos(theta),0));side=Vector((math.cos(theta),math.sin(theta),0))
        cam.location=direction*4.3+Vector((0,0,.1));look(cam,(0,0,0))
        key.location=direction*2-side*1.7+Vector((0,0,2.4));look(key,(0,0,0))
        fill.location=direction*1.6+side*2+Vector((0,0,.7));look(fill,(0,0,0))
        bpy.ops.file.pack_all();bpy.ops.wm.save_as_mainfile(filepath=str(root/f'view-{i}.blend'))
        sys.argv=[str(renderer),'--',str(out/f'view-{i}'),'artec-head-independent','test','--source-url',SOURCE,'--license','CC-BY-4.0','--credit',CREDIT+(' Neutral skin-color proxy, source has no textures.' if geometry_only else ''),'--width','256','--height','160','--samples','64','--appearance-teacher']
        runpy.run_path(str(renderer),run_name='__main__')
if __name__=='__main__':main()
