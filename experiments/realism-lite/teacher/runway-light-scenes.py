"""New procedural training and holdout material families, CC0.
Fixed geometry per render pair; only the trusted existing teacher changes transport.
"""
import random,math,runpy,sys
from pathlib import Path
import bpy
from mathutils import Vector
BASE=Path(__file__).resolve().parent
R=runpy.run_path(str(BASE/'render-loss-holdout.py'))
def mat(name,color,rough,metal,noise,bump,kind):
    m=R['material'](name,color,rough,metal,pattern=noise)
    nodes=m.node_tree.nodes;links=m.node_tree.links;p=nodes.get('Principled BSDF')
    coords=nodes.new('ShaderNodeTexCoord');tex=nodes.new('ShaderNodeTexNoise')
    tex.inputs['Scale'].default_value=noise;tex.inputs['Detail'].default_value=3
    links.new(coords.outputs['Generated'],tex.inputs['Vector'])
    if kind=='woven':
        wave=nodes.new('ShaderNodeTexWave');wave.wave_type='BANDS';wave.bands_direction='X';wave.inputs['Scale'].default_value=noise
        links.new(coords.outputs['Generated'],wave.inputs['Vector']);source=wave.outputs['Color']
    else:source=tex.outputs['Fac']
    b=nodes.new('ShaderNodeBump');b.inputs['Strength'].default_value=bump;b.inputs['Distance'].default_value=.035
    links.new(source,b.inputs['Height']);links.new(b.outputs['Normal'],p.inputs['Normal'])
    return m
def cube(loc,scale,material,index):
    bpy.ops.mesh.primitive_cube_add(size=2,location=loc);o=bpy.context.object;o.scale=scale
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    bevel=o.modifiers.new('Edges','BEVEL');bevel.width=.08;bevel.segments=4;o.modifiers.new('Normals','WEIGHTED_NORMAL')
    o.data.materials.append(material);o.pass_index=index;return o
