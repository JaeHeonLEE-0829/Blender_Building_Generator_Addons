import unittest
from copy import deepcopy
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument,placement,footprint
from building_creator.core.values import new_id
from building_creator.core.frames import point
from building_creator.core.parcels import contains_polygon
from building_creator.application.commands.parcels import edit,shape
from building_creator.application.commands.environment import connect_placement
from building_creator.application.commands.village import group_existing,capture,merge,transform
from building_creator.application.commands.regions import edit as region_edit
from building_creator.generators.environment import hillside,EnvironmentGenerator
from building_creator.profiles.authoring import create_blueprint

def fixture():
    e=hillside(size=64,road=False);g=next(iter(e.data['grounds']));e=e.edited(lambda d:(d['vegetation'].clear(),d['grounds'][g].update(slope=[0,0],amplitude=0)))
    e,c,v=group_existing(e,CityDocument(),'A',pivot=[0,0,0]);return e,c,next(iter(e.data['regions'])),g,v
def create(e,c,r,poly=None,kind='RECTANGLE'):
    d,t,report=edit(e,c,r,None,'CREATE',kind=kind,points=poly or shape(kind,[0,0],16,16,12,0))
    return d,t,report[0]['parcel_id']

class ParcelTests(unittest.TestCase):
    def test_legacy_region_without_city_explicitly_upgrades_only_on_parcel_edit(self):
        e=hillside(size=32,road=False);raw=e.dumps();r=next(iter(e.data['regions']))
        d,c,report=edit(e,None,r,None,'CREATE',points=shape('RECTANGLE',[0,0],8,8,8,0))
        self.assertEqual('1.5.0',d.data['version']);self.assertEqual('1.2.0',c.data['version']);self.assertEqual(raw,e.dumps());self.assertFalse(c.data['placements'])
    def test_three_shapes_and_explicit_version_lossless_legacy(self):
        e,c,r,g,v=fixture();raw=e.dumps()
        for kind,poly in [('RECTANGLE',None),('TRAPEZOID',None),('POLYGON',[[-8,-8],[8,-8],[8,0],[0,0],[0,8],[-8,8]])]:
            d,t,p=create(e,c,r,poly,kind);self.assertEqual('1.5.0',d.data['version']);self.assertFalse(d.read_only)
            self.assertEqual(raw,e.dumps());self.assertEqual(d.dumps(),EnvironmentDocument.loads(d.dumps()).dumps())
            self.assertEqual(c.dumps(),t.dumps())
        with self.assertRaisesRegex(ValueError,'구역'):create(e,c,'missing')

    def test_edit_preserves_identity_unknown_data_and_physical_plan(self):
        e,c,r,g,v=fixture();e,c,p=create(e,c,r);e=e.edited(lambda d:d['parcels'][p].update(future={'nested':[1,{'x':2}]}));old=deepcopy(e.data['parcels'][p]);gen=EnvironmentGenerator();plan=gen.generate(e)
        d,c,_=edit(e,c,r,p,'ADD',index=0,position=[0,-8]);d,c,_=edit(d,c,r,p,'MOVE',index=1,position=[0,-7]);d,c,_=edit(d,c,r,p,'DELETE',index=1)
        self.assertEqual(old['point_ids'],d.data['parcels'][p]['point_ids']);self.assertEqual(old['future'],d.data['parcels'][p]['future']);q=gen.generate(d)
        for x in plan.components:
            if not x.component['semantic'].startswith('parcel:'):self.assertEqual(x.hash,q.by_id[x.component_id].hash)
        self.assertEqual(0,gen.metrics['terrain_generated']);self.assertEqual(0,gen.metrics['scatter_generated'])
        d,_,_=edit(d,c,r,p,'REMOVE');self.assertNotIn(p,d.data['parcels'])

    def test_self_cross_degenerate_outside_and_concave_notch_block(self):
        e,c,r,g,v=fixture()
        for poly in ([[0,0],[4,4],[0,4],[4,0]],[[0,0],[0,0],[2,2]],[[-40,0],[0,0],[0,3]]):
            with self.assertRaises(ValueError):create(e,c,r,poly,'POLYGON')
        container=[[0,0],[10,0],[10,10],[7,10],[7,3],[3,3],[3,10],[0,10]]
        self.assertFalse(contains_polygon(container,[[1,2],[9,2],[9,9],[1,9]]))
        e=e.edited(lambda d:d['regions'][r].update(bounds=[0,0,10,10],polygon=container,point_ids=[new_id('rpt') for _ in container]) if d.update(version='1.5.0') is None else None)
        with self.assertRaisesRegex(ValueError,'구역'):create(e,c,r,[[1,2],[9,2],[9,9],[1,9]],'POLYGON')

    def test_overlap_ownership_locks_and_detach(self):
        e,c,r,g,v=fixture();e,c,p=create(e,c,r)
        with self.assertRaisesRegex(ValueError,'중첩'):create(e,c,r)
        for cat,key in (('parcels',p),('regions',r),('grounds',g),('villages',v)):
            for flag in ('locked','detached'):
                bad=e.edited(lambda d:d[cat][key].update({flag:True}));raw=bad.dumps()
                with self.assertRaisesRegex(ValueError,'잠금'):edit(bad,c,r,p,'MOVE',index=0,position=[-7,-8])
                self.assertEqual(raw,bad.dumps())
        with self.assertRaises(ValueError):e.edited(lambda d:d['parcels'][p].update(owner_id=e.building_id))

    def test_site_reference_placement_fit_and_occupied_edit_delete_block(self):
        e,c,r,g,v=fixture();e,c,parcel=create(e,c,r);bp=create_blueprint('HOUSE',parameters={'site.width':6,'site.depth':5,'building.floor_count':1})
        p=placement(bp.building_id,[0,0,0]);p.update(owner_id=v,frame_id=e.data['villages'][v]['frame_id'],environment_id=e.building_id)
        c=c.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'name':'A','design_id':bp.building_id}),d['placements'].__setitem__(p['placement_id'],p)))
        d,t=connect_placement(e,c,p['placement_id'],footprint(bp.parameters),g,parcel_id=parcel)
        site=d.data['sites'][t.data['placements'][p['placement_id']]['site_id']];self.assertEqual(parcel,site['parcel_id'])
        for op in ('MOVE','REMOVE'):
            with self.assertRaisesRegex(ValueError,'사용 중'):edit(d,t,r,parcel,op,index=0,position=[-9,-8])
        outside=t.edited(lambda x:x['placements'][p['placement_id']].update(position=[12,0,0]))
        with self.assertRaisesRegex(ValueError,'범위 밖'):connect_placement(d,outside,p['placement_id'],footprint(bp.parameters),g)
        with self.assertRaisesRegex(ValueError,'참조'):d.edited(lambda x:x['parcels'].pop(parcel))

    def test_region_edit_respects_existing_parcel_and_independent_imports_fork_ids(self):
        e,c,r,g,v=fixture();e,c,p=create(e,c,r);ids=set(e.data['parcels'][p]['point_ids'])
        with self.assertRaises(ValueError):region_edit(e,c,r,'MOVE',0,[0,0])
        preset=capture(e,c,v,{});d,t,bps,v2=merge(e,c,preset,[100,0,0])
        incoming=[p for p in d.data['parcels'].values() if p['owner_id']==v2][0]
        self.assertFalse(ids&set(incoming['point_ids']));self.assertEqual('1.5.0',d.data['version'])
        moved=transform(d,v2,[120,10,0],.4);self.assertEqual(incoming['polygon'],[p for p in moved.data['parcels'].values() if p['owner_id']==v2][0]['polygon'])

if __name__=='__main__':unittest.main()
