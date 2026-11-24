"""Focused existing direct-part edit/lock/save audit beyond the window sample."""
from copy import deepcopy
import bpy,unittest
from mathutils import Vector,Quaternion
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.adapters.editing import resolve_edit
from building_creator.blender.village_runtime import inventory
from building_creator.application.commands.editing import set_component_lock
from building_creator.application.commands.designs import capture_preset,validate_preset
from building_creator.profiles.authoring import create_blueprint


class ArchitecturalDirectPartsNative(unittest.TestCase):
    def setUp(self):
        self.previous=bpy.context.window.scene;self.scene=bpy.data.scenes.new('Private direct architectural part audit');bpy.context.window.scene=self.scene;self.ids=inventory()

    def tearDown(self):
        bpy.context.window.scene=self.previous
        for o in list(self.scene.objects):bpy.data.objects.remove(o,do_unlink=True)
        bpy.data.scenes.remove(self.scene)
        for kind in ('texts','collections','meshes','materials','images','node_groups'):
            values=getattr(bpy.data,kind)
            for v in list(values):
                if v.as_pointer() not in self.ids[kind] and v.users==0:values.remove(v)

    def check_part(self,semantic,style):
        svc=runtime.service(self.scene);bp=create_blueprint('APARTMENT',parameters={'building.style':style,'building.floor_count':2,'vegetation.count':0})
        bp,plan,_=svc.generate(bp);cid=next(k for k,c in bp.to_dict()['components'].items() if c['semantic']==semantic)
        obj=next(o for o in self.scene.objects if o.get('bc_component_id')==cid);old=bp.component(cid);host=bp.component(old['host_id'])
        vertices=[tuple(v.co) for v in obj.data.vertices];obj.location+=Quaternion(host['transform']['rotation_quaternion'])@Vector((.01,0,0));self.scene.view_layers[0].update();matrix=tuple(map(tuple,obj.matrix_world))
        bp,plan=resolve_edit(self.scene,obj,bp,plan,'ACCEPT',runtime.diagnostics());accepted=bp.component(cid)
        self.assertEqual('OVERRIDDEN',accepted['state']['override']);self.assertEqual(matrix,tuple(map(tuple,obj.matrix_world)));self.assertEqual(vertices,[tuple(v.co) for v in obj.data.vertices]);self.assertEqual([],svc.health(bp,plan))
        bp,plan,_=svc.generate(set_component_lock(bp,cid,True),plan);locked=deepcopy(accepted);locked['state']['lock']='LOCKED';self.assertEqual(locked,bp.component(cid));self.assertEqual(matrix,tuple(map(tuple,obj.matrix_world)))
        stored=validate_preset(capture_preset(bp,'Direct '+semantic));self.assertEqual(locked,stored.component(cid));self.assertEqual([],svc.health(bp,plan))
        for action in ('ACCEPT','RESTORE','DETACH'):
            with self.assertRaises(ValueError):resolve_edit(self.scene,obj,bp,plan,action,runtime.diagnostics())
        bp,plan,_=svc.generate(set_component_lock(bp,cid,False),plan);self.assertEqual(accepted,bp.component(cid));self.assertEqual([],svc.health(bp,plan))
        self.assertEqual(bp.dumps(),load_blueprint(bp.building_id).dumps());self.assertEqual(plan.manifest(),load_plan(bp.building_id).manifest())

    def test_seoul_door_direct_wall_move_accept_lock_save(self):self.check_part('OPENING.DOOR.MAIN','SEOUL_LOWRISE')
    def test_showa_corner_direct_move_accept_lock_save(self):self.check_part('FACADE.CORNER','TOKYO_SHOWA')
    def test_seoul_balcony_direct_move_accept_lock_save(self):self.check_part('EXTERIOR.BALCONY','SEOUL_LOWRISE')
