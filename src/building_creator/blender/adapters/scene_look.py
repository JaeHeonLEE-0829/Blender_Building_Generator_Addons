"""Transactional copied lighting; original World/nodes/images are never edited."""
from pathlib import Path
import hashlib
import math
from array import array
import bpy
from building_creator.core.scene_look import SceneLookDocument,lighting_enabled
from building_creator.core.values import digest
from building_creator.blender.adapters.execution import main_thread
from building_creator.blender.adapters.restoration import value,properties,scene_property
from building_creator.blender.observation import semantic_values,node_signature

DOCUMENT='bc_scene_look_document'
MANAGED={'bc_scene_look_id','bc_look_component','bc_look_plan_hash','bc_look_realized','bc_look_observation_version','bc_look_preview_retained'}

def load_look(scene):return SceneLookDocument.loads(scene[DOCUMENT]) if scene.get(DOCUMENT) else None

def source_binding(path):
    path=Path(bpy.path.abspath(path)).resolve()
    if not path.is_file() or path.suffix.lower() not in ('.hdr','.exr'):raise ValueError('실제 .hdr 또는 .exr 파일을 명시적으로 선택하세요.')
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return {'sha256':h.hexdigest(),'size':path.stat().st_size}

def user_values(item):return value({k:v for k,v in item.items() if k not in MANAGED})


def _source_curve(curve,owner):
    if curve.modifiers:raise ValueError('World 키프레임의 수정자는 먼저 보존하세요: '+owner.name_full)
    return {'settings':semantic_values(curve),'group':curve.group.as_pointer() if curve.group else None,
            'keys':[semantic_values(k) for k in curve.keyframe_points],
            'samples':[list(k.co) for k in curve.sampled_points]}


def _source_action(action,owner):
    if action is None:return None
    if not hasattr(action,'layers') or not hasattr(action,'slots'):raise ValueError('World 액션 형식을 안전하게 관찰할 수 없습니다: '+owner.name_full)
    layers=[]
    for layer in action.layers:
        strips=[]
        for strip in layer.strips:
            if strip.type!='KEYFRAME' or not hasattr(strip,'channelbags'):raise ValueError('지원하지 않는 World 액션 스트립입니다: '+owner.name_full)
            bags=[]
            for bag in strip.channelbags:
                curves=[]
                for curve in bag.fcurves:
                    curves.append(_source_curve(curve,owner))
                bags.append({'slot_handle':bag.slot_handle,'curves':curves})
            strips.append({'settings':semantic_values(strip),'bags':bags})
        layers.append({'settings':semantic_values(layer),'strips':strips})
    return {'pointer':action.as_pointer(),'uid':action.session_uid,'settings':semantic_values(action),
            'slots':[{'handle':slot.handle,'settings':semantic_values(slot)} for slot in action.slots],'layers':layers}


