from unittest import TestCase
from unittest.mock import patch

from building_creator.application.commands.facilities import propose
from building_creator.application.commands.village import capture,group_existing,merge,transform
from building_creator.blender.environment_preview import component_lines,lines
from building_creator.core.city import CityDocument
from building_creator.core.contracts.generation import PlannedComponent
from building_creator.core.frames import point
from building_creator.generators.environment import EnvironmentGenerator,hillside


class CompleteBlockoutTests(TestCase):
    def test_current_mode_and_frame_scope_match_fresh_full_plans(self):
        env=hillside(size=64,road=False)
        gid=next(iter(env.data['grounds']))
        env=env.edited(lambda d:d['grounds'][gid].update(slope=[0,0],amplitude=0))
        env,city,vid=group_existing(env,CityDocument(),'Destination',[0,0,0])
        floor=[[[-32,-32,0],[32,-32,0],[32,32,0]],[[-32,-32,0],[32,32,0],[-32,32,0]]]
        add=propose(env,city,next(iter(env.data['regions'])),'CREATE',kind='BIN',position=[10,10],surface_triangles=floor)
        self.assertFalse(add['blocked'],add['report'])
        env=add['environment']
        preset=capture(env,city,vid,{})
        desired,_,_,second=merge(env,city,preset,[140,0,0],.61)
        planner=EnvironmentGenerator()
        final=planner.generate(env)
        first=planner.generate(env,blockout=True)
        self.assertTrue(all(v.geometry_value('blockout') is True for v in first.components))
        second_plan=planner.generate(desired,blockout=True)
        self.assertGreaterEqual(planner.metrics['blockout_frames_reused'],1)
        self.assertTrue(all(v is second_plan.by_id[v.component_id] for v in first.components))
        moved=transform(desired,second,[165,24,0],.39)
        for document,mode in ((desired,True),(moved,True),(env,False)):
            expected=EnvironmentGenerator().generate(document,mode)
            got=planner.generate(document,mode)
            self.assertEqual(expected.input_hash,got.input_hash)
            self.assertEqual([v.payload_json for v in expected.components],[v.payload_json for v in got.components])
        self.assertEqual(final.hash,got.hash)
        # Previously computed geometry cannot replace local validation after an edit.
        edited=env.edited(lambda d:next(iter(d['facilities'].values()))['extensions'].update(unknown_locked_record=[1]))
        planner.generate(env,True)
        checked=planner.generate(edited,True)
        self.assertEqual(0,planner.metrics.get('blockout_frames_reused',0))
        self.assertEqual(EnvironmentGenerator().generate(edited,True).hash,checked.hash)

    def test_draw_indices_frame_and_geometry_storage(self):
        g={'kind':'ENV_MESH','vertices':[[0.,0.,0.],[3.,.5,1.],[2.,3.,-2.],[0.,2.,9.]],
           'faces':[[0,1,2],[0,2,3]],'frame':{'origin':[130.,-7.,2.],'yaw':.173}}
        expected=[point(g['frame'],g['vertices'][index]) for face in g['faces']
                  for pair in zip(face,face[1:]+face[:1]) for index in pair]
        self.assertEqual(expected,lines(g))
        entry=PlannedComponent.create({'component_id':'sample'},g)
        draw=lambda:[list(p) for p in component_lines(entry)]
        self.assertEqual(expected,draw())
        with patch.object(PlannedComponent,'payload',property(lambda _: self.fail('Decoded cached geometry'))):
            self.assertEqual(expected,draw())
        g['frame']['origin'][0]+=1
        changed=PlannedComponent.create({'component_id':'sample'},g)
        self.assertNotEqual(expected,[list(p) for p in component_lines(changed)])
