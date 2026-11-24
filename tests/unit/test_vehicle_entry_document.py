import json,math,subprocess,sys,unittest
from copy import deepcopy
from pathlib import Path
from building_creator.generators.districts import industrial,industrial_buildings
from building_creator.application.commands.access_surface import propose
from building_creator.core.access_surface import KEY,profile
from building_creator.core.access import metadata
from building_creator.core.city import footprint
from building_creator.assets.industrial_vehicle import resolve


class VehicleEntryDocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env,cls.city,cls.items=industrial_buildings(industrial(size=256),factory_offset=10.)
        cls.shapes={i['blueprint'].building_id:{**footprint(i['blueprint'].to_dict()['parameters']),'body':[[-18.,-12.],[18.,-12.],[18.,12.],[-18.,12.]]} for i in cls.items}
        cls.sid,site=next(iter(cls.env.data['sites'].items()));cls.pid=site['parcel_id'];cls.gate=next(f['gate']['gate_id'] for f in cls.env.data['fences'].values() if f.get('parcel_id')==cls.pid)
        q=propose(cls.env,cls.city,cls.pid,cls.sid,cls.gate,shapes=cls.shapes);assert not q['blocked'],q['report']['reasons'];cls.base=q['environment'];cls.entry={'version':'1.0.0','asset_binding':resolve()['binding'],'radius':8.,'arrival':'FORWARD'}

    def proposed(self,e=None,**kw):return propose(e or self.base,self.city,self.pid,self.sid,self.gate,end_index=2,shapes=self.shapes,**{'entry_action':'SET','entry':self.entry,**kw})
    def created(self):
        q=self.proposed();self.assertFalse(q['blocked'],q['report']['reasons']);return q

    def test_existing_authority_actual_generated_apron_legacy_reader_and_typed_import(self):
        from building_creator.generators.environment import EnvironmentGenerator
        from building_creator.application.commands.village import group_existing,capture,merge
        from building_creator.core.environment import latest_version
        q=self.created();d=q['environment'];self.assertEqual(latest_version(self.base.data['version'],'1.45.0'),d.data['version']);self.assertFalse(d.read_only);old=self.base.data['sites'][self.sid];new=d.data['sites'][self.sid];self.assertEqual(old['access'],new['access']);self.assertEqual(metadata(old),metadata(new));self.assertEqual(self.city.dumps(),q['city'].dumps());self.assertEqual('1.1.0',profile(new)['version'])
        planner=EnvironmentGenerator(_development_regions=('INDUSTRIAL',));a=planner.generate(self.base);b=planner.generate(d);self.assertEqual(set(a.by_id),set(b.by_id));changed=[e for e in b.components if e.hash!=a.by_id[e.component_id].hash];self.assertEqual(['site:'+self.sid],[e.component['semantic'] for e in changed]);self.assertGreater(len(changed[0].geometry_value('vertices')),len(a.by_id[changed[0].component_id].geometry_value('vertices')))
        raw=d.dumps();archive=Path(__file__).resolve().parents[2]/'dist/building_creator-0.8.297.zip';code='import sys;sys.path.insert(0,sys.argv[1]);from building_creator.core.environment import EnvironmentDocument;s=sys.stdin.read();d=EnvironmentDocument.loads(s);assert d.read_only and d.dumps()==s';done=subprocess.run([sys.executable,'-c',code,str(archive)],input=raw,encoding='utf8',text=True,capture_output=True);self.assertEqual(0,done.returncode,done.stderr)
        grouped,city,vid=group_existing(d,self.city,'Vehicle entry',_development_regions=('INDUSTRIAL',));bundle=capture(grouped,city,vid,{i['blueprint'].building_id:i['blueprint'] for i in self.items},include_connections=True);imported,_,_,owner=merge(grouped,city,bundle,[400,0,0]);s=next(v for v in imported.data['sites'].values() if v['owner_id']==owner and profile(v));self.assertEqual(self.entry,profile(s)['entry_turn']);self.assertNotEqual(profile(new)['gate_id'],profile(s)['gate_id']);self.assertNotEqual(profile(new)['ramp_point_id'],profile(s)['ramp_point_id'])

    def test_explicit_invalid_turn_flags_unknown_removal_and_unsupported_move_block(self):
        from building_creator.application.commands.parcel_movement import propose as move
        q=self.created();d=q['environment'];raw=d.dumps();self.assertTrue(self.proposed(d)['blocked']);self.assertTrue(self.proposed(entry={**self.entry,'radius':20.})['blocked']);self.assertTrue(self.proposed(entry={**self.entry,'arrival':'UNKNOWN'})['blocked'])
        for flag in ('locked','detached','user_modified','overrides'):
            locked=d.edited(lambda x:x['sites'][self.sid]['extensions'][KEY]['entry_turn'].update({flag:True}));self.assertTrue(self.proposed(locked,entry_action='CLEAR',entry=None)['blocked'])
        future=d.edited(lambda x:x['sites'][self.sid]['extensions'][KEY]['entry_turn'].update(opaque={'keep':self.sid}));edited=self.proposed(future,entry={**self.entry,'arrival':'REVERSE'});self.assertFalse(edited['blocked'],edited['report']['reasons']);self.assertEqual({'keep':self.sid},profile(edited['environment'].data['sites'][self.sid])['entry_turn']['opaque']);self.assertTrue(self.proposed(future,entry_action='CLEAR',entry=None)['blocked'])
        moved=move(d,self.city,'PARCEL','',self.pid,[.2,0],self.shapes);self.assertTrue(moved['blocked']);self.assertIn('앞치마',' / '.join(moved['report']['reasons']));removed=self.proposed(d,entry_action='CLEAR',entry=None);self.assertFalse(removed['blocked'],removed['report']['reasons']);self.assertEqual(profile(self.base.data['sites'][self.sid]),profile(removed['environment'].data['sites'][self.sid]));self.assertEqual(raw,d.dumps())

    def test_declared_paving_and_turn_attachments_block_without_dropping_data(self):
        d=self.created()['environment']
        for level in ('paving','turn'):
            def attached(x):
                value=x['sites'][self.sid]['extensions'][KEY]
                if level=='turn':value=value['entry_turn']
                value['attachments']={'user-resource':{'opaque':[1,2]}}
            guarded=d.edited(attached);raw=guarded.dumps()
            for action in ('SET','CLEAR','KEEP'):
                q=self.proposed(guarded,entry_action=action,width=3.3,entry={**self.entry,'radius':9.5});self.assertTrue(q['blocked']);self.assertIn('부착물',' / '.join(q['report']['reasons']))
            self.assertEqual(raw,guarded.dumps())