def _source_driver(curve,owner):
    driver=curve.driver;variables=[]
    for variable in driver.variables:
        if variable.type!='SINGLE_PROP' or len(variable.targets)!=1:raise ValueError('World의 이 드라이버 변수는 안전하게 관찰할 수 없습니다: '+owner.name_full+' / '+variable.name)
        target=variable.targets[0];source=target.id
        if source is None or not target.data_path:raise ValueError('World 드라이버 대상 참조가 끊어졌습니다: '+owner.name_full+' / '+variable.name)
        try:observed=source.path_resolve(target.data_path)
        except (ValueError,TypeError,AttributeError,KeyError) as exc:raise ValueError('World 드라이버 대상 경로를 확인하세요: '+owner.name_full+' / '+variable.name) from exc
        if not isinstance(observed,(bool,int,float,str)):
            try:observed=list(observed)
            except TypeError as exc:raise ValueError('World 드라이버 대상 값을 안전하게 관찰할 수 없습니다: '+variable.name) from exc
            if any(not isinstance(x,(bool,int,float,str)) for x in observed):raise ValueError('World 드라이버 대상 값 형식이 지원되지 않습니다: '+variable.name)
        variables.append({'name':variable.name,'settings':semantic_values(variable),'target':semantic_values(target),
                          'source_pointer':source.as_pointer(),'source_uid':source.session_uid,'value':observed})
    if driver.type=='SCRIPTED':
        # Never execute the expression ourselves. Unknown globals, attributes,
        # self or custom callbacks can depend on unobserved state, so retain
        # the original World and report that they cannot be checked safely.
        import ast
        if driver.use_self:raise ValueError('World 드라이버의 self 의존성은 자동 확인하지 않습니다: '+owner.name_full)
        names={v['name'] for v in variables}
        allowed=(ast.Expression,ast.BinOp,ast.UnaryOp,ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Pow,ast.Mod,ast.UAdd,ast.USub,ast.Load,ast.Constant,ast.Name)
        try:tree=ast.parse(driver.expression,mode='eval')
        except (SyntaxError,ValueError) as exc:raise ValueError('World 드라이버 표현식을 확인할 수 없습니다: '+owner.name_full) from exc
        for node in ast.walk(tree):
            if not isinstance(node,allowed):raise ValueError('World 드라이버의 외부 의존성을 자동 확인하지 않습니다: '+owner.name_full)
            if isinstance(node,ast.Name) and node.id not in names:raise ValueError('World 드라이버의 외부 이름을 자동 확인하지 않습니다: '+owner.name_full+' / '+node.id)
            if isinstance(node,ast.Constant) and (type(node.value) not in (int,float) or not math.isfinite(node.value)):raise ValueError('World 드라이버 상수 형식이 지원되지 않습니다: '+owner.name_full)
    return {'curve':_source_curve(curve,owner),'settings':semantic_values(driver),'variables':variables}


def source_animation_facts(owner):
    """Observe keyed Actions, simple property drivers and NLA clips read-only.

    Unsupported driver variables, NLA strip types and modifiers remain blocked
    rather than being silently omitted from the source comparison.
    """
    animation=owner.animation_data
    if animation is None:return None
    tracks=[]
    for track in animation.nla_tracks:
        strips=[]
        for strip in track.strips:
            if strip.type!='CLIP' or strip.action is None or strip.modifiers or strip.strips:raise ValueError('지원하지 않는 World NLA 스트립·수정자입니다: '+owner.name_full+' / '+strip.name)
            strips.append({'name':strip.name,'settings':semantic_values(strip),'slot_handle':strip.action_slot_handle,
                           'action':_source_action(strip.action,owner),'curves':[_source_curve(c,owner) for c in strip.fcurves]})
        tracks.append({'name':track.name,'settings':semantic_values(track),'strips':strips})
    return {'animation':semantic_values(animation),'action':_source_action(animation.action,owner),
            'slot_handle':animation.action_slot_handle,'drivers':[_source_driver(c,owner) for c in animation.drivers],
            'nla':tracks}


def source_world_facts(world,owner):
    """Retained user World may be keyed; owned Worlds keep strict v2 checks."""
    if world is None or world.get('bc_scene_look_id')==owner:return world_facts(world,2)
    trees=[];seen=set()
    def visit(tree):
        if tree is None or tree.as_pointer() in seen:return
        seen.add(tree.as_pointer());trees.append([tree.as_pointer(),source_animation_facts(tree)])
        for node in tree.nodes:visit(getattr(node,'node_tree',None))
    if world.use_nodes:visit(world.node_tree)
    if world.animation_data is None and not any(v for _,v in trees):return world_facts(world,2)
    return {'source_observation_version':1,'settings':semantic_values(world),
            'nodes':node_signature(world.node_tree,{}) if world.use_nodes and world.node_tree else None,
            'user':user_values(world),'animation':source_animation_facts(world),'node_animation':trees}

