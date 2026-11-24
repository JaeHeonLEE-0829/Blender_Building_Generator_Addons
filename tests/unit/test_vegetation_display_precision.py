import json,struct,unittest
from building_creator.core.vegetation import selection_snapshot,edit_display_input

class VegetationDisplayPrecision(unittest.TestCase):
    def setUp(self):
        self.row=[268.14710002288854,24.685392538338288,7.450580596923828e-9,1.200000000001,-2.8435165425901094,6,'stable-point',{'future':[17,31]}]
        self.frame={'origin':[17.123,3.456,1.234],'yaw':.137}
        f=lambda x:struct.unpack('f',struct.pack('f',x))[0]
        self.display={'position':[f(x) for x in self.row[:3]],'scale':f(self.row[3]),'yaw':f(self.row[4])}
        self.snapshot=json.loads(json.dumps(selection_snapshot('ground','TREE',self.row,self.frame,self.display)))

    def test_unchanged_display_retains_authority_doubles_without_tolerance(self):
        cfg,pos=edit_display_input(self.snapshot,'ground','TREE',self.row,self.frame,self.display,{'scale':self.display['scale'],'yaw':self.display['yaw'],'family':2})
        self.assertIsNone(pos);self.assertEqual(self.row[3],cfg['scale']);self.assertEqual(self.row[4],cfg['yaw']);self.assertEqual(2,cfg['family'])

    def test_single_float32_step_is_a_real_user_edit(self):
        display=dict(self.display);bits=struct.unpack('I',struct.pack('f',display['yaw']))[0];display['yaw']=struct.unpack('f',struct.pack('I',bits+1))[0]
        cfg,pos=edit_display_input(self.snapshot,'ground','TREE',self.row,self.frame,display,{'scale':display['scale'],'yaw':display['yaw']})
        self.assertIsNone(pos);self.assertEqual(display['yaw'],cfg['yaw']);self.assertNotEqual(self.row[4],cfg['yaw'])
        display['position']=[*self.display['position']];display['position'][0]+=1e-4
        _,pos=edit_display_input(self.snapshot,'ground','TREE',self.row,self.frame,display,cfg);self.assertEqual(display['position'],pos)

    def test_stale_point_frame_or_unknown_tail_requires_explicit_repick(self):
        for row,frame in [([self.row[0]+1,*self.row[1:]],self.frame),(self.row,{**self.frame,'yaw':.138}),([*self.row[:7],{'future':[18]}],self.frame)]:
            with self.assertRaisesRegex(ValueError,'다시 확인'):edit_display_input(self.snapshot,'ground','TREE',row,frame,self.display,{'scale':1,'yaw':0})

    def test_other_population_or_lock_metadata_is_not_an_authority_float_cache(self):
        before=json.dumps(self.snapshot,sort_keys=True);options={'scale':2,'yaw':1,'unrelated':{'future':17}}
        display={**self.display,'scale':2,'yaw':1};cfg,pos=edit_display_input(self.snapshot,'ground','TREE',self.row,self.frame,display,options)
        self.assertEqual(options,cfg);self.assertIsNone(pos);self.assertEqual(before,json.dumps(self.snapshot,sort_keys=True))

    def test_no_position_edit_does_not_resample_stored_height(self):
        from test_vegetation_edit import fixture_points
        from building_creator.core.values import digest
        from building_creator.core.vegetation import rows
        from building_creator.application.commands.vegetation import stroke
        from building_creator.generators.environment import EnvironmentGenerator
        e,c,g=fixture_points();d=e.to_dict();d['vegetation'][g]['frozen_points']['TREE'][0][2]=1.737e-8;d['vegetation'][g]['layout_hash']=digest(d['vegetation'][g]['frozen_points']);e=type(e)(d)
        q=stroke(e,c,g,EnvironmentGenerator().generate(e),[[-10,0,0]],'EDIT',{'scale':1.2,'yaw':.3,'variant':2},lambda x,y:0,entity_id='old-tree')
        self.assertEqual(1.737e-8,next(p for _,p in rows(q['environment'].data['vegetation'][g]) if p[6]=='old-tree')[2])
