import json,math,subprocess,sys,unittest
from pathlib import Path
from building_creator.generators.countryside import countryside,farmstead
from building_creator.application.commands.water_frontage import propose
from building_creator.core.water_frontage import KEY,resolve
from building_creator.core.environment import EnvironmentDocument


class WaterFrontageTests(unittest.TestCase):
    def source(self):
        e,c,_=farmstead(countryside());eid=next(k for k,v in e.data['water_edges'].items() if e.data['water_nodes'][v['source_id']]['position'][1]<0);edge=e.data['water_edges'][eid];a,b=[e.data['water_nodes'][edge[k]]['position'] for k in ('source_id','target_id')]
        return e,c,eid,edge['region_id'],(math.dist(a[:2],b[:2])-24.)/2

    def created(self):
        e,c,eid,rid,offset=self.source();desired,city,report=propose(e,c,rid,eid,offset=offset);self.assertFalse(any(r['reasons'] for r in report),report);return e,c,eid,desired,city,report

    def test_real_parcel_binding_and_original_authority_are_preserved(self):
        e,c,eid,d,city,report=self.created();self.assertEqual('1.42.0',d.data['version']);self.assertFalse(d.read_only);self.assertEqual(c.dumps(),city.dumps());pid=report[0]['parcel_id'];p=d.data['parcels'][pid];edge,index=resolve(d.data,p);self.assertEqual(eid,p['extensions'][KEY]['water_edge_id']);self.assertEqual(0,index);self.assertEqual('WATER_FRONTAGE',report[0]['action'])
        self.assertTrue(all(k in e.data['parcels'] for k in set(d.data['parcels'])-{pid}));self.assertEqual(4,len(p['point_ids']))
        for key in e.data:
            if key not in ('version','revision','parcels'):self.assertEqual(e.data[key],d.data[key],key)
        for k,p in e.data['parcels'].items():self.assertEqual(p,d.data['parcels'][k])

    def test_unfit_candidates_are_reported_without_partial_creation(self):
        e,c,eid,rid,offset=self.source();raw=e.dumps();d,_,report=propose(e,c,rid,eid,offset=offset,width=64.)
        self.assertTrue(report and any(r['reasons'] for r in report));self.assertEqual(raw,d.dumps());self.assertEqual(raw,e.dumps())
        for options in ({'first':99},{'setback':0.},{'side':'NEAREST'}):
            with self.assertRaises(ValueError):propose(e,c,rid,eid,**options)

    def test_actual_water_binding_rejects_edits_broken_refs_and_dual_frontage(self):
        e,c,eid,d,city,report=self.created();pid=report[0]['parcel_id'];raw=d.dumps()
        with self.assertRaisesRegex(ValueError,'수로 참조'):d.edited(lambda x:x['water_edges'].pop(eid))
        with self.assertRaisesRegex(ValueError,'강변 폭'):d.edited(lambda x:x['water_edges'][eid].update(width=2.))
        from building_creator.core.road_frontage import KEY as ROAD
        with self.assertRaises(ValueError):d.edited(lambda x:x['parcels'][pid]['extensions'].update({ROAD:{'version':'1.0.0'}}))
        # Flow appearance does not move bank geometry or replace the reference.
        q=d.edited(lambda x:x['water_edges'][eid].update(flow_speed=.5));self.assertEqual(d.data['parcels'],q.data['parcels']);self.assertEqual(raw,d.dumps())

    def test_old_reader_is_readonly_and_version_only_upgrade_does_not_regenerate_geometry(self):
        from building_creator.generators.environment import EnvironmentGenerator
        e,c,eid,d,city,report=self.created();raw=d.dumps();archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.291.zip'
        code='import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s'
        run=subprocess.run([sys.executable,'-c',code,str(archive)],input=raw,text=True,encoding='utf8',capture_output=True);self.assertEqual(0,run.returncode,run.stderr)
        version=e.edited(lambda x:x.update(version='1.42.0'));self.assertFalse(version.read_only);a=EnvironmentGenerator(_development_regions=('COUNTRYSIDE',)).generate(e);b=EnvironmentGenerator(_development_regions=('COUNTRYSIDE',)).generate(version);self.assertEqual({p.component_id:p.hash for p in a.components},{p.component_id:p.hash for p in b.components})

    def manual(self):
        from building_creator.core.city import placement
        from building_creator.core.parcel_layout import centroid
        e,c,eid,d,city,report=self.created();pid=report[0]['parcel_id'];p=d.data['parcels'][pid];center=centroid(p['polygon']);did=next(iter(city.data['designs']));pose=placement(did,(*center,0.));pose.update(owner_id=p['owner_id'],frame_id=p['frame_id'],environment_id=d.building_id);city=city.edited(lambda x:x['placements'].__setitem__(pose['placement_id'],pose));shape={'width':12.,'depth':9.,'height':8.,'angle':0.,'front':-math.pi/2}
        return d,city,pid,pose,shape

    def test_existing_manual_site_path_connects_inside_parcel_without_guessing_road_or_water_level(self):
        from building_creator.application.commands.environment import connect_placement
        from building_creator.core.parcel_layout import poses
        d,city,pid,pose,shape=self.manual();raw=d.dumps();p=d.data['parcels'][pid];new,town=connect_placement(d,city,pose['placement_id'],shape,p['ground_id'],margin=2.,parcel_id=pid);site=new.data['sites'][town.data['placements'][pose['placement_id']]['site_id']]
        self.assertEqual(p['extensions'][KEY]['entry']['front'],site['access'][0][:2]);self.assertTrue(all(q[1]<-30. for q in site['access']));self.assertTrue(all(q[2]==0. for q in site['access']));self.assertEqual(pose['position'],town.data['placements'][pose['placement_id']]['position']);self.assertEqual(d.data['roads'],new.data['roads']);self.assertEqual(d.data['water_edges'],new.data['water_edges']);self.assertEqual(d.data['vegetation'],new.data['vegetation']);self.assertEqual(d.data['parcels'],new.data['parcels']);self.assertEqual(raw,d.dumps());self.assertAlmostEqual(0.,poses(d.data,p,shape,42)[0][1])

    def test_wrong_entrance_and_manual_path_edits_block_without_rerouting(self):
        from building_creator.application.commands.environment import connect_placement,placement_connection
        d,city,pid,pose,shape=self.manual();p=d.data['parcels'][pid];wrong=city.edited(lambda x:x['placements'][pose['placement_id']].update(yaw=math.pi))
        with self.assertRaisesRegex(ValueError,'출입면'):connect_placement(d,wrong,pose['placement_id'],shape,p['ground_id'],margin=2.,parcel_id=pid)
        new,town=connect_placement(d,city,pose['placement_id'],shape,p['ground_id'],margin=2.,parcel_id=pid);sid=town.data['placements'][pose['placement_id']]['site_id'];manual=new.edited(lambda x:x['sites'][sid].update(access_manual=True,future={'preserve':'manual path'}));before=manual.dumps()
        _,site,_=placement_connection(manual,town,pose['placement_id'],shape,p['ground_id'],margin=2.,parcel_id=pid);self.assertEqual(manual.data['sites'][sid]['access'],site['access']);self.assertEqual({'preserve':'manual path'},site['future'])
        moved=town.edited(lambda x:x['placements'][pose['placement_id']]['position'].__setitem__(0,.25))
        with self.assertRaisesRegex(ValueError,'수동 진입로'):connect_placement(manual,moved,pose['placement_id'],shape,p['ground_id'],margin=2.,parcel_id=pid)
        self.assertEqual(before,manual.dumps())

    def test_captured_ui_fields_use_explicit_water_and_ignore_unselected_road(self):
        from building_creator.application.services.parcel_proposal import compute
        e,c,eid,rid,offset=self.source()
        values=dict(parcel_operation='WATER_FRONTAGE',region_selection_id=rid,water_edge_id=eid,frontage_road_id='not-a-road',frontage_first=1,frontage_last=1,frontage_side='LEFT',frontage_offset=offset,frontage_count=1,frontage_width=24.,frontage_depth=18.,frontage_setback=2.,frontage_gap=0.,frontage_boundary=0.,frontage_entry=0.,parcel_name='선택 수로')
        d,town,report=compute(e,c,values);self.assertFalse(report[0]['reasons']);self.assertEqual(eid,report[0]['water_edge_id']);self.assertEqual(c.dumps(),town.dumps());self.assertEqual(e.data['roads'],d.data['roads'])
        values['water_edge_id']='missing'
        with self.assertRaisesRegex(ValueError,'명시적으로'):compute(e,c,values)

    def test_manual_initial_world_yaw_preserves_frame_and_actual_entry_direction(self):
        from building_creator.core.water_frontage import initial_yaw
        from building_creator.application.commands.village import group_existing,transform
        e,c,eid,d,town,report=self.created();pid=report[0]['parcel_id'];p=d.data['parcels'][pid];shape={'front':-.9,'angle':.12}
        expected=math.atan2(*reversed(p['extensions'][KEY]['entry']['direction']))-.12+.9
        self.assertAlmostEqual(expected,initial_yaw(d.data,p,shape));grouped,city,vid=group_existing(d,town,'水路',_development_regions=('COUNTRYSIDE',));moved=transform(grouped,vid,[300,0,2],.31);self.assertAlmostEqual(expected+.31,initial_yaw(moved.data,moved.data['parcels'][pid],shape))

    def test_group_capture_and_independent_import_map_only_declared_water_ids(self):
        from building_creator.application.commands.village import group_existing,capture,merge,transform
        e,c,bps=farmstead(countryside());eid=next(k for k,v in e.data['water_edges'].items() if e.data['water_nodes'][v['source_id']]['position'][1]<0);edge=e.data['water_edges'][eid];rid=edge['region_id'];length=math.dist(*[e.data['water_nodes'][edge[k]]['position'][:2] for k in ('source_id','target_id')]);e,c,report=propose(e,c,rid,eid,offset=(length-24)/2);pid=report[0]['parcel_id']
        e=e.edited(lambda x:x['parcels'][pid]['extensions'][KEY].update(future={'opaque_identity':eid,'keep':[2,7]}));raw=e.dumps()
        grouped,town,vid=group_existing(e,c,'Water village',_development_regions=('COUNTRYSIDE',));self.assertEqual(e.data['parcels'][pid]['extensions'][KEY],grouped.data['parcels'][pid]['extensions'][KEY]);bundle=capture(grouped,town,vid,{v['blueprint'].building_id:v['blueprint'] for v in bps});moved=transform(grouped,vid,[300,100,2],.27);resolve(moved.data,moved.data['parcels'][pid])
        imported,city,designs,second=merge(grouped,town,bundle,[300,0,0]);third,city,more,other=merge(imported,city,bundle,[-300,0,0])
        owners=[]
        for owner in (vid,second,other):
            q=next(p for p in third.data['parcels'].values() if p['owner_id']==owner and KEY in p.get('extensions',{}));actual,index=resolve(third.data,q);self.assertEqual(owner,actual['owner_id']);self.assertEqual({'opaque_identity':eid,'keep':[2,7]},q['extensions'][KEY]['future']);owners.append(q['extensions'][KEY]['water_edge_id'])
        self.assertEqual(3,len(set(owners)));self.assertEqual(raw,e.dumps());self.assertTrue(set(designs).isdisjoint(more))


if __name__=='__main__':unittest.main()
