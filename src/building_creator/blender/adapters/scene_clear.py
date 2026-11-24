"""Reversible unlink of managed members, never a global datablock purge."""
import bpy
from building_creator.core.values import new_id,digest
from building_creator.blender.adapters.execution import main_thread,load_blueprint
from building_creator.blender.adapters.city import load_city,DOCUMENT

def targets(scene):
    result=[];blueprints={}
    for obj in scene.objects:
        if obj.get('bc_city_placement_id') and not obj.get('bc_city_preview'):
            result.append(obj);continue
        bid,cid=obj.get('bc_building_id'),obj.get('bc_component_id')
        if not bid or not cid or obj.get('bc_detached'):continue
        if bid not in blueprints:
            bp=load_blueprint(bid);blueprints[bid]=bp.to_dict()['components'] if bp else {}
        component=blueprints[bid].get(cid,{})
        if component.get('state',{}).get('generation')!='DETACHED':result.append(obj)
    return result

def _copy(value):
    if hasattr(value,'to_dict'):return {k:_copy(v) for k,v in value.to_dict().items()}
    if hasattr(value,'to_list'):return value.to_list()
    return value

def _serial(value):
    if isinstance(value,dict):return {k:_serial(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):return [_serial(v) for v in value]
    if isinstance(value,bpy.types.ID):return value.as_pointer()
    return value

class SceneClearAdapter:
    def __init__(self,scene):
        self.scene=scene
        self.members={new_id('cmp'):o for o in targets(scene)}
        self.city=load_city(scene)
        if self.city and self.city.read_only:raise ValueError('새 도시 형식은 초기화할 수 없습니다 / Newer city format is read-only')
        own=set(scene.collection.children_recursive)|{scene.collection}
        others=set(c for s in bpy.data.scenes if s!=scene for c in [s.collection,*s.collection.children_recursive])
        self.links={cid:[c for c in o.users_collection if c in own] for cid,o in self.members.items()}
        if any(c in others or c.library for links in self.links.values() for c in links):
            raise ValueError('다른 장면과 공유하거나 링크된 컬렉션입니다. 현재 장면의 컬렉션을 단일 사용자로 만든 뒤 초기화하세요 / Make shared collections single-user first')
        if any(o.library for o in self.members.values()):raise ValueError('링크된 건물은 먼저 로컬로 만들어주세요 / Make linked buildings local first')
        bids={o.get('bc_building_id') for o in self.members.values()}
        self.documents=[t for t in bpy.data.texts if t.get('bc_role')=='blueprint' and t.get('bc_building_id') in bids]

    def _state(self):
        return {'links':{cid:sorted(c.as_pointer() for c in o.users_collection) for cid,o in self.members.items()},
                'retained':{str(t.as_pointer()):t.get('bc_scene_clear_retained') for t in self.documents},
                'properties':{k:self.scene.get(k) for k in (DOCUMENT,'bc_city_design_bindings','bc_environment_document','bc_environment_plan')},
                'settings':{name:{k:_copy(v) for k,v in getattr(self.scene,name).items()} for name in ('bc_settings','bc_city')}}

    def snapshot(self,bid):
        main_thread();return self._state()

    def signature(self,snapshot):return digest(_serial(snapshot))
    def snapshot_signature(self,bid):return self.signature(self._state())
    def begin(self,context):main_thread()

    def apply(self,change,context):
        main_thread()
        if change.kind!='DELETE':raise ValueError('Scene clear only removes membership')
        obj=self.members[change.component_id]
        for collection in self.links[change.component_id]:collection.objects.unlink(obj)

    def bindings(self,bid):
        present={o.as_pointer() for o in self.scene.objects}
        return [{'component_id':cid,'plan_hash':'remaining','actual_hash':'remaining','realized_hash':'remaining'}
                for cid,o in self.members.items() if o.as_pointer() in present]

    def persist(self,document,plan):
        main_thread()
        active={o.get('bc_building_id') for s in bpy.data.scenes for o in s.objects if not o.get('bc_detached')}
        for text in self.documents:
            if text['bc_building_id'] not in active:text['bc_scene_clear_retained']=True
        if self.city:
            cleared=self.city.edited(lambda d:(d['placements'].clear(),d['designs'].clear()))
            self.scene[DOCUMENT]=cleared.dumps();self.scene['bc_city_design_bindings']='{}'
            from building_creator.blender.adapters.environment import load_environment,load_environment_plan,EnvironmentAdapter
            from building_creator.core.contracts.generation import GenerationPlan
            environment=load_environment(self.scene)
            if environment:
                removed=set(self.city.data['placements'])
                def detach(d):
                    for site in d['sites'].values():
                        if site.get('placement_id') in removed:site['placement_id']=None
                desired=environment.edited(detach)
                if desired.hash!=environment.hash:
                    # A cleared building releases its binding, not the authored
                    # pad, terrain or access geometry. This is metadata only.
                    plan=load_environment_plan(self.scene)
                    if plan is None:raise ValueError('환경 계획이 누락되어 건물 초기화를 취소했습니다.')
                    EnvironmentAdapter(self.scene).persist(desired,GenerationPlan(desired.building_id,desired.hash,plan.components))
        for name in ('bc_settings','bc_city'):
            group=getattr(self.scene,name)
            declared={p.identifier for p in group.bl_rna.properties}
            for key in list(group.keys()):
                if key in declared and key!='language':del group[key]

    def commit(self,context):
        # Unlinked data and saved Blueprints remain available to other scenes,
        # detached dependents and Blender undo. No user data is globally purged.
        from building_creator.blender import city_catalog
        city_catalog.invalidate()

    def restore(self,snapshot,context):
        main_thread()
        for text in self.documents:
            value=snapshot['retained'][str(text.as_pointer())]
            if value is None:
                if 'bc_scene_clear_retained' in text:del text['bc_scene_clear_retained']
            else:text['bc_scene_clear_retained']=value
        for cid,obj in self.members.items():
            for collection in self.links[cid]:
                if obj.name not in collection.objects:collection.objects.link(obj)
        for key,value in snapshot['properties'].items():
            if value is None:
                if key in self.scene:del self.scene[key]
            else:self.scene[key]=value
        for name,values in snapshot['settings'].items():
            group=getattr(self.scene,name)
            for key in list(group.keys()):del group[key]
            for key,value in values.items():group[key]=value
        self.scene.view_layers[0].update()
        self.commit(context)
