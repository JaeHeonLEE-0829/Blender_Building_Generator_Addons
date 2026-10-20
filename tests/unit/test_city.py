import math
import unittest
from building_creator.core.city import CityDocument,placement,footprint,corners,overlaps,collisions,snap
from building_creator.core.values import new_id
from building_creator.core.contracts.generation import PlanDiffService


class CityTests(unittest.TestCase):
    def setUp(self):
        self.did=new_id('bldg')
        self.city=CityDocument().edited(lambda d:d['designs'].update({
            self.did:{'design_id':self.did,'name':'Apartment','vendor_data':{'x':1}}}))
        self.shape=footprint({'site.width':10,'site.depth':6})

    def test_unique_placement_ids_and_design_reference(self):
        values=[placement(self.did) for _ in range(300)]
        self.assertEqual(300,len({p['placement_id'] for p in values}))
        city=self.city.edited(lambda d:d['placements'].update({p['placement_id']:p for p in values}))
        self.assertEqual(301,len(city.plan().components))
        self.assertEqual(city.hash,city.plan().input_hash)

    def test_unknown_data_and_future_version_survive(self):
        data=self.city.to_dict(); data['vendor']={'a':[1,2]}
        city=CityDocument(data).edited(lambda d:d['extensions'].update({'vendor':'test'}))
        self.assertEqual(data['vendor'],city.data['vendor'])
        data['version']='2.0.0'; future=CityDocument(data)
        self.assertTrue(future.read_only)
        self.assertEqual(data,future.to_dict())
        with self.assertRaises(ValueError): future.edited(lambda d:d.clear())
        self.assertEqual(data,CityDocument.loads(future.dumps()).to_dict())
        with self.assertRaisesRegex(ValueError,'Duplicate city JSON'):
            CityDocument.loads('{"version":"1.0.0","version":"2.0.0"}')

    def test_reject_bad_transforms_and_missing_design(self):
        for p in (placement(new_id('bldg')),placement(self.did,yaw=math.nan),
                  placement(self.did,clearance=-1),placement(self.did,position=(1,2))):
            with self.assertRaises(ValueError):
                self.city.edited(lambda d:d['placements'].update({p['placement_id']:p}))

    def test_move_diff_only_one_placement(self):
        p=placement(self.did)
        old=self.city.edited(lambda d:d['placements'].update({p['placement_id']:p}))
        new=old.edited(lambda d:d['placements'][p['placement_id']].update(position=[30,4,2],yaw=.7))
        changes=PlanDiffService().diff(old.plan(),new.plan()).changes
        self.assertEqual(1,len(changes))
        self.assertEqual(p['placement_id'],changes[0].after.payload['geometry']['placement_id'])
        self.assertEqual(old.data['designs'],new.data['designs'])

    def test_rotated_footprint_clearance_and_edge_contact(self):
        a=placement(self.did,clearance=0)
        b=placement(self.did,position=(10,0,0),clearance=0)
        self.assertFalse(overlaps(corners(a,self.shape),corners(b,self.shape)))
        b['position'][0]=9.9
        self.assertTrue(overlaps(corners(a,self.shape),corners(b,self.shape)))
        b.update(position=[8,0,0],yaw=math.pi/2)
        self.assertFalse(overlaps(corners(a,self.shape),corners(b,self.shape)))
        b['clearance']=.1
        self.assertTrue(overlaps(corners(a,self.shape),corners(b,self.shape)))

    def test_grid_and_adjacent_alignment(self):
        p=placement(self.did,(10.7,.2,3),clearance=.5)
        other=placement(self.did,clearance=.5)
        result=snap(p,self.shape,{'a':other},{self.did:self.shape},grid=0,align_distance=.75)
        self.assertEqual([11.,0.,3],result['position'])
        self.assertEqual([],collisions(result,self.shape,{'a':other},{self.did:self.shape}))
        result=snap(p,self.shape,{}, {},grid=2,align_distance=0)
        self.assertEqual([10,0,3],result['position'])

    def test_replacement_uses_new_footprint(self):
        small=footprint({'site.width':2,'site.depth':2})
        a=placement(self.did,(5,0,0),clearance=0); b=placement(self.did,clearance=0)
        self.assertEqual([],collisions(a,small,{'b':b},{self.did:small}))
        self.assertEqual(['b'],collisions(a,self.shape,{'b':b},{self.did:self.shape}))


if __name__=='__main__': unittest.main()
