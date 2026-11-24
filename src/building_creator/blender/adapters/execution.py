"""Blender main-thread realization, transaction-local snapshots and identity bindings."""
import json
import threading
import time
from collections import OrderedDict
import bpy
from mathutils import Matrix,Vector,Quaternion
from building_creator.core.values import canonical_json, digest
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.contracts.generation import GenerationPlan, PlannedComponent
from building_creator.blender.observation import fingerprint, facts as observed_facts, VERSION as OBSERVATION_VERSION
from building_creator.blender.resource_ownership import created,ResourceOwner,owned_method

_saved_documents=OrderedDict()

def _remember(key,value):
    _saved_documents[key]=value;_saved_documents.move_to_end(key)
    while len(_saved_documents)>16:_saved_documents.popitem(last=False)
    return value


def main_thread():
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError('Blender mutation outside main thread')


def rna_values(value):
    result={}
    for prop in value.bl_rna.properties:
        if prop.identifier in ('rna_type','name','persistent_uid') or prop.type not in ('BOOLEAN','INT','FLOAT','STRING','ENUM'):
            continue
        item=getattr(value,prop.identifier)
        if getattr(prop,'is_array',False):
            item=list(item)
        if isinstance(item,set):
            item=sorted(item)
        result[prop.identifier]=item
    return result


def material_identity(role,appearance):
    """Same role/content identity used for realization and legacy source lookup."""
    from building_creator.generators.surfaces import TRIM_ROLES
    surface_v2=appearance.get('material.surface_version',1)==2
    if surface_v2 and appearance.get('material.wall_texture')=='TRIM' and role in TRIM_ROLES and not appearance.get('material.override_all'):role='trim'
    return role,digest([role,appearance,2]) if surface_v2 or role in ('leaf_card','grass_card') else digest([role,appearance])


def material_facts(material):
    if material is None:
        return None
    result={'color':list(material.diffuse_color),'nodes':[],'links':[]}
    if material.get('bc_static_material_graph_v1'):
        from building_creator.blender.material_resources import capture
        from building_creator.application.commands.material_resources import semantic_hash
        try:state={'sha256':semantic_hash(capture(material))}
        except (ValueError,RuntimeError) as exc:state={'invalid_static_resource':str(exc)}
        result['static_material']={'receipt':material['bc_static_material_graph_v1'],**state}
        return result
    if material.get('bc_brush_card_version') in (1,2):
        result['card_settings']={key:getattr(material,key) for key in
            ('surface_render_method','use_backface_culling') if hasattr(material,key)}
    if material.use_nodes and material.node_tree:
        nodes=list(material.node_tree.nodes)
        for node in nodes:
            inputs=[]
            for socket in node.inputs:
                if hasattr(socket,'default_value'):
                    value=socket.default_value
                    if value is None or isinstance(value,(str,int,float,bool)):
                        inputs.append(value)
                    elif not isinstance(value,bpy.types.ID):
                        inputs.append(list(value))
            extra={}
            if hasattr(node,'color_ramp'):
                extra['ramp']={'interpolation':node.color_ramp.interpolation,
                    'elements':[[e.position,list(e.color)] for e in node.color_ramp.elements]}
            if material.get('bc_surface_version')==2 and node.type=='TEX_IMAGE' and node.image:
                import hashlib
                import numpy as np
                im=node.image
                pixels=np.empty(len(im.pixels),dtype=np.float32)
                im.pixels.foreach_get(pixels)
                extra['image']={'path':im.filepath,'size':list(im.size),'source':im.source,
                    'colorspace':im.colorspace_settings.name,
                    'pixels':hashlib.sha256(memoryview(pixels)).hexdigest()}
            result['nodes'].append([node.bl_idname,rna_values(node),inputs,extra])
        result['links']=[[nodes.index(l.from_node),l.from_socket.identifier,nodes.index(l.to_node),l.to_socket.identifier]
                         for l in material.node_tree.links]
    return result


def material_fingerprint(material,cache=None):
    version=material.get('bc_material_observation_version',1)
    if version not in (1,2,3):raise ValueError('Newer material observation version is read-only')
    if version in (2,3):
        from building_creator.blender.observation import material_signature
        cache=cache if cache is not None else {}
        actual=material_signature(material,cache,canonical_paths=version==3)
        if version==2 and actual!=material.get('bc_material_fingerprint'):
            absolute=material_signature(material,cache,canonical_paths=True)
            if absolute==material.get('bc_material_fingerprint'):return absolute
        return actual
    return digest(material_facts(material))


def stamp_material(material):
    material['bc_material_observation_version']=3
    material['bc_material_fingerprint']=material_fingerprint(material)


def object_facts(obj, *, materials=None):
    # A caller may share this map only within one synchronous observation slice.
    # Clear it before yielding: edits to nodes/images must be visible next frame.
    def observe_material(material):
        if materials is None or material is None:
            return material_facts(material)
        key=material.as_pointer()
        if key not in materials:
            materials[key]=material_facts(material)
        return materials[key]
    # Blender decomposes transforms through float32; observe at micrometer precision.
    data={'matrix':[[round(v,6) for v in row] for row in obj.matrix_world], 'type':obj.type,
          'visible':[obj.hide_viewport,obj.hide_render],
          'modifiers':[[m.type,rna_values(m)]
                       for m in obj.modifiers]}
    for modifier in obj.modifiers:
        if modifier.type=='NODES' and modifier.node_group:
            from building_creator.blender.geometry_nodes.contracts import read_input
            group=modifier.node_group
            mapping=json.loads(group.get('bc_socket_map','{}'))
            inputs={}
            for key,identifier in mapping.items():
                if key in ('geometry_in','geometry_out'):
                    continue
                value=read_input(modifier,identifier)
                inputs[key]=value if isinstance(value,(int,float,str,bool)) else list(value)
            data.setdefault('gn',[]).append({'contract':group.get('bc_contract_id'),'mapping':mapping,'inputs':inputs,
                'nodes':[(n.bl_idname,rna_values(n)) for n in group.nodes],
                'links':[(list(group.nodes).index(l.from_node),l.from_socket.identifier,list(group.nodes).index(l.to_node),l.to_socket.identifier)
                         for l in group.links]})
            if group.get('bc_node_inputs_contract')==1:
                defaults=[]
                for node in group.nodes:
                    values=[]
                    for socket in node.inputs:
                        if hasattr(socket,'default_value'):
                            value=socket.default_value
                            if value is None or isinstance(value,(str,int,float,bool)):
                                values.append(value)
                            elif not isinstance(value,bpy.types.ID):
                                values.append(list(value))
                    defaults.append(values)
                data['gn'][-1]['node_defaults']=defaults
    if obj.type=='MESH':
        data.update(vertices=[list(v.co) for v in obj.data.vertices],
                    faces=[list(p.vertices) for p in obj.data.polygons],
                    material_indices=[p.material_index for p in obj.data.polygons],
                    materials=[observe_material(m) for m in obj.data.materials])
        data['uv_layers']=[[list(item.uv) for item in layer.data] for layer in obj.data.uv_layers]
        if obj.data.get('bc_surface_contract')==2:
            attribute=obj.data.attributes.get('bc_trim_row')
            data['surface_attributes']={'trim_rows':[v.value for v in attribute.data] if attribute else [],
                                        'uv_names':[layer.name for layer in obj.data.uv_layers]}
        data['vertex_weights']=[[(g.group,g.weight) for g in v.groups] for v in obj.data.vertices]
        if obj.data.get('bc_smoothing_contract')==1:
            data['smooth_faces']=[p.use_smooth for p in obj.data.polygons]
        if obj.data.get('bc_corner_normals_contract')==1:
            data['corner_normals']=[list(n.vector) for n in obj.data.corner_normals]
        if obj.data.shape_keys:
            data['shape_keys']=[{'value':key.value,'coordinates':[list(p.co) for p in key.data]}
                                for key in obj.data.shape_keys.key_blocks]
    elif obj.type=='LIGHT':
        data.update(energy=obj.data.energy,color=list(obj.data.color))
    if obj.rigid_body:
        data['rigid_body']=rna_values(obj.rigid_body)
    return data


