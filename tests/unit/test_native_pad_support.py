"""Regression coordinates and RNA triangle vertices captured from the saved F400 baseline."""
import json
import math
from pathlib import Path
import struct
import unittest

from building_creator.core.ground_projection import GroundProjection
from building_creator.generators.environment import tile_mesh
from building_creator.generators.native_pad_support import native_support_sites, support_contour


def f32(value):
    return struct.unpack('f', struct.pack('f', value))[0]


def realized(mesh):
    return GroundProjection([[f32(v) for v in point] for point in mesh['vertices']], mesh['faces'])


def hits(surface, point):
    # Strict containment in observed geometry. Do not search for a nearest face.
    x, y = surface.local(point)
    contacts = []
    for tri, nz in surface.normals:
        a, b, c = tri
        det = (b[1]-c[1])*(a[0]-c[0])+(c[0]-b[0])*(a[1]-c[1])
        if not det:
            continue
        u = ((b[1]-c[1])*(x-c[0])+(c[0]-b[0])*(y-c[1])) / det
        v = ((c[1]-a[1])*(x-c[0])+(a[0]-c[0])*(y-c[1])) / det
        w = 1-u-v
        if min(u,v,w) >= 0:
            contacts.append((a[2]*u+b[2]*v+c[2]*w+surface.origin[2],nz))
    return contacts


def rect(x0,y0,x1,y1):
    return [[x0,y0],[x1,y0],[x1,y1],[x0,y1]]


class NativePadTests(unittest.TestCase):
    def test_reopened_steep_triangles_and_regenerated_native_planes(self):
        fixture = json.loads(Path(__file__).with_name('native_pad_contacts.json').read_text(encoding='utf-8'))
        for case in fixture['cases']:
            point, site = case['point'], case['site']
            with self.subTest(point=point):
                old = GroundProjection(case['observed_steep'], [[0,1,2]])
                old_hits = hits(old, point)
                self.assertTrue(old_hits)
                self.assertTrue(all(0 < nz < .25 for _,nz in old_hits))
                mesh = tile_mesh(fixture['ground'],case['bounds'],[site],case['roads'],[])
                fixed = hits(realized(mesh), point)
                self.assertTrue(fixed)
                top = max(z for z,_ in fixed)
                self.assertAlmostEqual(top, f32(site['height']), places=7)
                self.assertTrue(any(abs(z-top)<1e-7 and nz>.99999 for z,nz in fixed))

    def test_rotated_pad_seam_and_hole_remain_finite(self):
        ground = dict(kind='TERRAIN',origin=[0,0,0],slope=[.05,.1],cell_size=1,surface_version=4)
        c,s = math.cos(.42),math.sin(.42)
        poly = [[160+x*c-y*s,192+x*s+y*c] for x,y in rect(-2.1,-1.25,2.1,1.25)]
        site = {'polygon':poly,'height':2.}
        meshes = [tile_mesh(ground,b,[site],[],[]) for b in ([156,188,160,196],[160,188,164,196])]
        seams = [{tuple(map(f32,v)) for v in m['vertices'] if v[0]==160} for m in meshes]
        self.assertEqual(*seams)
        surfaces = [realized(mesh) for mesh in meshes]
        for point in poly:
            found = [hit for surf in surfaces for hit in hits(surf,point)]
            self.assertTrue(any(abs(z-2)<1e-7 and nz>.99999 for z,nz in found))
        self.assertFalse(any(hits(surf,[164.001,193]) for surf in surfaces))

    def test_internal_hole_has_no_contact_despite_surrounding_upward_faces(self):
        outer = rect(-2,-2,2,2)
        inner = rect(-.01,-.01,.01,.01)
        vertices = [[*p,0.] for p in outer+inner]
        faces = []
        for i in range(4):
            j = (i+1) % 4
            faces.extend(([i,j,j+4],[i,j+4,i+4]))
        surface = GroundProjection(vertices,faces)
        self.assertTrue(hits(surface,[.02,0.]))
        self.assertEqual([],hits(surface,[0.,0.]))
        with self.assertRaisesRegex(ValueError,'빈 공간'):
            surface.covered(rect(-.005,-.005,.005,.005))

    def test_legacy_and_representable_pads_keep_their_geometry(self):
        poly = rect(0,0,1,1)
        self.assertIs(poly,support_contour(poly))
        g = dict(kind='TERRAIN',origin=[0,0,0],slope=[.05,.1],cell_size=1,surface_version=3)
        from unittest.mock import patch
        with patch('building_creator.generators.native_pad_support.native_support_sites',side_effect=AssertionError):
            tile_mesh(g,[-2,-2,2,2],[{'polygon':rect(-.7,-.8,.71,.91),'height':1.}],[],[])

    def test_only_new_interference_is_rejected(self):
        site = {'placement_id':'pad-A','polygon':rect(0,0,100.000001,2),'height':1}
        # The exact y=0 edge already touches this road. Changing the far x
        # coordinate adds no road footprint, even at the original shared corner.
        tangent = {'width':1.,'points':[[-1,-.5,1],[110,-.5,1]],'surface_version':3}
        self.assertGreater(native_support_sites([site],[tangent])[0]['polygon'][1][0],100.000001)
        other = {'placement_id':'pad-B','polygon':rect(100.000002,0,101,2),'height':2}
        with self.assertRaisesRegex(ValueError,'pad-A, pad-B'):
            native_support_sites([site,other],[])
        road = {'width':1.,'points':[[100.500002,-1,2],[100.500002,3,2]],'point_ids':['road-a','road-b'],'surface_version':3}
        with self.assertRaisesRegex(ValueError,'pad-A.*road-a'):
            native_support_sites([site],[road])
