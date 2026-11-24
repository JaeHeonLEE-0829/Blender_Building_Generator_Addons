import unittest
from copy import deepcopy
from test_road_junctions import fixture as roads
from building_creator.application.commands.road_junctions import propose as connect
from building_creator.application.commands.road_crossings import propose
from building_creator.application.commands.village import capture,merge
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument
from building_creator.core.road_crossings import layout
from building_creator.core.road_junctions import geometry,basis,position
from building_creator.core.ground_surface import mesh_height,definition
from building_creator.core.regions import area,overlap
from building_creator.generators.environment import EnvironmentGenerator


def fixture(kind='CROSS'):
    e,c,a=roads(kind);p=connect(e,c,**a,width_a=4,walk_a=4,width_b=4,walk_b=4);assert not p['blocked'],p['report'];return p['environment'],c,p['report']['junction_id'],a


class RoadCrossingTests(unittest.TestCase):
    def create(self,kind='CROSS',**kw):
        e,c,jid,a=fixture(kind);q=propose(e,c,jid,'CREATE',road_id=a['road_a'],**kw);self.assertFalse(q['blocked'],q['report']['reasons']);return e,c,jid,a,q

    def test_real_ramps_ports_paint_and_unchanged_ground_roads(self):
        e,c,jid,a,q=self.create();d=q['environment'].data;value=q['report']['after'];j=d['road_junctions'][jid];item=layout(d,j,value);mesh=geometry(d,j);sample={'vertices':mesh['vertices'],'triangles':mesh['faces']};u,v=basis(d,j)
        for y,height in ((-3.8,.21),(-2.9,.135),(-2,.06),(0,.06),(2,.06),(2.9,.135),(3.8,.21)):
            p=position(5,y,0,j['center'],u,v);self.assertAlmostEqual(height,mesh_height(sample,*p[:2]),places=7)
        self.assertEqual([0,0,0],item['asset']['anchors'][0]['transform']['position']);self.assertEqual([7.6,0,0],item['asset']['ports'][1]['transform']['position']);self.assertEqual([7.6,2,2.35],item['asset']['clearance'][0]['dimensions'])
        # Top area is conserved; ramps replace raised cells and curb gates,
        # rather than overlaying another disconnected surface.
        tops=[[mesh['vertices'][i][:2] for i in f] for f,role in zip(mesh['faces'],mesh['face_materials']) if mesh['materials'][role] in ('asphalt','sidewalk')]
        self.assertAlmostEqual(144,sum(abs(area(p)) for p in tops),places=7)
        for i,p in enumerate(tops):
            for other in tops[i+1:]:self.assertLess(overlap(p,other),1e-7)
        old=EnvironmentGenerator().generate(e);new=EnvironmentGenerator().generate(q['environment']);changed=[p.component['semantic'] for p in new.components if p.component_id not in old.by_id or p.payload['geometry']!=old.by_id[p.component_id].payload['geometry']]
        self.assertEqual({'junction:'+jid,'crossing:'+jid+':'+value['crossing_id']},set(changed));gid=j['ground_id'];self.assertEqual(definition(e,gid),definition(q['environment'],gid));self.assertEqual(c.dumps(),q['city'].dumps());self.assertEqual('1.18.0',d['version'])

    def test_t_leg_missing_rejected_and_rules_independent_of_architecture(self):
        e,c,jid,a=fixture('T');bad=propose(e,c,jid,'CREATE',road_id=a['road_b'],leg=-1);self.assertTrue(bad['blocked']);self.assertIn('도로와 연결 보도가 없습니다',' '.join(bad['report']['reasons']));self.assertEqual(e.dumps(),bad['environment'].dumps())
        for rule in ('KR','JP'):
            q=propose(e,c,jid,'CREATE',road_id=a['road_b'],leg=1,infrastructure_rule=rule);self.assertFalse(q['blocked'],q['report']['reasons']);self.assertEqual(rule,q['report']['after']['infrastructure_rule'])

    def test_no_fit_overlap_and_invalid_parameters_never_shrink_or_skip(self):
        e,c,jid,a,q=self.create();doc=q['environment'];cid=q['report']['crossing_id'];duplicate=propose(doc,c,jid,'CREATE',road_id=a['road_a']);self.assertTrue(duplicate['blocked']);self.assertIn(cid,str(duplicate['report']['reasons']));self.assertEqual(doc.dumps(),duplicate['environment'].dumps())
        for values in ({'offset':.1},{'band_width':4},{'ramp_length':4.1},{'infrastructure_rule':'UNKNOWN'},{'ramp_length':float('nan')}):
            q=propose(e,c,jid,'CREATE',road_id=a['road_a'],**values);self.assertTrue(q['blocked']);self.assertTrue(q['report']['reasons']);self.assertEqual(e.dumps(),q['environment'].dumps())

    def test_identity_nested_opaque_data_edit_delete_and_locks(self):
        e,c,jid,a,q=self.create();e=q['environment'];cid=q['report']['crossing_id']
        def future(d):
            x=d['road_junctions'][jid]['crossings'][cid];x['future']={'source':cid};x['junction_binding']['future_parent']=[1,2];x['junction_binding']['members'][0]['future_member']={'source':a['road_a']};x['asset_binding']['future_provider']='retained'
        e=e.edited(future);q=propose(e,c,jid,'EDIT',crossing_id=cid,road_id=a['road_a'],offset=2.7);self.assertFalse(q['blocked'],q['report']['reasons']);x=q['report']['after'];self.assertEqual(cid,x['crossing_id']);self.assertEqual(e.data['road_junctions'][jid]['crossings'][cid]['junction_binding'],x['junction_binding']);self.assertEqual('retained',x['asset_binding']['future_provider'])
        with self.assertRaisesRegex(ValueError,'미지'):propose(q['environment'],c,jid,'REMOVE',crossing_id=cid)
        locked=e.edited(lambda d:d['road_junctions'][jid]['crossings'][cid].update(locked=True))
        with self.assertRaisesRegex(ValueError,'잠금'):propose(locked,c,jid,'EDIT',crossing_id=cid,road_id=a['road_a'],offset=2.7)

    def test_two_connections_order_does_not_change_geometry_and_stale_edit_blocks(self):
        e,c,jid,a,q=self.create();e=q['environment'];q=propose(e,c,jid,'CREATE',road_id=a['road_b']);self.assertFalse(q['blocked'],q['report']['reasons']);e=q['environment'];first=geometry(e.data,e.data['road_junctions'][jid]);reverse=e.edited(lambda d:d['road_junctions'][jid].update(crossings=dict(reversed(list(d['road_junctions'][jid]['crossings'].items())))));self.assertEqual(first,geometry(reverse.data,reverse.data['road_junctions'][jid]))
        raw,town=e.dumps(),c.dumps();children=e.data['road_junctions'][jid]['crossings'];self.assertEqual(2,len(children))
        bad=connect(e,c,junction_id=jid,height=.15,width_a=4,walk_a=4,width_b=4,walk_b=4)
        self.assertTrue(bad['blocked']);changes=bad['report']['crossing_changes']
        self.assertCountEqual([(jid,cid) for cid in children],[(x['junction_id'],x['crossing_id']) for x in changes])
        for x in changes:
            cid=x['crossing_id'];self.assertEqual(children[cid],x['before']);self.assertIsNone(x['after'])
            self.assertTrue(any(jid in msg and cid in msg and '명시적 공동 편집' in msg for msg in bad['report']['reasons']))
        self.assertEqual((raw,town),(bad['environment'].dumps(),bad['city'].dumps()));self.assertEqual((raw,town),(e.dumps(),c.dumps()))

    def test_previous_documents_unchanged_future_crossings_read_only(self):
        e,c,jid,a,q=self.create();raw=e.dumps();self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps());doc=q['environment'];self.assertEqual(doc.dumps(),EnvironmentDocument.loads(doc.dumps()).dumps());d=doc.to_dict();next(iter(d['road_junctions'][jid]['crossings'].values()))['crossing_schema_version']='99.0.0';future=EnvironmentDocument(d);self.assertTrue(future.read_only);self.assertEqual(d,future.to_dict())

    def test_village_import_maps_connection_ids_and_retains_provider_opaque_values(self):
        e,c,jid,a,q=self.create();e=q['environment'];cid=q['report']['crossing_id'];e=e.edited(lambda d:d['road_junctions'][jid]['crossings'][cid]['extensions'].update(opaque_source=cid));vid=next(iter(e.data['villages']));bundle=capture(e,c,vid,{})
        first,fc,bps,va=merge(EnvironmentDocument(),CityDocument(),bundle,[0,0,0]);both,bc,bps,vb=merge(first,fc,bundle,[200,0,0]);ids=[]
        for parent_id,parent in both.data['road_junctions'].items():
            for xid,x in parent['crossings'].items():
                self.assertEqual(parent_id,x['junction_id']);self.assertEqual(xid,x['crossing_id']);self.assertEqual(cid,x['extensions']['opaque_source']);layout(both.data,parent,x);ids.append(xid)
        self.assertEqual(2,len(set(ids)))
