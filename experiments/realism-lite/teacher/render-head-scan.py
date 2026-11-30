"""Pinned, attributed head-scan render experiment. Run in Python 3.11 with bpy 4.2."""
import hashlib
import math
import runpy
import sys
import urllib.request
from pathlib import Path
import bpy
from mathutils import Vector

REV='150b6c46ebb6a011b93ed2e0fee9b612df78281b'
SOURCE='https://github.com/keijiro/InfiniteScan/tree/'+REV+'/Assets/InfiniteScan'
RAW='https://raw.githubusercontent.com/keijiro/InfiniteScan/'+REV+'/Assets/InfiniteScan/'
CREDIT='Infinite 3D Head Scan by Lee Perry-Smith (CC BY 3.0); conversion by Morgan McGuire and Guedis Cardenas; Unity adjustments by Keijiro Takahashi; DeckBild: Blender materials, lighting and rendering.'
FILES={
 'Head.fbx':(684896,'64141c98ff7a582bdfe7f24bd220675f1e091094'),
 'License.txt':(1747,'60d7710707cd2bfd3943fe9e61a556e47b3e6cfa'),
 'Textures/bump-lowRes.png':(377110,'a6b5f98cbe6e5d22ce5ac5d5cabaf79b88fc1463'),
 'Textures/lambertian.jpg':(8975275,'b72646747f915687eb66092c8c9095df3d2132de'),
}

def download(root):
    root.mkdir(exist_ok=False)
    for name,(size,sha) in FILES.items():
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
        with urllib.request.urlopen(RAW+name,timeout=60) as response:
            data=response.read(size+1)
        if len(data)!=size or hashlib.sha1(('blob '+str(size)+'\0').encode()+data).hexdigest()!=sha:
            raise RuntimeError('Pinned asset verification failed: '+name)
        p.write_bytes(data)

def look(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()

def main():
    root=Path(sys.argv[1]).resolve();root.mkdir(parents=True,exist_ok=False)
    assets=root/'source';download(assets)
    out=root/'renders';out.mkdir()
    (out/'CREDITS.txt').write_text(CREDIT+'\n'+SOURCE+'\nhttps://creativecommons.org/licenses/by/3.0/\n'+(assets/'License.txt').read_text())
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene;s.view_layers[0].name='ViewLayer'
    bpy.ops.import_scene.fbx(filepath=str(assets/'Head.fbx'))
    meshes=[o for o in s.objects if o.type=='MESH']
    if not meshes: raise RuntimeError('No imported head mesh')
    bpy.context.view_layer.update()
    corners=[o.matrix_world@Vector(c) for o in meshes for c in o.bound_box]
    lo=Vector(tuple(min(v[i] for v in corners) for i in range(3)))
    hi=Vector(tuple(max(v[i] for v in corners) for i in range(3)))
    center=(lo+hi)/2;extent=max(hi-lo)
    if extent<=0:raise RuntimeError('Degenerate bounds')
    # Parent-free world transform normalization; keep imported UVs.
    from mathutils import Matrix
    transforms=[(o,o.matrix_world.copy()) for o in meshes]
    for o,matrix in transforms:
        o.parent=None;o.matrix_world=Matrix.Scale(2/extent,4)@Matrix.Translation(-center)@matrix
        if not o.data.uv_layers:raise RuntimeError('Missing UV map')
        o.pass_index=1
    mat=bpy.data.materials.new('Scan skin proxy');mat.use_nodes=True
    nodes=mat.node_tree.nodes;links=mat.node_tree.links;p=nodes.get('Principled BSDF')
    p.inputs['Roughness'].default_value=.48
    p.inputs['Subsurface Weight'].default_value=.08
    p.inputs['Subsurface Scale'].default_value=.035
    tex=nodes.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(assets/'Textures/lambertian.jpg'));tex.image.colorspace_settings.name='sRGB';links.new(tex.outputs['Color'],p.inputs['Base Color'])
    bumptex=nodes.new('ShaderNodeTexImage');bumptex.image=bpy.data.images.load(str(assets/'Textures/bump-lowRes.png'));bumptex.image.colorspace_settings.name='Non-Color'
    bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.25;bump.inputs['Distance'].default_value=.012;links.new(bumptex.outputs['Color'],bump.inputs['Height']);links.new(bump.outputs['Normal'],p.inputs['Normal'])
    for o in meshes:
        o.data.materials.clear();o.data.materials.append(mat)
    s.world=bpy.data.worlds.new('Studio');s.world.use_nodes=True;s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.12
    bpy.ops.object.camera_add();cam=bpy.context.object;cam.data.lens=48;s.camera=cam
    bpy.ops.object.light_add(type='AREA');key=bpy.context.object;key.data.energy=330;key.data.size=1.6
    bpy.ops.object.light_add(type='AREA');fill=bpy.context.object;fill.data.energy=85;fill.data.size=2
    # All views of one identity remain in the train split. Not an independent evaluation.
    for i,angle in enumerate([0,90,180,270]):
        theta=math.radians(angle);direction=Vector((math.sin(theta),-math.cos(theta),0));side=Vector((math.cos(theta),math.sin(theta),0))
        cam.location=direction*4.3+Vector((0,0,.1));look(cam,(0,0,0))
        key.location=direction*2+side*-1.7+Vector((0,0,2.4));look(key,(0,0,0))
        fill.location=direction*1.6+side*2+Vector((0,0,.7));look(fill,(0,0,0))
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(root/('view-%d.blend'%i)))
        script=Path(__file__).with_name('render-blender-pair.py')
        sys.argv=[str(script),'--',str(out/('view-%d'%i)),'infinite-head-scan','train','--source-url',SOURCE,'--license','CC-BY-3.0','--credit',CREDIT,'--width','256','--height','160','--samples','64','--appearance-teacher']
        runpy.run_path(str(script),run_name='__main__')
if __name__=='__main__':main()
