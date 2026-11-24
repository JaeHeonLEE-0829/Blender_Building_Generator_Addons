"""Curved frontage uses existing parcel, site and road authority."""
from copy import deepcopy
from pathlib import Path
import subprocess,sys,unittest
from test_road_frontage import setup
from building_creator.application.commands.roads import propose as road_edit
from building_creator.application.commands.road_frontage import propose
from building_creator.application.commands.frontage_reconnection import propose as reconnect
from building_creator.application.commands.parcel_movement import propose as move
from building_creator.application.commands.environment import connect_placement,placement_connection
from building_creator.application.commands.village import capture,merge
from building_creator.core.city import CityDocument,placement
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.parcel_layout import centroid
from building_creator.core.road_frontage import KEY,CURVED_VERSION,resolve,bind
from building_creator.core.roads import identities,promote
from building_creator.core.values import new_id

def fixture():
    env,city,region,ground,owner,road=setup();sid=identities(env.data['roads'][road],road)[1][0]
    q=road_edit(env,city,road,region,'CURVE',segment_id=sid,handle_start=[-9,8,0],handle_end=[9,8,0])
    assert not q['blocked'],q['report']['reasons']
    return q['environment'],city,region,ground,owner,road

class CurvedRoadFrontage(unittest.TestCase):
    def test_actual_parcels_versioned_binding_and_stale_curve_block(self):
        env,city,region,ground,owner,road=fixture();raw=env.dumps()
        desired,town,report=propose(env,city,region,road,side='RIGHT',offset=8,count=2,width=9,depth=12,setback=2,gap=1)
        self.assertFalse(any(r['reasons'] for r in report),report);self.assertEqual(raw,env.dumps())
        self.assertEqual('1.32.0',desired.data['version']);self.assertEqual(2,len(desired.data['parcels']))
        for row in report:
            parcel=desired.data['parcels'][row['parcel_id']];front=parcel['extensions'][KEY]
            self.assertEqual('POLYGON',parcel['shape']);self.assertEqual(CURVED_VERSION,front['version']);self.assertEqual(0,resolve(desired.data['roads'][road],front))
            changed=deepcopy(desired.data['roads'][road]);sid=changed['segment_ids'][0]
            changed['extensions']['org.buildingcreator.road_curves']['segments'][sid]['handle_start'][1]+=.1
            with self.assertRaisesRegex(ValueError,'핸들'):resolve(changed,front)
        self.assertEqual(desired.dumps(),EnvironmentDocument.loads(desired.dumps()).dumps())
        old=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.122.zip'
        code="import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s;print('old-reader-preserved')"
        result=subprocess.run([sys.executable,'-c',code,str(old)],input=desired.dumps(),text=True,encoding='utf8',capture_output=True)
        self.assertEqual(0,result.returncode,result.stderr)

    def test_manual_placement_uses_exact_selected_curve_edge(self):
        env,city,region,ground,owner,road=fixture()
        env,city,report=propose(env,city,region,road,side='RIGHT',offset=8,width=14,depth=15,setback=2)
        self.assertFalse(report[0]['reasons'],report);pid=report[0]['parcel_id'];parcel=env.data['parcels'][pid]
        center=centroid(parcel['polygon']);bid=new_id('bldg');placed=placement(bid,[*center,0],clearance=0)
        placed.update(owner_id=owner,frame_id=parcel['frame_id'],environment_id=env.building_id)
        city=city.edited(lambda d:(d['designs'].__setitem__(bid,{'design_id':bid,'name':'test','owner_id':owner}),d['placements'].__setitem__(placed['placement_id'],placed)))
        desired,town=connect_placement(env,city,placed['placement_id'],{'width':3,'depth':3},ground,margin=.1,parcel_id=pid)
        site=desired.data['sites'][town.data['placements'][placed['placement_id']]['site_id']]
        self.assertEqual(pid,site['parcel_id']);self.assertEqual(parcel['extensions'][KEY]['entry']['road_edge'],site['access'][0][:2])

    def test_explicit_reconnection_to_curved_edge_keeps_existing_access(self):
        env,city,region,ground,owner,road=fixture()
        env,city,report=propose(env,city,region,road,side='RIGHT',offset=8,width=14,depth=15,setback=2)
        self.assertFalse(report[0]['reasons'],report);pid=report[0]['parcel_id'];parcel=env.data['parcels'][pid]
        bid=new_id('bldg');shape={'width':3,'depth':3};placed=placement(bid,[*centroid(parcel['polygon']),0],clearance=0)
        placed.update(owner_id=owner,frame_id=parcel['frame_id'],environment_id=env.building_id)
        city=city.edited(lambda d:(d['designs'].__setitem__(bid,{'design_id':bid,'name':'test','owner_id':owner}),d['placements'].__setitem__(placed['placement_id'],placed)))
        env,city=connect_placement(env,city,placed['placement_id'],shape,ground,margin=.1,parcel_id=pid)
        sid=city.data['placements'][placed['placement_id']]['site_id'];front=parcel['extensions'][KEY]
        station=sum(front['span'])/2+.2;segment=front['binding']['segment_id'];before=env.dumps()
        q=reconnect(env,city,pid,road,segment,sid,station,{bid:shape})
        self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(before,env.dumps())
        after=q['environment'];new=after.data['parcels'][pid]['extensions'][KEY]
        self.assertEqual(CURVED_VERSION,new['version']);self.assertEqual(0,resolve(after.data['roads'][road],new))
        from building_creator.core.curve_frontage import edge_station
        self.assertAlmostEqual(station,edge_station(after.data['roads'][road],0,new['side'],new['entry']['road_edge']),places=7)
        self.assertEqual(env.data['sites'][sid]['access'],after.data['sites'][sid]['access'][1:])
        self.assertEqual(city.dumps(),q['city'].dumps())
        _,site,_=placement_connection(after,city,placed['placement_id'],shape,ground,.1,False,pid,preserve_road=True)
        self.assertEqual(new['entry']['road_edge'],site['access'][0][:2])
        for bad_segment,bad_station in [('rdseg_missing',station),(segment,-1)]:
            bad=reconnect(env,city,pid,road,bad_segment,sid,bad_station,{bid:shape})
            self.assertTrue(bad['blocked']);self.assertEqual(before,bad['environment'].dumps())
        manual=env.edited(lambda d:d['sites'][sid].update(access_manual=True));raw=manual.dumps()
        bad=reconnect(manual,city,pid,road,segment,sid,station,{bid:shape})
        self.assertTrue(bad['blocked']);self.assertEqual(raw,bad['environment'].dumps())

    def test_curved_parcel_translation_retains_site_and_explicit_edge(self):
        env,city,region,ground,owner,road=fixture()
        env,city,report=propose(env,city,region,road,side='RIGHT',offset=8,width=14,depth=15,setback=2)
        self.assertFalse(report[0]['reasons'],report);pid=report[0]['parcel_id'];parcel=env.data['parcels'][pid]
        bid=new_id('bldg');shape={'width':3,'depth':3};placed=placement(bid,[*centroid(parcel['polygon']),0],clearance=0)
        placed.update(owner_id=owner,frame_id=parcel['frame_id'],environment_id=env.building_id)
        city=city.edited(lambda d:(d['designs'].__setitem__(bid,{'design_id':bid,'name':'test','owner_id':owner}),d['placements'].__setitem__(placed['placement_id'],placed)))
        env,city=connect_placement(env,city,placed['placement_id'],shape,ground,margin=.1,parcel_id=pid)
        before=env.dumps();sid=city.data['placements'][placed['placement_id']]['site_id']
        q=move(env,city,'PARCEL',placed['placement_id'],pid,[0,-.2],{bid:shape})
        self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(before,env.dumps())
        changed=q['environment'];new=changed.data['parcels'][pid]['extensions'][KEY]
        self.assertEqual(0,resolve(changed.data['roads'][road],new))
        self.assertEqual(new['entry']['road_edge'],changed.data['sites'][sid]['access'][0][:2])
        self.assertEqual(env.data['roads'],changed.data['roads'])
        self.assertEqual(parcel['point_ids'],changed.data['parcels'][pid]['point_ids'])
        for delta in ([40,0],[0,25]):
            bad=move(env,city,'PARCEL',placed['placement_id'],pid,delta,{bid:shape})
            self.assertTrue(bad['blocked']);self.assertEqual(before,bad['environment'].dumps())
        locked=env.edited(lambda d:d['parcels'][pid].update(locked=True));raw=locked.dumps()
        bad=move(locked,city,'PARCEL',placed['placement_id'],pid,[0,-.2],{bid:shape})
        self.assertTrue(bad['blocked']);self.assertEqual(raw,bad['environment'].dumps())
        front=parcel['extensions'][KEY];station=sum(front['span'])/2+.2
        q=reconnect(env,city,pid,road,front['binding']['segment_id'],sid,station,{bid:shape})
        self.assertFalse(q['blocked'],q['report']['reasons']);reconnected=q['environment'];raw=reconnected.dumps()
        bent=move(reconnected,city,'PARCEL',placed['placement_id'],pid,[0,-.2],{bid:shape})
        self.assertFalse(bent['blocked'],bent['report']['reasons']);self.assertEqual(raw,reconnected.dumps())
        oldpath=reconnected.data['sites'][sid]['access'];newpath=bent['environment'].data['sites'][sid]['access']
        self.assertEqual([[v[0],v[1]-.2,*v[2:]] for v in oldpath[1:]],newpath[1:])
        newfront=bent['environment'].data['parcels'][pid]['extensions'][KEY]
        self.assertEqual(newfront['entry']['road_edge'],newpath[0][:2]);self.assertEqual(env.data['roads'],bent['environment'].data['roads'])
        from building_creator.application.commands.parcel_translation import external_access_safety
        data=bent['environment'].to_dict();other=deepcopy(data['parcels'][pid]);x,y=newpath[0][:2]
        other['polygon']=[[x-1,y-1],[x+1,y-1],[x+1,y+1],[x-1,y+1]];data['parcels']['parcel_obstacle']=other
        with self.assertRaisesRegex(ValueError,'다른 필지'):external_access_safety(data,bent['city'].to_dict(),{bid:shape},sid,pid,road)
        data=bent['environment'].to_dict();data['sites'][sid]['access'][0][2]+=10
        with self.assertRaisesRegex(ValueError,'경사'):external_access_safety(data,bent['city'].to_dict(),{bid:shape},sid,pid,road)

    def test_invalid_candidate_retains_all_inputs_and_reports_reason(self):
        env,city,region,ground,owner,road=fixture();before=env.dumps()
        desired,town,report=propose(env,city,region,road,side='RIGHT',offset=50,count=2,width=12,depth=10)
        self.assertEqual(before,desired.dumps());self.assertEqual(city.dumps(),town.dumps());self.assertEqual(2,len(report));self.assertTrue(any(r['reasons'] for r in report))

    def test_adjacent_tangent_changes_are_detected_and_unknown_binding_is_preserved(self):
        from building_creator.core.road_curves import edit
        road={'points':[[-28,0,0],[0,0,0],[28,0,0]],'width':4,'sidewalk':1,'extensions':{}}
        promote(road,'road_test','region_test')
        edit(road,road['segment_ids'][0],[-20,4,0],[-10,4,0])
        front=bind({},road,0);front['binding']['vendor']={'keep':[1,2]}
        self.assertEqual(front,bind(front,road,0))
        changed=deepcopy(road);changed['points'][2][1]=4
        with self.assertRaisesRegex(ValueError,'인접'):resolve(changed,front)
        with self.assertRaisesRegex(ValueError,'알 수 없는'):bind(front,changed,0)

    def test_curve_bundle_imports_keep_local_binding_and_independent_ids(self):
        env,city,region,ground,owner,road=fixture()
        env,city,report=propose(env,city,region,road,side='RIGHT',offset=8,width=14,depth=15,setback=2)
        self.assertFalse(report[0]['reasons'],report);bundle=capture(env,city,owner,{})
        a,ac,_,av=merge(EnvironmentDocument(),CityDocument(),bundle,[0,0,0])
        b,bc,_,bv=merge(a,ac,bundle,[200,0,0]);parcels=list(b.data['parcels'].values())
        self.assertEqual({av,bv},{p['owner_id'] for p in parcels})
        self.assertEqual(2,len({p['extensions'][KEY]['binding']['segment_id'] for p in parcels}))
        for parcel in parcels:
            front=parcel['extensions'][KEY];self.assertEqual(0,resolve(b.data['roads'][front['road_id']],front))

    def test_weighted_automatic_layout_uses_curve_entry_deterministically(self):
        from test_parcel_layout import items
        from building_creator.application.commands.parcel_layout import propose as layout
        env,city,region,ground,owner,road=fixture()
        env,city,report=propose(env,city,region,road,side='RIGHT',offset=8,width=20,depth=18,setback=2)
        self.assertFalse(report[0]['reasons'],report);pid=report[0]['parcel_id'];sources=items()
        a=layout(env,city,[pid],sources,42,margin=.1);b=layout(env,city,[pid],sources,42,margin=.1)
        self.assertFalse(a['blocked'],a['report']);self.assertFalse(b['blocked'],b['report'])
        self.assertEqual([(r['preset_key'],r['position'],r['yaw']) for r in a['report']],[(r['preset_key'],r['position'],r['yaw']) for r in b['report']])
        entry=env.data['parcels'][pid]['extensions'][KEY]['entry']['road_edge']
        self.assertEqual(entry,a['environment'].data['sites'][a['report'][0]['site_id']]['access'][0][:2])

if __name__=='__main__':unittest.main()
