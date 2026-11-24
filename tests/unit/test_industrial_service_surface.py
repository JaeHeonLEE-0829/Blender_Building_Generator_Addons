import math,unittest
from copy import deepcopy
from building_creator.core.industrial_service import derive,pose
from building_creator.generators.industrial_service import top_mesh
from building_creator.generators.access import connected
from building_creator.core.ground_surface import mesh_height,polygon_area
import test_industrial_service as service_helpers


class IndustrialServiceSurfaceTests(unittest.TestCase):
    def source(self):
        e,y,u,s=service_helpers.IndustrialServiceTests().source();route=derive(e,y,u,s)
        existing={'vertices':[[62.35,3.5,.02],[65.65,3.5,.02],[65.65,54.94,.02],[62.35,54.94,.02]],'faces':[[0,1,2,3]]}
        surface=[[[0.,0.,0.],[100.,0.,0.],[100.,80.,0.]],[[0.,0.,0.],[100.,80.,0.],[0.,80.,0.]]]
        return route,y,existing,surface

    def test_new_connector_has_no_duplicate_top_and_respects_both_original_floors(self):
        route,yard,existing,surface=self.source();before=deepcopy((route,yard,existing,surface));g=top_mesh(route,surface,existing,yard_polygon=yard['polygon']);self.assertTrue(g['faces']);self.assertEqual(before,(route,yard,existing,surface))
        # Explicit union with untouched old site, then add the untouched yard
        # top only to the read-only floor query. They remain distinct owners.
        joined=connected(existing,g,.36);vertices=list(joined['vertices']);up=[];edges={}
        for f in joined['faces']:
            for a,b in zip(f,f[1:]+f[:1]):edges[tuple(sorted((a,b)))]=edges.get(tuple(sorted((a,b))),0)+1
            for i in range(1,len(f)-1):
                t=[f[0],f[i],f[i+1]];a,b,c=[vertices[j] for j in t]
                if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>1e-10:up.append(t)
        self.assertTrue(all(n==2 for n in edges.values()),set(edges.values()))
        for triangle in yard['surface']:
            start=len(vertices);vertices.extend([[p[0],p[1],p[2]+.025] for p in triangle]);up.append([start,start+1,start+2])
        query={'vertices':vertices,'triangles':up}
        self.assertAlmostEqual(.02,mesh_height(query,64.,35.95))
        self.assertAlmostEqual(.025,mesh_height(query,37.3,43.95))
        # Independent poses throughout every line and arc. A whole continuous
        # envelope proof remains mandatory in the native acceptance boundary.
        for segment in route['segments']:
            for i in range(101):
                rear,yaw=pose(segment,i/100);co,si=math.cos(yaw),math.sin(yaw)
                for x in (-1.8,2.5,6.8):
                    for y in (-1.55,0.,1.55):
                        at=[rear[0]+co*x-si*y,rear[1]+si*x+co*y];z=mesh_height(query,*at);self.assertTrue(.0199999<=z<=.0250001,(segment['role'],at,z))

    def test_missing_or_duplicate_capture_is_an_explicit_block(self):
        route,yard,existing,surface=self.source()
        # The original lower half actually covers all new exterior paving.
        # Remove that relevant half, rather than declaring valid coverage bad.
        for bad in (surface[1:],surface+surface):
            with self.assertRaisesRegex(ValueError,'실제 지면'):top_mesh(route,bad,existing,yard_polygon=yard['polygon'])

    def test_normal_join_remains_byte_for_byte_equal_to_installed300(self):
        from pathlib import Path
        import zipfile
        previous={};path=Path(r'D:\blender_background_generator_addon\dist\building_creator-0.8.300.zip')
        with zipfile.ZipFile(path) as archive:source=archive.read('building_creator/generators/access.py').decode('utf8')
        exec(compile(source,str(path),'exec'),previous)
        original={'vertices':[[0.,0.,.2],[3.,0.,.2],[3.,8.,.2],[0.,8.,.2]],'faces':[[0,1,2,3]]}
        extra={'vertices':[[-3.,0.,0.],[0.,0.,.2],[0.,3.,.2],[-3.,3.,0.]],'faces':[[0,1,2,3]]}
        for thickness in (0.,.36):self.assertEqual(previous['connected'](original,extra,thickness),connected(original,extra,thickness))

    def test_native_triangulation_uses_identical_positive_top_negative_bottom_triangles(self):
        from building_creator.generators.access import native_top
        # Real301 failed bottom fan points; their float32 cross is positive
        # despite being a nominally collinear descending bottom edge.
        points=[[61.776920318603516,46.26640701293945,.1],[61.86034393310547,46.2191162109375,.1],[61.92051315307617,46.18500900268555,.1],[62.,47.,.1],[61.,47.,.1]]
        vs,faces=native_top(points,[list(range(len(points)))])
        def cross(f):
            a,b,c=[vs[k] for k in f];return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
        self.assertTrue(all(len(f)==3 and cross(f)>0 and cross(list(reversed(f)))<0 for f in faces))
        from array import array
        expected=array('f',[v for p in points for v in p]);self.assertEqual({tuple(expected[i:i+3]) for i in range(0,len(expected),3)},{tuple(p) for p in vs})
        route,yard,existing,surface=self.source();g=top_mesh(route,surface,existing,yard_polygon=yard['polygon']);closed=connected(existing,g,.36,native_triangles=True);edges={}
        for f in closed['faces']:
            for a,b in zip(f,f[1:]+f[:1]):edges[tuple(sorted((a,b)))]=edges.get(tuple(sorted((a,b))),0)+1
        self.assertTrue(all(n==2 for n in edges.values()),set(edges.values()))


if __name__=='__main__':unittest.main()
