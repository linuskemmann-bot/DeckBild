"""Self-contained Blender integration fixture, NOT photorealistic training data."""
import runpy
import sys
from pathlib import Path
import bpy
from mathutils import Vector

def material(name,color,roughness):
    m=bpy.data.materials.new(name);m.use_nodes=True
    p=m.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value=(*color,1)
    p.inputs['Roughness'].default_value=roughness
    return m

def main():
    root=Path(sys.argv[1]).resolve();root.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene
    s.view_layers[0].name='ViewLayer'
    s.world=bpy.data.worlds.new('Fixture world');s.world.use_nodes=True
    s.world.node_tree.nodes['Background'].inputs['Strength'].default_value=.15
    def box(name,loc,scale,mat,index):
        bpy.ops.mesh.primitive_cube_add(size=2,location=loc)
        o=bpy.context.object;o.name=name;o.scale=scale;o.data.materials.append(mat);o.pass_index=index
    floor=material('Floor',(.55,.45,.32),.75)
    wall=material('Red wall',(.55,.08,.04),.85)
    skin=material('Skin-color proxy',(.55,.28,.16),.5)
    box('Floor',(0,0,-.1),(4,4,.1),floor,1)
    box('Wall',(0,1.3,1.2),(3,.1,1.2),wall,2)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=.75,location=(0,0,.75))
    o=bpy.context.object;o.data.materials.append(skin);o.pass_index=3
    for polygon in o.data.polygons: polygon.use_smooth=True
    bpy.ops.object.camera_add(location=(3,-5,2.4))
    c=bpy.context.object;c.rotation_euler=(Vector((0,0,.8))-c.location).to_track_quat('-Z','Y').to_euler();c.data.lens=48;s.camera=c
    bpy.ops.object.light_add(type='AREA',location=(-2,-2,4))
    l=bpy.context.object;l.rotation_euler=(Vector((0,0,.8))-l.location).to_track_quat('-Z','Y').to_euler();l.data.energy=650;l.data.shape='DISK';l.data.size=2
    bpy.ops.wm.save_as_mainfile(filepath=str(root/'fixture.blend'))
    renderer=Path(__file__).with_name('render-blender-pair.py')
    sys.argv=[str(renderer),'--',str(root/'pair'),'synthetic-ci-fixture','train','--source-url','https://github.com/linuskemmann-bot/DeckBild','--license','CC0-1.0','--credit','DeckBild original test fixture','--width','96','--height','64','--samples','32']
    runpy.run_path(str(renderer),run_name='__main__')

if __name__=='__main__':main()
