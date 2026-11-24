"""Versioned observation must detect edits without dependency-graph invalidation."""
from pathlib import Path
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'src'))
import bpy
from building_creator.blender.observation import fingerprint
from building_creator.blender.adapters.execution import object_facts,load_blueprint,text_for
from building_creator.core.values import digest
from building_creator.profiles.authoring import create_blueprint

class ObservationTests(unittest.TestCase):
    def setUp(self):
        mesh=bpy.data.meshes.new('Observation');mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)])
        self.obj=bpy.data.objects.new('Observation',mesh);bpy.context.scene.collection.objects.link(self.obj)
        self.obj['bc_observation_version']=2
    def changed(self,edit):
        before=fingerprint(self.obj);edit();self.assertNotEqual(before,fingerprint(self.obj))
    def test_coordinate_topology_uv_color_and_modifier_changes(self):
        self.changed(lambda:setattr(self.obj.data.vertices[0].co,'z',.1))
        uv=self.obj.data.uv_layers.new();self.changed(lambda:setattr(uv.data[0],'uv',(.2,.4)))
        self.changed(lambda:setattr(self.obj.data.polygons[0],'use_smooth',True))
        bevel=self.obj.modifiers.new('Bevel','BEVEL');self.changed(lambda:setattr(bevel,'width',.8))
        mat=bpy.data.materials.new('Observation material');mat.use_nodes=True;self.obj.data.materials.append(mat)
        shader=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
        self.changed(lambda:setattr(shader.inputs['Roughness'],'default_value',.22))
    def test_legacy_compatibility_and_future_block(self):
        del self.obj['bc_observation_version'];self.assertEqual(digest(object_facts(self.obj)),fingerprint(self.obj))
        self.obj['bc_observation_version']=999
        with self.assertRaises(ValueError):fingerprint(self.obj)
    def test_document_cache_observes_external_text_change(self):
        bp=create_blueprint('HOUSE');text=bpy.data.texts.new('Observation BP')
        text['bc_building_id']=bp.building_id;text['bc_role']='blueprint';text.from_string(bp.dumps())
        cached=load_blueprint(bp.building_id)
        changed=bp.edited(lambda d:d['parameters'].update({'site.width':20}))
        text.from_string(changed.dumps());self.assertEqual(changed.hash,load_blueprint(bp.building_id).hash)
        self.assertEqual(bp.hash,cached.hash)

    def test_bulk_rna_access_reads_identical_semantic_fields(self):
        from building_creator.blender.observation import semantic_values,_presentation,_node_presentation
        bevel=self.obj.modifiers.new('Read all settings','BEVEL');bevel.width=.28
        material=bpy.data.materials.new('Array settings');material.use_nodes=True
        mapping=material.node_tree.nodes.new('ShaderNodeMapping')
        for value in (bevel,mapping):
            is_node=isinstance(value,bpy.types.Node);expected={}
            for p in value.bl_rna.properties:
                if (p.identifier in _presentation or (is_node and p.identifier in _node_presentation) or
                    p.is_readonly or p.type not in ('BOOLEAN','INT','FLOAT','STRING','ENUM')):continue
                item=getattr(value,p.identifier)
                expected[p.identifier]=list(item) if getattr(p,'is_array',False) else sorted(item) if isinstance(item,set) else item
            self.assertEqual(expected,semantic_values(value))
        bevel.show_viewport=False
        self.assertFalse(semantic_values(bevel)['show_viewport'])

    def test_environment_header_keeps_exact_immutable_matrix_and_modifier_state(self):
        from building_creator.blender.environment_observations import header
        bpy.context.view_layer.update();before=header(self.obj)
        self.obj.location.x=1e-8;bpy.context.view_layer.update()
        self.assertNotEqual(before,header(self.obj),'Sub-micrometre edits must not be rounded away')
        original=header(self.obj);self.obj.location.x=2;bpy.context.view_layer.update()
        self.assertNotEqual(original,header(self.obj))
        bevel=self.obj.modifiers.new('Header settings','BEVEL');old=header(self.obj)
        bevel.show_render=False;self.assertNotEqual(old,header(self.obj))

    def test_matrix_header_does_not_lose_previously_detected_float32_edits(self):
        import struct
        from mathutils import Matrix
        from building_creator.blender.environment_observations import header
        for value in (1.,10.,100.,1000.,1000000.):
            bits=struct.unpack('I',struct.pack('f',value))[0]
            for steps in (1,2,4):
                changed=struct.unpack('f',struct.pack('I',bits+steps))[0]
                a=Matrix.Translation((value,0,0));b=Matrix.Translation((changed,0,0))
                self.obj.matrix_world=a;before=header(self.obj)
                self.obj.matrix_world=b;after=header(self.obj)
                if round(value,6)!=round(changed,6):
                    self.assertNotEqual(before,after,(value,changed))

if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ObservationTests))
    if not result.wasSuccessful():raise SystemExit(1)
