"""Actual copied metadata/source guards and atomic registry publication."""
import unittest,json,bpy
from unittest.mock import patch
from building_creator.blender import asset_inspection as inspection
from building_creator.blender.adapters.asset_sources import _ids
from building_creator.blender.adapters.assets import registry
from building_creator.blender.adapters.environment import facts
from building_creator.core.values import digest
from building_creator.blender.adapters.restoration import value

class AssetInspectionNative(unittest.TestCase):
    def test_gate_vertex_groups_are_explicit_and_rechecked_at_publication(self):
        from test_gate_asset_motion import fixture as gate_fixture
        from building_creator.core.gate_asset_motion import KEY
        for index,kind in enumerate(('SWING','SLIDE')):
            if index:self.tearDown();self.setUp()
            value=gate_fixture(kind);geometry=value['realization'];groups=value['asset']['extensions'][KEY]['groups']
            self.obj.data.clear_geometry();self.obj.data.from_pydata(geometry['vertices'],[],geometry['faces']);self.obj.data.update()
            names=('LEFT','RIGHT') if kind=='SWING' else ('SLIDE',)
            for name in names:
                group=self.obj.vertex_groups.new(name=name);group.add([i for i,v in enumerate(groups) if v==name],1.,'REPLACE')
            s=self.scene.bc_asset_inspection;s.profile='BOUNDARY.'+kind;s.gate_left_group='LEFT';s.gate_right_group='RIGHT';s.gate_slide_group='SLIDE';bpy.context.view_layer.update();before=self.evidence()
            inspection.defaults(self.scene);p=inspection.preview(self.scene);self.assertEqual([],p['report']['reasons']);self.assertEqual(groups,p['asset'].to_dict()['extensions'][KEY]['groups']);self.assertEqual(before,self.evidence())
            first=self.obj.vertex_groups[names[0]];vertex=next(i for i,v in enumerate(groups) if v==names[0]);first.remove([vertex])
            with self.assertRaisesRegex(ValueError,'정점'):inspection.validate(self.scene,p)
            first.add([vertex],1.,'REPLACE');p=inspection.preview(self.scene);s.acknowledged=True
            with patch('building_creator.blender.adapters.thumbnails.render_thumbnail',return_value=None):registered=inspection.register_asset(self.scene)
            doc=registered.to_dict();self.assertEqual(groups,doc['extensions'][KEY]['groups']);self.assertEqual(registered,registry().get(doc['asset_id'],doc['version']));self.assertEqual(before,self.evidence())
    def setUp(self):
        self.before=_ids();self.scene=bpy.data.scenes.new('Private spatial registration test');self.previous=bpy.context.window.scene;bpy.context.window.scene=self.scene
        mesh=bpy.data.meshes.new('User asset source mesh');mesh.from_pydata([(-.5,-.4,0),(.5,-.4,0),(.5,.4,0),(-.5,.4,0),(-.5,-.4,1.8),(.5,-.4,1.8),(.5,.4,1.8),(-.5,.4,1.8)],[],[(0,3,2,1),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7)])
        self.obj=bpy.data.objects.new('User source keep',mesh);self.scene.collection.objects.link(self.obj);self.obj.location=(7.125,-3.375,.5)
        self.obj['opaque']={'keep':[2,3]};mesh['opaque_surface']={'keep':True}
        material=bpy.data.materials.new('User source copied material');material.use_nodes=True;mesh.materials.append(material)
        uv=mesh.uv_layers.new(name='User UV');self.scene.bc_settings.asset_source=self.obj;self.scene.bc_asset_inspection.profile='LIVING.VENDING_DRINK'
        bpy.context.view_layer.update()
    def tearDown(self):
        inspection.clear(self.scene);bpy.context.window.scene=self.previous
        bpy.data.batch_remove([v for ptr,v in _ids().items() if ptr not in self.before])
    def evidence(self):return digest(facts(self.obj)),tuple(map(tuple,self.obj.matrix_world)),value(dict(self.obj['opaque'].items())),value(dict(self.obj.data['opaque_surface'].items()))
    def ready(self):
        inspection.defaults(self.scene);p=inspection.preview(self.scene);self.assertEqual([],p['report']['reasons']);return p
    def test_pole_channel_mapping_is_explicit_editable_and_source_read_only(self):
        from building_creator.assets.pole_contract import KEY
        from building_creator.assets.utility_poles import CHANNELS
        s=self.scene.bc_asset_inspection;s.profile='LIVING.POLE_KR';before=self.evidence();inspection.defaults(self.scene)
        mapping=json.loads(s.pole_channels);self.assertEqual(set(CHANNELS),set(mapping));self.assertEqual(4,len(set(mapping.values())))
        bad=dict(mapping);bad['PHASE_A']=bad['TELECOM'];s.pole_channels=json.dumps(bad);p=inspection.preview(self.scene)
        self.assertTrue(p['report']['reasons']);self.assertEqual(before,self.evidence())
        s.pole_channels=json.dumps(mapping);p=inspection.preview(self.scene);self.assertEqual([],p['report']['reasons']);inspection.validate(self.scene,p)
        self.assertEqual(mapping,p['asset'].to_dict()['extensions'][KEY]['ports']);self.assertEqual(before,self.evidence())
    def test_sign_art_metadata_is_explicit_and_invalid_speed_blocks(self):
        from building_creator.assets.sign_contract import KEY
        s=self.scene.bc_asset_inspection;s.profile='LIVING.SIGN_SPEED';s.sign_rule='JP';s.sign_speed=35;before=self.evidence();inspection.defaults(self.scene)
        p=inspection.preview(self.scene);self.assertTrue(p['report']['reasons']);self.assertEqual(before,self.evidence())
        s.sign_speed=40;p=inspection.preview(self.scene);self.assertEqual([],p['report']['reasons']);inspection.validate(self.scene,p)
        self.assertEqual({'version':'1.0.0','rule':'JP','speed':40,'arrow':None},p['asset'].to_dict()['extensions'][KEY]);self.assertEqual(before,self.evidence())
    def test_readonly_inspection_exact_ID_publication_cancel_and_essential_candidate_rejection(self):
        old=self.evidence();ids=set(_ids());p=self.ready();self.assertEqual(ids,set(_ids()));self.assertEqual(old,self.evidence());inspection.validate(self.scene,p)
        inspection.clear(self.scene);self.assertEqual(ids,set(_ids()));self.assertEqual(old,self.evidence())
        p=inspection.preview(self.scene);self.scene.bc_asset_inspection.acknowledged=True
        with patch('building_creator.blender.adapters.thumbnails.render_thumbnail',return_value=None):asset=inspection.register_asset(self.scene)
        self.assertEqual(p['asset'],asset);self.assertEqual(old,self.evidence());self.assertNotIn(self.scene.as_pointer(),inspection._drafts)
        d=asset.to_dict();self.assertEqual(asset,registry().get(d['asset_id'],d['version']));self.assertEqual({t.as_pointer() for t in bpy.data.texts if t.get('bc_asset_id')==d['asset_id']},set(_ids())-ids)
        from building_creator.assets.catalog import AssetResolver,AssetRegistry
        bad=d.copy();bad['ports']=[];r=AssetRegistry();r.register(bad);q=AssetResolver(r).resolve({'semantic':bad['semantic'],'dimensions':list(self.scene.bc_asset_inspection.minimum)})
        self.assertFalse(q.ok);self.assertIn('spatial_front_access_port_required',q.reasons)
    def test_stale_actual_source_and_inputs_block_without_erasing_edits_or_assets(self):
        p=self.ready();s=self.scene.bc_asset_inspection;s.acknowledged=True;ids=set(_ids());self.obj.data.vertices[0].co.z+=.0005;self.obj.data.update();bpy.context.view_layer.update();edited=self.evidence()
        with self.assertRaisesRegex(ValueError,'원본 메시'):inspection.register_asset(self.scene)
        self.assertEqual(ids,set(_ids()));self.assertEqual(edited,self.evidence());self.assertIn(self.scene.as_pointer(),inspection._drafts)
        self.obj.data.vertices[0].co.z-=.0005;self.obj.data.update();p=inspection.preview(self.scene);s.acknowledged=True;s.minimum[0]*=.9
        with self.assertRaisesRegex(ValueError,'입력'):inspection.register_asset(self.scene)
        self.assertEqual(ids,set(_ids()))
    def test_acknowledgement_and_thumbnail_failure_restore_native_inventory_and_source(self):
        p=self.ready();ids=set(_ids());old=self.evidence()
        with self.assertRaisesRegex(ValueError,'확인'):inspection.register_asset(self.scene)
        self.scene.bc_asset_inspection.acknowledged=True
        with patch('building_creator.blender.adapters.thumbnails.render_thumbnail',side_effect=RuntimeError('Injected thumbnail failure')),self.assertRaisesRegex(RuntimeError,'Injected'):inspection.register_asset(self.scene)
        self.assertEqual(ids,set(_ids()));self.assertEqual(old,self.evidence());self.assertIn(self.scene.as_pointer(),inspection._drafts)

    def test_explicit_copy_adapter_matches_realization_without_changing_rotated_scaled_source(self):
        from building_creator.application.services.building import BuildingService
        self.obj.scale=(2,.5,1.25);self.obj.rotation_euler.z=.4;bpy.context.view_layer.update();old=self.evidence();ids=set(_ids())
        s=self.scene.bc_asset_inspection;s.adapter_mode='CUSTOM';p=self.ready();d=p['asset'].to_dict()
        self.assertEqual([1,1,1],d['adapter_transform']['scale']);self.assertEqual([1,0,0,0],d['adapter_transform']['rotation_quaternion'])
        for a,b in zip(d['anchors']+d['ports'],p['report']['anchors']+p['report']['ports']):self.assertEqual(BuildingService.compose_asset_transform(d['adapter_transform'],a['transform']),b['transform'])
        inspection.validate(self.scene,p);self.assertEqual(old,self.evidence());self.assertEqual(ids,set(_ids()))
        s.adapter_scale[0]=1.1
        with self.assertRaisesRegex(ValueError,'입력'):inspection.validate(self.scene,p)
        self.assertEqual(old,self.evidence());self.assertEqual(ids,set(_ids()))

    def test_generic_profile_persists_and_resolves_without_UI_only_contract_hint(self):
        from building_creator.assets.spatial import KEY,VERSION
        from building_creator.assets.catalog import AssetResolver,AssetRegistry
        s=self.scene.bc_asset_inspection;s.profile='PROP';p=self.ready();d=p['asset'].to_dict()
        self.assertEqual({'version':VERSION,'profile':'PROP'},d['extensions'][KEY]);old=self.evidence();r=AssetRegistry();r.register(p['asset'])
        request={'semantic':d['semantic'],'dimensions':p['report']['dimensions'],'capabilities':d['compatibility']['required_capabilities']}
        self.assertTrue(AssetResolver(r).resolve(request).ok)
        s.profile='BOUNDARY.SWING'
        with self.assertRaisesRegex(ValueError,'입력'):inspection.validate(self.scene,p)
        s.profile='PROP';s.acknowledged=True
        with patch('building_creator.blender.adapters.thumbnails.render_thumbnail',return_value=None):registered=inspection.register_asset(self.scene)
        self.assertEqual(d,registered.to_dict());self.assertEqual(old,self.evidence())
