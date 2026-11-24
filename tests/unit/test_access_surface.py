import math,subprocess,sys,unittest
from copy import deepcopy
from pathlib import Path
from building_creator.generators.districts import industrial,industrial_buildings
from building_creator.application.commands.access_surface import propose
from building_creator.core.access_surface import KEY,end_index,profile
from building_creator.core.access import metadata,initialize
from building_creator.core.city import footprint
from building_creator.core.values import digest


class AccessSurfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env,cls.city,cls.items=industrial_buildings(industrial(size=256),factory_offset=10.)
        cls.shapes={i['blueprint'].building_id:{**footprint(i['blueprint'].to_dict()['parameters']),'body':[[-18.,-12.],[18.,-12.],[18.,12.],[-18.,12.]]} for i in cls.items}

    def inputs(self,e=None):
        e=e or self.env;sid,s=next(iter(e.data['sites'].items()));pid=s['parcel_id'];fid,f=next((k,v) for k,v in e.data['fences'].items() if v.get('parcel_id')==pid)
        return e,self.city,pid,sid,f['gate']['gate_id']

    def created(self):
        args=self.inputs();q=propose(*args,shapes=self.shapes);self.assertFalse(q['blocked'],q['report']['reasons']);return args,q

    def test_explicit_conversion_retains_city_door_gate_and_point_ids_without_second_path(self):
        from building_creator.core.environment import latest_version
        (e,c,pid,sid,gate),q=self.created();d=q['environment'];s=d.data['sites'][sid];old=e.data['sites'][sid];raw=e.dumps();self.assertEqual(latest_version(e.data['version'],'1.45.0'),d.data['version']);self.assertFalse(d.read_only)
        self.assertEqual(c.dumps(),q['city'].dumps());self.assertEqual(old['access'][-3:],s['access'][-3:]);self.assertEqual(old['polygon'],s['polygon']);self.assertEqual(old['height'],s['height']);self.assertAlmostEqual(.04,s['access'][0][2]);self.assertEqual(5,len(s['access']))
        initial=deepcopy(old);ids=initialize(initial,sid)['point_ids'];self.assertEqual(ids,metadata(s)['point_ids'][:1]+metadata(s)['point_ids'][2:]);self.assertEqual(digest(s['access']),metadata(s)['access_hash']);self.assertEqual(2,end_index(s));self.assertNotIn('points',profile(s))
        for fid,f in e.data['fences'].items():
            actual=deepcopy(d.data['fences'][fid]);actual['support_token']=f['support_token'];self.assertEqual(f,actual)
        self.assertEqual(raw,e.dumps())

    def test_width_edits_keep_grade_unknown_data_and_block_duplicate_manual_locks(self):
        args,q=self.created();e,c,pid,sid,gate=args;d=q['environment'];d=d.edited(lambda x:x['sites'][sid]['extensions'][KEY].update(future={'opaque':gate}))
        edited=propose(*self.inputs(d),width=3.3,end_index=2,shapes=self.shapes);self.assertFalse(edited['blocked'],edited['report']['reasons']);s=edited['environment'].data['sites'][sid];self.assertEqual(d.data['sites'][sid]['access'],s['access']);self.assertEqual({'opaque':gate},profile(s)['future'])
        self.assertTrue(propose(*self.inputs(d),end_index=2,shapes=self.shapes)['blocked'])
        for update in ({'access_manual':True},{'locked':True},{'detached':True},{'user_modified':True}):
            locked=e.edited(lambda x:x['sites'][sid].update(update));self.assertTrue(propose(*self.inputs(locked),shapes=self.shapes)['blocked'])
        for settings in ({'width':2.9},{'width':4.},{'transition':60.},{'transition':.11},{'gate_id':'missing'}):
            supplied=list(args);settings=dict(settings)
            if 'gate_id' in settings:supplied[-1]=settings.pop('gate_id')
            self.assertTrue(propose(*supplied,shapes=self.shapes,**settings)['blocked'],settings)

    def test_slab_is_closed_and_old_geometry_remains_exact_without_profile(self):
        from building_creator.generators.environment import site_geometry
        from building_creator.core.regions import area
        (e,c,pid,sid,gate),q=self.created();old=e.data['sites'][sid];g=e.data['grounds'][old['ground_id']];a=site_geometry(old,g);s=q['environment'].data['sites'][sid];b=site_geometry(s,g);edges={}
        for face,material in zip(b['faces'],b['face_materials']):
            if b['materials'][material]!='sidewalk':continue
            for x,y in zip(face,face[1:]+face[:1]):edges[tuple(sorted((x,y)))]=edges.get(tuple(sorted((x,y))),0)+1
        self.assertTrue(all(v==2 for v in edges.values()),set(edges.values()));self.assertEqual(a,site_geometry(old,g))
        near=[v[0] for v in b['vertices'] if abs(v[1]-s['access'][0][1])<1e-7 and abs(v[2]-.06)<1e-7];self.assertAlmostEqual(3.2,max(near)-min(near))
        import json
        archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.295.zip';code='import sys,json;sys.path.insert(0,sys.argv[1]);from building_creator.generators.environment import site_geometry;s,g=json.load(sys.stdin);print(json.dumps(site_geometry(s,g),sort_keys=True))'
        done=subprocess.run([sys.executable,'-c',code,str(archive)],input=json.dumps([old,g]),encoding='utf8',text=True,capture_output=True);self.assertEqual(0,done.returncode,done.stderr);self.assertEqual(a,json.loads(done.stdout))

    def test_previous_reader_preserves_raw_and_group_import_maps_only_typed_refs(self):
        from building_creator.application.commands.village import group_existing,capture,merge
        args,q=self.created();d=q['environment'];sid=args[3];d=d.edited(lambda x:x['sites'][sid]['extensions'][KEY].update(opaque={'retain':args[4]}));raw=d.dumps();archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.295.zip'
        code='import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s'
        done=subprocess.run([sys.executable,'-c',code,str(archive)],input=raw,encoding='utf8',text=True,capture_output=True);self.assertEqual(0,done.returncode,done.stderr)
        grouped,city,vid=group_existing(d,args[1],'Paved industrial',_development_regions=('INDUSTRIAL',));bundle=capture(grouped,city,vid,{i['blueprint'].building_id:i['blueprint'] for i in self.items},include_connections=True);imported,_,_,owner=merge(grouped,city,bundle,[400,0,0]);site=next(s for s in imported.data['sites'].values() if s['owner_id']==owner and profile(s));value=profile(site)
        self.assertNotEqual(profile(d.data['sites'][sid])['end_point_id'],value['end_point_id']);self.assertIn(value['end_point_id'],metadata(site)['point_ids']);self.assertEqual({'retain':args[4]},value['opaque']);self.assertEqual(2,end_index(site))


if __name__=='__main__':unittest.main()
