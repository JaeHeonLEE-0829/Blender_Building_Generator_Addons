from copy import deepcopy
import unittest
from building_creator.application.commands.village import capture,merge
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.core.fences import layout
from building_creator.core.utility_connections import layout as wires,create as connect
from building_creator.core.values import digest

class VillageAttachmentBundles(unittest.TestCase):
    def test_copied_shared_panel_import_preserves_one_mesh_and_both_members(self):
        from test_fence_asset_candidates import fixture as asset_fixture
        from test_shared_fences import fixture as shared_fixture,create
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.core.fence_assets import KEY
        from building_creator.generators.environment import EnvironmentGenerator
        e,c,ids=shared_fixture();created=create(e,c,ids);self.assertFalse(created['blocked']);e=created['environment'];fid=created['report']['fence_id']
        part=next(p for p in created['report']['parts'] if p['role']=='PANEL');asset,_=asset_fixture(part['length'])
        changed=propose(e,c,fid,part['part_id'],asset,confirmed_parcels=ids[:2]);self.assertFalse(changed['blocked'],changed['report']['reasons']);e=changed['environment'];owner=e.data['fences'][fid]['owner_id']
        bundle=capture(e,c,owner,{});imported,_,_,_=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0]);f=next(iter(imported.data['fences'].values()))
        mapped,record=next(iter(f['extensions'][KEY]['panels'].items()));self.assertNotEqual(part['part_id'],mapped);self.assertEqual(asset,record);self.assertEqual(2,len(f['shared']['members']))
        plan=EnvironmentGenerator().generate(imported);self.assertEqual(1,sum(x.geometry_value('fence_part')==mapped for x in plan.components))

    def test_copied_fence_panels_follow_explicit_part_mapping_on_repeated_imports(self):
        from test_fence_asset_candidates import fixture as asset_fixture
        from test_fences import fixture as scene_fixture,create
        from building_creator.application.commands.fence_asset_replace import propose
        from building_creator.core.fence_assets import KEY
        from building_creator.generators.environment import EnvironmentGenerator
        e,c,p,s=scene_fixture();created=create(e,c,p,s);self.assertFalse(created['blocked']);e=created['environment'];fid=created['report']['fence_id']
        part=next(p for p in created['report']['parts'] if p['role']=='PANEL');asset,_=asset_fixture(part['length'])
        changed=propose(e,c,fid,part['part_id'],asset);self.assertFalse(changed['blocked'],changed['report']['reasons']);e=changed['environment'];before=e.dumps();owner=e.data['fences'][fid]['owner_id']
        bundle=capture(e,c,owner,{})
        first,town,_,_=merge(EnvironmentDocument(),CityDocument(),bundle,[100,0,0]);both,_,_,_=merge(first,town,bundle,[200,0,0])
        self.assertEqual(before,e.dumps());self.assertEqual(2,len(both.data['fences']))
        selected=[]
        for fence in both.data['fences'].values():
            records=fence['extensions'][KEY]['panels'];self.assertEqual(1,len(records));new_part,new_record=next(iter(records.items()))
            self.assertNotEqual(part['part_id'],new_part);self.assertEqual(asset,new_record)
            self.assertIn(new_part,{v['part_id'] for v in layout(both.data,fence)});selected.append(new_part)
        self.assertNotEqual(*selected)
        plan=EnvironmentGenerator().generate(both)
        self.assertEqual(set(selected),{entry.geometry_value('fence_part') for entry in plan.components if entry.geometry_value('boundary_asset_binding')})
        self.assertEqual(both.dumps(),EnvironmentDocument.loads(both.dumps()).dumps())

    def test_gate_and_independent_fence_local_parts_and_opaque_data_survive_two_imports(self):
        from test_fences import fixture,create
        e,c,p,s=fixture();q=create(e,c,p,s);self.assertFalse(q['blocked'],q['report']);e=q['environment'];fid=q['report']['fence_id'];owner=e.data['parcels'][p]['owner_id']
        e=e.edited(lambda d:d['fences'][fid].update(extensions={'future':{'opaque_ID_string':p}},user_note={'keep':fid}))
        before=e.dumps();preset=capture(e,c,owner,{})
        self.assertEqual('1.1.0',preset['version']);self.assertEqual(before,e.dumps())
        a,t,_,v=merge(EnvironmentDocument(),CityDocument(),preset,[100,0,0]);b,u,_,w=merge(a,t,preset,[200,0,0])
        self.assertEqual(2,len(b.data['fences']));self.assertEqual(2,len(b.data['villages']))
        source=e.data['fences'][fid];original=layout(e.data,source)
        for f in b.data['fences'].values():
            self.assertNotEqual(fid,f['fence_id']);self.assertEqual(source['extensions'],f['extensions']);self.assertEqual(source['user_note'],f['user_note'])
            self.assertIn(f['gate']['site_id'],b.data['sites']);self.assertIn(f['gate']['edge_id'],f['edges'])
            self.assertEqual([(p['role'],p['a'],p['b']) for p in original],[(p['role'],p['a'],p['b']) for p in layout(b.data,f)])
            self.assertEqual(sorted(source['samples'].values()),sorted(f['samples'].values()))
        self.assertTrue(set(a.data['fences']).isdisjoint(set(b.data['fences'])-set(a.data['fences'])))
    def test_shared_fence_stays_one_physical_attachment_with_both_references(self):
        from test_shared_fences import fixture,create
        e,c,ids=fixture();q=create(e,c,ids);self.assertFalse(q['blocked']);e=q['environment'];owner=e.data['parcels'][ids[0]]['owner_id'];preset=capture(e,c,owner,{})
        d,t,_,vid=merge(EnvironmentDocument(),CityDocument(),preset,[100,0,0]);self.assertEqual(1,len(d.data['fences']))
        f=next(iter(d.data['fences'].values()));self.assertEqual(2,len(f['shared']['members']))
        for m in f['shared']['members']:
            self.assertIn(m['parcel_id'],d.data['parcels']);self.assertTrue(set(m['points'])<=set(d.data['parcels'][m['parcel_id']]['point_ids']))
        self.assertEqual(len(layout(e.data,next(iter(e.data['fences'].values())))),len(layout(d.data,f)))
    def test_scene_owned_port_links_require_explicit_export_and_rebind_exact_new_frame(self):
        from test_utility_connections import fixture
        e,c,ids=fixture();v=connect(e.data,*ids);e=e.edited(lambda d:(d.update(version='1.20.0'),d.setdefault('utility_spans',{}).__setitem__(v['span_id'],v)))
        owner=e.data['facilities'][ids[0]]['owner_id']
        with self.assertRaisesRegex(ValueError,'명시적으로'):capture(e,c,owner,{})
        preset=capture(e,c,owner,{},include_connections=True);raw=e.dumps()
        d,t,_,vid=merge(EnvironmentDocument(),CityDocument(),preset,[150,20,2],.4)
        self.assertEqual(raw,e.dumps());self.assertEqual(1,len(d.data['utility_spans']))
        s=next(iter(d.data['utility_spans'].values()));self.assertEqual('SCENE',s['scope']);self.assertNotIn('owner_id',s)
        self.assertEqual([p['points'] for p in wires(e.data,v)],[p['points'] for p in wires(d.data,s)])
        self.assertNotEqual(v['span_id'],s['span_id']);self.assertEqual([150,20,2],s['endpoint_binding'][0]['frame']['origin'])
        for p in s['endpoint_binding']:self.assertIn(p['facility_id'],d.data['facilities'])
    def test_old_reader_contract_and_unsupported_attachments_do_not_silently_disappear(self):
        from test_shared_fences import fixture,create
        e,c,ids=fixture();e=create(e,c,ids)['environment'];owner=e.data['parcels'][ids[0]]['owner_id'];preset=capture(e,c,owner,{})
        old=deepcopy(preset);old['version']='1.0.0'
        with self.assertRaisesRegex(ValueError,'담장'):merge(EnvironmentDocument(),CityDocument(),old,[100,0,0])
        fid=next(iter(e.data['fences']));e=e.edited(lambda d:d['fences'][fid].update(attachments={'unknown':'must remain'}));raw=e.dumps()
        with self.assertRaisesRegex(ValueError,'부착물'):capture(e,c,owner,{})
        self.assertEqual(raw,e.dumps())
