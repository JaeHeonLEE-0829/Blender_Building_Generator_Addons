"""Private scene: native editable copies, explicit links and atomic recovery."""
from pathlib import Path
import sys,time,math,unittest,json,tempfile
from unittest.mock import patch
from threading import Event
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
import bpy,building_creator
from building_creator.blender import runtime
from building_creator.blender.village_runtime import inventory,commit_steps
from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter,facts
from building_creator.blender.adapters.city import load_city,create_source,root_for
from building_creator.blender.ground_sources import source_evidence,mesh_snapshot,validate_links
from building_creator.blender.ground_runtime import copy_proposal,link_proposal,accept_proposal
from building_creator.application.commands.village import group_existing,capture,merge,remove
from building_creator.application.commands.environment import connect_placement,height_stroke
from building_creator.core.city import CityDocument,placement,footprint
from building_creator.core.values import digest
from building_creator.generators.environment import hillside
from building_creator.profiles.authoring import create_blueprint
from building_creator.validation.reconciliation import reconcile


def drain(steps):
    while True:
        try:
            if next(steps)=='WAIT':time.sleep(.001)
        except StopIteration as done:return done.value


class GroundModesIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):building_creator.register()
    @classmethod
    def tearDownClass(cls):building_creator.unregister()
    def setUp(self):
        self.original=bpy.context.window.scene;self.before=inventory()
        self.scene=bpy.data.scenes.new('Ground modes integration');bpy.context.window.scene=self.scene
        self.scene.bc_environment.size=32;self.scene.bc_environment.buildings=False
    def tearDown(self):
        from building_creator.operators.ground import cancel_all
        from building_creator.operators.village import cancel_all as cancel_village
        cancel_all();cancel_village();bpy.context.window.scene=self.original
        added=[v for kind,known in self.before.items() for v in getattr(bpy.data,kind) if v.as_pointer() not in known]
        if added:bpy.data.batch_remove(added)
        runtime.lifecycle()
    def state(self):return tuple(self.scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))
    def source(self,x=-100,z=0,hole=False):
        mesh=bpy.data.meshes.new('Original external mesh');n=16
        vertices=[[-32+i*4,-32+j*4,0] for j in range(n+1) for i in range(n+1)];faces=[]
        for j in range(n):
            for i in range(n):
                if hole and 6<=i<=9 and 6<=j<=9:continue
                k=j*(n+1)+i;faces.append([k,k+1,k+n+2,k+n+1])
        mesh.from_pydata(vertices,[],faces);mesh.update();uv=mesh.uv_layers.new(name='Original UV')
        for p in mesh.polygons:
            for loop in p.loop_indices:uv.data[loop].uv=(loop%3/2,loop%5/4)
        attr=mesh.attributes.new('future_weight','FLOAT','POINT')
        for i,v in enumerate(attr.data):v.value=i/len(vertices)
        mat=bpy.data.materials.new('Original ground material');mat.use_nodes=True;mat.use_fake_user=True;mesh.materials.append(mat)
        image=bpy.data.images.new('Original texture',width=2,height=2);image.generated_color=(.2,.4,.15,1);image.pixels[:]=[.2,.4,.15,1]*4;image.use_fake_user=True
        group=bpy.data.node_groups.new('Original nested shader','ShaderNodeTree');group.use_fake_user=True
        group.interface.new_socket(name='Color',in_out='OUTPUT',socket_type='NodeSocketColor')
        texture=group.nodes.new('ShaderNodeTexImage');texture.image=image;output=group.nodes.new('NodeGroupOutput');group.links.new(texture.outputs['Color'],output.inputs[0])
        node=mat.node_tree.nodes.new('ShaderNodeGroup');node.node_tree=group
        bsdf=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED');mat.node_tree.links.new(node.outputs[0],bsdf.inputs['Base Color'])
        obj=bpy.data.objects.new('Original external ground',mesh);self.scene.collection.objects.link(obj);obj.location=(x,0,z);obj.rotation_euler.z=.17;obj.scale=(1.4,.8,1)
        obj['future']={'values':[1,2]};self.scene.view_layers[0].update();self.scene.bc_environment.ground=obj
        return obj
    def publish(self,p,**kwargs):
        with runtime.MutationGuard():
            return drain(commit_steps(self.scene,load_environment(self.scene),p['environment'],load_city(self.scene),p['city'],
                material_sources=p.get('material_sources'),input_validator=p.get('validate'),accepted_copies=p.get('accepted'),**kwargs))
    def copy(self,obj,offset=(200,0,0)):
        p=copy_proposal(self.scene,obj,offset);self.publish(p)
        return p,next(o for o in self.scene.objects if o.get('bc_ground_copy'))
    def village(self,buildings=False):
        env=hillside(size=32,road=False);gid=next(iter(env.data['grounds']))
        env=env.edited(lambda d:d['grounds'][gid].update(slope=[0,0],amplitude=0));city=CityDocument();bps={}
        if buildings:
            bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0,'site.width':6,'site.depth':5})
            for x in (-8,8):
                p=placement(bp.building_id,(x,0,0))
                city=city.edited(lambda d,p=p:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'Shared house'}),d['placements'].__setitem__(p['placement_id'],p)))
                env,city=connect_placement(env,city,p['placement_id'],footprint(bp.parameters),gid,margin=1)
            bps[bp.building_id]=bp
        env,city,vid=group_existing(env,city,'A',pivot=[0,0,0])
        with runtime.MutationGuard():drain(commit_steps(self.scene,None,env,None,city,bps))
        return env,city,vid,bps

    def test_copy_preserves_original_and_deep_material_image_uv_attribute_data(self):
        source=self.source();before=source_evidence(self.scene,source);parents=list(source.users_collection);matrix=source.matrix_world.copy()
        p,obj=self.copy(source);self.assertEqual(before,source_evidence(self.scene,source));self.assertEqual(parents,list(source.users_collection));self.assertEqual(matrix,source.matrix_world)
        self.assertNotEqual(source.data,obj.data);self.assertNotEqual(source.data.materials[0],obj.data.materials[0])
        self.assertEqual(len(source.data.uv_layers),len(obj.data.uv_layers));self.assertEqual(list(source.data.attributes['future_weight'].data[3:4])[0].value,obj.data.attributes['future_weight'].data[3].value)
        a=next(n.node_tree for n in source.data.materials[0].node_tree.nodes if n.type=='GROUP');b=next(n.node_tree for n in obj.data.materials[0].node_tree.nodes if n.type=='GROUP');self.assertNotEqual(a,b)
        ai=next(n.image for n in a.nodes if n.type=='TEX_IMAGE');bi=next(n.image for n in b.nodes if n.type=='TEX_IMAGE');self.assertNotEqual(ai,bi)
        bi.pixels[0]=.9;b.nodes[0].location.x=70
        next(n for n in obj.data.materials[0].node_tree.nodes if n.type=='BSDF_PRINCIPLED').inputs['Roughness'].default_value=.8
        self.assertEqual(before,source_evidence(self.scene,source));self.assertTrue(source.data.materials[0].use_fake_user);self.assertFalse(obj.data.materials[0].use_fake_user)

    def test_copy_height_brush_and_explicit_mesh_edit_acceptance(self):
        source=self.source();before=source_evidence(self.scene,source);p,obj=self.copy(source)
        env=load_environment(self.scene);desired=height_stroke(env,p['ground_id'],[100,0,0],10,2)
        self.publish({'environment':desired,'city':load_city(self.scene)})
        self.assertTrue(max(v.co.z for v in obj.data.vertices)>1);self.assertEqual(before,source_evidence(self.scene,source))
        obj.data.vertices[0].co.z+=.25;self.scene.view_layers[0].update();edited=obj.data.as_pointer()
        with self.assertRaises(Exception):self.publish({'environment':height_stroke(desired,p['ground_id'],[100,0,0],10,.2),'city':load_city(self.scene)})
        self.assertEqual(edited,obj.data.as_pointer());accepted=accept_proposal(self.scene,obj);self.publish(accepted)
        self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(env.building_id)))
        self.assertEqual(before,source_evidence(self.scene,source))

    def test_preview_cancel_changes_no_documents_or_blender_ids(self):
        self.source();before=self.state();ids=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.ground_copy(action='PREVIEW',offset=(200,0,0)))
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.ground_copy(action='CANCEL'));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_copy_failure_before_after_apply_and_after_persist_restores_every_id(self):
        source=self.source();p=copy_proposal(self.scene,source,(200,0,0));before=self.state();ids=inventory();original=source_evidence(self.scene,source)
        for phase in ('BEFORE','PRECOMMIT','APPLY','PERSIST'):
            def fail(at):
                if at==phase:raise RuntimeError('Injected '+phase)
            apply=EnvironmentAdapter.apply;persist=EnvironmentAdapter.persist
            def faulty_apply(adapter,change,context):
                result=apply(adapter,change,context)
                if phase=='APPLY':raise RuntimeError('Injected APPLY')
                return result
            def faulty_persist(adapter,*args):
                result=persist(adapter,*args)
                if phase=='PERSIST':raise RuntimeError('Injected PERSIST')
                return result
            with patch.object(EnvironmentAdapter,'apply',faulty_apply),patch.object(EnvironmentAdapter,'persist',faulty_persist),self.assertRaises(Exception):self.publish(p,fault=fail)
            self.assertEqual(before,self.state(),phase);self.assertEqual(ids,inventory(),phase);self.assertEqual(original,source_evidence(self.scene,source))

    def test_copy_cancel_after_actual_mesh_creation_restores_resources(self):
        source=self.source();p=copy_proposal(self.scene,source,(200,0,0));before=self.state();ids=inventory();stop=Event();original=EnvironmentAdapter.apply
        def applied(adapter,change,context):
            result=original(adapter,change,context)
            if any(o.get('bc_ground_copy') for o in self.scene.objects):stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',applied),self.assertRaises(Exception):self.publish(p,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_source_change_after_preview_blocks_copy_without_new_floor(self):
        source=self.source();p=copy_proposal(self.scene,source,(200,0,0));source.location.z=1;self.scene.view_layers[0].update();before=self.state();ids=inventory()
        with self.assertRaisesRegex(ValueError,'변경'):self.publish(p)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_external_link_keeps_original_plots_foliage_and_building_sharing(self):
        env,city,vid,bps=self.village(buildings=True);source=self.source(x=0);before=source_evidence(self.scene,source)
        desired,town,bindings=link_proposal(self.scene,env,city,vid,source)
        original_layout=env.data['vegetation'];original_sites=env.data['sites'];original_city=city.dumps()
        self.publish({'environment':desired,'city':town},external_bindings=bindings)
        self.assertEqual(before,source_evidence(self.scene,source));self.assertEqual(original_sites,desired.data['sites']);self.assertEqual(original_layout,desired.data['vegetation']);self.assertEqual(original_city,load_city(self.scene).dumps())
        self.assertFalse(any(o.get('bc_environment_component') and o.name.startswith('terrain:') for o in self.scene.objects))
        self.assertEqual(1,len({o.instance_collection.as_pointer() for o in self.scene.objects if o.get('bc_city_placement_id')}))
        self.assertEqual([],reconcile(load_environment_plan(self.scene),EnvironmentAdapter(self.scene).bindings(env.building_id)))

    def test_independent_preset_import_links_to_owned_copy_and_external(self):
        env,city,vid,bps=self.village(buildings=True);preset=capture(env,city,vid,bps);source=self.source();source_before=source_evidence(self.scene,source)
        p,copy=self.copy(source,offset=(200,0,0));env=load_environment(self.scene);city=load_city(self.scene)
        desired,town,designs,other=merge(env,city,preset,[100,0,0],.2,validate=False)
        desired,town,bindings=link_proposal(self.scene,desired,town,other,copy)
        self.publish({'environment':desired,'city':town},external_bindings=bindings,**{}) if not designs else self.import_commit(desired,town,designs,bindings)
        self.assertTrue(set(designs).isdisjoint(bps));self.assertEqual(4,len(load_city(self.scene).data['placements']))
        self.assertEqual(source_before,source_evidence(self.scene,source));self.assertEqual(env.data['vegetation'],{k:v for k,v in desired.data['vegetation'].items() if v['owner_id']==vid})
        validate_links(self.scene,desired)

    def import_commit(self,env,city,designs,bindings=None,**kwargs):
        with runtime.MutationGuard():return drain(commit_steps(self.scene,load_environment(self.scene),env,load_city(self.scene),city,designs,external_bindings=bindings,**kwargs))

    def test_bad_reference_outside_hole_height_and_conflict_block_explicitly(self):
        env,city,vid,bps=self.village();before=self.state()
        for opts in ({'x':100},{'x':0,'z':2},{'x':0,'hole':True}):
            source=self.source(**opts);ids=inventory()
            with self.assertRaises(ValueError):link_proposal(self.scene,env,city,vid,source)
            self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        with self.assertRaises(ValueError):link_proposal(self.scene,env,city,vid,None)

    def test_link_cancel_and_failure_restore_exact_raw_plan_and_all_resources(self):
        env,city,vid,bps=self.village();source=self.source(x=0);desired,town,bindings=link_proposal(self.scene,env,city,vid,source)
        before=self.state();ids=inventory();stop=Event();original=EnvironmentAdapter.apply
        def applied(adapter,change,context):
            result=original(adapter,change,context);stop.set();return result
        with patch.object(EnvironmentAdapter,'apply',applied),self.assertRaises(Exception):self.publish({'environment':desired,'city':town},external_bindings=bindings,cancelled=stop.is_set)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        original_persist=EnvironmentAdapter.persist
        def persisted(adapter,*args):original_persist(adapter,*args);raise RuntimeError('Injected before commit')
        with patch.object(EnvironmentAdapter,'persist',persisted),self.assertRaises(Exception):self.publish({'environment':desired,'city':town},external_bindings=bindings)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_target_change_or_deleted_reference_blocks_later_edits(self):
        env,city,vid,bps=self.village();source=self.source(x=0);desired,town,bindings=link_proposal(self.scene,env,city,vid,source)
        self.publish({'environment':desired,'city':town},external_bindings=bindings);before=self.state()
        source.location.z=1;self.scene.view_layers[0].update();ids=inventory()
        with self.assertRaises(ValueError):validate_links(self.scene,desired)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        bpy.data.objects.remove(source,do_unlink=True)
        with self.assertRaises(ValueError):validate_links(self.scene,desired)

    def test_native_operators_copy_and_existing_village_link_preview_apply(self):
        env,city,vid,bps=self.village();source=self.source(x=0);original=source_evidence(self.scene,source)
        self.scene.bc_environment.village=vid
        before=self.state();ids=inventory()
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='LINK',village_id=vid));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='CANCEL'));self.assertEqual(before,self.state())
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='LINK',village_id=vid))
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
        self.assertTrue(any(g['kind']=='LINK' for g in load_environment(self.scene).data['grounds'].values()))
        self.assertEqual(original,source_evidence(self.scene,source))

    def test_native_import_mode_link_and_apply_to_external_is_readonly(self):
        env,city,vid,bps=self.village(buildings=True);preset=capture(env,city,vid,bps);source=self.source();original=source_evidence(self.scene,source)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'village.bcvillage.json';path.write_text(json.dumps(preset),encoding='utf8')
            self.scene.cursor.location=(-100,0,0);self.scene.bc_environment.village_ground_mode='APPLY_TERRAIN';before=self.state();ids=inventory()
            self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(path)));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            self.scene.bc_environment.village_ground_mode='LINK'
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='IMPORT',filepath=str(path)));self.assertEqual(before,self.state());self.assertEqual(ids,inventory())
            self.assertEqual({'FINISHED'},bpy.ops.building_creator.village(action='APPLY'))
            self.assertEqual(4,len(load_city(self.scene).data['placements']));self.assertEqual(original,source_evidence(self.scene,source))

    def test_import_failure_and_cancel_remove_sources_and_link_resources(self):
        env,city,vid,bps=self.village(buildings=True);source=self.source();preset=capture(env,city,vid,bps)
        desired,town,designs,other=merge(env,city,preset,[-100,0,0],validate=False)
        desired,town,bindings=link_proposal(self.scene,desired,town,other,source)
        before=self.state();ids=inventory();original=source_evidence(self.scene,source)
        for stage in ('BEFORE','SOURCE','PRECOMMIT'):
            def fault(at):
                if at==stage:raise RuntimeError('Injected '+stage)
            with self.assertRaises(Exception):self.import_commit(desired,town,designs,bindings,fault=fault)
            self.assertEqual(before,self.state(),stage);self.assertEqual(ids,inventory(),stage)
        apply=EnvironmentAdapter.apply;stop=Event()
        def applied(adapter,change,context):
            result=apply(adapter,change,context)
            if (change.after or change.before).geometry_value('kind')=='ENV_GROUND_LINK':stop.set()
            return result
        with patch.object(EnvironmentAdapter,'apply',applied),self.assertRaises(Exception):self.import_commit(desired,town,designs,bindings,cancelled=stop.is_set)
        self.assertTrue(stop.is_set());self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(original,source_evidence(self.scene,source))

    def test_managed_target_lock_and_missing_pointer_do_not_replace_ground(self):
        env,city,vid,bps=self.village();source=self.source();p,obj=self.copy(source)
        obj['bc_locked']=True;env=load_environment(self.scene);city=load_city(self.scene)
        # A read-only target lock remains intact; linking does not unlock or edit it.
        preset=capture(env,city,vid,bps);desired,town,designs,other=merge(env,city,preset,[100,0,0],validate=False)
        desired,town,bindings=link_proposal(self.scene,desired,town,other,obj);self.import_commit(desired,town,designs,bindings)
        self.assertTrue(obj['bc_locked'])
        self.scene.bc_environment.ground=None;self.scene.bc_environment.ground_requested=True;self.scene.bc_environment.village_ground_mode='LINK';before=self.state();ids=inventory()
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='IMPORT',filepath='not-read-because-reference-is-invalid'))
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_tiny_hole_between_grid_samples_is_blocked(self):
        env,city,vid,bps=self.village();source=self.source(x=0)
        source.rotation_euler.z=0;source.scale=(1,1,1);source.data.clear_geometry()
        source.data.from_pydata([[-40,-40,0],[40,-40,0],[40,40,0],[-40,40,0],[1.21,1.21,0],[1.31,1.21,0],[1.31,1.31,0],[1.21,1.31,0]],[],[[0,1,5,4],[1,2,6,5],[2,3,7,6],[3,0,4,7]])
        source.data.update();self.scene.view_layers[0].update();before=self.state();ids=inventory()
        with self.assertRaisesRegex(ValueError,'빈 공간'):link_proposal(self.scene,env,city,vid,source)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_linked_copy_allows_remote_edit_but_rolls_back_contact_changes(self):
        env,city,vid,bps=self.village(buildings=True);preset=capture(env,city,vid,bps);source=self.source();original=source_evidence(self.scene,source)
        p,obj=self.copy(source);env=load_environment(self.scene);city=load_city(self.scene)
        desired,town,designs,other=merge(env,city,preset,[100,0,0],.2,validate=False)
        desired,town,bindings=link_proposal(self.scene,desired,town,other,obj);self.import_commit(desired,town,designs,bindings)
        remote=height_stroke(load_environment(self.scene),p['ground_id'],[130,0,0],6,1)
        self.publish({'environment':remote,'city':load_city(self.scene)});validate_links(self.scene,load_environment(self.scene))
        before=self.state();ids=inventory();mesh=obj.data.as_pointer()
        local=height_stroke(load_environment(self.scene),p['ground_id'],[100,0,0],14,2)
        with self.assertRaisesRegex(Exception,'보호된'):self.publish({'environment':local,'city':load_city(self.scene)})
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(mesh,obj.data.as_pointer());self.assertEqual(original,source_evidence(self.scene,source))

    def test_copy_direct_plot_height_is_checked_without_flattening(self):
        source=self.source();p,obj=self.copy(source);env=load_environment(self.scene);city=load_city(self.scene)
        bp=create_blueprint('HOUSE',parameters={'building.floor_count':1,'facade.bays':1,'vegetation.count':0})
        frame=env.data['grounds'][p['ground_id']]['frame_id'];place=placement(bp.building_id,(100,0,2));place.update(owner_id=env.building_id,frame_id=frame,environment_id=env.building_id)
        city=city.edited(lambda d:(d['designs'].__setitem__(bp.building_id,{'design_id':bp.building_id,'name':'House'}),d['placements'].__setitem__(place['placement_id'],place)))
        desired,town=connect_placement(env,city,place['placement_id'],footprint(bp.parameters),p['ground_id'],margin=1)
        before=self.state();ids=inventory();original=source_evidence(self.scene,source)
        with self.assertRaisesRegex(Exception,'보호된'):self.import_commit(desired,town,{bp.building_id:bp})
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory());self.assertEqual(original,source_evidence(self.scene,source))

    def test_missing_source_image_blocks_without_copy_or_replacement(self):
        source=self.source();group=next(n.node_tree for n in source.data.materials[0].node_tree.nodes if n.type=='GROUP')
        node=next(n for n in group.nodes if n.type=='TEX_IMAGE');image=bpy.data.images.new('Missing image',width=1,height=1)
        image.source='FILE';image.filepath=str(ROOT/'does-not-exist.png');node.image=image;image.buffers_free()
        before=self.state();ids=inventory()
        with self.assertRaisesRegex(ValueError,'픽셀'):copy_proposal(self.scene,source)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_ground_preview_ownership_blocks_village_preview(self):
        env,city,vid,bps=self.village();self.source(x=0)
        self.assertEqual({'FINISHED'},bpy.ops.building_creator.ground_copy(action='PREVIEW',offset=(100,0,0)))
        before=self.state();ids=inventory()
        self.assertEqual({'CANCELLED'},bpy.ops.building_creator.village(action='LINK',village_id=vid))
        from building_creator.operators.environment import _previews
        self.assertEqual('GROUND',_previews[self.scene.as_pointer()]['owner']);self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_acceptance_retains_unknown_mesh_and_attribute_metadata(self):
        source=self.source();p=copy_proposal(self.scene,source,(200,0,0));gid=p['ground_id']
        def extensions(d):
            mesh=d['grounds'][gid]['mesh'];mesh['extensions']={'future':{'values':[1,2]}};mesh['attributes'][0]['future']={'keep':[4,5]}
            d['grounds'][gid]['mesh_hash']=digest(mesh)
        p['environment']=p['environment'].edited(extensions);self.publish(p)
        obj=next(o for o in self.scene.objects if o.get('bc_ground_copy'));obj.data.vertices[0].co.z+=.1;self.scene.view_layers[0].update()
        accepted=accept_proposal(self.scene,obj);self.publish(accepted);mesh=load_environment(self.scene).data['grounds'][gid]['mesh']
        self.assertEqual({'future':{'values':[1,2]}},mesh['extensions']);self.assertEqual({'keep':[4,5]},mesh['attributes'][0]['future'])

    def test_narrow_peak_between_grid_samples_blocks_protected_plot(self):
        env,city,vid,bps=self.village(buildings=True);source=self.source(x=0);source.rotation_euler.z=0;source.scale=(1,1,1)
        vertices=[[-32+i*4,-32+j*4,0] for j in range(17) for i in range(17)];faces=[]
        for j in range(16):
            for i in range(16):
                k=j*17+i
                if (i,j)!=(6,8):faces.append([k,k+1,k+18,k+17])
        outer=[142,143,160,159];inner=[]
        for x,y in ((-7.74,.26),(-7.66,.26),(-7.66,.34),(-7.74,.34)):inner.append(len(vertices));vertices.append([x,y,0])
        peak=len(vertices);vertices.append([-7.7,.3,.03])
        for i in range(4):
            j=(i+1)%4;faces.append([outer[i],outer[j],inner[j],inner[i]]);faces.append([inner[i],inner[j],peak])
        source.data.clear_geometry();source.data.from_pydata(vertices,[],faces);source.data.update();self.scene.view_layers[0].update();before=self.state();ids=inventory()
        with self.assertRaisesRegex(ValueError,'돌출'):link_proposal(self.scene,env,city,vid,source)
        self.assertEqual(before,self.state());self.assertEqual(ids,inventory())

    def test_explicit_generated_terrain_target_is_read_only_and_reused(self):
        from copy import deepcopy
        from building_creator.core.values import new_id
        env,city,vid,bps=self.village();own=next(iter(env.data['grounds']));target_gid=new_id('gnd');fid=new_id('frame')
        def target(d):
            d['frames'][fid]={'owner_id':env.building_id,'origin':[0,0,0],'yaw':0}
            d['grounds'][target_gid]={**deepcopy(d['grounds'][own]),'owner_id':env.building_id,'frame_id':fid}
        env=env.edited(target);self.publish({'environment':env,'city':city})
        obj=next(o for o in self.scene.objects if o.get('bc_environment_component') and o.name.startswith('terrain:'+target_gid+':'))
        pointer=obj.data.as_pointer();before=source_evidence(self.scene,obj)
        desired,town,bindings=link_proposal(self.scene,env,city,vid,obj);self.publish({'environment':desired,'city':town},external_bindings=bindings)
        self.assertEqual(pointer,obj.data.as_pointer());self.assertEqual(before,source_evidence(self.scene,obj));validate_links(self.scene,desired)


if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(GroundModesIntegrationTests))
    if not result.wasSuccessful():raise RuntimeError('Ground modes integration failed')
