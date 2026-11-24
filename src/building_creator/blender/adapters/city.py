"""Collection instances are realizations of a city document, never design identity."""
import json
import math
import bpy
from building_creator.core.city import CityDocument
from building_creator.core.values import canonical_json,digest,stable_id
from building_creator.blender.adapters.execution import main_thread,load_blueprint

DOCUMENT='bc_city_document'
_member_cache={}


def load_city(scene):
    raw=scene.get(DOCUMENT)
    return CityDocument.loads(raw) if raw else None


def frames(scene):
    from building_creator.blender.adapters.environment import load_environment
    environment=load_environment(scene)
    return environment.data.get('frames') if environment else None


def source_scene(design_id):
    matches=[s for s in bpy.data.scenes if s.get('bc_city_design_id')==design_id]
    if len(matches)>1:
        raise ValueError('Duplicate city design source ID')
    return matches[0] if matches else None


def source_collection(design_id):
    scene=source_scene(design_id)
    if scene is None:
        return None
    matches=[c for c in scene.collection.children if c.get('bc_city_design_id')==design_id]
    if len(matches)!=1:
        raise ValueError('Missing or duplicate city source collection')
    return matches[0]


def create_source(design_id):
    from building_creator.blender.resource_ownership import created
    main_thread()
    if source_scene(design_id):
        raise ValueError('Design source already exists')
    scene=created('scenes',bpy.data.scenes.new('BC Design '+design_id[-8:]))
    scene['bc_city_design_id']=design_id
    collection=created('collections',bpy.data.collections.new('BC Design geometry'))
    collection['bc_city_design_id']=design_id
    scene.collection.children.link(collection)
    return scene


def discard_source(design_id):
    """Only for unpublished, newly-owned sources after cancellation/failure."""
    scene=source_scene(design_id)
    if scene is None:
        return
    collection=source_collection(design_id)
    owned_data={obj.data for obj in scene.objects if isinstance(obj.data,(bpy.types.Mesh,bpy.types.Light)) and obj.data.get('bc_owned')}
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj,do_unlink=True)
    bpy.data.scenes.remove(scene)
    bpy.data.collections.remove(collection)
    for text in list(bpy.data.texts):
        if text.get('bc_building_id')==design_id:
            bpy.data.texts.remove(text)
    for data in owned_data:
        if data.get('bc_owned') and data.users==0:
            (bpy.data.meshes if isinstance(data,bpy.types.Mesh) else bpy.data.lights).remove(data)


def roots(scene):
    return [o for o in scene.objects if o.get('bc_city_placement_id') and not o.get('bc_city_preview')]


def root_for(scene,pid):
    matches=[o for o in roots(scene) if o.get('bc_city_placement_id')==pid]
    if len(matches)>1:
        raise ValueError('Duplicate placement ID; use City Duplicate / 도시 복제를 사용하세요')
    return matches[0] if matches else None


def root_facts(obj):
    return {'city_id':obj.get('bc_city_id'),
            'placement_id':obj.get('bc_city_placement_id'),'design_id':obj.get('bc_city_design_id'),
            'source':obj.instance_collection.get('bc_city_design_id') if obj.instance_collection else None,
            'instance_type':obj.instance_type,
            'matrix':[[round(v,5) for v in row] for row in obj.matrix_world]}


def source_facts(did, proposed_plan=None, excluded=()):
    from building_creator.blender.adapters.execution import text_for
    collection=source_collection(did)
    blueprint=text_for(did,'blueprint')
    raw=blueprint.as_string() if blueprint else ''
    cached=_member_cache.get(did)
    if cached is None or cached[0]!=raw:
        expected=sorted(cid for cid,c in json.loads(raw)['components'].items()
                        if c['state']['generation']!='DETACHED') if raw else []
        if len(_member_cache)>64:_member_cache.clear()
        _member_cache[did]=(raw,expected)
    else:expected=cached[1]
    if proposed_plan is not None:
        expected=sorted(c.component_id for c in proposed_plan.components
                        if c.payload['component']['state']['generation']!='DETACHED')
    return {'design_id':did,'source':collection.get('bc_city_design_id') if collection else None,
            'documents_present':blueprint is not None and text_for(did,'plan') is not None,
            'members_complete':bool(collection) and
                sorted(o.get('bc_component_id') for o in collection.objects if o.get('bc_component_id') and o not in excluded)==
                expected}


