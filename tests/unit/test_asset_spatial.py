import unittest,sys
from copy import deepcopy
from building_creator.assets.catalog import Asset,AssetRegistry,AssetResolver
from building_creator.assets.spatial import inspect,requirements,template,transform
from building_creator.core.values import Transform,digest,stable_id

class AssetSpatialTests(unittest.TestCase):
    def test_builtin_contracts_keep_existing_exact_bindings(self):
        from building_creator.assets.living import registry as living,PROFILES,resolve
        from building_creator.assets.fence_kits import registry as fences
        from building_creator.assets.utility_wires import registry as wires
        for registry in (living(),fences(),wires()):
            for a in registry.all():self.assertEqual([],requirements(a.to_dict()),a.to_dict()['semantic'])
        for k in PROFILES:self.assertEqual('EXACT',resolve(k)['binding']['binding_mode'])
        self.assertNotIn('bpy',sys.modules)

    def test_incomplete_registered_asset_excluded_with_reasons_without_changing_record(self):
        from building_creator.assets.living import registry
        d=next(a.to_dict() for a in registry().all() if a.to_dict()['semantic']=='LIVING.VENDING_DRINK');d['ports']=[];d['clearance']=[]
        d['extensions']['opaque.test']={'keep':[1,2,3]};a=Asset.from_dict(d);before=a.payload;r=AssetRegistry();r.register(a,owner='user');resolver=AssetResolver(r)
        for binding in (None,{'asset_id':d['asset_id'],'asset_version':d['version'],'content_hash':d['content_hash'],'binding_mode':'EXACT'}):
            q=resolver.resolve({'semantic':d['semantic'],'dimensions':[1,.78,1.85]},binding=binding)
            self.assertFalse(q.ok);self.assertIn('spatial_front_access_port_required',q.reasons);self.assertIn('spatial_front_clearance_required',q.reasons)
        self.assertEqual(before,a.payload);self.assertEqual(d,a.to_dict())

    def test_actual_copied_geometry_ground_and_size_are_candidate_constraints(self):
        from building_creator.assets.living import registry
        d=next(a.to_dict() for a in registry().all() if a.to_dict()['semantic']=='LIVING.VENDING_DRINK')
        d['extensions']['org.buildingcreator.geometry']={'vertices':[[-.5,-.39,.2],[.5,.39,2.05]],'faces':[]}
        d['adapter_transform']=Transform(space='ASSET').to_dict();r=AssetRegistry();r.register(d)
        q=AssetResolver(r).resolve({'semantic':d['semantic'],'dimensions':[1,.78,1.85]})
        self.assertFalse(q.ok);self.assertIn('spatial_geometry_ground_origin',q.reasons)
        d['adapter_transform']['position'][2]=-.2;d['anchors'][0]['transform']['position'][2]=.2;r=AssetRegistry();r.register(d)
        self.assertTrue(AssetResolver(r).resolve({'semantic':d['semantic'],'dimensions':[1,.78,1.85]}).ok)
        d['adapter_transform']['scale'][0]=2;r=AssetRegistry();r.register(d)
        q=AssetResolver(r).resolve({'semantic':d['semantic'],'dimensions':[1,.78,1.85]});self.assertIn('spatial_geometry_size_range',q.reasons)

    def test_explicit_templates_preserve_stable_member_ids_and_required_clearance(self):
        aid=stable_id('ast','spatial-template-test')
        for semantic in ('FIXTURE.CUSTOM','BOUNDARY.PANEL','BOUNDARY.SWING','BOUNDARY.SLIDE','LIVING.VENDING_DRINK','LIVING.POLE_KR'):
            d=template(aid,semantic,[2,1,3]);self.assertEqual(d,template(aid,semantic,[2,1,3]))
            value={'semantic':semantic,**d,'compatibility':{'size_range':d['size_range']}}
            self.assertEqual([],requirements(value,'PROP' if semantic=='FIXTURE.CUSTOM' else None),semantic)
            if semantic=='BOUNDARY.SWING':
                broken=deepcopy(value);broken['clearance']=[c for c in broken['clearance'] if c['purpose']!='ACCESS'];self.assertIn('spatial_gate_passage_required',requirements(broken))
            if semantic=='LIVING.POLE_KR':
                broken=deepcopy(value);broken['ports']=broken['ports'][:3];self.assertIn('spatial_power_telecom_ports_required',requirements(broken))
        linear=template(aid,'BOUNDARY.PANEL',[2,1,3]);linear.update(semantic='BOUNDARY.PANEL',compatibility={'size_range':linear['size_range']});linear['ports'][0]['direction']=[1,0,0]
        self.assertIn('spatial_linear_port_direction',requirements(linear))

    def test_adapter_rotation_scale_and_report_are_observational(self):
        t=Transform((1,2,3),(2**-.5,0,0,2**-.5),(2,3,4),space='ASSET').to_dict()
        p=transform(t,[1,0,0]);self.assertAlmostEqual(1,p[0]);self.assertAlmostEqual(4,p[1]);self.assertAlmostEqual(3,p[2])
        from building_creator.assets.living import registry
        d=next(a.to_dict() for a in registry().all() if a.to_dict()['semantic']=='LIVING.BENCH');before=digest(d)
        report=inspect(d);self.assertEqual(before,digest(d));self.assertIsNone(report['dimensions']);self.assertEqual([],report['reasons'])

    def test_report_uses_same_adapter_anchor_port_and_clearance_projection_as_building(self):
        from building_creator.application.services.building import BuildingService
        from building_creator.core.semantic.spatial import clearance_bounds
        from building_creator.assets.living import registry
        d=next(a.to_dict() for a in registry().all() if a.to_dict()['semantic']=='LIVING.VENDING_DRINK')
        d['adapter_transform']=Transform((2,3,4),(2**-.5,0,0,2**-.5),(2,3,4),space='ASSET').to_dict();before=digest(d);r=inspect(d)
        for src,actual in zip(d['anchors']+d['ports'],r['anchors']+r['ports']):self.assertEqual(BuildingService.compose_asset_transform(d['adapter_transform'],src['transform']),actual['transform'])
        self.assertAlmostEqual(1,r['ports'][0]['direction'][0]);self.assertAlmostEqual(0,r['ports'][0]['direction'][1],places=12)
        low,high=clearance_bounds({'transform':d['adapter_transform']},d['clearance'][0]);c=r['clearance'][0]
        self.assertEqual([high[i]-low[i] for i in range(3)],c['dimensions']);self.assertEqual(before,digest(d))

    def test_persisted_generic_profile_and_future_conditions_are_fail_closed_without_migration(self):
        from building_creator.assets.spatial import KEY,VERSION
        from building_creator.assets.living import registry
        d=next(a.to_dict() for a in registry().all() if a.to_dict()['semantic']=='LIVING.BENCH');d['semantic']='FIXTURE.CUSTOM';d['anchors']=[]
        legacy=Asset.from_dict(d);r=AssetRegistry();r.register(legacy)
        request={'semantic':d['semantic'],'dimensions':[1.8,.65,.95]};self.assertTrue(AssetResolver(r).resolve(request).ok)
        self.assertEqual(d,legacy.to_dict())
        d['extensions'][KEY]={'version':VERSION,'profile':'PROP'};r=AssetRegistry();a=r.register(d);raw=a.payload;q=AssetResolver(r).resolve(request)
        self.assertFalse(q.ok);self.assertIn('spatial_ground_anchor_required',q.reasons);self.assertEqual(raw,a.payload)
        d['extensions'][KEY]={'version':'2.0.0','profile':'PROP','opaque':{'preserve':True}};r=AssetRegistry();a=r.register(d);q=AssetResolver(r).resolve(request)
        self.assertFalse(q.ok);self.assertIn('spatial_contract_version',q.reasons);self.assertEqual(d,a.to_dict())
        d['semantic']='LIVING.VENDING_DRINK';d['extensions'][KEY]={'version':VERSION,'profile':'PROP'};self.assertIn('spatial_contract_profile_conflict',inspect(d)['reasons'])