def world_facts(world,version=None):
    if world is None:return None
    version=world.get('bc_look_observation_version',1) if version is None else version
    if version==2:
        if world.animation_data or (world.node_tree and world.node_tree.animation_data):raise ValueError('World의 직접 애니메이션을 자동 덮어쓰지 않습니다.')
        return {'observation_version':2,'settings':semantic_values(world),'nodes':node_signature(world.node_tree,{}) if world.use_nodes and world.node_tree else None,'user':user_values(world)}
    if version!=1:raise ValueError('새 World 관찰 형식은 읽기 전용입니다.')
    nodes=list(world.node_tree.nodes) if world.use_nodes and world.node_tree else [];values=[]
    for n in nodes:
        inputs=[]
        for s in n.inputs:
            if hasattr(s,'default_value'):
                v=s.default_value;inputs.append(v if v is None or isinstance(v,(str,int,float,bool)) else getattr(v,'filepath',None) if isinstance(v,bpy.types.ID) else list(v))
        values.append([n.bl_idname,inputs,n.image.filepath if getattr(n,'image',None) else None])
    return {'nodes':values,'links':[(nodes.index(l.from_node),l.from_socket.identifier,nodes.index(l.to_node),l.to_socket.identifier) for l in world.node_tree.links] if nodes else [],'color':list(world.color)}

def sun_facts(sun,version=None):
    version=sun.get('bc_look_observation_version',1) if version is None else version
    if version==1:return {'rotation':list(sun.rotation_euler),'energy':sun.data.energy,'angle':sun.data.angle,'color':list(sun.data.color)}
    if version!=2:raise ValueError('새 태양 관찰 형식은 읽기 전용입니다.')
    if sun.constraints or sun.animation_data or sun.data.animation_data:raise ValueError('태양의 직접 제약·애니메이션을 자동 덮어쓰지 않습니다.')
    return {'observation_version':2,'children':sorted(o.name_full for o in sun.children),'rotation_mode':sun.rotation_mode,'location':list(sun.location),'rotation':list(sun.rotation_euler),'quaternion':list(sun.rotation_quaternion),'axis_angle':list(sun.rotation_axis_angle),'scale':list(sun.scale),'parent':sun.parent.name_full if sun.parent else None,'matrix_parent_inverse':list(map(list,sun.matrix_parent_inverse)),'hidden':[sun.hide_viewport,sun.hide_render,sun.hide_get()],'locks':[list(sun.lock_location),list(sun.lock_rotation),list(sun.lock_scale)],'light':semantic_values(sun.data),'nodes':node_signature(sun.data.node_tree,{}) if sun.data.use_nodes and sun.data.node_tree else None,'user':user_values(sun),'light_user':user_values(sun.data)}

def protect(item,facts,owner):
    if item is None or item.get('bc_scene_look_id')!=owner or item.get('bc_locked') or item.get('bc_detached') or item.get('bc_look_realized')!=digest(facts(item)):
        raise ValueError('조명·World가 직접 수정/교체·잠금·분리됐습니다. 사용자 변경을 먼저 보존하세요: '+(item.name if item else owner))

