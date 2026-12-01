"""Original CC0 environmental scenes: wood, foliage and reflective water proxy.
Geometry labels only for supervision. Test layout differs from training.
"""
import math,random,runpy,sys
from pathlib import Path
import bpy
BASE=Path(__file__).resolve().parent
R=runpy.run_path(str(BASE/'render-vnext-materials.py'))
def build(root,seed,split,family):
    rng=random.Random(seed);bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene;s.view_layers[0].name='ViewLayer'
    s.world=bpy.data.worlds.new('Sky');s.world.use_nodes=True
    bg=s.world.node_tree.nodes['Background'];bg.inputs['Color'].default_value=(.24,.39,.62,1);bg.inputs['Strength'].default_value=rng.uniform(.22,.55)
    mat=R['mat'];cube=R['cube'];look=R['R']['look']
    stone=mat('Weathered stone',(.19,.21,.23),.82,0,14,.32,'noise')
    wood=mat('Wood grain proxy',(.29,.13,.048),.62,0,30,.35,'woven')
    leaves=mat('Foliage proxy',(.052,.23,.047),.66,0,27,.21,'noise')
    water=mat('Opaque reflective water proxy',(.025,.11,.14),.12,.15,18,.17,'noise')
    metal=mat('Iron',(.33,.37,.40),.28,.85,45,.12,'woven')
    cloth=mat('Cloth',(.22,.08,.04),.85,0,46,.38,'woven')
    cube((0,0,-.12),(4.5,3.8,.12),stone,5)
    if family=='bridge':
        cube((0,.65,.045),(2.8,1.35,.04),water,8)
        for i in range(9):cube((-2.0+i*.50,.65,.29),(.23,.36,.065),wood,6)
        for x in (-2.35,2.35):cube((x,.65,.62),(.12,.12,.62),wood,6)
    else:
        cube((1.1,.95,.05),(1.6,1.65,.045),water,8)
        for i in range(6):cube((-1.4,-1.3+i*.55,.18),(.45,.24,.18),wood,6)
        cube((-.55,1.85,.58),(.16,.16,.58),wood,6)
    for i in range(11):
        x=rng.choice((-1,1))*rng.uniform(1.7,3.0);y=rng.uniform(.0,2.8);z=rng.uniform(.30,.75)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2,radius=rng.uniform(.20,.43),location=(x,y,z))
        o=bpy.context.object;o.scale=(.85,.65,1.35);o.data.materials.append(leaves);o.pass_index=7
    cube((-.65,-.92,.47),(.32,.23,.47),metal,4)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=20,radius=.35,location=(.55,-1.12,.40))
    o=bpy.context.object;o.scale=(1.15,.85,.85);o.data.materials.append(cloth);o.pass_index=2
    for p in o.data.polygons:p.use_smooth=True
    bpy.ops.object.camera_add(location=(rng.uniform(-1.3,1.3),-7.6,rng.uniform(2.1,3.0)))
    cam=bpy.context.object;look(cam,(0,.15,.65));cam.data.lens=43;s.camera=cam
    for loc,power,size,col in [((-3,-2,4.0),rng.uniform(350,850),2.6,(1.,.79,.58)),((2.7,.8,3.2),rng.uniform(60,230),1.3,(.65,.82,1.))]:
        bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;look(o,(0,0,.7));o.data.energy=power;o.data.size=size;o.data.color=col
    name=f'{family}-{seed}';root.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(root/(name+'.blend')))
    sys.argv=['renderer','--',str(root/name),name,split,'--source-url','https://github.com/linuskemmann-bot/DeckBild','--license','CC0-1.0','--credit','DeckBild original environmental wood foliage reflective-water proxy fixture','--width','256','--height','160','--samples','64','--appearance-teacher']
    runpy.run_path(str(BASE/'render-blender-pair.py'),run_name='__main__')
if __name__=='__main__':
    root=Path(sys.argv[1]).resolve();mode=sys.argv[2]
    cases=[(5201,'train','bridge'),(5202,'train','bridge'),(5301,'validation','bridge')] if mode=='development' else [(6101,'test','pond'),(6102,'test','pond')]
    for seed,split,family in cases:build(root/split if mode=='development' else root,seed,split,family)
