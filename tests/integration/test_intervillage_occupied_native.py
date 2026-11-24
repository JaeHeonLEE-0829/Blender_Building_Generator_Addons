"""Real houses, independent imported designs and frozen plants around a link."""
from copy import deepcopy
from test_ground_modes import GroundModesIntegrationTests,inventory
from intervillage_occupied_fixture import source_village
from building_creator.application.commands.ground import copy_surface,link_village
from building_creator.application.commands.village import merge
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,facts
from building_creator.blender.adapters.city import load_city
from building_creator.blender.adapters.execution import load_blueprint,load_plan
from building_creator.blender.ground_sources import surface
from building_creator.blender.utility_runtime import proposal
from building_creator.blender.utility_contacts import contacts


class OccupiedInterVillageNative(GroundModesIntegrationTests):
    def prepare_scene(self):
        env,city,source_owner,blueprints,preset=source_village()
        self.publish({'environment':env,'city':city},blueprints=blueprints)
        # The selected existing ground explicitly contains the original
        # supporting terrain for both villages, including road/access support.
        # A flat floor cannot preserve those authored protected heights.
        from building_creator.application.services.road_proposal import mesh_values
        source_gid=next(k for k,g in env.data['grounds'].items() if g['owner_id']==source_owner)
        vertices,triangles=mesh_values(env,load_environment_plan(self.scene),source_gid)
        mesh={'vertices':[],'faces':[],'triangles':[],'face_materials':[],'extensions':{}}
        for dx in (200,335):
            offset=len(mesh['vertices']);mesh['vertices'].extend([[x+dx,y,z] for x,y,z in vertices]);mesh['triangles'].extend([[offset+i for i in t] for t in triangles])
        for x0,y0,x1,y1 in ((100,-150,150,150),(150,-150,250,-50),(150,50,250,150),(250,-150,285,150),(285,-150,385,-50),(285,50,385,150),(385,-150,450,150)):
            offset=len(mesh['vertices']);mesh['vertices'].extend([[x0,y0,0],[x1,y0,0],[x1,y1,0],[x0,y1,0]]);mesh['triangles'].extend([[offset,offset+1,offset+2],[offset,offset+2,offset+3]])
        mesh['faces']=deepcopy(mesh['triangles']);mesh['face_materials']=[0]*len(mesh['faces'])
        env,city,gid=copy_surface(env,city,mesh,[]);self.publish({'environment':env,'city':city})
        _,evidence=surface(self.scene,env,gid,plan=load_environment_plan(self.scene));owners=[]
        for x in (200,335):
            env,city,imported,owner=merge(env,city,preset,[x,0,0],validate=False)
            env,city=link_village(env,city,owner,gid,evidence)
            self.publish({'environment':env,'city':city},blueprints=imported);owners.append(owner)
        from building_creator.blender.ground_sources import validate_links,value_surface
        _,evidence=surface(self.scene,env,gid,plan=load_environment_plan(self.scene))
        flat=value_surface([[100,-150,0],[450,-150,0],[450,150,0],[100,150,0]],[[0,1,2],[0,2,3]])
        before_rejection=self.state()
        with self.assertRaisesRegex(ValueError,'진입로|도로'):
            validate_links(self.scene,env,proposed={gid:(flat,evidence)})
        self.assertEqual(before_rejection,self.state())
        by_owner=[{p['design_id'] for p in city.data['placements'].values() if p['owner_id']==v} for v in owners]
        self.assertEqual([1,1],list(map(len,by_owner)));self.assertFalse(by_owner[0]&by_owner[1])
        poles=[[f for f in env.data['facilities'].values() if f['owner_id']==owner] for owner in owners]
        source=max(poles[0],key=lambda f:f['position'][0])['facility_id'];target=min(poles[1],key=lambda f:f['position'][0])['facility_id']
        s=self.scene.bc_environment;s.utility_action='CREATE';s.utility_source_id=source;s.utility_target_id=target;s.utility_cross_village=True
        self.env,self.city,self.villages,self.source,self.target=env,city,owners,source,target

    def test_cross_wire_preserves_occupied_independent_villages_and_frozen_plants(self):
        self.prepare_scene();env,city=self.env,self.city
        city_raw=load_city(self.scene).dumps();frozen=deepcopy(env.data['vegetation']);designs={bid:(load_blueprint(bid).dumps(),load_plan(bid).hash) for bid in city.data['designs']}
        physical={o.as_pointer():(o.data.as_pointer() if o.data else None,facts(o) if o.type in ('MESH','CURVE','LIGHT') else tuple(map(tuple,o.matrix_world))) for o in self.scene.objects}
        q=proposal(self.scene);self.assertFalse(q['blocked'],q['report']);self.publish(q)
        after=load_environment(self.scene);contacts(self.scene,after,load_environment_plan(self.scene))
        self.assertEqual(city_raw,load_city(self.scene).dumps());self.assertEqual(frozen,after.data['vegetation'])
        for bid,value in designs.items():self.assertEqual(value,(load_blueprint(bid).dumps(),load_plan(bid).hash))
        for obj in self.scene.objects:
            if obj.as_pointer() in physical:
                self.assertEqual(physical[obj.as_pointer()],(obj.data.as_pointer() if obj.data else None,facts(obj) if obj.type in ('MESH','CURVE','LIGHT') else tuple(map(tuple,obj.matrix_world))))
        self.assertEqual(6,len(city.data['placements']));self.assertEqual(4,len([o for o in self.scene.objects if o.type=='CURVE']))