def text_for(building_id, role):
    matches=[t for t in bpy.data.texts if t.get('bc_building_id')==building_id and t.get('bc_role')==role]
    if len(matches)>1:
        raise ValueError('Duplicate persistent Blueprint text')
    return matches[0] if matches else None


def load_blueprint(building_id):
    text=text_for(building_id,'blueprint')
    if not text:return None
    raw=text.as_string();key=('blueprint',building_id,raw)
    return _saved_documents.get(key) or _remember(key,BuildingBlueprint.loads(raw))


def load_plan(building_id):
    text=text_for(building_id,'plan')
    if not text:
        return None
    raw=text.as_string();key=('plan',building_id,raw)
    if key in _saved_documents:return _saved_documents[key]
    if raw.startswith('{"plan_storage":2,\n'):
        rows=raw.splitlines();input_hash=json.loads('{'+rows[1].rstrip(',')+'}')['input_hash'];components=[]
        decoder=json.JSONDecoder();prefix='{"component":'
        for row in rows[3:-1]:
            if not row.strip():continue
            payload=row[:-1] if row.endswith(',') else row
            if not payload.startswith(prefix):raise ValueError('Invalid canonical plan entry')
            component,_=decoder.raw_decode(payload,len(prefix))
            entry=PlannedComponent(component['component_id'],payload)
            import hashlib
            object.__setattr__(entry,'canonical_payload',payload)
            object.__setattr__(entry,'hash',hashlib.sha256(payload.encode('utf8')).hexdigest())
            components.append(entry)
        return _remember(key,GenerationPlan(building_id,input_hash,tuple(components)))
    data=json.loads(raw)
    return _remember(key,GenerationPlan(building_id,data['input_hash'],tuple(PlannedComponent(c['component_id'],c['payload_json']) for c in data['components'])))


class _MaterialSnapshot:
    """Lightweight rollback snapshot for verified appearance-only MESH updates.

    Captures exact material-slot link modes (including dormant OBJECT overrides)
    and ID properties without allocating or removing Blender Object IDs.
    """
    __slots__=('component_id','slots','props')

    def __init__(self,obj):
        from building_creator.blender.adapters.restoration import value
        self.component_id=obj.get('bc_component_id')
        slots=[]
        for slot in obj.material_slots:
            link=slot.link
            if link=='OBJECT':
                obj_mat=slot.material
            else:
                slot.link='OBJECT'
                try:obj_mat=slot.material
                finally:slot.link=link
            slots.append((link,obj_mat))
        self.slots=tuple(slots)
        self.props={k:value(v) for k,v in obj.items()}


