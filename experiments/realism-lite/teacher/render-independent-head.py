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
            if p.suffix.lower() not in {'.obj','.mtl','.jpg','.jpeg','.png','.tif','.tiff','.bmp'}:continue
            out=dst.joinpath(*p.parts);out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(z.read(i))
    models=list(dst.rglob('*.obj'))+list(dst.rglob('*.OBJ'))
    if len(models)!=1:raise ValueError('expected one OBJ, got '+str(models))
    model=models[0]
    # Refuse external references and require all material libraries to be local.
    for line in model.read_text(errors='replace').splitlines():
        if line.startswith('mtllib '):
            rel=PurePosixPath(line[7:].strip())
            if rel.is_absolute() or '..' in rel.parts or '\\' in str(rel) or not (model.parent/str(rel)).is_file():raise ValueError('unsafe or missing material library')
    for mtl in dst.rglob('*'):
        if mtl.suffix.lower()!='.mtl':continue
        for line in mtl.read_text(errors='replace').splitlines():
            tokens=line.strip().split()
            if tokens and (tokens[0].lower().startswith('map_') or tokens[0].lower() in ('bump','disp','decal','refl')):
                # Official archive expected to use simple relative texture names.
                rel=PurePosixPath(' '.join(tokens[1:]))
                if rel.is_absolute() or '..' in rel.parts or '\\' in str(rel) or not (mtl.parent/str(rel)).is_file():raise ValueError('unsafe or unsupported texture reference: '+line)
    manifest={'url':URL,'source':SOURCE,'license':'CC-BY-4.0','credit':CREDIT,'archive_sha256':hashlib.sha256(data).hexdigest(),'archive_bytes':len(data),'files':{str(p.relative_to(dst)):hashlib.sha256(p.read_bytes()).hexdigest() for p in dst.rglob('*') if p.is_file()}}
    (root/'source-provenance.json').write_text(json.dumps(manifest,indent=2))
    return model
def look(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()
def main():
    root=Path(sys.argv[1]).resolve();model=fetch(root);out=root/'renders';out.mkdir()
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
    if not textured:raise ValueError('texture missing: not a textured head evaluation')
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
        sys.argv=[str(renderer),'--',str(out/f'view-{i}'),'artec-head-independent','test','--source-url',SOURCE,'--license','CC-BY-4.0','--credit',CREDIT,'--width','256','--height','160','--samples','64','--appearance-teacher']
        runpy.run_path(str(renderer),run_name='__main__')
if __name__=='__main__':main()