class CityAdapter:
    def frames(self):
        return frames(self.scene)

    allowed_design_removals=frozenset()
    accepted_transforms=frozenset()

    def __init__(self,scene):
        self.scene=scene; self.pending_delete=[]; self.created_sources=[]; self.migrations=[]
        self.touched=[]
        self.changed_placements=None

    def configure_changes(self,changes):
        self.changed_placements={entry.geometry_value('placement_id') for c in changes.changes
            if (entry:=c.after or c.before).geometry_value('kind')=='CITY_PLACEMENT'}

    def changed_roots(self):
        return [o for o in roots(self.scene) if self.changed_placements is None or o['bc_city_placement_id'] in self.changed_placements]

    def snapshot(self,cid):
        from building_creator.blender.adapters.restoration import ObjectState
        main_thread()
        self.created_sources=[]; self.migrations=[]
        result={'city_id':cid,'document':self.scene.get(DOCUMENT),
                'design_bindings':self.scene.get('bc_city_design_bindings'),
                'roots':[(o,ObjectState(o)) for o in self.changed_roots()]}
        result['signature']=self.snapshot_signature(cid)
        return result

    def signature(self,snapshot):
        return snapshot['signature']

    def snapshot_signature(self,cid):
        return digest({'document':self.scene.get(DOCUMENT),
            'design_bindings':self.scene.get('bc_city_design_bindings'),
            'roots':sorted((o['bc_city_placement_id'],root_facts(o)) for o in self.changed_roots())})

    def begin(self,context):
        main_thread()

    def apply(self,change,context):
        main_thread()
        g=(change.after or change.before).payload['geometry']
        if g['kind']=='CITY_DESIGN':
            if change.kind=='DELETE':
                if g['design_id'] not in self.allowed_design_removals:
                    raise ValueError('Design removal requires explicit source cleanup')
                bindings=json.loads(self.scene.get('bc_city_design_bindings','{}'))
                bindings.pop(change.component_id,None)
                self.scene['bc_city_design_bindings']=canonical_json(bindings)
                return
            did=g['design_id']
            if source_scene(did) is None:
                objects=[o for o in self.scene.objects if o.get('bc_building_id')==did and not o.get('bc_detached')]
                if not objects or load_blueprint(did) is None:
                    raise ValueError('Building source is missing')
                if any(o.library or (o.parent and o.parent not in objects) for o in objects):
                    raise ValueError('Make linked/external parent relationships local before registering')
                for other in bpy.data.scenes:
                    if other!=self.scene and any(o.name in other.objects for o in objects):
                        raise ValueError('Building belongs to multiple scenes; create a local design first')
                library=create_source(did); self.created_sources.append(did)
                collection=source_collection(did)
                for obj in objects:
                    old=list(obj.users_collection); self.migrations.append((obj,old))
                    collection.objects.link(obj)
                    for c in old:
                        c.objects.unlink(obj)
            bindings=json.loads(self.scene.get('bc_city_design_bindings','{}'))
            facts=source_facts(did)
            if not facts['documents_present'] or not facts['members_complete']:
                raise ValueError('City source is incomplete')
            bindings[change.component_id]={'design_id':did,'plan_hash':change.after.hash,'realized_hash':digest(facts)}
            self.scene['bc_city_design_bindings']=canonical_json(bindings)
            return
        obj=root_for(self.scene,g['placement_id'])
        if obj and (obj.get('bc_locked') or obj.get('bc_detached')):
            raise ValueError('보호된 도시 배치입니다: '+g['placement_id'])
        if obj and g['placement_id'] not in self.accepted_transforms and obj.get('bc_city_realized_hash')!=digest(root_facts(obj)):
            raise ValueError('도시 배치를 직접 수정했습니다. 변경을 먼저 반영하거나 되돌리세요: '+g['placement_id'])
        if change.kind=='DELETE':
            if obj is not None:
                self.pending_delete.append(obj)
            return
        collection=source_collection(g['design_id'])
        if collection is None:
            raise ValueError('Design is not prepared')
        if obj is None:
            obj=bpy.data.objects.new('Building '+g['placement_id'][-6:],None)
            self.scene.collection.objects.link(obj)
        obj.instance_type='COLLECTION'; obj.instance_collection=collection
        obj.location=g['position']; obj.rotation_mode='XYZ'; obj.rotation_euler=(0,0,g['yaw']); obj.scale=(1,1,1)
        obj.lock_rotation=(True,True,False); obj.lock_scale=(True,True,True)
        obj.empty_display_size=.2
        obj['bc_city_id']=self._saved['city_id']
        obj['bc_city_placement_id']=g['placement_id']; obj['bc_city_design_id']=g['design_id']
        obj['bc_city_plan_hash']=change.after.hash
        obj['bc_city_realized_hash']=digest(root_facts(obj))
        self.touched.append((obj,list(obj.location),list(obj.rotation_euler),root_facts(obj)))

    def flush(self,evaluate=True):
        if evaluate:self.scene.view_layers[0].update()
        for obj,position,rotation,expected in self.touched:
            if list(obj.location)==position and list(obj.rotation_euler)==rotation:
                expected['matrix']=root_facts(obj)['matrix']
            obj['bc_city_realized_hash']=digest(expected)
        self.touched=[]

    def bindings(self,cid,component_ids=None):
        result=[]
        for key,b in json.loads(self.scene.get('bc_city_design_bindings','{}')).items():
            if component_ids is not None and key not in component_ids:continue
            facts=source_facts(b['design_id'])
            result.append({'component_id':key,**b,'actual_hash':digest(facts)})
        for obj in roots(self.scene):
            if obj in self.pending_delete:
                continue
            key=stable_id('cmp',cid,'placement',obj['bc_city_placement_id'])
            if component_ids is not None and key not in component_ids:continue
            result.append({'component_id':key,'plan_hash':obj.get('bc_city_plan_hash'),
                           'realized_hash':obj.get('bc_city_realized_hash'),'actual_hash':digest(root_facts(obj))})
        return result

    def persist(self,document,plan):
        self.scene[DOCUMENT]=document.dumps()

    def record_committed(self,changes):
        from building_creator.blender.undo_scope import record
        record(self.scene,changes)

    def commit(self,context):
        for obj in self.pending_delete:
            bpy.data.objects.remove(obj,do_unlink=True)
        self.pending_delete=[]
        self._release()

    def restore(self,snapshot,context,*,evaluate=True):
        from building_creator.blender.adapters.restoration import properties,scene_property,transform
        main_thread(); self.pending_delete=[]
        original={obj.as_pointer() for obj,_ in snapshot['roots']}
        for obj in self.changed_roots():
            if obj.as_pointer() not in original:
                bpy.data.objects.remove(obj,do_unlink=True)
        for obj,backup in snapshot['roots']:
            if obj.instance_type!=backup.instance_type:obj.instance_type=backup.instance_type
            if obj.instance_collection!=backup.instance_collection:obj.instance_collection=backup.instance_collection
            transform(obj,backup);properties(obj,backup)
            for name in ('lock_rotation','lock_scale','empty_display_size'):
                current=getattr(obj,name);previous=getattr(backup,name)
                if (tuple(current) if name!='empty_display_size' else current)!=previous:setattr(obj,name,previous)
        for obj,collections in self.migrations:
            for c in list(obj.users_collection):
                c.objects.unlink(obj)
            for c in collections:
                c.objects.link(obj)
        for did in self.created_sources:
            discard_source(did) if source_scene(did) and len(source_scene(did).objects) else self._empty_source(did)
        for key,value in ((DOCUMENT,snapshot['document']),('bc_city_design_bindings',snapshot['design_bindings'])):
            scene_property(self.scene,key,value)
        if evaluate:self.scene.view_layers[0].update()
        self._release(snapshot)

    @staticmethod
    def _empty_source(did):
        scene=source_scene(did)
        if scene:
            collection=source_collection(did)
            bpy.data.scenes.remove(scene); bpy.data.collections.remove(collection)

    def _release(self,snapshot=None):
        self.created_sources=[]; self.migrations=[]
        self._saved={}

    def snapshot_steps(self,cid,time_budget=.012):
        self._saved=self.snapshot(cid)
        complete=False
        try:
            yield len(self._saved['roots']),len(self._saved['roots'])
            complete=True
            return self._saved
        finally:
            if not complete:
                self._release()


