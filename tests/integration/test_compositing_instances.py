"""Actual native instance/GN capture and explicit shared-prototype refusal."""
from pathlib import Path
import os,time,unittest
import bpy
from test_compositing_capture import fixture
from building_creator.blender.compositor_capture import Capture,source_facts
from building_creator.blender.compositor_sources import dependencies
from building_creator.blender.compositor_worker import capture
from building_creator.core.values import digest
from building_creator.blender.village_runtime import inventory


def instance_fixture():
    sc,vfx=fixture()
    for obj in list(vfx.objects):bpy.data.objects.remove(obj,do_unlink=True)
    wall=next(o for o in sc.objects if o.type=='MESH');prototype=bpy.data.collections.new('Native source prototype');obj=bpy.data.objects.new('Native source object',wall.data.copy());prototype.objects.link(obj);obj.scale=(.1,.1,.1);obj.location.y=-.2
    roots=[]
    for x in (-1.,1.):
        root=bpy.data.objects.new('Native collection instance',None);root.instance_type='COLLECTION';root.instance_collection=prototype;root.location.x=x;sc.collection.objects.link(root);roots.append(root)
    geo=bpy.data.objects.new('Geometry Nodes surface',obj.data.copy());sc.collection.objects.link(geo);geo.scale=(.05,.05,.05);geo.location.y=-.1
    group=bpy.data.node_groups.new('Explicit GN material contract','GeometryNodeTree');group.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');group.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry');inp=group.nodes.new('NodeGroupInput');out=group.nodes.new('NodeGroupOutput');assign=group.nodes.new('GeometryNodeSetMaterial');assign.inputs['Material'].default_value=wall.data.materials[0];group.links.new(inp.outputs['Geometry'],assign.inputs['Geometry']);group.links.new(assign.outputs['Geometry'],out.inputs['Geometry']);modifier=geo.modifiers.new('Native GN capture','NODES');modifier.node_group=group
    sc.view_layers[0].update();return sc,vfx,prototype,obj,roots,geo


class CompositorInstancesNative(unittest.TestCase):
    def test_native_instances_and_gn_are_preserved_and_all_background_transmits_one(self):
        sc,vfx,collection,prototype,roots,geo=instance_fixture();layer=sc.view_layers[0];objects=dependencies(sc.objects);self.assertIn(prototype,objects);before=digest(source_facts(sc,vfx,layer));mat=prototype.material_slots[0].material;group=geo.modifiers[0].node_group;job=Capture(sc,vfx,layer,directory=Path(os.environ['BC_COMPOSITOR_EVIDENCE']))
        try:
            deadline=time.monotonic()+180
            while job.poll() is None:
                if time.monotonic()>deadline:self.fail('Private instance capture timeout')
                time.sleep(.1)
            refs,receipt=job.result();self.assertEqual(before,digest(source_facts(sc,vfx,layer)));self.assertEqual(mat,prototype.material_slots[0].material);self.assertEqual(group,geo.modifiers[0].node_group)
            image=next(im for im in job.images if im['bc_compositor_image_id']==refs['TRANSMITTANCE']['image_id']);values=list(image.pixels)
            self.assertTrue(values);self.assertTrue(all(v==1. for i,v in enumerate(values) if i%4!=3));self.assertEqual([1.,1.],receipt['transmittance_range'])
        finally:job.cancel()

    def test_prototype_shared_by_background_and_vfx_is_blocked_before_render_or_allocation(self):
        sc,vfx,collection,prototype,roots,geo=instance_fixture();fx=bpy.data.objects.new('Explicit VFX shared instance',None);fx.instance_type='COLLECTION';fx.instance_collection=collection;vfx.objects.link(fx);sc.view_layers[0].update();before=inventory();facts=digest(source_facts(sc,vfx,sc.view_layers[0]))
        with self.assertRaisesRegex(ValueError,'같은 실제 형상 소스'):capture(sc,vfx,sc.view_layers[0].name,Path(os.environ['BC_COMPOSITOR_EVIDENCE'])/'blocked-shared-prototype')
        self.assertEqual(before,inventory());self.assertEqual(facts,digest(source_facts(sc,vfx,sc.view_layers[0])))