class BlenderExecutionAdapter:
    def __init__(self, scene=None):
        self.scene=scene or bpy.context.scene
        self.mutating=False
        self.pending_delete=[]
        self._snapshot=None
        self.restore_ids=set()
        self._instance_meshes={}
        self._touched={}
        self._owned_data=set()
        self._apply_observations=None
        self._apply_objects={}
        self._overlay=None
        self._overlay_header={}
        self._snapshot_filter=None
        self._material_only_ids=None
        self._created_texts=[]
        self._static_graph_pool={}
        self._created_resources=ResourceOwner()

    def configure_blueprint(self,blueprint):
        from building_creator.application.commands import village_assets
        copied=blueprint.to_dict().get('extensions',{}).get(village_assets.KEY)
        self._static_graph_pool=village_assets.material_pool(copied['records']) if copied else {}

    def geometry_material(self,role,geometry):
        refs=geometry.get('material_resources',{})
        if role not in refs:return self.material(role,geometry.get('appearance',{}))
        from building_creator.blender.material_resources import capture,realize,MATERIAL_RECEIPT
        from building_creator.application.commands.material_resources import semantic_hash
        key=refs[role];record=self._static_graph_pool.get(key)
        if record is None:raise ValueError('Static material resource has no authoritative Blueprint input: '+str(key))
        cache=self._apply_observations;token=('static-material',key)
        if cache is not None and token in cache:return cache[token]
        found=None
        for material in bpy.data.materials:
            if material.get(MATERIAL_RECEIPT)!=key:continue
            try:
                if semantic_hash(capture(material))==semantic_hash(record):found=material;break
            except (ValueError,RuntimeError):pass
        if found is None:found=realize(record)
        if cache is not None:cache[token]=found
        return found

    def observation_slice(self):
        self._apply_observations={}
        self._apply_objects={}

    def configure_changes(self,changes):
        self._overlay=None
        objects={o.get('bc_component_id'):o for o in self.objects(changes.building_id)}
        self._snapshot_filter={c.component_id for c in changes.changes if not (
            c.before and c.after and c.component_id in objects and objects[c.component_id].get('bc_binding_id') and
            objects[c.component_id].get('bc_observation_version') in (2,3) and self.metadata_only(c))}
        self._material_only_ids={c.component_id for c in changes.changes if (
            c.kind=='UPDATE' and c.before and c.after and
            getattr(c.after,'appearance_source_hash',None)==c.before.hash and
            c.component_id in objects and objects[c.component_id].type=='MESH' and
            not objects[c.component_id].get('bc_detached') and
            c.after.component['state']['generation']!='DETACHED')}

    @classmethod
    def metadata_only(cls,change):
        if not change.before or not change.after:return False
        after=change.after
        if getattr(after,'appearance_source_hash',None)==change.before.hash:
            if after.appearance_changed_keys-{'material.color'}:return False
            kind,roles,raw=after.appearance_info;p=json.loads(raw)
            return not p.get('material.override_all') and 'wall' not in roles and p.get('material.wall_texture')!='TRIM'
        return cls._color_metadata_only(change.before.payload,change.after.payload)

    def overlay(self,bid):
        if self._overlay is None:
            text=text_for(bid,'binding_overlay')
            document=json.loads(text.as_string()) if text else {'version':1,'components':{}}
            if document.get('version')!=1:raise ValueError('Newer realization binding overlay is read-only')
            self._overlay_header={k:v for k,v in document.items() if k!='components'}
            self._overlay=document['components']
        return self._overlay

    def binding_hash(self,obj):
        item=self.overlay(obj['bc_building_id']).get(obj['bc_component_id'])
        if item and item['binding_id']==obj.get('bc_binding_id') and item['before_hash']==obj.get('bc_plan_hash'):
            return item['after_hash']
        return obj.get('bc_plan_hash')

    def objects(self,bid):
        from building_creator.blender.adapters.city import source_scene
        library=source_scene(bid)
        if library is not None:
            self.scene=library
        if not self.pending_delete:
            return [o for o in self.scene.objects if o.get('bc_building_id')==bid]
        pending_ptrs={o.as_pointer() for o in self.pending_delete}
        return [o for o in self.scene.objects if o.get('bc_building_id')==bid and o.as_pointer() not in pending_ptrs]

    def bindings(self,bid):
        steps=self.bindings_steps(bid)
        while True:
            try:
                next(steps)
            except StopIteration as done:
                return done.value

    def bindings_steps(self,bid,time_budget=.012):
        if not self.mutating:self._overlay=None
        result=[]; clock=time.monotonic(); materials={}
        objects=[o for o in self.objects(bid) if 'bc_component_id' in o]
        # Any inactive Scene (including a design library or comparison scene)
        # can retain stale matrix_world values after reopening. Evaluate saved
        # transforms before observing; never rewrite the realization fingerprint.
        main_thread(); self.scene.view_layers[0].update()
        yield 0,len(objects)
        for index,o in enumerate(objects):
            result.append({'component_id':o['bc_component_id'],'plan_hash':self.binding_hash(o),
                 'realized_hash':o.get('bc_realized_hash'),'actual_hash':fingerprint(o,materials),
                 'detached':bool(o.get('bc_detached'))})
            if time.monotonic()-clock>=time_budget:
                yield index+1,len(objects)
                materials.clear()
                clock=time.monotonic()
        return result

    def snapshot(self,bid):
        return self._drain(self.snapshot_steps(bid))

    @staticmethod
    def _drain(steps):
        while True:
            try:
                next(steps)
            except StopIteration as done:
                return done.value

    @staticmethod
    def _signature_item(obj,materials=None):
        # Transaction-local fingerprints, never persistent plan/Blueprint hashes.
        # Hash one object's facts at a time instead of normalizing the whole scene twice.
        return (obj.get('bc_component_id'),fingerprint(obj,materials),obj.get('bc_plan_hash'),
                bool(obj.get('bc_detached')))

    def snapshot_steps(self,bid,time_budget=.012):
        main_thread();self._created_texts=[]
        snapshot={'building_id':bid,'objects':[], 'texts':{},'text_states':[],'retained_texts':{},'rigid_world':self.scene.rigidbody_world is not None,
                  'collections':set(c.name for c in bpy.data.collections)}
        self._snapshot=snapshot
        items=[]; all_objects=self.objects(bid)
        snapshot['original_ids']={o.get('bc_component_id') for o in all_objects}
        objects=[o for o in all_objects if self._snapshot_filter is None or o.get('bc_component_id') in self._snapshot_filter]
        clock=time.monotonic(); materials={}
        self._owned_data={o.data for o in objects if o.data is not None and o.data.get('bc_owned')}
        try:
            for index,obj in enumerate(objects):
                if obj.library or (obj.data and obj.data.library):
                    raise ValueError('Linked data is read-only; create a local derivative explicitly')
                if self._material_only_ids and obj.get('bc_component_id') in self._material_only_ids:
                    backup=_MaterialSnapshot(obj)
                else:
                    backup=obj.copy()
                snapshot['objects'].append((obj.name,backup,[c.name for c in obj.users_collection]))
                items.append(self._signature_item(obj,materials))
                if time.monotonic()-clock>=time_budget:
                    yield index+1,len(objects)
                    materials.clear()
                    clock=time.monotonic()
            for text in bpy.data.texts:
                if text.get('bc_building_id')==bid:
                    from building_creator.blender.adapters.restoration import value
                    snapshot['text_states'].append((text,text.session_uid,text.as_string(),{k:value(v) for k,v in text.items()},text.use_fake_user))
                    snapshot['texts'][text['bc_role']]=text.as_string()
                    if text.get('bc_scene_clear_retained'):
                        snapshot['retained_texts'][text['bc_role']]=True
            snapshot['signature']=digest({'objects':sorted(items),'texts':snapshot['texts']})
            return snapshot
        except BaseException:
            self._release_snapshot()
            raise

    def snapshot_signature(self,bid):
        return self._drain(self.snapshot_signature_steps(bid))

    def snapshot_signature_steps(self,bid,time_budget=.012):
        main_thread(); items=[]; objects=self.objects(bid); clock=time.monotonic(); materials={}
        if self._snapshot_filter is not None:objects=[o for o in objects if o.get('bc_component_id') in self._snapshot_filter]
        for index,obj in enumerate(objects):
            items.append(self._signature_item(obj,materials))
            if time.monotonic()-clock>=time_budget:
                yield index+1,len(objects)
                materials.clear()
                clock=time.monotonic()
        return digest({'objects':sorted(items),
                       'texts':{t['bc_role']:t.as_string() for t in bpy.data.texts if t.get('bc_building_id')==bid}})

    def signature(self,snapshot):
        self._snapshot_filter=None
        self._material_only_ids=None
        return snapshot['signature']

    def begin(self,context):
        main_thread(); self.mutating=True; self._instance_meshes={}; self._touched={};self._apply_objects={};self._created_texts=[]
        self._created_resources=ResourceOwner()

    def flush(self):
        for _ in self.flush_steps():
            pass

    def flush_steps(self,time_budget=.012):
        """Observe committed transforms after Blender evaluates float32 decompositions."""
        main_thread(); self.scene.view_layers[0].update()
        yield
        clock=time.monotonic()
        for obj in self.scene.objects:
            key=(obj.get('bc_building_id'),obj.get('bc_component_id'))
            if key in self._touched:
                expected,transform=self._touched[key]
                current=[list(obj.location),list(obj.rotation_quaternion),list(obj.scale)]
                if current==transform:
                    expected['matrix']=[[round(v,6) for v in row] for row in obj.matrix_world]
                obj['bc_realized_hash']=digest(expected)
                if time.monotonic()-clock>=time_budget:
                    yield
                    clock=time.monotonic()
        self._touched.clear()

    @owned_method
    def apply(self,change,context):
        main_thread()
        bid=context.building_id
        # One synchronous slice shares an identity index, never an index across
        # Undo/load boundaries. The postcondition still enumerates real objects.
        if bid not in self._apply_objects:
            lookup={}
            for item in self.objects(bid):lookup.setdefault(item.get('bc_component_id'),[]).append(item)
            self._apply_objects[bid]=lookup
        matches=self._apply_objects[bid].get(change.component_id,[])
        if len(matches)>1:
            raise ValueError('Duplicate component binding')
        obj=matches[0] if matches else None
        if obj and obj.get('bc_detached'):
            raise ValueError('Detached binding is immutable to generators')
        if change.kind=='DELETE':
            self.overlay(bid).pop(change.component_id,None)
            if obj:
                self.pending_delete.append(obj)
            return
        if obj and self.metadata_only(change):
            if change.component_id not in self.restore_ids and fingerprint(obj,self._apply_observations)!=obj.get('bc_realized_hash'):
                raise ValueError('External modification requires accept, detach or restore')
            from building_creator.core.values import new_id
            if not obj.get('bc_binding_id'):obj['bc_binding_id']=new_id('bind')
            rows=self.overlay(bid)
            rows[change.component_id]={**rows.get(change.component_id,{}),'binding_id':obj['bc_binding_id'],
                'before_hash':obj.get('bc_plan_hash'),'after_hash':change.after.hash}
            if obj.get('bc_observation_version') not in (2,3):
                obj['bc_observation_version']=OBSERVATION_VERSION;obj['bc_realized_hash']=fingerprint(obj,self._apply_observations)
            return
        c=change.after.component
        if self.scene.get('bc_city_design_id') and c['state']['generation']=='DETACHED':
            # Detached user objects stay in their original scene, outside instances.
            return
        if obj and c['state']['generation']=='DETACHED':
            obj['bc_detached']=True
            obj['bc_plan_hash']=change.after.hash
            obj['bc_payload']=change.after.payload_json
            return
        current_facts=None
        if obj and obj.get('bc_observation_version') in (2,3):
            current_facts=observed_facts(obj,self._apply_observations)
        if obj and change.component_id not in self.restore_ids:
            actual=digest(current_facts) if current_facts is not None else fingerprint(obj,self._apply_observations)
            if actual!=obj.get('bc_realized_hash'):
                raise ValueError('External modification requires accept, detach or restore')
        if (obj and obj.type=='MESH' and change.before and
                getattr(change.after,'appearance_source_hash',None)==change.before.hash):
            # Verified appearance-only edit: bind materials without decoding
            # geometry JSON or re-hashing unchanged mesh buffers.
            _,roles,raw_app=change.after.appearance_info
            appearance=json.loads(raw_app)
            if '"material_resources":' in change.after.canonical_payload:
                refs=change.after.geometry_value('material_resources') or {}
                geom_stub={'appearance':appearance,'material_resources':refs}
                materials=[self.geometry_material(role,geom_stub) for role in roles]
            else:
                materials=[self.material(role,appearance) for role in roles]
            if len(obj.material_slots)!=len(materials):
                raise ValueError('Material slot layout changed outside the design')
            for slot,material in zip(obj.material_slots,materials):
                slot.link='OBJECT';slot.material=material
            self.overlay(bid).pop(change.component_id,None)
            obj['bc_plan_hash']=change.after.hash;obj['bc_payload']=change.after.payload_json
            if current_facts is not None and obj.get('bc_observation_version')==OBSERVATION_VERSION:
                from building_creator.blender.observation import material_signature
                cache=self._apply_observations if self._apply_observations is not None else {}
                current_facts['materials']=[('OBJECT',material_signature(m,cache,canonical_paths=True)) for m in materials]
                obj['bc_realized_hash']=digest(current_facts)
            else:
                obj['bc_observation_version']=OBSERVATION_VERSION
                obj['bc_realized_hash']=digest(observed_facts(obj,self._apply_observations))
            return
        payload=change.after.payload; c=payload['component']; geometry=payload['geometry']
        before=change.before.payload if change.before else None
        if obj and before and self._color_metadata_only(before,payload):
            # Wall color is carried in every historical plan's appearance map,
            # including lights/windows/plants that do not consume it. Update
            # their manifest without copying meshes, changing nodes or provoking
            # dependency-graph reevaluation. The ordinary pre/post checks remain.
            from building_creator.core.values import new_id
            if not obj.get('bc_binding_id'):obj['bc_binding_id']=new_id('bind')
            rows=self.overlay(bid)
            rows[change.component_id]={**rows.get(change.component_id,{}),'binding_id':obj['bc_binding_id'],
                'before_hash':obj.get('bc_plan_hash'),'after_hash':change.after.hash}
            if current_facts is None:
                obj['bc_observation_version']=OBSERVATION_VERSION
                obj['bc_realized_hash']=fingerprint(obj,self._apply_observations)
            return
        if (obj and obj.type=='MESH' and before and payload['component']==before['component'] and
                {k:v for k,v in before['geometry'].items() if k!='appearance'}==
                {k:v for k,v in geometry.items() if k!='appearance'}):
            # Bind materials on the object, leaving shared geometry untouched.
            # Snapshot object copies retain these slots for transactional rollback.
            materials=[self.geometry_material(role,geometry) for role in geometry['materials']]
            if len(obj.material_slots)!=len(materials):
                raise ValueError('Material slot layout changed outside the design')
            for slot,material in zip(obj.material_slots,materials):
                slot.link='OBJECT';slot.material=material
            self.overlay(bid).pop(change.component_id,None)
            obj['bc_plan_hash']=change.after.hash;obj['bc_payload']=change.after.payload_json
            if current_facts is not None and obj.get('bc_observation_version')==OBSERVATION_VERSION:
                from building_creator.blender.observation import material_signature
                cache=self._apply_observations if self._apply_observations is not None else {}
                current_facts['materials']=[('OBJECT',material_signature(m,cache,canonical_paths=True)) for m in materials]
                obj['bc_realized_hash']=digest(current_facts)
            else:
                obj['bc_observation_version']=OBSERVATION_VERSION
                obj['bc_realized_hash']=digest(observed_facts(obj,self._apply_observations))
            return
        is_shared_kit=(geometry['kind']=='MESH' and (c['component_type']=='VEGETATION' or c['parameters'].get('kit_kind')))
        shared_key=digest(geometry) if is_shared_kit else None
        shared=self._instance_meshes.get(shared_key) if is_shared_kit else None
        if shared is not None:
            data=shared
        elif geometry['kind']=='LIGHT':
            data=created('lights',bpy.data.lights.new(c['semantic'],'POINT'))
            data.energy=geometry['energy']; data.color=geometry['color']; data.shadow_soft_size=geometry['radius']
        elif (obj and obj.type=='MESH' and before and
              {k:v for k,v in before['geometry'].items() if k!='appearance'}==
              {k:v for k,v in geometry.items() if k!='appearance'}):
            # Material-only edits retain topology, UVs and mesh attributes. Copy
            # before changing slots: the rollback snapshot may share the old mesh.
            data=created('meshes' if isinstance(obj.data,bpy.types.Mesh) else 'lights',obj.data.copy())
            data.materials.clear()
            for name in geometry['materials']:
                data.materials.append(self.geometry_material(name,geometry))
            face_materials=geometry['face_materials']
            if len(face_materials)==len(data.polygons):
                if face_materials:data.polygons.foreach_set('material_index',face_materials)
            else:
                for face,material in zip(data.polygons,face_materials):
                    face.material_index=material
        else:
            data=created('meshes',bpy.data.meshes.new(c['semantic']))
            data.from_pydata(geometry['vertices'],geometry.get('edges',[]),geometry['faces']); data.update()
            n_polys=len(data.polygons)
            for name in geometry['materials']:
                data.materials.append(self.geometry_material(name,geometry))
            face_materials=geometry['face_materials']
            if len(face_materials)==n_polys:
                if face_materials:data.polygons.foreach_set('material_index',face_materials)
            else:
                for face,material in zip(data.polygons,face_materials):
                    face.material_index=material
            if 'smooth_faces' in geometry:
                data['bc_smoothing_contract']=1
                smooth_faces=geometry['smooth_faces']
                if len(smooth_faces)==n_polys:
                    if smooth_faces:data.polygons.foreach_set('use_smooth',smooth_faces)
                else:
                    for face,smooth in zip(data.polygons,smooth_faces):
                        face.use_smooth=smooth
            has_uv_maps='uv_maps' in geometry
            if not has_uv_maps:
                uv=data.uv_layers.new(name='BC Surface')
                need_box_uv=True
                if 'corner_uvs' in geometry:
                    corner_uvs=geometry['corner_uvs']
                    flat=[coord for face in corner_uvs for pair in face for coord in pair]
                    if len(corner_uvs)==n_polys and len(flat)==len(uv.data)*2:
                        if flat:uv.data.foreach_set('uv',flat)
                        need_box_uv=False
                if need_box_uv:
                    for face in data.polygons:
                        axis=max(range(3),key=lambda i:abs(face.normal[i]))
                        u,v=[i for i in range(3) if i!=axis]
                        for loop_index in face.loop_indices:
                            point=data.vertices[data.loops[loop_index].vertex_index].co
                            uv.data[loop_index].uv=(point[u],point[v])
                    if 'corner_uvs' in geometry:
                        for face,values in zip(data.polygons,geometry['corner_uvs']):
                            for loop_index,value in zip(face.loop_indices,values):
                                uv.data[loop_index].uv=value
            if has_uv_maps or 'attributes' in geometry:
                from building_creator.blender.mesh_layers import apply
                apply(data,geometry)
            if 'corner_normals' in geometry:
                data.normals_split_custom_set([v for face in geometry['corner_normals'] for v in face])
                data['bc_corner_normals_contract']=1
            attribute=data.attributes.new('bc_component_index','INT','FACE')
            # Each mesh owns its collision-free lookup table; zero denotes its component.
            if len(attribute.data):
                attribute.data.foreach_set('value',[0]*len(attribute.data))
            if not is_shared_kit:
                data['bc_component_id_map']=canonical_json({'0':c['component_id']})
        if shared is None:
            if geometry['kind']=='MESH' and geometry.get('appearance',{}).get('material.surface_version')==2:
                data['bc_surface_contract']=2
            if geometry['kind']=='MESH' and 'surface_trim_rows' in geometry:
                attribute=data.attributes.get('bc_trim_row')
                if attribute is None:
                    attribute=data.attributes.new('bc_trim_row','FLOAT','FACE')
                attribute.data.foreach_set('value',geometry['surface_trim_rows'])
                data['bc_surface_contract']=2
            if is_shared_kit:
                # Object-scoped ID maps keep shared source geometry identity-free.
                if 'bc_component_id_map' in data:
                    del data['bc_component_id_map']
                data['bc_identity_scope']='OBJECT'
                self._instance_meshes[shared_key]=data
            data['bc_owned']=True
            self._owned_data.add(data)
        if obj is None:
            obj=created('objects',bpy.data.objects.new(c['semantic'],data))
            from building_creator.blender.adapters.city import source_collection
            collection=source_collection(bid) if self.scene.get('bc_city_design_id') else self.scene.collection
            collection.objects.link(obj)
        else:
            obj.data=data
        # Geometry replacement consumes the new plan's DATA bindings. Previous
        # appearance-only OBJECT overrides must not shadow the new materials.
        for slot in obj.material_slots:slot.link='DATA'
        transform=c['transform']
        if transform['space'] not in ('BUILDING','WORLD'):
            raise ValueError('Resolve local coordinate space before realization')
        obj.location=transform['position']; obj.rotation_mode='QUATERNION'
        obj.rotation_quaternion=transform['rotation_quaternion']; obj.scale=transform['scale']
        obj.matrix_world=Matrix.LocRotScale(Vector(transform['position']),Quaternion(transform['rotation_quaternion']),Vector(transform['scale']))
        obj['bc_building_id']=bid; obj['bc_component_id']=c['component_id']; obj['bc_semantic']=c['semantic']
        from building_creator.core.values import new_id
        if not obj.get('bc_binding_id'):obj['bc_binding_id']=new_id('bind')
        self.overlay(bid).pop(c['component_id'],None)
        obj['bc_component_id_map']=canonical_json({'0':c['component_id']})
        obj['bc_plan_hash']=change.after.hash; obj['bc_payload']=change.after.payload_json
        obj['bc_detached']=c['state']['generation']=='DETACHED'
        obj.hide_viewport=not geometry.get('visible',True); obj.hide_render=not geometry.get('visible',True)
        if geometry.get('rigid_body'):
            if obj.rigid_body is None:
                with bpy.context.temp_override(scene=self.scene,view_layer=self.scene.view_layers[0],object=obj,active_object=obj,
                                               selected_objects=[obj],selected_editable_objects=[obj]):
                    bpy.ops.rigidbody.object_add()
            obj.rigid_body.mass=geometry['rigid_body']['mass']
            obj.rigid_body.collision_shape=geometry['rigid_body']['collision_shape']
        if geometry['kind']=='MESH' and not obj['bc_detached']:
            from building_creator.blender.geometry_nodes.contracts import ensure_modifier
            ensure_modifier(obj,c['component_id'],values={'component_index':0,'semantic_index':0},cache=self._apply_observations)
            # Owned modifiers stay live. Switching designs disables their effect
            # instead of removing them, so rollback can restore their exact state.
            bevel=next((m for m in obj.modifiers if m.persistent_uid==obj.get('bc_edge_bevel_uid')),None)
            width=geometry.get('edge_bevel_m',0.)
            if width and bevel is None:
                bevel=obj.modifiers.new('BC Entrance edges / 출입문 모서리','BEVEL')
                obj['bc_edge_bevel_uid']=bevel.persistent_uid
            if bevel is not None:
                bevel.width=width
                bevel.segments=2
            owners=json.loads(obj.get('bc_gn_modifiers','{}'))
            if 'foliage_wind' in geometry or c['component_id']+':wind' in owners:
                from building_creator.blender.geometry_nodes.foliage import ensure_wind
                ensure_wind(obj,c['component_id'],geometry.get('foliage_wind',0.))
        obj['bc_observation_version']=OBSERVATION_VERSION
        facts=observed_facts(obj,self._apply_observations)
        obj['bc_realized_hash']=digest(facts)
        self._touched[(bid,c['component_id'])]=(facts,
            [list(obj.location),list(obj.rotation_quaternion),list(obj.scale)])

    @staticmethod
    def _color_metadata_only(before,after):
        if before['component']!=after['component']:
            return False
        a,b=before['geometry'],after['geometry']
        if {k:v for k,v in a.items() if k!='appearance'}!={k:v for k,v in b.items() if k!='appearance'}:
            return False
        old,new=a.get('appearance',{}),b.get('appearance',{})
        if {k:v for k,v in old.items() if k!='material.color'}!={k:v for k,v in new.items() if k!='material.color'}:
            return False
        if new.get('material.override_all') or 'wall' in b.get('materials',[]):
            return False
        # Trim atlases can resolve a structural role into the wall surface.
        if new.get('material.wall_texture')=='TRIM':
            return False
        return True

    def material(self,role,appearance,*,reuse=True):
        from building_creator.generators.surfaces import validate_surface,TRIM_ROLES
        validate_surface(appearance)
        surface_v2=appearance.get('material.surface_version',1)==2
        if (surface_v2 and appearance.get('material.wall_texture')=='TRIM' and
                role in TRIM_ROLES and not appearance.get('material.override_all')):
            role='trim'
        mode=appearance.get('material.mode',appearance.get('material.style','HYBRID'))
        mapping=appearance.get('material.mapping','OBJECT')
        if mode not in ('NPR','HYBRID','PBR') or mapping not in ('UV','OBJECT','GENERATED','TRIPLANAR'):
            raise ValueError('Unsupported material mode or mapping')
        if (surface_v2 and mode=='NPR' and appearance.get('material.toon_lighting')=='SCENE'
                and 'EEVEE' not in self.scene.render.engine):
            raise ValueError('Scene toon lighting requires Eevee; select Art lighting for Cycles / 장면 툰 조명은 Eevee 전용입니다')
        role,key=material_identity(role,appearance)
        cache=self._apply_observations
        resolved=('resolved-material',key)
        if reuse and cache is not None and resolved in cache:return cache[resolved]
        found=next((m for m in bpy.data.materials if m.get('bc_material_key')==key),None)
        if reuse and found and found.get('bc_material_fingerprint')==material_fingerprint(found,cache):
            if cache is not None:cache[resolved]=found
            return found
        palette={'wall':appearance.get('material.color',[.62,.64,.67,1]),'glass':[.08,.17,.23,1],
                 'frame':[.16,.18,.2,1],'roof':[.25,.2,.18,1],'metal':[.3,.32,.34,1],
                 'foliage':[.13,.28,.08,1],'bark':[.2,.12,.06,1],'damage':[.09,.08,.06,1],
                 'interior':[.5,.33,.15,1],'door':[.2,.15,.1,1],
                 'planter':[.23,.27,.29,1],'planter_rim':[.39,.43,.42,1],'soil':[.09,.065,.035,1],
                 'paver':[.49,.51,.47,1],'equipment':[.55,.62,.61,1],'tank':[.66,.69,.61,1],
                 'accent':[.55,.26,.09,1],'structure':[.25,.28,.3,1],
                 'paper':[.72,.67,.51,1],'frosted':[.68,.78,.8,1]}
        foliage_palettes={'CITY':([.075,.21,.16,1],[.16,.36,.22,1],[.34,.52,.24,1]),
                          'GARDEN':([.075,.18,.055,1],[.18,.34,.08,1],[.4,.53,.13,1]),
                          'AUTUMN':([.29,.11,.035,1],[.64,.24,.055,1],[.88,.5,.12,1])}
        if 'material.foliage_palette' in appearance:
            colors=foliage_palettes[appearance['material.foliage_palette']]
            palette.update(dict(zip(('foliage_dark','foliage','foliage_light'),colors)))
        color=palette.get(role,[.4,.4,.4,1])
        color=appearance.get('material.'+role+'_color',color)
        if appearance.get('material.override_all'):
            color=appearance.get('material.color',color)
        material=created('materials',bpy.data.materials.new('BC '+role)); material['bc_material_key']=key;material['bc_material_role']=role
        material.diffuse_color=color; material.use_nodes=True
        if role in ('leaf_card','grass_card'):
            from building_creator.blender.adapters.foliage import brush_material
            colors=foliage_palettes[appearance.get('material.foliage_palette','GARDEN')]
            brush_material(material,colors,grass=role=='grass_card')
            material.diffuse_color=colors[1]
            stamp_material(material)
            if cache is not None:cache[resolved]=material
            return material
        tree=material.node_tree; shader=next(n for n in tree.nodes if n.type=='BSDF_PRINCIPLED')
        shader.inputs['Base Color'].default_value=color
        shader.inputs['Roughness'].default_value=appearance.get('material.'+role+'_roughness',
            appearance.get('material.roughness',.15 if role=='glass' else .65))
        shader.inputs['Metallic'].default_value=appearance.get('material.metallic',.65 if role in ('metal','frame') else 0)
        shader.inputs['IOR'].default_value=appearance.get('material.ior',1.5)
        shader.inputs['Alpha'].default_value=appearance.get('material.alpha',1.)
        if role in ('glass','interior'):
            shader.inputs['Emission Color'].default_value=color
            shader.inputs['Emission Strength'].default_value=appearance.get('lighting.window_glow',.25 if role=='glass' else .7)
        if mode=='PBR' and role=='glass':
            shader.inputs['Transmission Weight'].default_value=.9
        if 'material.transmission' in appearance:
            shader.inputs['Transmission Weight'].default_value=appearance['material.transmission']
        if 'material.emission_color' in appearance:
            shader.inputs['Emission Color'].default_value=appearance['material.emission_color']
            shader.inputs['Emission Strength'].default_value=appearance.get('material.emission_strength',0.)
        strength=appearance.get('aging.strength',0)
        aging_kind=appearance.get('aging.kind','DIRT').upper()
        if aging_kind not in ('DIRT','RUST','LEAK','STAIN','PAINT_WEAR','CRACK'):
            raise ValueError('Unsupported surface aging mask')
        if (strength or (mode=='NPR' and not surface_v2)) and role in ('wall','metal','roof','slab'):
            noise=tree.nodes.new('ShaderNodeTexNoise'); noise.inputs['Scale'].default_value=8
            coordinates=tree.nodes.new('ShaderNodeTexCoord')
            # Volumetric object coordinates avoid projection seams on procedural surfaces.
            output={'UV':'UV','GENERATED':'Generated','OBJECT':'Object','TRIPLANAR':'Object'}[mapping]
            coordinate_output=coordinates.outputs[output]
            if aging_kind=='LEAK':
                stretch=tree.nodes.new('ShaderNodeVectorMath'); stretch.operation='MULTIPLY'
                stretch.inputs[1].default_value=(8,8,.15)
                tree.links.new(coordinate_output,stretch.inputs[0]); coordinate_output=stretch.outputs['Vector']
            tree.links.new(coordinate_output,noise.inputs['Vector'])
            mask=noise.outputs['Fac']
            if aging_kind=='CRACK':
                cells=tree.nodes.new('ShaderNodeTexVoronoi'); cells.feature='DISTANCE_TO_EDGE'
                cells.inputs['Scale'].default_value=3
                tree.links.new(coordinate_output,cells.inputs['Vector']); mask=cells.outputs['Distance']
            ramp=tree.nodes.new('ShaderNodeValToRGB')
            ramp.color_ramp.elements[0].color=[color[i]*(1-min(1,max(strength,.25 if mode=='NPR' else 0))) for i in range(3)]+[1]
            if aging_kind=='RUST':
                ramp.color_ramp.elements[0].color=(.24,.065,.015,1)
            elif aging_kind=='STAIN':
                ramp.color_ramp.elements[0].color=(.06,.1,.045,1)
            elif aging_kind=='PAINT_WEAR':
                ramp.color_ramp.elements[0].color=(.43,.43,.42,1)
            ramp.color_ramp.elements[1].color=color
            if aging_kind=='CRACK':
                ramp.color_ramp.elements[1].position=.015+.035*strength
            if mode=='NPR' and not surface_v2:
                ramp.color_ramp.interpolation='CONSTANT'
                ramp.color_ramp.elements[1].position=.55
            tree.links.new(mask,ramp.inputs[0]); tree.links.new(ramp.outputs[0],shader.inputs['Base Color'])
            if mode in ('PBR','HYBRID'):
                bump=tree.nodes.new('ShaderNodeBump'); bump.inputs['Strength'].default_value=min(1,strength)*.2
                bump.inputs['Distance'].default_value=.025
                tree.links.new(mask,bump.inputs['Height'])
                tree.links.new(bump.outputs['Normal'],shader.inputs['Normal'])
        if surface_v2 and ((role in ('wall','trim') and not appearance.get('material.override_all')) or appearance.get('material.asset_texture_contract')==1):
            from building_creator.blender.adapters.surface import layered_surface
            layered_surface(material,shader,appearance,color)
        elif not surface_v2 and role=='wall' and appearance.get('material.wall_texture','SMOOTH')!='SMOOTH':
            from building_creator.blender.adapters.surface import wall_texture
            wall_texture(tree,shader,appearance,color)
        if surface_v2 and role not in ('glass','interior','paper','frosted'):
            from building_creator.blender.adapters.surface import stylized_output
            stylized_output(material,shader,appearance)
        stamp_material(material)
        if cache is not None:cache[resolved]=material
        return material

    def persist(self,blueprint,plan):
        for _ in self.persist_steps(blueprint,plan):
            pass

    def persist_steps(self,blueprint,plan):
        main_thread()
        # Blender's Text datablock is very slow with megabyte-long single lines,
        # even with from_string(). JSON whitespace leaves hashes and the wire
        # structure unchanged while bounding each line to one component payload.
        saved_plan='{"plan_storage":2,\n"input_hash":'+json.dumps(plan.input_hash)+',\n"components":[\n'+',\n'.join(c.canonical_payload for c in plan.components)+'\n]}\n'
        values={'blueprint':blueprint.pretty_dumps(),
                'plan':saved_plan,
                'manifest':json.dumps(plan.manifest(),ensure_ascii=False,indent=1)}
        if self._overlay is not None:values['binding_overlay']=json.dumps({**self._overlay_header,'version':1,'components':self._overlay},ensure_ascii=False,indent=1)
        for index,(role,value) in enumerate(values.items()):
            text=text_for(blueprint.building_id,role)
            if not text:
                from building_creator.blender.resource_ownership import created
                text=created('texts',bpy.data.texts.new('BC '+role));self._created_texts.append((text,text.session_uid))
                text['bc_building_id']=blueprint.building_id; text['bc_role']=role
            text.from_string(value)
            if role in ('blueprint','plan'):_remember((role,blueprint.building_id,value),blueprint if role=='blueprint' else plan)
            if 'bc_scene_clear_retained' in text:del text['bc_scene_clear_retained']
            yield index+1,len(values)

    def commit(self,context):
        self._drain(self.commit_steps(context))

    def record_committed(self,changes):
        from building_creator.blender.undo_scope import record
        record(self.scene,changes)

    def commit_steps(self,context,time_budget=.012):
        main_thread()
        # Failures while pruning unused new resources remain reversible: keep
        # original objects and snapshot IDs alive until this succeeds.
        yield from self._prune_created_steps(time_budget)
        clock=time.monotonic()
        for obj in self.pending_delete:
            bpy.data.objects.remove(obj,do_unlink=True)
            if time.monotonic()-clock>=time_budget:
                yield
                clock=time.monotonic()
        self.pending_delete=[]
        yield from self._release_snapshot_steps(time_budget,pruned=True)
        self._snapshot_filter=None
        self._material_only_ids=None
        self.mutating=False
        if self.scene.get('bc_city_design_id'):
            from building_creator.blender import city_catalog
            city_catalog.invalidate()

    def restore(self,snapshot,context):
        self._drain(self.restore_steps(snapshot,context))

    def restore_steps(self,snapshot,context,time_budget=.012):
        main_thread(); bid=snapshot['building_id']; self.pending_delete=[]
        clock=time.monotonic()
        saved={backup.component_id if isinstance(backup,_MaterialSnapshot) else backup.get('bc_component_id') for _,backup,_ in snapshot['objects']}
        existing={}
        for obj in self.objects(bid):
            if obj.get('bc_component_id') not in snapshot.get('original_ids',saved):
                bpy.data.objects.remove(obj,do_unlink=True)
            else:
                existing.setdefault(obj.get('bc_component_id'),[]).append(obj)
            if time.monotonic()-clock>=time_budget:
                yield
                clock=time.monotonic()
        for original_name,backup,collections in snapshot['objects']:
            cid=backup.component_id if isinstance(backup,_MaterialSnapshot) else backup.get('bc_component_id')
            candidates=existing.get(cid,[])
            obj=candidates[0] if len(candidates)==1 else next((o for o in candidates if o.name==original_name),None)
            if isinstance(backup,_MaterialSnapshot):
                if obj is None:
                    raise RuntimeError('Material-only snapshot target missing during rollback')
                for slot,(saved_link,saved_mat) in zip(obj.material_slots,backup.slots):
                    try:
                        slot.link='OBJECT'
                        slot.material=saved_mat
                    finally:
                        slot.link=saved_link
                for key in list(obj.keys()):
                    if key not in backup.props:
                        del obj[key]
                for key,val in backup.props.items():
                    obj[key]=val
            elif obj:
                obj.data=backup.data
                for slot,saved_slot in zip(obj.material_slots,backup.material_slots):
                    saved_link=saved_slot.link
                    # DATA hides, but does not release, an OBJECT override.
                    # Read its original value from our private snapshot copy,
                    # restore that exact reference, then restore the link mode.
                    # Clearing all overrides would discard dormant user data.
                    try:
                        saved_slot.link='OBJECT';slot.link='OBJECT'
                        slot.material=saved_slot.material
                    finally:
                        saved_slot.link=saved_link;slot.link=saved_link
                obj.location=backup.location; obj.rotation_mode=backup.rotation_mode
                obj.rotation_quaternion=backup.rotation_quaternion; obj.rotation_euler=backup.rotation_euler
                obj.scale=backup.scale
                obj.hide_viewport=backup.hide_viewport; obj.hide_render=backup.hide_render
                saved_mods={m.persistent_uid:m for m in backup.modifiers}
                for modifier in list(obj.modifiers):
                    if modifier.persistent_uid not in saved_mods:
                        obj.modifiers.remove(modifier)
                for modifier in obj.modifiers:
                    original=saved_mods[modifier.persistent_uid]
                    for key,value in rna_values(original).items():
                        prop=modifier.bl_rna.properties[key]
                        if not prop.is_readonly:
                            setattr(modifier,key,value)
                    if modifier.type=='NODES':
                        from building_creator.blender.geometry_nodes.contracts import read_input,_write_input,_field_settings,_write_field_settings
                        modifier.node_group=original.node_group
                        for key,identifier in json.loads(original.node_group.get('bc_socket_map','{}')).items():
                            if key not in ('geometry_in','geometry_out'):
                                _write_input(modifier,identifier,read_input(original,identifier))
                                _write_field_settings(modifier,identifier,_field_settings(original,identifier))
                if obj.rigid_body and backup.rigid_body is None:
                    with bpy.context.temp_override(scene=self.scene,object=obj,active_object=obj,selected_objects=[obj]):
                        bpy.ops.rigidbody.object_remove()
                elif obj.rigid_body and backup.rigid_body:
                    for key,value in rna_values(backup.rigid_body).items():
                        if not obj.rigid_body.bl_rna.properties[key].is_readonly:
                            setattr(obj.rigid_body,key,value)
                for key in list(obj.keys()):
                    del obj[key]
                for key in backup.keys():
                    obj[key]=backup[key]
            else:
                obj=backup.copy(); obj.name=original_name
                for name in collections:
                    collection=bpy.data.collections.get(name)
                    (collection or self.scene.collection).objects.link(obj)
                if not obj.users_collection:
                    self.scene.collection.objects.link(obj)
            if time.monotonic()-clock>=time_budget:
                yield
                clock=time.monotonic()
        for text,uid in self._created_texts:
            try:
                if text.session_uid==uid:bpy.data.texts.remove(text)
            except ReferenceError:pass
        self._created_texts=[]
        from building_creator.blender.adapters.restoration import properties
        for text,uid,raw,props,fake_user in snapshot['text_states']:
            if text.session_uid!=uid:raise RuntimeError('복원할 원본 Text ID가 변경됐습니다. 다른 문서로 대체하지 않습니다.')
            if text.as_string()!=raw:text.from_string(raw)
            properties(text,props)
            if text.use_fake_user!=fake_user:text.use_fake_user=fake_user
            yield
        self._overlay=None
        self.scene.view_layers[0].update()
        yield
        if not snapshot['rigid_world'] and self.scene.rigidbody_world:
            with bpy.context.temp_override(scene=self.scene):
                bpy.ops.rigidbody.world_remove()
            for collection in list(bpy.data.collections):
                if collection.name not in snapshot['collections'] and len(collection.objects)==0:
                    bpy.data.collections.remove(collection)
        yield from self._release_snapshot_steps(time_budget)
        self.mutating=False

    def _release_snapshot(self):
        self._drain(self._release_snapshot_steps())

    def _prune_created_steps(self,time_budget=.012):
        garbage=[]
        for data in self._owned_data:
            if data.get('bc_owned') and data.users==0:garbage.append(data)
        self._owned_data.clear()
        for start in range(0,len(garbage),32):
            bpy.data.batch_remove(garbage[start:start+32]);yield
        # Use only exact allocation receipts. Users may have linked one of our
        # resources during a modal yield; those references and fake users win.
        while True:
            removed=False
            for kind in ('objects','meshes','lights','curves','materials','node_groups','images','collections'):
                if kind not in self._created_resources.ids:continue
                values=[v for v in getattr(bpy.data,kind) if self._created_resources.owns(kind,v) and v.users==0 and not v.use_fake_user]
                for start in range(0,len(values),32):
                    bpy.data.batch_remove(values[start:start+32]);removed=True;yield
            if not removed:break

    def _release_snapshot_steps(self,time_budget=.012,*,pruned=False):
        self._instance_meshes.clear()
        self._touched.clear()
        clock=time.monotonic()
        if not pruned:yield from self._prune_created_steps(time_budget)
        if self._snapshot:
            backups=[backup for _,backup,_ in self._snapshot['objects'] if not isinstance(backup,_MaterialSnapshot)]
            for start in range(0,len(backups),32):
                bpy.data.batch_remove(backups[start:start+32])
                yield
            self._snapshot=None
        self._material_only_ids=None
        self._created_texts.clear()
        self._created_resources=ResourceOwner()