class CloneDesignAdapter:
    """Decorate the standard adapter's CREATE to preserve accepted live modifiers."""
    def __new__(cls,scene,source_id,source_plan,cloned_plan):
        from building_creator.blender.adapters.execution import BlenderExecutionAdapter,object_facts
        adapter=BlenderExecutionAdapter(scene)
        original={c.payload['component'].get('slot_key',c.component_id):c.component_id for c in source_plan.components}
        source={o.get('bc_component_id'):o for o in source_collection(source_id).objects}
        apply=adapter.apply
        clones={}
        def clone(change,context):
            c=change.after.payload['component']
            if change.kind!='CREATE':
                return apply(change,context)
            if c['state']['generation']=='DETACHED':
                return
            old_id=original[c.get('slot_key',change.component_id)]
            old=source[old_id]
            obj=old.copy()
            clones[old]=obj
            if old.data is not None: obj.data=old.data.copy()
            source_collection(context.building_id).objects.link(obj)
            # IDs in owned metadata are rebased; arbitrary user metadata stays exact.
            for key in list(obj.keys()):
                if key.startswith('bc_') and isinstance(obj[key],str):
                    obj[key]=obj[key].replace(old_id,c['component_id']).replace(source_id,context.building_id)
            if obj.data and obj.data.get('bc_component_id_map'):
                obj.data['bc_component_id_map']=canonical_json({'0':c['component_id']})
            obj['bc_building_id']=context.building_id; obj['bc_component_id']=c['component_id']
            obj['bc_plan_hash']=change.after.hash; obj['bc_payload']=change.after.payload_json
            from building_creator.blender.observation import fingerprint
            obj['bc_realized_hash']=fingerprint(obj)
        flush=adapter.flush_steps
        def flush_clones(time_budget=.012):
            # Preserve relationships within the new design. External targets
            # remain external references; do not modify the original objects.
            for old,obj in clones.items():
                if old.parent in clones:
                    obj.parent=clones[old.parent]
                for owner in (*obj.modifiers,*obj.constraints):
                    for prop in owner.bl_rna.properties:
                        if prop.type=='POINTER' and not prop.is_readonly:
                            value=getattr(owner,prop.identifier)
                            if isinstance(value,bpy.types.Object) and value in clones:
                                setattr(owner,prop.identifier,clones[value])
                    if getattr(owner,'type',None)=='NODES':
                        try: keys=list(owner.keys())
                        except TypeError: keys=[]
                        for key in keys:
                            value=owner[key]
                            if isinstance(value,bpy.types.Object) and value in clones:
                                owner[key]=clones[value]
                if obj.animation_data:
                    for curve in obj.animation_data.drivers:
                        for variable in curve.driver.variables:
                            for target in variable.targets:
                                if isinstance(target.id,bpy.types.Object) and target.id in clones:
                                    target.id=clones[target.id]
                yield
            yield from flush(time_budget)
            for obj in clones.values():
                from building_creator.blender.observation import fingerprint
                obj['bc_realized_hash']=fingerprint(obj)
                yield
        adapter.apply=clone
        adapter.flush_steps=flush_clones
        return adapter
