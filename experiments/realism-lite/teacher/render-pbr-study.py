"""Independent texture evaluation, no training on these assets."""
import math
import random
import runpy
import sys
from pathlib import Path
import bpy
from mathutils import Vector

def look(obj,target):
    obj.rotation_euler=(Vector(target)-obj.location).to_track_quat('-Z','Y').to_euler()

def material(name,color,roughness,metal=0.,pattern=None):
    m=bpy.data.materials.new(name);m.use_nodes=True
    n=m.node_tree.nodes;links=m.node_tree.links;p=n.get('Principled BSDF')
    p.inputs['Base Color'].default_value=(*color,1)
    p.inputs['Roughness'].default_value=roughness
    p.inputs['Metallic'].default_value=metal
    if pattern:
        coords=n.new('ShaderNodeTexCoord')
        tex=n.new('ShaderNodeTexNoise');tex.inputs['Scale'].default_value=pattern;tex.inputs['Detail'].default_value=2
        links.new(coords.outputs['Generated'],tex.inputs['Vector'])
        ramp=n.new('ShaderNodeValToRGB')
        ramp.color_ramp.elements[0].color=(*[c*.75 for c in color],1)
        ramp.color_ramp.elements[1].color=(*[min(1,c*1.15) for c in color],1)
        links.new(tex.outputs['Fac'],ramp.inputs['Fac']);links.new(ramp.outputs['Color'],p.inputs['Base Color'])
    return m

def main():
    root=Path(sys.argv[1]).resolve();root.mkdir(parents=True,exist_ok=False)
    renderer=Path(__file__).with_name('render-blender-pair.py')
    helper=runpy.run_path(str(Path(__file__).with_name('polyhaven-maps.py')))
    assets={name:helper['maps'](asset,root/'textures'/asset) for name,asset in helper['ASSETS'].items()}
    for seed,split in [(66,'test'),(77,'test')]:
        rng=random.Random(seed)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        s=bpy.context.scene;s.view_layers[0].name='ViewLayer'
        s.world=bpy.data.worlds.new('Studio');s.world.use_nodes=True
        s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.10
        tone=rng.uniform(.65,1.15)
        skin=material('Skin proxy',(.46*tone,.24*tone,.15*tone),.48,pattern=18)
        # Keep subsurface unchanged across profiles; this is a skin-color proxy.
        cloth=material('Fabric',(.12,.22,.35) if seed%2 else (.32,.12,.08),.86,pattern=45)
        leather=material('Leather',(.22,.09,.04),.53,pattern=29)
        metal=material('Metal',(.55,.47,.35),.28,metal=.85,pattern=12)
        for mat in (cloth,leather,metal):helper['apply'](mat,assets[mat.name])
        floor=material('Floor',(.30,.32,.34),.75)
        bpy.ops.mesh.primitive_cube_add(size=2,location=(0,0,-.08));o=bpy.context.object;o.scale=(4,3,.08);o.data.materials.append(floor);o.pass_index=5
        for i,mat in enumerate((skin,cloth,leather,metal)):
            x=(i-1.5)*1.12
            if (seed+i)%3==0:
                bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=24,radius=.49,location=(x,0,.52));o=bpy.context.object;o.scale=(1,.88,1.05)
                for f in o.data.polygons:f.use_smooth=True
            elif (seed+i)%3==1:
                bpy.ops.mesh.primitive_cube_add(size=.82,location=(x,0,.48));o=bpy.context.object
                bevel=o.modifiers.new('Rounded edges','BEVEL');bevel.width=.13;bevel.segments=5
                o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
            else:
                bpy.ops.mesh.primitive_cylinder_add(vertices=48,radius=.43,depth=.9,location=(x,0,.48));o=bpy.context.object
                bevel=o.modifiers.new('Rounded rim','BEVEL');bevel.width=.08;bevel.segments=4
                o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
            o.rotation_euler.z=rng.uniform(-.35,.35);o.data.materials.append(mat);o.pass_index=i+1
        bpy.ops.object.camera_add(location=(rng.uniform(-.45,.45),-7,2.4));cam=bpy.context.object;look(cam,(0,0,.55));cam.data.type='ORTHO';cam.data.ortho_scale=5.4;s.camera=cam
        bpy.ops.object.light_add(type='AREA',location=(rng.uniform(-2.5,-1),-2.5,4));key=bpy.context.object;look(key,(0,0,.5));key.data.energy=650;key.data.size=2.1
        bpy.ops.object.light_add(type='AREA',location=(2,1.2,2.5));fill=bpy.context.object;look(fill,(0,0,.5));fill.data.energy=160;fill.data.size=1.6
        name=f'pbr-{seed}'
        bpy.ops.file.pack_all()
        bpy.ops.wm.save_as_mainfile(filepath=str(root/(name+'.blend')))
        sys.argv=[str(renderer),'--',str(root/name),name,split,'--source-url','https://github.com/linuskemmann-bot/DeckBild','--license','CC0-1.0','--credit','DeckBild original fixture; CC0 textures from Poly Haven: denim_fabric, fabric_leather_01, metal_plate; Powered by Poly Haven https://polyhaven.com/','--width','256','--height','160','--samples','64','--appearance-teacher']
        runpy.run_path(str(renderer),run_name='__main__')
if __name__=='__main__':main()