class SceneLookAdapter:
    sun_facts=staticmethod(sun_facts)
    def __init__(self,scene):
        from building_creator.blender.compositor_resource import CompositorResource
        self.scene=scene;self.pending_delete=None;self.compositor=CompositorResource(scene)
    def sun(self,owner):
        matches=[o for o in self.scene.objects if o.get('bc_scene_look_id')==owner and not o.get('bc_detached') and not o.get('bc_look_preview_retained')]
        if len(matches)>1:raise ValueError('동일 조명 ID의 태양이 중복됐습니다: '+owner)
        return matches[0] if matches else None
    def signature(self,snapshot):return snapshot['signature']
    def configure_blueprint(self,document):self.desired_document=document
    def snapshot_signature(self,owner):
        sun=self.sun(owner);world=self.scene.world
        return digest({'doc':self.scene.get(DOCUMENT),'world_pointer':world.as_pointer() if world else None,'world':source_world_facts(world,owner),'sun_pointer':sun.as_pointer() if sun else None,'sun_data_pointer':sun.data.as_pointer() if sun else None,'sun':sun_facts(sun,2) if sun else None,'binding':self.scene['bc_original_world'].as_pointer() if self.scene.get('bc_original_world') else None,'compositor':self.compositor.signature()})
    def snapshot(self,owner):
        self.owner=owner;sun=self.sun(owner);world=self.scene.world;self.saved={'world':world,'sun':sun,'sun_data':sun.data if sun else None,'sun_rotation':tuple(sun.rotation_euler) if sun else None,'sun_rotation_mode':sun.rotation_mode if sun else None,'sun_visibility':(sun.hide_viewport,sun.hide_render) if sun else None,'sun_props':value(dict(sun.items())) if sun else None,'document':self.scene.get(DOCUMENT),'binding':self.scene.get('bc_original_world'),'signature':self.snapshot_signature(owner)}
        self.saved['compositor']=self.compositor.snapshot(owner)
        self.previous_images=[n.image for n in world.node_tree.nodes if getattr(n,'image',None) and n.image.get('bc_scene_look_id')==owner] if world and world.use_nodes else []
        self.created_worlds=[];self.created_lights=[];self.created_images=[];self.created_objects=[];self.pending_delete=None;return self.saved
    def begin(self,context):main_thread()
    def apply(self,change,context):
        main_thread();g=(change.after or change.before).payload['geometry']
        if g['kind']=='LOOK_COMPOSITOR':self.compositor.apply(change);return
        if g['kind'] not in ('LOOK_WORLD','LOOK_SUN'):raise ValueError('미지원 SceneLook 계획은 원본을 보존합니다.')
        previous=load_look(self.scene)
        if previous and previous.data['version'] in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0') and previous.data['compositing']['enabled'] and getattr(self,'desired_document',previous).data['compositing']['enabled']:
            raise ValueError('고정 프레임 합성을 유지한 채 조명만 바꾸지 않습니다. 합성을 복원하고 다시 캡처하세요.')
        if change.kind=='DELETE':
            if g['kind']=='LOOK_WORLD':
                protect(self.scene.world,world_facts,self.owner);self.scene.world=self.scene.get('bc_original_world')
            else:
                sun=self.sun(self.owner)
                if sun:protect(sun,sun_facts,self.owner);self.pending_delete=sun;sun.hide_render=True;sun.hide_viewport=True
            return
        if g['kind']=='LOOK_WORLD':
            old=self.scene.world;previous=load_look(self.scene)
            if lighting_enabled(previous):protect(old,world_facts,self.owner)
            image=None
            if g['hdri']:
                binding=source_binding(g['hdri'])
                if g.get('hdri_source') is not None and any(binding[k]!=g['hdri_source'].get(k) for k in ('sha256','size')):raise ValueError('HDRI 파일 내용이 미리보기/저장된 원본과 달라졌습니다. 명시적으로 다시 선택하세요.')
                image=bpy.data.images.load(str(Path(bpy.path.abspath(g['hdri'])).resolve()),check_existing=False);self.created_images.append(image);image['bc_scene_look_id']=self.owner
                # Blender can return a placeholder Image for an invalid file
                # without raising. Force actual decode before realizing a World.
                width,height=image.size;pixels=array('f',[0])*len(image.pixels)
                if not width or not height or image.channels<3 or not pixels or not image.is_float:raise ValueError('HDRI를 실제 부동소수점 이미지로 해독할 수 없습니다. 파일과 지원 형식을 확인하세요.')
                image.pixels.foreach_get(pixels)
                if not math.isfinite(sum(pixels)):raise ValueError('HDRI 픽셀에 유한하지 않은 값이 있습니다.')
            world=bpy.data.worlds.new('BC Environment lighting');self.created_worlds.append(world);world.use_nodes=True;world['bc_scene_look_id']=self.owner;world['bc_look_observation_version']=2
            nodes,links=world.node_tree.nodes,world.node_tree.links;bg=next(n for n in nodes if n.type=='BACKGROUND');bg.inputs['Color'].default_value=g['color'];bg.inputs['Strength'].default_value=g['strength']
            if image:
                coord=nodes.new('ShaderNodeTexCoord');mapping=nodes.new('ShaderNodeMapping');mapping.inputs['Rotation'].default_value=(0,0,g['rotation']);env=nodes.new('ShaderNodeTexEnvironment');env.image=image
                links.new(coord.outputs['Generated'],mapping.inputs['Vector']);links.new(mapping.outputs['Vector'],env.inputs['Vector']);links.new(env.outputs['Color'],bg.inputs['Color'])
            if not lighting_enabled(previous):scene_property(self.scene,'bc_original_world',old)
            world['bc_look_component']=change.component_id;world['bc_look_plan_hash']=change.after.hash;world['bc_look_realized']=digest(world_facts(world));self.scene.world=world
        else:
            sun=self.sun(self.owner)
            if sun:protect(sun,sun_facts,self.owner)
            data=sun.data.copy() if sun else bpy.data.lights.new('BC Sun','SUN');self.created_lights.append(data);data['bc_scene_look_id']=self.owner;data.energy=g['sun_energy'];data.angle=g['sun_angle']
            if sun is None:sun=bpy.data.objects.new('BC Sun',data);self.created_objects.append(sun);self.scene.collection.objects.link(sun)
            else:sun.data=data
            sun.rotation_mode='XYZ';sun.rotation_euler=g['sun_rotation'];sun['bc_scene_look_id']=self.owner;sun['bc_look_observation_version']=2;sun['bc_look_component']=change.component_id;sun['bc_look_plan_hash']=change.after.hash;sun['bc_look_realized']=digest(sun_facts(sun))
    def bindings(self,owner):
        result=[]
        for item,facts in ((self.scene.world,world_facts),(self.sun(owner),sun_facts)):
            if item and item!=self.pending_delete and item.get('bc_scene_look_id')==owner:result.append({'component_id':item['bc_look_component'],'plan_hash':item.get('bc_look_plan_hash'),'realized_hash':item.get('bc_look_realized'),'actual_hash':digest(facts(item))})
        return result+self.compositor.bindings(owner)
    def persist(self,doc,plan):self.scene[DOCUMENT]=doc.dumps()
    def commit(self,context):
        self.compositor.commit()
        old_sun=self.pending_delete.data if self.pending_delete else None
        data_items={d.as_pointer():d for d in (self.saved['world'],self.saved['sun_data'],old_sun) if d}
        if self.pending_delete:bpy.data.objects.remove(self.pending_delete,do_unlink=True);self.pending_delete=None
        for data in data_items.values():
            if data.users==0 and data.get('bc_scene_look_id')==self.owner:(bpy.data.worlds if isinstance(data,bpy.types.World) else bpy.data.lights).remove(data)
        if not lighting_enabled(load_look(self.scene)):scene_property(self.scene,'bc_original_world',None)
        images={i.as_pointer():i for i in self.previous_images+self.created_images}
        for image in images.values():
            if image.users==0:bpy.data.images.remove(image)
    def restore(self,snapshot,context):
        self.compositor.restore(snapshot['compositor'])
        self.scene.world=snapshot['world'];sun=snapshot['sun']
        if sun:
            sun.data=snapshot['sun_data'];sun.rotation_mode=snapshot['sun_rotation_mode'];sun.rotation_euler=snapshot['sun_rotation'];sun.hide_viewport,sun.hide_render=snapshot['sun_visibility'];properties(sun,snapshot['sun_props'])
        for obj in self.created_objects:
            if obj!=sun:bpy.data.objects.remove(obj,do_unlink=True)
        for key,v in ((DOCUMENT,snapshot['document']),('bc_original_world',snapshot['binding'])):scene_property(self.scene,key,v)
        for data in self.created_worlds+self.created_lights:
            if data.users==0:(bpy.data.worlds if isinstance(data,bpy.types.World) else bpy.data.lights).remove(data)
        for image in self.created_images:
            if image.users==0:bpy.data.images.remove(image)
        self.pending_delete=None
