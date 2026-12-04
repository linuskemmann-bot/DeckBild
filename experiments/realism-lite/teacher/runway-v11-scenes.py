"""Original CC0 scene sequences with independently rendered moving geometry.
Restricted orthographic camera + rigid translations give exact integer motion
in pixel coordinates. No Blender Vector-pass sign assumptions. No game assets.
"""
import json,sys,runpy,hashlib
from pathlib import Path
import bpy
import math,random
BASE=Path(__file__).resolve().parent
W,H,SCALE=192,112,6.4
CASES=(('train','v11-foundry',28101),('train','v11-terrace',28102),
       ('validation','v11-arcade',28103),('validation','v11-stair',28104),
       ('test','v11-warehouse',28105),('test','v11-bridge',28106))
def material(name,color,rough,metal):
    m=bpy.data.materials.new(name);m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Roughness'].default_value=rough;p.inputs['Metallic'].default_value=metal
    return m
def cube(loc,scale,mat,index):
    bpy.ops.mesh.primitive_cube_add(size=2,location=loc);o=bpy.context.object;o.scale=scale;o.data.materials.append(mat);o.pass_index=index;return o
def build(root,split,family,seed):
    rng=random.Random(seed)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene;s.view_layers[0].name='ViewLayer'
    s.world=bpy.data.worlds.new('World');s.world.use_nodes=True;s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.22
    s.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.24,.32,.5,1)
    stone=material('Stone',tuple(rng.uniform(.16,.38) for _ in range(3)),.85,0)
    metal=material('Metal',tuple(rng.uniform(.25,.55) for _ in range(3)),rng.uniform(.19,.42),.85)
    cloth=material('Cloth',(rng.uniform(.18,.50),rng.uniform(.03,.16),rng.uniform(.03,.12)),.8,0)
    wood=material('Wood',(rng.uniform(.18,.40),.10,.045),.6,0)
    cube((0,0,-.2),(8,8,.2),stone,1)
    for i,x in enumerate((-2,0,2)):
        cube((x,1.35+rng.uniform(-.12,.12),.2),(.55,.35,.2),wood,2+i)
    if family.startswith('v11-'):
        layout={
          'v11-foundry':[(-2.3,.8,.65,.25,.55,.65),(-1.1,.8,.65,.25,.55,.65),(1.1,.8,.65,.25,.55,.65),(2.3,.8,.65,.25,.55,.65),(0,2.1,.55,2.7,.18,.55)],
          'v11-terrace':[(1.5,.5,.15,.7,.25,.15),(1.5,1.1,.30,.7,.25,.30),(1.5,1.7,.45,.7,.25,.45),(-1.7,-.9,.45,.45,.55,.45)],
          'v11-arcade':[(-2.4,1.6,.8,.16,.3,.8),(-.8,1.6,.8,.16,.3,.8),(.8,1.6,.8,.16,.3,.8),(2.4,1.6,.8,.16,.3,.8),(0,1.6,1.5,2.7,.3,.18)],
          'v11-stair':[(-2.,1.,.1,.23,.6,.1),(-1.45,1.,.23,.23,.6,.23),(-.9,1.,.36,.23,.6,.36),(-.35,1.,.49,.23,.6,.49),(1.5,-1.2,.6,.6,.4,.6)],
          'v11-warehouse':[(-2.2,-1.2,.45,.42,.42,.45),(-2.2,.8,.45,.42,.42,.45),(2.2,-.8,.45,.42,.42,.45),(2.2,1.2,.45,.42,.42,.45),(0,2.1,.35,1.4,.25,.35)],
          'v11-bridge':[(0,1.5,.4,2.7,.35,.4),(-2.,1.8,.9,.14,.14,.5),(-.75,1.8,.9,.14,.14,.5),(.75,1.8,.9,.14,.14,.5),(2.,1.8,.9,.14,.14,.5),(1.8,-1.2,.35,.55,.35,.35)]
        }[family]
        for j,v in enumerate(layout):cube(v[:3],v[3:],(metal,stone,wood)[j%3],10+j)
    elif family=='light-pavilion':
        cube((-1.4,-.9,.45),(.35,.8,.45),metal,5)
        cube((2.3,.8,.4),(.45,.45,.4),stone,7)
        cube((0,2.1,.8),(2.8,.12,.8),wood,9)
        cube((-2.5,-1.7,.5),(.4,.6,.5),metal,10)
    elif family=='light-canal':
        cube((1.4,-.6,.6),(.6,.35,.6),metal,5)
        cube((-2.2,.9,.5),(.3,.7,.5),stone,7)
        cube((0,1.9,.9),(.3,.35,.9),metal,8)
        cube((2.3,-1.3,.4),(.5,.4,.4),wood,10)
        cube((-2.0,1.9,.35),(.55,.35,.35),stone,11)
    elif family=='gallery':
        cube((-1.4,-.9,.45),(.35,.8,.45),metal,5)
    elif family=='courtyard':
        cube((1.4,-.6,.6),(.6,.35,.6),metal,5)
    elif family=='forge':
        cube((.4,.15,.4),(.65,.45,.4),metal,5)
        cube((1.85,-.35,.25),(.45,.45,.25),stone,7)
    elif family=='cloister':
        cube((-.15,1.05,.65),(.3,.4,.65),metal,5)
        for j,x in enumerate((-2.2,2.1)):cube((x,-.65,.5),(.22,.7,.5),stone,7+j)
    else:cube((.5,.1,.4),(.45,.7,.4),metal,5)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=.45,location=(-.9,-.35,.5))
    moving=bpy.context.object;moving.data.materials.append(cloth);moving.pass_index=6
    for p in moving.data.polygons:p.use_smooth=True
    bpy.ops.object.camera_add(location=(0,0,8));cam=bpy.context.object;cam.rotation_euler=(0,0,0);cam.data.type='ORTHO';cam.data.ortho_scale=SCALE;s.camera=cam
    for loc,power,color in [((-2,-1,4),650,(1,.72,.48)),((2,2,3.8),240,(.48,.68,1))]:
        bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;o.rotation_euler=(0,0,0);o.data.energy=power*rng.uniform(.65,1.4);o.data.size=rng.uniform(1.3,2.8);o.data.color=color
    root.mkdir(parents=True,exist_ok=False)
    initial=tuple(moving.location);frames=[]
    # Distinct geometry, distinct camera movement, distinct scene IDs across splits.
    lamps=[(o,tuple(o.location),o.data.energy) for o in s.objects if o.type=='LIGHT']
    for i in range(6):
        camera=((0,2,5,3,-1,1)[i],(0,-1,1,3,1,-1)[i])
        obj=((0,4,9,13,9,5)[i]+(seed%3)*i,(0,1,3,2,-1,-2)[i])
        cam.location=(camera[0]*SCALE/W,camera[1]*SCALE/W,8)
        moving.location=(initial[0]+obj[0]*SCALE/W,initial[1]+obj[1]*SCALE/W,initial[2])
        for j,(lamp,loc,power) in enumerate(lamps):
            lamp.location=(loc[0]+(.29*i if j==0 else -.18*i),loc[1],loc[2])
            lamp.data.energy=power*([1.,1.55,.55,1.15,.42,1.3][i] if j==0 else [1.,.72,1.48,.9,1.2,.62][i])
        bpy.context.view_layer.update()
        bpy.ops.wm.save_as_mainfile(filepath=str(root/'scene.blend'))
        name=f'frame-{i:03d}'
        sys.argv=['renderer','--',str(root/name),f'{family}-{seed}-{i}',split,'--source-url','https://github.com/linuskemmann-bot/DeckBild','--license','CC0-1.0','--credit','DeckBild original temporal orthographic fixture','--width',str(W),'--height',str(H),'--samples','32','--appearance-teacher']
        runpy.run_path(str(BASE/'render-blender-pair.py'),run_name='__main__')
        # The renderer modifies area sizes; target restores originals.
        frames.append({'directory':name,'frame':i,'camera_xy_pixels':list(camera),'object_xy_pixels':{'6':list(obj)},'reset':i==0,'light_energy':[float(lamp.data.energy) for lamp,_,_ in lamps],'light_locations':[list(lamp.location) for lamp,_,_ in lamps]})
    m={'schema':1,'clip_id':f'{family}-{seed}','family':family,'seed':seed,'split':split,'width':W,'height':H,'encoding':'scene-linear multilayer EXR','motion':'current-to-previous pixels, x right y down, orthographic rigid translation','license':'CC0-1.0','frames':frames}
    (root/'sequence.json').write_text(json.dumps(m,indent=2)+'\n')
if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    shard=int(sys.argv[2]) if len(sys.argv)>2 else 0
    shards=int(sys.argv[3]) if len(sys.argv)>3 else 1
    assert 0<=shard<shards<=12
    for split,family,seed in CASES[shard::shards]:build(root/f'{family}-{seed}',split,family,seed)
