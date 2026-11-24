"""Minimum native checks for explicit removal of an applied terrain layer."""
from test_ground_modes import GroundModesIntegrationTests,inventory
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.blender.terrain_application import proposal,unapply_proposal
from building_creator.application.commands.village import capture,merge
import bpy


class TerrainUnapplyNative(GroundModesIntegrationTests):
    def test_unapply_blocks_incompatible_base_without_mutation(self):
        env,city,vid,bps=self.village(buildings=True);preset=capture(env,city,vid,bps)
        source=self.source(x=-100,z=-2);source.rotation_euler.z=0;source.scale=(1,1,1);self.scene.view_layers[0].update()
        copied,target=self.copy(source);env,city=load_environment(self.scene),load_city(self.scene)
        merged,town,designs,other=merge(env,city,preset,[100,0,0],validate=False)
        applied,town,bindings,_=proposal(self.scene,merged,town,other,target)
        self.import_commit(applied,town,designs,bindings)
        before=self.state();ids=inventory();mesh=target.data.as_pointer()
        with self.assertRaises(ValueError):unapply_proposal(self.scene,load_environment(self.scene),load_city(self.scene),other)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(mesh,target.data.as_pointer())

    def test_flat_surface_unapply_cancel_commit_and_protected_mismatch(self):
        env,city,vid,bps=self.village(buildings=True);preset=capture(env,city,vid,bps)
        source=self.source(x=-100,z=0);source.rotation_euler.z=0;source.scale=(1,1,1);self.scene.view_layers[0].update()
        vertices=[[-32+i*2,-32+j*2,2 if (i,j)==(25,25) else 0] for j in range(33) for i in range(33)]
        faces=[]
        for j in range(32):
            for i in range(32):
                k=j*33+i;faces.extend([[k,k+1,k+34],[k,k+34,k+33]])
        source.data.clear_geometry();source.data.from_pydata(vertices,[],faces);source.data.update();self.scene.view_layers[0].update()
        copied,target=self.copy(source);env,city=load_environment(self.scene),load_city(self.scene)
        base=[tuple(v.co) for v in target.data.vertices]
        merged,town,designs,other=merge(env,city,preset,[100,0,0],validate=False)
        applied,town,bindings,_=proposal(self.scene,merged,town,other,target)
        self.import_commit(applied,town,designs,bindings)
        self.assertNotEqual(base,[tuple(v.co) for v in target.data.vertices])
        old=load_environment(self.scene);town=load_city(self.scene);before=self.state();ids=inventory()
        desired,desired_city,_,report=unapply_proposal(self.scene,old,town,other)
        self.assertEqual([(copied['ground_id'],next(g for g,v in old.data['grounds'].items() if v.get('owner_id')==other))],report['ground_pairs'])
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.scene.bc_environment.village=other
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='UNAPPLY',village_id=other))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'))
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        def fail(phase):
            if phase=='PRECOMMIT':raise RuntimeError('unapply failure')
        with self.assertRaisesRegex(Exception,'unapply failure'):self.publish({'environment':desired,'city':desired_city},fault=fail)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='UNAPPLY',village_id=other))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
        self.assertEqual('LINK',load_environment(self.scene).data['villages'][other]['ground_mode'])
        self.assertEqual(town.dumps(),load_city(self.scene).dumps())
        self.assertEqual(base,[tuple(v.co) for v in target.data.vertices])

