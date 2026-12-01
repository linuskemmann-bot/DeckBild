"""Original procedural material study; no external assets, no real skin scan.
Run with bpy 4.2; distinct generated scenes across train/validation/test.
"""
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
    for seed,split in [(3109,'train'),(3251,'train'),(3373,'train'),(3491,'train'),(3613,'validation'),(3733,'validation')]:
        rng=random.Random(seed)
        bpy.ops.wm.read_factory_settings(use_empty=True)
        s=bpy.context.scene;s.view_layers[0].name='ViewLayer'
        s.world=bpy.data.worlds.new('Studio');s.world.use_nodes=True
        s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=rng.uniform(.035,.22)
        tone=rng.uniform(.65,1.15)
        skin=material('Skin proxy',(.46*tone,.24*tone,.15*tone),.48,pattern=18)
        # Keep subsurface unchanged across profiles; this is a skin-color proxy.
        cloth=material('Fabric',rng.choice([(.08,.30,.15),(.28,.11,.34),(.38,.31,.12),(.08,.16,.29)]),rng.uniform(.65,.94),pattern=rng.uniform(30,65))
        leather=material('Leather',rng.choice([(.06,.035,.02),(.31,.14,.08),(.20,.24,.14)]),rng.uniform(.38,.74),pattern=rng.uniform(18,42))
        metal=material('Metal',rng.choice([(.48,.52,.56),(.62,.31,.17),(.40,.42,.39)]),rng.uniform(.15,.55),metal=rng.uniform(.8,1.),pattern=12)
        floor=material('Floor',rng.choice([(.17,.21,.23),(.38,.33,.28),(.12,.14,.12)]),rng.uniform(.5,.9),pattern=10)
        bpy.ops.mesh.primitive_cube_add(size=2,location=(0,0,-.08));o=bpy.context.object;o.scale=(4,3,.08);o.data.materials.append(floor);o.pass_index=5
        for i,mat in enumerate((skin,cloth,leather,metal)):
            x=(i-1.5)*1.12; depth=rng.uniform(-.35,.35)
            if (seed+i)%3==0:
                bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=24,radius=.49,location=(x,depth,.52));o=bpy.context.object;o.scale=(1,.88,1.05)
                for f in o.data.polygons:f.use_smooth=True
            elif (seed+i)%3==1:
                bpy.ops.mesh.primitive_cube_add(size=.82,location=(x,depth,.48));o=bpy.context.object
                bevel=o.modifiers.new('Rounded edges','BEVEL');bevel.width=.13;bevel.segments=5
                o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
            else:
                bpy.ops.mesh.primitive_cylinder_add(vertices=48,radius=.43,depth=.9,location=(x,depth,.48));o=bpy.context.object
                bevel=o.modifiers.new('Rounded rim','BEVEL');bevel.width=.08;bevel.segments=4
                o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
            o.rotation_euler.z=rng.uniform(-.35,.35);o.data.materials.append(mat);o.pass_index=i+1
        # Add a rear wall, foreground props, varied object depths and cast shadows.
        bpy.ops.mesh.primitive_cube_add(size=2,location=(0,2.4,1.4));o=bpy.context.object;o.scale=(4,.12,1.4);o.data.materials.append(floor);o.pass_index=5
        for j,mat in enumerate((skin,cloth,leather,metal)):
            bpy.ops.mesh.primitive_cube_add(size=.35,location=((j-1.5)*.95,-.8,.18));o=bpy.context.object
            o.rotation_euler.z=rng.uniform(-.7,.7);o.data.materials.append(mat);o.pass_index=j+1
            bevel=o.modifiers.new('Rounded prop','BEVEL');bevel.width=.05;bevel.segments=3
            o.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
        bpy.ops.object.camera_add(location=(rng.uniform(-.9,.9),-8.5,rng.uniform(2.0,3.3)));cam=bpy.context.object
        look(cam,(0,0,.6));cam.data.type='PERSP';cam.data.lens=50;s.camera=cam
        bpy.ops.object.light_add(type='AREA',location=(rng.uniform(-3.0,2.0),rng.uniform(-3.0,-1.0),rng.uniform(3.0,5.0)));key=bpy.context.object;look(key,(0,0,.5));key.data.energy=rng.uniform(300,900);key.data.size=rng.uniform(1.0,3.0);key.data.color=rng.choice([(1.,.82,.64),(.72,.86,1.),(1.,1.,1.)])
        bpy.ops.object.light_add(type='AREA',location=(2,1.2,2.5));fill=bpy.context.object;look(fill,(0,0,.5));fill.data.energy=rng.uniform(60,270);fill.data.size=rng.uniform(.9,2.1)
        name=f'hdr-expanded-{seed}'
        bpy.ops.wm.save_as_mainfile(filepath=str(root/(name+'.blend')))
        sys.argv=[str(renderer),'--',str(root/name),name,split,'--source-url','https://github.com/linuskemmann-bot/DeckBild','--license','CC0-1.0','--credit','DeckBild new held-out procedural lighting/material fixture','--width','384','--height','240','--samples','64','--appearance-teacher']
        runpy.run_path(str(renderer),run_name='__main__')
if __name__=='__main__':main()
