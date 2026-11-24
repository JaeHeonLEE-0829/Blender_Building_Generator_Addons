import json,math,unittest,zipfile
from copy import deepcopy
import test_industrial_service as fixture
from building_creator.core.industrial_service import arc,line,derive,pose,angle_difference,corners

class IndustrialServiceReverseTests(unittest.TestCase):
 def test_legacy_forward_recipe_and_primitives_match_immutable305_bytes(self):
  old={}
  with zipfile.ZipFile(r'D:\blender_background_generator_addon\dist\building_creator-0.8.305.zip') as z:exec(compile(z.read('building_creator/core/industrial_service.py').decode('utf8'),'immutable305','exec'),old)
  source=fixture.IndustrialServiceTests().source();binding=source[0]['asset']['binding'];canonical=lambda x:json.dumps(x,sort_keys=True,separators=(',',':'))
  self.assertEqual(canonical(old['derive'](*source)),canonical(derive(*source)))
  for sign in (-1,1):self.assertEqual(canonical(old['arc']([2.3,-4.7],8.2,.31,sign*2.712,binding=binding)),canonical(arc([2.3,-4.7],8.2,.31,sign*2.712,binding=binding)))
  self.assertEqual(canonical(old['line']([0.,0.],[2.,0.],heading=0.,binding=binding)),canonical(line([0.,0.],[2.,0.],heading=0.,binding=binding)))
  source[-1]['loading_motion']='opaque.old.value';self.assertEqual(canonical(old['derive'](*source)),canonical(derive(*source)))

 def test_reverse_arc_contains_analytic_continuous_body_support_without_shrinking(self):
  source=fixture.IndustrialServiceTests().source();binding=source[0]['asset']['binding'];_,box=corners(binding)
  for sign in (-1,1):
   c=[2.3,-4.7];r=8.2;start=.31;sweep=sign*2.712;q=arc(c,r,start,sweep,binding=binding,motion='REVERSE');lo,hi=sorted((start,start+sweep))
   for degree in range(0,360,3):
    theta=math.radians(degree);n=[math.cos(theta),math.sin(theta)];support=[]
    for x,y in box:
     radial,tangential=r+sign*y,-sign*x;a=n[0]*radial+n[1]*tangential;b=-n[0]*tangential+n[1]*radial;ts=[lo,hi];critical=math.atan2(b,a)
     for k in range(-3,4):
      t=critical+k*math.tau
      if lo<=t<=hi:ts.append(t)
     support.append(sum(c[k]*n[k] for k in (0,1))+max(a*math.cos(t)+b*math.sin(t) for t in ts))
    exact=max(support);bound=max(sum(p[k]*n[k] for k in (0,1)) for p in q['clearance_polygon']);self.assertGreaterEqual(bound+1e-10,exact);self.assertLessEqual(bound-exact,q['max_radial_overestimate']+1e-10)
   for f in (0.,.173,1.):
    p,h=pose(q,f);self.assertAlmostEqual(r,math.dist(p,c));self.assertAlmostEqual(start+sweep*f+sign*math.pi/2+math.pi,h)
   self.assertLess(q['max_radial_overestimate'],.0006)
  reverse=line([3.,0.],[0.,0.],heading=0.,binding=binding,motion='REVERSE');self.assertEqual(([1.5,0.],0.),pose(reverse,.5))
  for end,motion in (([4.,0.],'REVERSE'),([0.,0.],'FORWARD'),([0.,0.],'NEAREST')):
   with self.assertRaises(ValueError):line([3.,0.],end,heading=0.,binding=binding,motion=motion)

 def test_reverse_loading_has_one_explicit_stop_continuous_body_pose_and_fixed_target(self):
  entry,yard,use,settings=fixture.IndustrialServiceTests().source();settings={**settings,'version':'1.1.0','loading_side':'RIGHT','loading_motion':'REVERSE'};before=deepcopy((entry,yard,use,settings));q=derive(entry,yard,use,settings)
  self.assertEqual(before,(entry,yard,use,settings));self.assertEqual(q,derive(entry,yard,use,settings));self.assertEqual(1,len(q['gear_stops']));self.assertEqual(['FORWARD','FORWARD','FORWARD','FORWARD','REVERSE','REVERSE'],[s.get('motion','FORWARD') for s in q['segments']])
  for a,b in zip(q['segments'],q['segments'][1:]):self.assertLess(math.dist(a['rear_end'],b['rear_start']),1e-7);self.assertLess(abs(angle_difference(a['heading_end'],b['heading_start'])),1e-10)
  a,b=q['segments'][3:5];stop=q['gear_stops'][0];self.assertEqual('RESERVED_TURN',stop['after_role']);self.assertEqual(a['rear_end'],stop['rear']);self.assertAlmostEqual(0.,angle_difference(a['heading_end'],stop['heading']));self.assertEqual(b['rear_start'],stop['rear']);self.assertEqual([57.3,33.25],q['loading_rear']);self.assertAlmostEqual(0.,angle_difference(pose(q['segments'][-1],1.)[1],use['loading_yaw']))
  for changed in ({'loading_motion':'AUTO'},{'version':'9.0.0'}):
   with self.assertRaises(ValueError):derive(entry,yard,use,{**settings,**changed})
  missing=deepcopy(settings);missing.pop('loading_motion')
  with self.assertRaisesRegex(ValueError,'명시'):derive(entry,yard,use,missing)

if __name__=='__main__':unittest.main()