def make(root,seed,split,family):
    rng=random.Random(seed);bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene;s.view_layers[0].name='ViewLayer'
    s.world=bpy.data.worlds.new('World');s.world.use_nodes=True
    s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=rng.uniform(.035,.18)
    colors=[(.46,.22,.12),(.08,.27,.12),(.27,.12,.055),(.45,.49,.53),(.17,.20,.22)]
    colors=[tuple(min(.95,max(.015,v*rng.uniform(.70,1.30))) for v in c) for c in colors]
    mats=[mat('Skin tone proxy',colors[0],.46,0,22,.12,'noise'),
          mat('Woven cloth',colors[1],.86,0,56,.48,'woven'),
          mat('Leather grain',colors[2],.59,0,34,.40,'noise'),
          mat('Brushed metal',colors[3],.24,.92,48,.20,'woven'),
          mat('Stone floor',colors[4],.77,0,18,.38,'noise')]
    cube((0,0,-.12),(4.5,3.8,.12),mats[4],5)
    if family=='alcove':
        cube((0,2.5,1.5),(4.4,.15,1.5),mats[4],5)
        cube((-3.4,.5,1.4),(.16,2,1.4),mats[4],5)
        cube((2.1,1.1,.24),(.72,.65,.24),mats[4],5)
    elif family=='vault':
        cube((0,2.1,1.3),(3.8,.18,1.3),mats[4],5)
        for x in (-2.5,2.5):cube((x,.4,1.2),(.30,.50,1.2),mats[4],5)
        cube((.25,1.5,.18),(.7,.5,.18),mats[4],5)
    elif family=='atrium':
        for x in (-2.4,0,2.4):cube((x,2.2,1.05),(.22,.25,1.05),mats[4],5)
        cube((0,2.2,2.2),(3.3,.28,.16),mats[4],5)
        cube((-.8,.6,.22),(.7,.5,.22),mats[4],5)
    elif family=='workbench':
        cube((0,1.8,.4),(2.6,.6,.4),mats[4],5)
        cube((-2.3,.2,.6),(.2,1.1,.6),mats[4],5)
    elif family=='stairs':
        for j in range(3):cube((1.85,1.7-j*.65,.18*(j+1)),(.95,.33,.18*(j+1)),mats[4],5)
        cube((-2.2,1.4,.8),(.35,.38,.8),mats[4],5)
    elif family=='gallery':
        cube((0,2.4,1.3),(3.9,.18,1.3),mats[4],5)
        for x in (-2.8,2.8):cube((x,.2,1.0),(.35,.8,1.0),mats[4],5)
    elif family=='bridge':
        cube((0,1.4,.15),(2.8,.65,.15),mats[4],5)
        for x in (-2.7,2.7):cube((x,1.4,.7),(.2,.8,.7),mats[4],5)
    elif family=='rotunda':
        for x in (-2.4,0,2.4):cube((x,2.4,.95),(.26,.26,.95),mats[4],5)
        cube((0,2.4,2.0),(3.3,.22,.14),mats[4],5)
    elif family=='terrace':
        cube((0,1.9,.45),(3.5,.20,.45),mats[4],5)
        cube((-2.5,-.4,.24),(.64,.8,.24),mats[4],5)
    else:
        # Distinct geometry arrangement: steps and two offset columns.
        cube((-2.0,1.2,.22),(1.2,1.0,.22),mats[4],5)
        cube((2.6,1.9,.6),(.4,.45,.6),mats[4],5)
        cube((-2.9,2.1,.9),(.33,.4,.9),mats[4],5)
    poses=[(-1.75,-.30,.64),(-.58,.35,.55),(.6,-.30,.59),(1.85,.40,.65)]
    if family=='vault':poses=[(-1.5,.1,.85),(-.45,-.5,.5),(.7,.35,.6),(1.85,-.35,.8)]
    if family=='atrium':poses=[(-1.6,.35,.8),(-.5,-.4,.55),(.8,.3,.7),(1.6,-.4,.6)]
    if family=='workbench':poses=[(-1.7,-.6,.65),(-.5,.4,.55),(.7,-.45,.6),(1.9,.45,.75)]
    if family=='stairs':poses=[(-1.6,-.35,.8),(-.6,.4,.6),(.5,-.5,.6),(1.85,.1,.78)]
    if family=='gallery':poses=[(-1.6,-.5,.65),(-.4,.4,.6),(.6,-.3,.65),(1.6,.6,.75)]
    if family=='bridge':poses=[(-1.55,1.4,.95),(-.5,-.4,.55),(.8,1.4,.85),(1.65,-.4,.6)]
    if family=='rotunda':poses=[(-1.6,.2,.7),(-.6,-.6,.55),(.8,.3,.65),(1.6,-.35,.8)]
    if family=='terrace':poses=[(-1.7,-.3,.88),(-.6,.4,.55),(.5,-.6,.62),(1.85,.3,.8)]
    if family=='courtyard':poses=[(-1.8,.7,1.02),(-.75,-.65,.55),(.5,.4,.61),(1.65,-.25,.67)]
    for i,loc in enumerate(poses):
        if i==0:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=32,radius=.55,location=loc);o=bpy.context.object;o.scale=(.82,.9,1.12)
            for f in o.data.polygons:f.use_smooth=True
        elif i==1:
            bpy.ops.mesh.primitive_torus_add(major_radius=.36,minor_radius=.17,major_segments=48,minor_segments=20,location=loc);o=bpy.context.object;o.rotation_euler.x=1.0
            for f in o.data.polygons:f.use_smooth=True
        elif i==2:
            cube(loc,(.43,.42,.53),mats[i],i+1);continue
        else:
            bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=24,radius=.53,location=loc);o=bpy.context.object;o.scale=(.95,.72,1.15)
            for f in o.data.polygons:f.use_smooth=True
        o.data.materials.append(mats[i]);o.pass_index=i+1
    bpy.ops.object.camera_add(location=(rng.uniform(-1.5,1.5),-7.5,rng.uniform(2.0,3.5)))
    cam=bpy.context.object;R['look'](cam,(0,.15,.65));cam.data.type='PERSP';cam.data.lens=rng.uniform(38,52);s.camera=cam
    for loc,power,size,col in [((-3,-2,4.0),rng.uniform(500,950),2.3,(1.,.79,.58)),((2.7,.8,3.2),rng.uniform(90,310),1.2,(.65,.82,1.))]:
        bpy.ops.object.light_add(type='AREA',location=loc);o=bpy.context.object;R['look'](o,(0,0,.7));o.data.energy=power;o.data.size=size;o.data.color=col
    if family=='vault':
        s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.06
        for o in s.objects:
            if o.type=='LIGHT':o.data.energy*=.55
    if family=='stairs':
        for o in s.objects:
            if o.type=='LIGHT':o.data.energy*=.5
    if family=='bridge':
        for o in s.objects:
            if o.type=='LIGHT':o.data.energy*=.72
    name=f'{family}-{seed}';root.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(root/(name+'.blend')))
    sys.argv=['renderer','--',str(root/name),name,split,'--source-url','https://github.com/linuskemmann-bot/DeckBild','--license','CC0-1.0','--credit','DeckBild procedural material and textured lighting fixture','--width','256','--height','160','--samples','48','--appearance-teacher']
    runpy.run_path(str(BASE/'render-light-factorial.py'),run_name='__main__')
if __name__=='__main__':
    root=Path(sys.argv[1]).resolve();mode=sys.argv[2]
    cases=[(23101,'train','workbench'),(23102,'train','alcove'),(23103,'train','stairs')] if mode=='train' else [(23201,'validation','rotunda'),(23202,'validation','rotunda')] if mode=='validation' else [(23301,'test','terrace'),(23302,'test','terrace')]
    for seed,split,family in cases:make(root/split,seed,split,family)
