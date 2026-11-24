from copy import deepcopy
import unittest
from building_creator.core.city import CityDocument,placement
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import new_id,digest
from building_creator.generators.environment import hillside,EnvironmentGenerator
from building_creator.application.commands.ground import copy_surface,link_village
from building_creator.application.commands.village import group_existing,capture,merge,transform,remove
from building_creator.application.commands.environment import connect_placement,height_stroke
from building_creator.profiles.authoring import create_blueprint


def grid(x=0,z=0):
    vertices=[[x+i*4-20,j*4-20,z] for j in range(11) for i in range(11)];faces=[];triangles=[]
    for j in range(10):
        for i in range(10):
            k=j*11+i;faces.append([k,k+1,k+12,k+11]);triangles.extend([[k,k+1,k+12],[k,k+12,k+11]])
    return {'vertices':vertices,'faces':faces,'triangles':triangles,'face_materials':[0]*100,'extensions':{'future':{'keep':[1,2]}}}


class GroundModesTests(unittest.TestCase):
    def setUp(self):
        self.env=hillside(size=32,road=False)
        self.env=self.env.edited(lambda d:next(iter(d['grounds'].values())).update(slope=[0,0],amplitude=0))
        self.bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        self.city=CityDocument();p=placement(self.bp.building_id,(0,0,0))
        self.city=self.city.edited(lambda d:(d['designs'].__setitem__(self.bp.building_id,{'design_id':self.bp.building_id,'name':'House','extensions':{'future':4}}),d['placements'].__setitem__(p['placement_id'],p)))
        self.env,self.city=connect_placement(self.env,self.city,p['placement_id'],{'width':4,'depth':4},next(iter(self.env.data['grounds'])),margin=1)
        self.env,self.city,self.vid=group_existing(self.env,self.city,'A',pivot=[0,0,0])
        self.preset=capture(self.env,self.city,self.vid,{self.bp.building_id:self.bp})

    def target(self):return copy_surface(self.env,self.city,grid(100),[])

    def test_legacy_read_unchanged_explicit_upgrade_and_unknown_data(self):
        raw=self.env.dumps();self.assertEqual(raw,EnvironmentDocument.loads(raw).dumps())
        e,c,gid=self.target();self.assertEqual('1.2.0',e.data['version']);self.assertEqual('1.1.0',self.env.data['version'])
        self.assertEqual(e.dumps(),EnvironmentDocument.loads(e.dumps()).dumps())
        self.assertEqual({'future':{'keep':[1,2]}},e.data['grounds'][gid]['mesh']['extensions'])
        future=e.to_dict();future['version']='99.0.0';self.assertTrue(EnvironmentDocument(future).read_only)

    def test_copy_plan_is_deterministic_and_does_not_change_input(self):
        mesh=grid(100);raw=deepcopy(mesh);e,c,gid=copy_surface(self.env,self.city,mesh,[])
        before=e.dumps();a=EnvironmentGenerator().generate(e);b=EnvironmentGenerator().generate(e)
        self.assertEqual(a,b);self.assertEqual(before,e.dumps());self.assertEqual(raw,mesh)
        item=next(x for x in a.components if x.geometry_value('ground_id')==gid)
        self.assertEqual('ENV_MESH',item.geometry_value('kind'));self.assertEqual(mesh['vertices'],item.geometry_value('vertices'))

    def test_height_brush_edits_copy_and_protects_sites(self):
        e,c,gid=self.target();sid=new_id('site');g=e.data['grounds'][gid]
        e=e.edited(lambda d:d['sites'].__setitem__(sid,{'ground_id':gid,'polygon':[[98,-2],[102,-2],[102,2],[98,2]],'height':0,'blend':1,'owner_id':e.building_id,'frame_id':g['frame_id']}))
        before=deepcopy(e.data['grounds'][gid]['mesh']);desired=height_stroke(e,gid,[100,0,0],10,2)
        plan=EnvironmentGenerator().generate(desired);mesh=next(x for x in plan.components if x.geometry_value('ground_id')==gid).payload['geometry']
        self.assertEqual(before,e.data['grounds'][gid]['mesh']);self.assertTrue(any(p[2]>0 for p in mesh['vertices']))
        self.assertTrue(all(p[2]==0 for p in mesh['vertices'] if 98<=p[0]<=102 and -2<=p[1]<=2))
        with self.assertRaisesRegex(ValueError,'정점'):height_stroke(e,gid,[900,900,0],1,1)

    def test_link_keeps_sites_local_layout_and_independent_designs(self):
        e,c,target=self.target();e,c,designs,vid=merge(e,c,self.preset,[100,0,0],validate=False)
        before=e.to_dict();city=c.dumps();linked,c=link_village(e,c,vid,target,'boundary-evidence')
        self.assertEqual(city,c.dumps());self.assertEqual(before['sites'],linked.data['sites']);self.assertEqual(before['vegetation'],linked.data['vegetation'])
        self.assertTrue(set(designs).isdisjoint(self.city.data['designs']))
        aliases=[g for g in linked.data['grounds'].values() if g.get('owner_id')==vid]
        self.assertEqual(['LINK'],[g['kind'] for g in aliases]);self.assertEqual(target,aliases[0]['target_ground_id'])
        plan=EnvironmentGenerator().generate(linked)
        self.assertTrue(any(x.geometry_value('kind')=='ENV_GROUND_LINK' for x in plan.components))
        self.assertFalse(any(x.component.get('owner_id')==vid and x.component['semantic'].startswith('terrain:') for x in plan.components))
        old_plan=EnvironmentGenerator().generate(e)
        old={x.component_id:x.geometry_value('groups') for x in old_plan.components if x.component.get('owner_id')==vid and x.geometry_value('kind')=='ENV_SCATTER'}
        new={x.component_id:x.geometry_value('groups') for x in plan.components if x.component.get('owner_id')==vid and x.geometry_value('kind')=='ENV_SCATTER'}
        self.assertEqual(old,new)

    def test_bad_target_cycle_and_protection_block(self):
        e,c,target=self.target()
        with self.assertRaises(ValueError):link_village(e,c,self.vid,'missing','x')
        own=next(k for k,g in e.data['grounds'].items() if g.get('owner_id')==self.vid)
        with self.assertRaises(ValueError):link_village(e,c,self.vid,own,'x')
        e=e.edited(lambda d:d['grounds'][own].update(locked=True))
        with self.assertRaisesRegex(ValueError,'보호'):link_village(e,c,self.vid,target,'x')

    def test_link_rejects_conflicts_without_moving_existing_buildings(self):
        e,c,target=copy_surface(self.env,self.city,grid(),[])
        before=(e.dumps(),c.dumps())
        # A new village at A's protected plots still conflicts, irrespective of ground mode.
        both,town,_,vid=merge(e,c,self.preset,[0,0,0],validate=False)
        with self.assertRaises(ValueError):link_village(both,town,vid,target,'x')
        self.assertEqual(before,(e.dumps(),c.dumps()))

    def test_link_blocks_unannounced_frame_change_and_portable_resource_export(self):
        e,c,target=self.target();e,c,designs,vid=merge(e,c,self.preset,[100,0,0],validate=False);e,c=link_village(e,c,vid,target,'x')
        with self.assertRaisesRegex(ValueError,'지면'):transform(e,vid,[101,0,0],0)
        with self.assertRaises(ValueError):capture(e,c,vid,{**designs,self.bp.building_id:self.bp})

    def test_malformed_mesh_and_changed_hash_are_rejected(self):
        from building_creator.core.ground_surface import validate_mesh
        mesh=grid();mesh['triangles'][0][0]=999
        with self.assertRaises(ValueError):validate_mesh(mesh)
        e,c,gid=self.target();d=e.to_dict();d['grounds'][gid]['mesh']['vertices'][0][2]=5
        with self.assertRaisesRegex(ValueError,'checksum'):EnvironmentDocument(d)

    def test_exact_projected_coverage_detects_tiny_holes_and_overlapping_triangles(self):
        from building_creator.core.ground_surface import uncovered_area
        polygon=[[0,0],[2,0],[2,2],[0,2]]
        triangles=[[[0,0,0],[2,0,0],[2,2,0]],[[0,0,0],[2,2,0],[0,2,0]]]
        self.assertAlmostEqual(0,uncovered_area(polygon,triangles*2))
        self.assertAlmostEqual(2,uncovered_area(polygon,triangles[:1]*2))
        # A 1cm square hole between regular grid samples remains uncovered.
        vertices=[[0,0,0],[2,0,0],[2,2,0],[0,2,0],[.315,.315,0],[.325,.315,0],[.325,.325,0],[.315,.325,0]]
        faces=[[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]]
        ring=[[vertices[i] for i in t] for a,b,c,d in faces for t in ((a,b,c),(a,c,d))]
        self.assertAlmostEqual(.0001,uncovered_area(polygon,ring))

    def test_delete_linked_village_keeps_target_and_blocks_other_connection(self):
        e,c,target=self.target();e,c,designs,vid=merge(e,c,self.preset,[100,0,0],validate=False);e,c=link_village(e,c,vid,target,'x')
        old=deepcopy(e.data['grounds'][target]);deleted,_,_=remove(e,c,vid,remove_terrain=True)
        self.assertEqual(old,deleted.data['grounds'][target]);self.assertIn(self.vid,deleted.data['villages'])
        from building_creator.application.commands.ground import link_village as link
        own=next(k for k,g in e.data['grounds'].items() if g.get('owner_id')==self.vid)
        # A village target cannot be deleted while another village references it.
        e=e.edited(lambda d:next(g for g in d['grounds'].values() if g['kind']=='LINK').update(target_ground_id=own))
        with self.assertRaisesRegex(ValueError,'연결'):remove(e,c,self.vid,remove_terrain=True)

    def test_contact_points_include_narrow_peak_and_path_edge_intersections(self):
        from building_creator.core.ground_surface import contact_points
        triangles=[[[0,0,0],[2,0,0],[.313,.317,.8]],[[0,0,0],[.313,.317,.8],[0,2,0]]]
        self.assertIn((.313,.317),contact_points([[0,0],[2,0],[2,2],[0,2]],triangles))
        points=contact_points([[0,.2],[2,.2]],triangles)
        self.assertTrue(any(0<x<.4 and abs(y-.2)<1e-8 for x,y in points))


if __name__=='__main__':unittest.main()

