"""CC0 forge/market scenes with colored indirect light, skin proxy and detailed
metal, leather, cloth, masonry and wood. No game assets."""
import random,math,sys,runpy
from pathlib import Path
import bpy
BASE=Path(__file__).resolve().parent
R=runpy.run_path(str(BASE/'render-vnext-materials.py'))
def build(root,seed,split,family):
    rng=random.Random(seed);bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene;s.view_layers[0].name='ViewLayer'
    s.world=bpy.data.worlds.new('Atmosphere');s.world.use_nodes=True
    bg=s.world.node_tree.nodes['Background'];bg.inputs['Color'].default_value=(.24,.34,.48,1);bg.inputs['Strength'].default_value=rng.uniform(.10,.30)
    mat=R['mat'];cube=R['cube'];look=R['R']['look']
    skin=mat('Skin proxy',(.48,.27,.18),.45,0,26,.1,'noise')
    cloth=mat('Woven cloak',(.20,.045,.03),.86,0,52,.3,'woven')
    leather=mat('Leather',(.22,.085,.035),.55,0,32,.28,'noise')
    metal=mat('Forged metal',(.34,.38,.42),.24,.9,45,.22,'woven')
    stone=mat('Masonry',(.18,.20,.23),.85,0,15,.34,'noise')
    wood=mat('Oak',(.29,.13,.048),.63,0,30,.32,'woven')
    cube((0,0,-.12),(4.5,3.8,.12),stone,5)
    if family=='forge':
        cube((0,2.4,1.4),(4.4,.15,1.4),stone,5)
        cube((-.9,.2,.39),(1.2,.64,.39),wood,6)
        cube((-.9,.2,.88),(.75,.35,.1),metal,4)
        cube((2.3,.8,.42),(.6,.5,.42),leather,3)
    elif family=='workshop':
        cube((0,2.4,1.4),(4.4,.15,1.4),stone,5)
        for x in (-2.4,2.4):
            cube((x,.75,.9),(.14,1.5,.9),wood,6)
            cube((x,.15,.45),(.45,.55,.45),leather,3)
        cube((.9,.85,.7),(.7,.44,.7),wood,6)
        cube((.9,.85,1.44),(.45,.34,.06),metal,4)
        cube((-1.4,2.2,1.3),(.48,.08,.75),cloth,2)
    elif family=='terrace':
        for x in (-2.5,-1.25,1.25,2.5):
            cube((x,1.9,.7),(.18,.18,.7),stone,5)
        cube((0,1.9,1.35),(2.75,.15,.08),wood,6)
        cube((-1.2,.35,.42),(.72,.5,.42),wood,6)
        cube((-1.2,.35,.9),(.37,.32,.06),metal,4)
        cube((1.35,.8,.42),(.55,.48,.42),leather,3)
        cube((1.25,1.65,.85),(.6,.05,.4),cloth,2)
    elif family=='armory':
        cube((0,2.4,1.4),(4.4,.15,1.4),stone,5)
        for z in (.48,1.02,1.58):
            cube((1.35,1.75,z),(1.05,.38,.07),wood,6)
            for x in (.65,1.35,2.05):
                cube((x,1.72,z+.14),(.21,.17,.12),metal,4)
        cube((-1.4,.42,.50),(.73,.48,.50),leather,3)
        cube((-1.4,.42,1.04),(.58,.38,.045),metal,4)
        cube((-2.1,2.24,1.52),(.42,.07,.63),cloth,2)
    elif family=='courtyard':
        for x in (-2.4,-1.2,1.2,2.4):
            bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=.22,depth=2.4,location=(x,1.45,1.20))
            o=bpy.context.object;o.data.materials.append(stone);o.pass_index=5
        cube((0,1.45,2.42),(2.65,.24,.14),stone,5)
        cube((1.5,.15,.36),(.74,.50,.36),wood,6)
        cube((1.5,.15,.77),(.23,.23,.05),metal,4)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=.20,location=(1.5,.15,1.0))
        o=bpy.context.object;o.data.materials.append(metal);o.pass_index=4
        cube((-1.5,.3,.38),(.48,.4,.38),leather,3)
        cube((-.9,1.45,1.2),(.56,.07,.58),cloth,2)
    elif family=='foundry':
        cube((0,2.4,1.4),(4.4,.15,1.4),stone,5)
        for x in (-2.0,-1.3,1.4,2.1):
            cube((x,1.6,.55),(.24,.25,.55),stone,5)
            bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=.22,depth=.15,location=(x,1.6,1.18))
            o=bpy.context.object;o.data.materials.append(metal);o.pass_index=4
        cube((1.45,.05,.38),(.73,.52,.38),wood,6)
        cube((1.45,.05,.83),(.58,.36,.07),metal,4)
        cube((-1.4,.52,.40),(.5,.4,.4),leather,3)
    elif family=='garden':
        for x in (-2.4,2.4):
            cube((x,1.4,.48),(.27,.75,.48),stone,5)
            cube((x,1.4,.99),(.4,.8,.035),wood,6)
        cube((0,2.4,.62),(1.6,.16,.62),stone,5)
        cube((-.9,1.7,.35),(.7,.4,.35),wood,6)
        bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=.22,location=(-.9,1.7,.92))
        o=bpy.context.object;o.data.materials.append(metal);o.pass_index=4
        cube((1.6,.12,.40),(.52,.39,.4),leather,3)
        cube((.8,2.2,1.0),(.38,.08,.56),cloth,2)
    elif family=='alley':
        for x in (-2.5,2.5):
            cube((x,.75,1.35),(.20,2.45,1.35),stone,5)
            for y in (-1.5,.1,1.7):cube((x*.92,y,.92),(.12,.12,.92),wood,6)
        cube((-.8,1.2,.36),(.65,.48,.36),wood,6)
        cube((-.8,1.2,.81),(.35,.34,.09),metal,4)
        cube((1.5,.1,.36),(.42,.36,.36),leather,3)
        cube((2.26,.9,1.46),(.04,.44,.68),cloth,2)
    elif family=='shrine':
        cube((0,2.6,.15),(2.25,.85,.15),stone,5)
        for x in (-2.05,2.05):
            bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=.18,depth=2.6,location=(x,1.6,1.3))
            o=bpy.context.object;o.data.materials.append(stone);o.pass_index=5
        cube((0,1.7,2.55),(2.25,.45,.12),wood,6)
        cube((-1.5,.45,.42),(.5,.4,.42),leather,3)
        cube((1.4,.4,.37),(.55,.5,.37),wood,6)
        cube((1.4,.4,.8),(.38,.3,.06),metal,4)
    elif family=='hall':
        cube((0,2.7,1.8),(4.4,.15,1.8),stone,5)
        for x in (-2.6,-1.7,1.7,2.6):
            bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=.20,depth=2.8,location=(x,1.2,1.4))
            o=bpy.context.object;o.data.materials.append(stone);o.pass_index=5
        cube((-.85,.65,.38),(.65,.48,.38),wood,6)
        cube((-.85,.65,.86),(.36,.34,.11),metal,4)
        cube((1.5,-.35,.28),(.44,.33,.28),leather,3)
        cube((1.45,2.48,1.4),(.38,.05,1.0),cloth,2)
    else:
        for x in (-2.4,2.4):cube((x,.9,1.1),(.14,.15,1.1),wood,6)
        cube((0,.9,2.1),(2.65,.85,.07),cloth,2)
        cube((1.05,.10,.33),(.9,.55,.33),wood,6)
        cube((1.1,.10,.74),(.43,.34,.08),metal,4)
        cube((-2.0,.4,.35),(.45,.37,.35),leather,3)
    # Abstract bust, not a scanned person. Keep actual facial claims separate.
    for loc,scale,material,index in [((0,-.55,.65),(.52,.35,.55),cloth,2),((0,-.61,1.35),(.31,.28,.40),skin,1),((0,-.89,1.35),(.065,.09,.08),skin,1),((0,-.55,.95),(.16,.15,.25),skin,1)]:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=32,radius=1,location=loc)
        o=bpy.context.object;o.scale=scale;o.data.materials.append(material);o.pass_index=index
        for p in o.data.polygons:p.use_smooth=True
    bpy.ops.mesh.primitive_torus_add(major_radius=.30,minor_radius=.035,major_segments=48,minor_segments=16,location=(.0,-.55,.97))
    o=bpy.context.object;o.data.materials.append(metal);o.pass_index=4
    cube((.65,-.70,.22),(.27,.2,.22),leather,3)
    bpy.ops.object.camera_add(location=(rng.uniform(-1.1,1.1),-6.7,rng.uniform(1.7,2.5)))
    cam=bpy.context.object;look(cam,(0,.15,.95));cam.data.lens=44;s.camera=cam
    colors=[(1.,.55,.22),(.42,.70,1.)] if family=='forge' else [(1.,.84,.63),(.65,.83,1.)]
    for loc,power,size,col in [((-2.8,-1.7,3.3),rng.uniform(420,820),2.0,colors[0]),((2.5,1.0,2.8),rng.uniform(100,300),1.3,colors[1])]:
        bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;look(o,(0,0,.8));o.data.energy=power;o.data.size=size;o.data.color=col
    name=f'{family}-{seed}';root.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(root/(name+'.blend')))
    sys.argv=['renderer','--',str(root/name),name,split,'--source-url','https://github.com/linuskemmann-bot/DeckBild','--license','CC0-1.0','--credit','DeckBild original forge/market illumination fixture','--width','256','--height','160','--samples','64','--appearance-teacher']
    runpy.run_path(str(BASE/'render-blender-pair.py'),run_name='__main__')
if __name__=='__main__':
    root=Path(sys.argv[1]).resolve();mode=sys.argv[2]
    cases=[(13401,'test','foundry'),(13402,'test','garden')]
    for seed,split,family in cases:build(root/split if mode=='development' else root,seed,split,family)
