"""Surface4 finite pad conformity; legacy output remains opt-in."""
from copy import deepcopy
import math
import unittest
from building_creator.generators.environment import hillside,tile_mesh,tile_layout,EnvironmentGenerator,surface_sampler
from building_creator.core.ground_surface import mesh_height,polygon_area
from building_creator.core.regions import triangles
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.city import CityDocument,placement
from building_creator.core.values import new_id
from building_creator.application.commands.environment import connect_placement
from building_creator.application.commands.village import group_existing
from building_creator.application.commands.ground import conform_sites


def specimen():
    env=hillside(size=32,road=False);gid=next(iter(env.data['grounds']))
    city=CityDocument();bid=new_id('bldg');p=placement(bid,(.17,.73,0))
    city=city.edited(lambda d:(d['designs'].__setitem__(bid,{'design_id':bid,'name':'Pad'}),d['placements'].__setitem__(p['placement_id'],p)))
    env,city=connect_placement(env,city,p['placement_id'],{'width':6,'depth':5},gid,margin=1)
    env,city,owner=group_existing(env,city,'Fractional pads',pivot=[0,0,0])
    return env,city,gid


class ProtectedTerrainTests(unittest.TestCase):
    def test_explicit_transition_preserves_old_authority_and_ids(self):
        env,city,gid=specimen();raw=env.dumps();plan=EnvironmentGenerator().generate(env)
        q=conform_sites(env,city,gid);after=q['environment']
        self.assertEqual('1.28.0',after.data['version']);self.assertEqual(4,after.data['grounds'][gid]['surface_version'])
        self.assertEqual(city.dumps(),q['city'].dumps());self.assertEqual(raw,env.dumps())
        self.assertEqual(plan,EnvironmentGenerator().generate(EnvironmentDocument.loads(raw)))
        a,b=env.to_dict(),after.to_dict();a['version']=b['version'];a['revision']=b['revision'];a['grounds'][gid]['surface_version']=4
        self.assertEqual(a,b);self.assertEqual(after.dumps(),EnvironmentDocument.loads(after.dumps()).dumps())
        with self.assertRaisesRegex(ValueError,'이미'):conform_sites(after,city,gid)

    def check_mesh(self,polygon,bounds=(-8,-8,8,8)):
        g={'kind':'TERRAIN','bounds':list(bounds),'origin':[0,0,0],'slope':[.025,.07],'amplitude':.35,'cell_size':2,'tile_cells':4,'surface_version':4}
        site={'polygon':polygon,'height':1.37,'blend':3}
        mesh=tile_mesh(g,list(bounds),[site],[],[]);mesh['triangles']=mesh['faces']
        self.assertTrue(all(len(set(f))==3 for f in mesh['faces']))
        total=sum(polygon_area([mesh['vertices'][i] for i in f]) for f in mesh['faces'])
        self.assertAlmostEqual((bounds[2]-bounds[0])*(bounds[3]-bounds[1]),total,places=7)
        # Every original polygon triangle centroid, vertex and boundary midpoint
        # must have the protected height in the actual tessellation.
        points=[*polygon,*[[(a[i]+b[i])/2 for i in (0,1)] for a,b in zip(polygon,polygon[1:]+polygon[:1])]]
        points.extend([[sum(p[i] for p in t)/3 for i in (0,1)] for t in triangles(polygon)])
        for x,y in points:self.assertAlmostEqual(1.37,mesh_height(mesh,x,y),places=7)
        self.assertEqual(tile_mesh(g,list(bounds),[site],[],[]),{k:v for k,v in mesh.items() if k!='triangles'})
        return mesh

    def test_fractional_rectangles_rotations_and_concave_boundaries(self):
        for dx,dy,angle in ((.17,.73,0),(.731,.173,.27),(-.137,.021,-.61)):
            with self.subTest(dx=dx,angle=angle):
                c,s=math.cos(angle),math.sin(angle)
                self.check_mesh([[x*c-y*s+dx,x*s+y*c+dy] for x,y in ((-3,-2.5),(3,-2.5),(3,2.5),(-3,2.5))])
        self.check_mesh([[-3.17,-2.73],[3.17,-2.73],[3.17,-.13],[.17,-.13],[.17,3.73],[-3.17,3.73]])

    def test_tiles_share_cut_vertices_and_sampler_uses_actual_triangles(self):
        poly=[[-3.17,-2.73],[3.17,-2.73],[3.17,2.73],[-3.17,2.73]];self.check_mesh(poly)
        g={'kind':'TERRAIN','bounds':[-8,-8,8,8],'origin':[0,0,0],'slope':[.025,.07],'cell_size':2,'tile_cells':4,'surface_version':4}
        s={'polygon':poly,'height':1.37,'blend':3};edges={}
        for cell,bounds in tile_layout(g):
            mesh=tile_mesh(g,bounds,[s],[],[])
            for p in mesh['vertices']:
                if p[0]==0:edges.setdefault(cell[0],set()).add(tuple(p))
            sample=surface_sampler(g,bounds,[s],[],[])
            for x,y in ((-.17,-.73),(.17,.73)):
                if bounds[0]<=x<=bounds[2] and bounds[1]<=y<=bounds[3]:self.assertAlmostEqual(1.37,sample(x,y),places=7)
        self.assertEqual(edges[-1],edges[0])

    def test_unknown_surface_and_unversioned_surface4_are_read_only(self):
        env,city,gid=specimen();d=env.to_dict();d['grounds'][gid]['surface_version']=4
        self.assertTrue(EnvironmentDocument(d).read_only)
        d['version']='1.28.0';self.assertFalse(EnvironmentDocument(d).read_only)
        d['grounds'][gid]['surface_version']=5;future=EnvironmentDocument(d)
        self.assertTrue(future.read_only);self.assertEqual(d,future.to_dict())

    def test_lock_and_dependent_link_are_explicit_blocks(self):
        env,city,gid=specimen()
        for field in ('locked','detached','user_modified'):
            e=env.edited(lambda d:d['grounds'][gid].update({field:True}))
            with self.assertRaisesRegex(ValueError,gid):conform_sites(e,city,gid)
        d=env.to_dict();d['grounds'][new_id('gnd')]={**deepcopy(d['grounds'][gid]),'kind':'LINK','target_ground_id':gid,'surface_evidence':'x','template':deepcopy(d['grounds'][gid])};d['version']='1.2.0'
        with self.assertRaisesRegex(ValueError,'공동 전환'):conform_sites(EnvironmentDocument(d),city,gid)

    def test_site_order_does_not_change_geometry(self):
        g={'kind':'TERRAIN','origin':[0,0,0],'slope':[.1,.05],'cell_size':2,'surface_version':4}
        sites=[{'polygon':[[-6.3,-4.1],[-1.3,-4.1],[-1.3,.1],[-6.3,.1]],'height':1.3},
               {'polygon':[[1.7,-.1],[6.7,-.1],[6.7,4.1],[1.7,4.1]],'height':2.1}]
        self.assertEqual(tile_mesh(g,[-8,-8,8,8],sites,[],[]),tile_mesh(g,[-8,-8,8,8],list(reversed(sites)),[],[]))

