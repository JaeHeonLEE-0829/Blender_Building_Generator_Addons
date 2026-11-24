import math,json,sys,subprocess,unittest
from copy import deepcopy
from pathlib import Path
from building_creator.generators.districts import industrial,industrial_buildings
from building_creator.core.yards import patches
from building_creator.core.industrial_clearance import KEY,zones
from building_creator.application.commands.yards import propose
from building_creator.core.environment import EnvironmentDocument


class IndustrialUseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.env,cls.city,cls.blueprints=industrial_buildings(industrial(size=256),factory_offset=10.)

    def source(self):
        e,c=self.env,self.city;pid,p=next(iter(e.data['parcels'].items()));y=patches(p.get('yard'))[0];sid=next(k for k,v in e.data['sites'].items() if v.get('parcel_id')==pid);f=next(f for f in e.data['fences'].values() if f.get('parcel_id')==pid)
        lo,hi=min(v[0] for v in y['polygon']),max(v[0] for v in y['polygon']);front=min(v[1] for v in y['polygon'])
        from building_creator.assets.industrial_vehicle import resolve,KIND
        base={'version':'1.0.0','vehicle_kind':KIND,'asset_binding':resolve()['binding'],'turn_center':[0,0],'turn_radius':8.,'loading_center':[0,0],'loading_length':10.,'loading_width':4.,'loading_yaw':math.pi/2};radius=zones(base)['outer_radius']
        settings={k:v for k,v in base.items() if k not in ('version','vehicle_kind','asset_binding')};settings.update(site_id=sid,gate_id=f['gate']['gate_id'],turn_center=[lo+radius+.5,front+radius+.5],loading_center=[hi-2.5,front+radius+.5])
        return e,c,pid,y,settings

    def created(self):
        e,c,pid,y,settings=self.source();q=propose(e,c,pid,'SERVICE',yard_id=y['yard_id'],industrial=settings);self.assertFalse(q['blocked']);return e,c,pid,y,settings,q

    def test_new_draft_factory_offset_and_wire_repetition_preserve_original_assets(self):
        from building_creator.core.utility_connections import layout
        old=industrial(size=192);new=industrial(size=256)
        old_poles=[p for p in old.data['facilities'].values() if p['asset_kind'].startswith('POLE_')]
        new_poles=[p for p in new.data['facilities'].values() if p['asset_kind'].startswith('POLE_')]
        self.assertEqual(sorted([v*192 for v in (-.42,-.14,.14,.42)]),sorted(p['position'][0] for p in old_poles))
        self.assertEqual(4,len(old_poles));self.assertEqual(5,len(new_poles));self.assertEqual(4,len(new.data['utility_spans']))
        for span in new.data['utility_spans'].values():
            for curve in layout(new.data,span):self.assertLessEqual(math.dist(curve['points'][0][:2],curve['points'][-1][:2]),curve['asset']['size_range']['max'][0]);self.assertEqual(33,len(curve['points']))
        self.assertTrue(all(p['position'][1]==.24*256+10. for p in self.city.data['placements'].values()))
        for offset in (float('nan'),-1.,41.):
            with self.assertRaises(ValueError):industrial_buildings(new,factory_offset=offset)

    def test_ordinary_yard_authority_exact_support_refs_and_only_selected_mesh_changes(self):
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.core.environment import latest_version
        e,c,pid,y,s,q=self.created();d=q['environment'];self.assertEqual(latest_version(e.data['version'],'1.43.0'),d.data['version']);self.assertFalse(d.read_only);self.assertEqual(c.dumps(),q['city'].dumps());selected=next(v for v in patches(d.data['parcels'][pid]['yard']) if v['yard_id']==y['yard_id']);self.assertEqual(s['site_id'],selected['extensions'][KEY]['site_id'])
        old=deepcopy(selected);old['extensions'].pop(KEY);self.assertEqual(y,old)
        for name in e.data:
            if name not in ('revision','version','parcels'):self.assertEqual(e.data[name],d.data[name],name)
        for oid,p in e.data['parcels'].items():
            if oid!=pid:self.assertEqual(p,d.data['parcels'][oid])
        a=EnvironmentGenerator(_development_regions=('INDUSTRIAL',)).generate(e);b=EnvironmentGenerator(_development_regions=('INDUSTRIAL',)).generate(d);changed=[p for p in b.components if p.hash!=a.by_id[p.component_id].hash];self.assertEqual(['yard:'+y['yard_id']],[p.component['semantic'] for p in changed]);g=changed[0].payload['geometry'];self.assertTrue(g['industrial_paint_start']);self.assertIn('marking',g['materials']);self.assertEqual(len(g['faces']),len(g['face_materials']))

    def test_invalid_use_locks_missing_references_duplicate_and_too_small_legacy_yard_block(self):
        e,c,pid,y,s,q=self.created();raw=e.dumps()
        for update in ({'turn_radius':7.9},{'loading_center':s['turn_center']},{'site_id':'missing'},{'gate_id':'missing'},{'turn_center':[0,0]}):
            with self.assertRaises(ValueError):propose(e,c,pid,'SERVICE',yard_id=y['yard_id'],industrial={**s,**update})
        f=next(k for k,v in e.data['fences'].items() if v.get('parcel_id')==pid);locked=e.edited(lambda x:x['fences'][f].update(locked=True))
        with self.assertRaisesRegex(ValueError,'잠금|보호'):propose(locked,c,pid,'SERVICE',yard_id=y['yard_id'],industrial=s)
        with self.assertRaisesRegex(ValueError,'변경이 없습니다'):propose(q['environment'],c,pid,'SERVICE',yard_id=y['yard_id'],industrial=s)
        self.assertEqual(raw,e.dumps())
        old,old_city,_=industrial_buildings(industrial(size=192));old_pid,p=next(iter(old.data['parcels'].items()));old_y=patches(p['yard'])[0]
        from building_creator.core.industrial_clearance import validate_yard
        value=next(v for v in patches(q['environment'].data['parcels'][pid]['yard']) if v['yard_id']==y['yard_id'])['extensions'][KEY]
        # The original 192m template is retained, not squeezed to make a truck fit.
        center=[sum(v[i] for v in old_y['polygon'])/len(old_y['polygon']) for i in (0,1)]
        with self.assertRaisesRegex(ValueError,'회전'):validate_yard(old_y,{**value,'turn_center':center})

    def test_old_reader_unknown_data_and_explicit_reservation_removal_preserve_original_yard(self):
        e,c,pid,y,s,q=self.created();d=q['environment'];raw=d.dumps();archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.293.zip';code='import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s'
        run=subprocess.run([sys.executable,'-c',code,str(archive)],input=raw,text=True,encoding='utf8',capture_output=True);self.assertEqual(0,run.returncode,run.stderr)
        from building_creator.core.environment import latest_version
        new=propose(d,c,pid,'CLEAR_SERVICE',yard_id=y['yard_id'])['environment'];self.assertEqual(e.data['parcels'],new.data['parcels']);self.assertEqual(latest_version(e.data['version'],'1.43.0'),new.data['version'])
        def unknown(x):next(v for v in patches(x['parcels'][pid]['yard']) if v['yard_id']==y['yard_id'])['extensions'][KEY]['future']={'opaque':s['site_id']}
        future=d.edited(unknown);modified=propose(future,c,pid,'SERVICE',yard_id=y['yard_id'],industrial={**s,'loading_yaw':s['loading_yaw']+.01})['environment'];use=next(v for v in patches(modified.data['parcels'][pid]['yard']) if v['yard_id']==y['yard_id'])['extensions'][KEY];self.assertEqual({'opaque':s['site_id']},use['future'])
        with self.assertRaisesRegex(ValueError,'미지'):propose(future,c,pid,'CLEAR_SERVICE',yard_id=y['yard_id'])

    def test_missing_asset_binding_and_protected_use_record_are_never_replaced(self):
        e,c,pid,y,s,q=self.created();d=q['environment'];raw=d.dumps()
        def changed(x,key,value):next(v for v in patches(x['parcels'][pid]['yard']) if v['yard_id']==y['yard_id'])['extensions'][KEY][key]=value
        with self.assertRaisesRegex(ValueError,'바인딩'):d.edited(lambda x:changed(x,'asset_binding',{}))
        for flag in ('locked','detached','user_modified','overrides'):
            locked=d.edited(lambda x:changed(x,flag,{'preserve':[4]} if flag=='overrides' else True));before=locked.dumps()
            for mode in ('SERVICE','CLEAR_SERVICE'):
                with self.assertRaisesRegex(ValueError,'잠금|보호|수정|분리'):propose(locked,c,pid,mode,yard_id=y['yard_id'],industrial={**s,'loading_yaw':s['loading_yaw']+.01})
            self.assertEqual(before,locked.dumps())
        self.assertEqual(raw,d.dumps())

    def test_group_and_independent_bundle_keep_vehicle_asset_and_map_actual_gate_site_only(self):
        from building_creator.application.commands.village import group_existing,capture,merge
        e,c,pid,y,s,q=self.created();d=q['environment'];grouped,town,vid=group_existing(d,c,'Industrial use',_development_regions=('INDUSTRIAL',));bundle=capture(grouped,town,vid,{v['blueprint'].building_id:v['blueprint'] for v in self.blueprints},include_connections=True);imported,city,bps,owner=merge(grouped,town,bundle,[400,0,0]);p=next(v for v in imported.data['parcels'].values() if v['owner_id']==owner and any(KEY in y.get('extensions',{}) for y in patches(v.get('yard'))));use=next(y['extensions'][KEY] for y in patches(p['yard']) if KEY in y.get('extensions',{}));self.assertNotEqual(s['site_id'],use['site_id']);self.assertNotEqual(s['gate_id'],use['gate_id']);self.assertEqual(owner,imported.data['sites'][use['site_id']]['owner_id']);self.assertEqual(next(v for v in patches(d.data['parcels'][pid]['yard']) if v['yard_id']==y['yard_id'])['extensions'][KEY]['asset_binding'],use['asset_binding'])
