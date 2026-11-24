"""Main-thread realization of owned terrain and scatter batches.

Copy-on-write meshes and deferred unlinking allow the existing Transaction to
restore the exact old data on cancellation. External ground is never mutated.
"""
import json
from array import array
import hashlib
import time
from collections import OrderedDict
import bpy
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import canonical_json, digest
from building_creator.core.contracts.generation import GenerationPlan, PlannedComponent
from building_creator.blender.adapters.execution import main_thread, BlenderExecutionAdapter
from building_creator.blender.resource_ownership import created,ResourceOwner,owned_method

DOCUMENT = 'bc_environment_document'
PLAN = 'bc_environment_plan'
_plan_cache = OrderedDict()


def remember_plan(raw,plan):
    _plan_cache[raw]=plan;_plan_cache.move_to_end(raw)
    while len(_plan_cache)>4:_plan_cache.popitem(last=False)
    return plan


def load_environment(scene):
    raw = scene.get(DOCUMENT)
    return EnvironmentDocument.loads(raw) if raw else None


def load_environment_plan(scene):
    raw = scene.get(PLAN)
    if not raw:
        return None
    if raw in _plan_cache:
        _plan_cache.move_to_end(raw)
        return _plan_cache[raw]
    d = json.loads(raw)
    version=d.get('plan_storage',1)
    if version not in (1,2):raise ValueError('Newer environment plan storage is read-only')
    entries=[]
    for cid,payload in d['components']:
        entry=PlannedComponent(cid,payload)
        if version==2:
            # Storage 2 explicitly carries canonical JSON bytes. The complete
            # content hash still detects edits; distant geometry needs no parse.
            if not payload.startswith('{"component":'):raise ValueError('Invalid canonical environment plan entry')
            object.__setattr__(entry,'canonical_payload',payload)
            object.__setattr__(entry,'hash',hashlib.sha256(payload.encode('utf8')).hexdigest())
            if entry.component['component_id']!=cid:raise ValueError('Environment plan identity mismatch')
        entries.append(entry)
    return remember_plan(raw,GenerationPlan(d['owner'],d['input_hash'],tuple(entries)))


def mesh_signature(mesh):
    result = hashlib.sha256()
    for collection, prop, count, code in ((mesh.vertices, 'co', 3, 'f'),
                                         (mesh.loops, 'vertex_index', 1, 'i'),
                                         (mesh.polygons, 'material_index', 1, 'i')):
        values = array(code, [0])*len(collection)*count
        collection.foreach_get(prop, values)
        result.update(values.tobytes())
    for attribute in mesh.attributes:
        if attribute.name.startswith('bc_'):
            code = 'i' if attribute.data_type == 'INT' else 'f'
            width = 3 if attribute.data_type == 'FLOAT_VECTOR' else 1
            values = array(code, [0])*len(attribute.data)*width
            attribute.data.foreach_get('vector' if width == 3 else 'value', values)
            result.update(attribute.name.encode()); result.update(values.tobytes())
    result.update(canonical_json([m.get('bc_material_key', m.name) if m else None for m in mesh.materials]).encode())
    return result.hexdigest()


def facts(obj):
    if obj.type=='CURVE':
        from building_creator.blender.environment_curves import signature
        return {'matrix':tuple(map(tuple,obj.matrix_world)),'curve':signature(obj.data),'visible':[obj.hide_render,obj.hide_viewport],'modifiers':[(m.type,m.name) for m in obj.modifiers],'animated':bool(obj.animation_data)}
    if obj.type=='LIGHT':
        from building_creator.blender.environment_lights import signature
        return {'matrix':tuple(map(tuple,obj.matrix_world)),'light':signature(obj.data),'visible':[obj.hide_render,obj.hide_viewport],'modifiers':[(m.type,m.name) for m in obj.modifiers]}
    if obj.get('bc_facility_asset_copy') or obj.get('bc_boundary_asset_copy') or obj.get('bc_water_surface') or obj.get('bc_coast_surface') or obj.get('bc_cultivation_surface'):
        # Copied Assets carry UVs, per-domain attributes, custom normals and
        # full material graphs. The legacy environment mesh signature does not
        # include those; use the existing complete native observation instead.
        from building_creator.blender.observation import facts as full_facts
        return {'facility_asset':full_facts(obj)}
    if obj.get('bc_ground_copy'):
        from building_creator.blender.ground_sources import mesh_snapshot,material_evidence
        mesh,materials=mesh_snapshot(obj.users_scene[0],obj,include_layers=bool(obj.get('bc_ground_resources_version')))
        return {'surface':digest(mesh),'materials':[material_evidence(m) for m in materials],
                'visible':[obj.hide_render,obj.hide_viewport],'modifiers':[(m.type,m.name) for m in obj.modifiers]}
    return {'matrix': [[round(v, 6) for v in row] for row in obj.matrix_world],
            'geometry': mesh_signature(obj.data), 'visible': [obj.hide_render, obj.hide_viewport],
            'modifiers': [(m.type, m.node_group.get('bc_environment_scatter') if m.type == 'NODES' and m.node_group else None)
                          for m in obj.modifiers]}


def make_mesh(name, geometry, material):
    mesh = created('meshes',bpy.data.meshes.new(name))
    mesh.from_pydata(geometry['vertices'], geometry.get('edges',[]), geometry['faces']); mesh.update()
    mesh['bc_environment_owned'] = True
    for role in geometry.get('materials', []):
        mesh.materials.append(material(role))
    for face, index in zip(mesh.polygons, geometry.get('face_materials', [])):
        face.material_index = index
        face.use_smooth = geometry.get('smooth', False)
    if 'corner_uvs' in geometry:
        uv = mesh.uv_layers.new(name='BC Foliage')
        for face, values in zip(mesh.polygons, geometry['corner_uvs']):
            for loop, value in zip(face.loop_indices, values):
                uv.data[loop].uv = value
    if 'uv_active' in geometry or 'uv_render' in geometry:
        from building_creator.blender.mesh_layers import apply
        apply(mesh,geometry)
    for name,faces in (() if 'uv_active' in geometry or 'uv_render' in geometry else geometry.get('uv_maps',{}).items()):
        uv=mesh.uv_layers.new(name=name)
        for face,values in zip(mesh.polygons,faces):
            for loop,value in zip(face.loop_indices,values):uv.data[loop].uv=value
    for item in ([] if 'uv_active' in geometry or 'uv_render' in geometry else geometry.get('attributes',[])):
        attribute=mesh.attributes.get(item['name']) or mesh.attributes.new(item['name'],item['type'],item['domain'])
        if len(attribute.data)!=len(item['values']):raise ValueError('지면 속성의 토폴로지가 다릅니다: '+item['name'])
        for target,value in zip(attribute.data,item['values']):setattr(target,item['field'],value)
    if 'smooth_faces' in geometry:
        for face, smooth in zip(mesh.polygons, geometry['smooth_faces']):
            face.use_smooth = smooth
    if 'corner_normals' in geometry:
        encoding=geometry.get('org.buildingcreator.ground.normal_encoding')
        if encoding:
            from building_creator.blender.vegetation_resources import restore_normals
            restore_normals(mesh,encoding,geometry['corner_normals'])
        else:mesh.normals_split_custom_set([v for face in geometry['corner_normals'] for v in face])
    return mesh


def make_scatter_group(key,collection):
    """One native graph builder for realization and read-only save references."""
    group=created('node_groups',bpy.data.node_groups.new('BC Environment scatter','GeometryNodeTree'))
    group['bc_environment_scatter']=key
    group.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry')
    group.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry')
    nodes,links=group.nodes,group.links
    inp=nodes.new('NodeGroupInput');out=nodes.new('NodeGroupOutput')
    info=nodes.new('GeometryNodeCollectionInfo');info.inputs['Collection'].default_value=collection;info.inputs['Separate Children'].default_value=True
    instances=nodes.new('GeometryNodeInstanceOnPoints');instances.inputs['Pick Instance'].default_value=True
    links.new(inp.outputs['Geometry'],instances.inputs['Points']);links.new(info.outputs['Instances'],instances.inputs['Instance'])
    for name,dtype,socket in (('bc_kind','INT','Instance Index'),('bc_scale','FLOAT_VECTOR','Scale'),('bc_rotation','FLOAT_VECTOR','Rotation')):
        attr=nodes.new('GeometryNodeInputNamedAttribute');attr.data_type=dtype;attr.inputs['Name'].default_value=name;links.new(attr.outputs['Attribute'],instances.inputs[socket])
    links.new(instances.outputs['Instances'],out.inputs['Geometry'])
    return group


class EnvironmentAdapter:
    def __init__(self, scene):
        self.scene = scene
        self.pending_delete = []
        self._created_resources=ResourceOwner()
        self.touched = []
        self.materials = {}
        self.changed_ids = None
        self._curve_expected={};self._created_curves=set()
        self.external_bindings = {}
        self._apply_index = None
        self._document_evidence = {}
        self.material_sources={};self.accepted_copies={};self.fresh_grounds={};self.ground_document=None;self.ground_plan=None;self.input_validator=None

    def observation_slice(self):
        # Blender references are local to one synchronous transaction slice.
        # Rebuild after every yield; reconciliation always enumerates the scene.
        self._apply_index = None

    def configure_changes(self, changes):
        self.changed_ids = {c.component_id for c in changes.changes}

    def changed_objects(self, owner):
        return [o for o in self.objects(owner) if self.changed_ids is None or o['bc_environment_component'] in self.changed_ids]

    def objects(self, owner):
        return [o for o in self.scene.objects if o.get('bc_environment_id') == owner]

    def snapshot(self, owner):
        from building_creator.blender.adapters.restoration import ObjectState
        main_thread()
        self.owner = owner
        state = {'owner': owner, 'document': self.scene.get(DOCUMENT), 'plan': self.scene.get(PLAN),
                 'objects': [(o, ObjectState(o)) for o in self.changed_objects(owner)],
                 'external': dict(self.scene.get('bc_external_grounds',{}).items()),
                 'external_manifest': self.scene.get('bc_external_ground_manifest')}
        state['ground_materials']=dict(self.scene['bc_ground_materials'].items()) if 'bc_ground_materials' in self.scene else None
        self._document_evidence={key:(state[name],hashlib.sha256(state[name].encode('utf8')).hexdigest() if state[name] is not None else None)
                                 for key,name in ((DOCUMENT,'document'),(PLAN,'plan'))}
        state['signature'] = self.snapshot_signature(owner)
        self._snapshot = state
        self._resource_ids = {category: {v.as_pointer() for v in getattr(bpy.data, category)}
                              for category in ('meshes', 'materials', 'node_groups', 'objects', 'collections','images','lights','curves')}
        return state

    def signature(self, snapshot):
        return snapshot['signature']

    def snapshot_signature(self, owner):
        def source_hash(key):
            raw=self.scene.get(key)
            known=self._document_evidence.get(key)
            # Exact immutable-string equality is evidence, not a cached plan hash.
            if known is not None and raw==known[0]:return known[1]
            return hashlib.sha256(raw.encode('utf8')).hexdigest() if raw is not None else None
        return digest({'document': source_hash(DOCUMENT), 'plan': source_hash(PLAN),
                       'external': {k: {'object':o.as_pointer() if o else None} for k,o in self.scene.get('bc_external_grounds',{}).items()},
                       'external_manifest': self.scene.get('bc_external_ground_manifest'),
                       'ground_materials':{k:v.as_pointer() if v else None for k,v in self.scene.get('bc_ground_materials',{}).items()},
                       'objects': sorted((o['bc_environment_component'], facts(o)) for o in self.changed_objects(owner))})

    def begin(self, context):
        main_thread()
        if self.input_validator:self.input_validator()
        self.pending_delete = []; self.touched = []
        self._curve_expected={};self._created_curves=set();self._created_resources=ResourceOwner()
        self._apply_index = None

    @owned_method
    def material(self, role, expression, blockout=False,version=1,*,reuse=True):
        key = (role, expression, blockout,version,reuse)
        if key in self.materials:
            return self.materials[key]
        if (version>=2 or role.startswith(('facility_','river_'))) and not blockout:
            from building_creator.blender.environment_materials import material
            value=material(role,expression,reuse=reuse)
            if value:
                self.materials[key]=value
                return value
        palette = {'ground': (.21,.31,.105,1), 'asphalt': (.075,.09,.11,1), 'sidewalk': (.47,.43,.34,1),
                   'curb': (.63,.59,.47,1), 'marking': (.92,.78,.38,1), 'retaining': (.27,.31,.32,1)}
        appearance = {'material.mode': 'HYBRID' if expression == 'ANIME' else 'PBR',
                      'material.foliage_palette': 'CITY' if version>=3 and expression=='ANIME' else 'GARDEN'}
        if role in palette:
            appearance['material.'+role+'_color'] = list(palette[role])
        if blockout:
            appearance.update({'material.override_all': True, 'material.color': [.42,.42,.42,1]})
        value = BlenderExecutionAdapter(self.scene).material(role, appearance,reuse=reuse)
        if version>=4 and expression=='ANIME' and role in ('leaf_card','grass_card'):
            from building_creator.blender.environment_materials import lit_brush
            value=lit_brush(value,role,reuse=reuse)
        self.materials[key] = value
        return value

    def scatter_group(self, expression,version=1,base=4,resources=None):
        from building_creator.application.commands.vegetation_resources import scoped_key
        key = scoped_key(expression,version,base,resources)
        found = next((g for g in bpy.data.node_groups if g.get('bc_environment_scatter') == key), None)
        if found:
            if resources:
                from building_creator.blender.vegetation_resources import verify
                verify(self.ground_document,resources,expression,version,base)
            return found
        if resources:
            from building_creator.blender.vegetation_resources import realize
            gid=resources['ground_id'];settings=self.ground_document.data['vegetation'][gid]
            return realize(self.scene,settings,gid,expression,resources)
        from building_creator.generators.vegetation import painterly
        collection = created('collections',bpy.data.collections.new('BC Environment plant resources'))
        collection['bc_environment_resource'] = key
        if version in (5,6):
            # Copy the actual legacy prototype objects, sharing their existing
            # mesh/material data. User-edited geometry, slots, transforms and
            # modifiers survive the explicit family upgrade. Do not rename or
            # mutate the old resource or infer identity from an object name.
            from building_creator.core.vegetation_catalog import entries,encode,instance_index
            from building_creator.assets.vegetation_catalog import resolve
            if version==5:from building_creator.generators.vegetation.family_pack import geometry as prototype
            else:from building_creator.generators.vegetation.family_pack_dense import geometry as prototype
            legacy_group=next((g for g in bpy.data.node_groups if g.get('bc_environment_scatter')==expression+':'+str(base)),None)
            old=[]
            if legacy_group:
                sources=[n.inputs['Collection'].default_value for n in legacy_group.nodes if n.bl_idname=='GeometryNodeCollectionInfo']
                if len(sources)!=1 or sources[0] is None or len(sources[0].objects)!=12 or sources[0].children:raise ValueError('기존 식생 자원의 변경된 구성은 자동 대체하지 않습니다.')
                old=sorted(sources[0].objects,key=lambda o:o.name)
            for kind,family,variant in entries():
                index=encode(kind,family,variant);asset,binding=resolve(kind,expression,family,variant,version)
                if family==0 and old:
                    obj=created('objects',old[instance_index(kind,variant,4)].copy())
                else:
                    mesh=make_mesh(kind,prototype(kind,expression,index),lambda r:self.material(r,expression,version=base if family==0 else version))
                    obj=created('objects',bpy.data.objects.new(kind,mesh))
                # Collection Info orders actual instances by name. Fixed,
                # zero-padded ordinal names are only an internal transport;
                # Asset identity is stored separately and never name-derived.
                obj.name='BCV'+str(version)+'_'+str(instance_index(kind,index)).zfill(2)+'_'+kind
                obj['bc_environment_resource']=key;obj['bc_vegetation_asset']=json.dumps(binding,sort_keys=True)
                obj['bc_vegetation_family']=family;obj['bc_vegetation_variant']=variant
                collection.objects.link(obj)
        for kind in (() if version in (5,6) else ('GRASS','ROCK','SHRUB','TREE') if version>=2 else ('GRASS','SHRUB','TREE')):
            for variant in range(3 if version>=2 else 1):
                if version>=2:
                    from building_creator.generators.vegetation.environment_pack import geometry as prototype
                    geometry=prototype(kind,expression,variant)
                else:geometry = painterly.geometry(kind, quality='LOW', planters=False)
                mesh = make_mesh(kind, geometry, lambda r: self.material(r, expression,version=version))
                obj = created('objects',bpy.data.objects.new(kind+str(variant), mesh))
                obj['bc_environment_resource'] = key
                collection.objects.link(obj)
        return make_scatter_group(key,collection)

    @owned_method
    def apply(self, change, context):
        main_thread()
        entry=change.after or change.before
        if entry.geometry_value('kind')=='ENV_GROUND_LINK':
            manifest=json.loads(self.scene.get('bc_external_ground_manifest','{}'))
            if change.kind=='DELETE':manifest.pop(change.component_id,None)
            else:
                from building_creator.blender.ground_sources import surface
                g=entry.payload['geometry']
                _,actual=surface(self.scene,self.ground_document,g['target_ground_id'],self.external_bindings,self.ground_plan,{**self.accepted_copies,**self.fresh_grounds})
                if actual!=g['surface_evidence']:raise ValueError('기존 지면이 변경되었습니다. 연결을 다시 확인하세요.')
                manifest[change.component_id]={'target_ground_id':g['target_ground_id'],'plan_hash':entry.hash,'realized_hash':actual}
            self.scene['bc_external_ground_manifest']=canonical_json(manifest);return
        if entry.geometry_value('kind')=='ENV_EXTERNAL':
            geometry=entry.payload['geometry']
            key=geometry['object_id']
            bindings=dict(self.scene.get('bc_external_grounds',{}).items())
            manifest=json.loads(self.scene.get('bc_external_ground_manifest','{}'))
            if change.kind=='DELETE':
                manifest.pop(change.component_id,None)
                # Keep the source reference until all owned plots are explicitly disconnected.
            else:
                obj=bindings.get(key) or self.external_bindings.get(key)
                if obj is None or obj.type!='MESH' or obj.name not in self.scene.objects:
                    raise ValueError('지정된 외부 지면 참조가 끊어졌습니다. 다시 연결하세요.')
                bindings[key]=obj
                manifest[change.component_id]={'object_id':key,'plan_hash':change.after.hash,
                    'realized_hash':digest(facts(obj))}
            self.scene['bc_external_grounds']=bindings
            self.scene['bc_external_ground_manifest']=canonical_json(manifest)
            return
        owner = self.owner
        if self._apply_index is None:
            self._apply_index={}
            for item in self.objects(owner):
                self._apply_index.setdefault(item.get('bc_environment_component'),[]).append(item)
        matches = self._apply_index.get(change.component_id,[])
        if len(matches) > 1:
            raise ValueError('Duplicate environment component identity')
        obj = matches[0] if matches else None
        if obj and (obj.get('bc_detached') or obj.get('bc_locked')):
            raise ValueError('보호된 환경 부품입니다: '+change.component_id)
        if obj and digest(facts(obj)) != obj.get('bc_environment_realized') and self.accepted_copies.get(change.component_id)!=digest(facts(obj)):
            raise ValueError('환경 메시를 직접 수정했습니다. 변경을 보존하거나 분리한 뒤 적용하세요: '+change.component_id)
        if obj:
            from building_creator.blender.adapters.execution import material_fingerprint
            for material in getattr(obj.data,'materials',()):
                if material and material.get('bc_material_key') and (
                        material.get('bc_material_fingerprint') != material_fingerprint(material)):
                    raise ValueError('환경 재질을 직접 수정했습니다. 변경을 보존하거나 분리한 뒤 적용하세요: '+change.component_id)
        if change.kind == 'DELETE':
            if obj:
                self.pending_delete.append(obj)
            return
        if change.after.geometry_value('kind')=='ENV_CURVE':self._curve_expected[change.component_id]=change.after.payload['geometry']
        local_hash=getattr(change.after,'frame_source_hash',None)
        if obj and change.before and local_hash is not None and local_hash==getattr(change.before,'frame_source_hash',None):
            frame=change.after.geometry_value('frame')
            if change.after.geometry_value('kind')=='ENV_LIGHT':
                from building_creator.blender.environment_lights import place
                place(obj,change.after.payload['geometry'])
            else:obj.location=frame['origin'];obj.rotation_mode='XYZ';obj.rotation_euler=(0,0,frame['yaw']);obj.scale=(1,1,1)
            obj['bc_environment_plan_hash']=change.after.hash
            self.touched.append(obj)
            return
        g = change.after.payload['geometry']
        frame=g.get('frame')
        if obj and change.before:
            old=change.before.payload['geometry']
            if {k:v for k,v in old.items() if k!='frame'}=={k:v for k,v in g.items() if k!='frame'}:
                if g['kind']=='ENV_LIGHT':
                    from building_creator.blender.environment_lights import place
                    place(obj,g)
                elif frame:
                    obj.location=frame['origin'];obj.rotation_euler=(0,0,frame['yaw'])
                obj['bc_environment_plan_hash']=change.after.hash
                self.touched.append(obj)
                return
        if g['kind']=='ENV_LIGHT':
            from building_creator.blender.environment_lights import create
            mesh=create(g,obj.data if obj else None)
        elif g['kind']=='ENV_CURVE':
            from building_creator.blender.environment_curves import create
            mesh=create(g,lambda r:self.material(r,g['expression'],g.get('blockout',False),g.get('material_version',1)));self._created_curves.add(mesh)
        elif g['kind'] == 'ENV_SCATTER':
            # Collection Info sorts children by name. Keep type IDs independent of that order.
            kinds=('GRASS','ROCK','SHRUB','TREE') if g.get('resource_version',1)>=2 else ('GRASS','SHRUB','TREE')
            rows = [(kind, p) for kind in kinds for p in g['groups'][kind]]
            mesh = make_mesh('Environment plant points', {'vertices': [p[:3] for _, p in rows], 'faces': []}, None)
            for name, dtype in (('bc_kind', 'INT'), ('bc_scale', 'FLOAT_VECTOR'), ('bc_rotation', 'FLOAT_VECTOR')):
                attr = mesh.attributes.new(name, dtype, 'POINT')
                if dtype == 'INT':
                    from building_creator.core.values import seed_for
                    from building_creator.core.vegetation_catalog import instance_index
                    attr.data.foreach_set('value', [instance_index(kind,p[5] if len(p)>5 else seed_for(42,p[0],p[1])%3,g.get('resource_version',1)) if g.get('resource_version',1)>=2 else instance_index(kind,0,1) for kind,p in rows])
                else:
                    values = [v for _, p in rows for v in ([p[3]]*3 if name == 'bc_scale' else [0,0,p[4]])]
                    attr.data.foreach_set('vector', values)
        else:
            if 'facility_asset_binding' in g or 'boundary_asset_binding' in g:
                from building_creator.application.commands.village_assets import material_pool
                from building_creator.blender.material_resources import realize
                from building_creator.blender.adapters.execution import material_fingerprint
                fid=g.get('facility_id') or g.get('fence_id');facility=self.ground_document.data.get('facilities',{}).get(fid) if self.ground_document and 'facility_asset_binding' in g else None
                if facility:
                    copied=facility.get('asset_copy');binding=facility.get('asset_binding');expected=g['facility_asset_binding']
                else:
                    from building_creator.core.fence_assets import KEY as FENCE_ASSETS
                    fence=self.ground_document.data.get('fences',{}).get(fid,{}) if self.ground_document else {}
                    copied=fence.get('extensions',{}).get(FENCE_ASSETS,{}).get('panels',{}).get(g.get('fence_part'))
                    expected=g.get('boundary_asset_binding');asset=copied.get('asset',{}) if copied else {}
                    binding={'asset_id':asset.get('asset_id'),'asset_version':asset.get('version'),'content_hash':asset.get('content_hash'),'binding_mode':'EXACT'}
                if not copied or binding!=expected:
                    raise ValueError('시설 계획의 자산 참조와 환경 문서가 다릅니다: '+str(fid))
                pool=material_pool([copied]);refs=g.get('material_resources',{})
                if refs!=copied['realization'].get('material_resources',{}) or set(refs)!=set(g.get('materials',[])):
                    raise ValueError('시설 계획의 재질 참조가 원본과 다릅니다: '+fid)
                def copied_material(role):
                    key=refs[role];cache_key=('facility_asset',key)
                    if cache_key not in self.materials:
                        mat=realize(pool[key],name='BC copied facility material')
                        mat['bc_material_key']='facility-asset:'+key
                        mat['bc_material_fingerprint']=material_fingerprint(mat)
                        self.materials[cache_key]=mat
                    return self.materials[cache_key]
                mesh=make_mesh(change.after.payload['component']['semantic'],g,copied_material)
                mesh['bc_mesh_layers_contract']=1
                if 'corner_normals' in g:mesh['bc_corner_normals_contract']=1
            else:
                mesh = make_mesh(change.after.payload['component']['semantic'], g,
                                 lambda r: self.material(r, g['expression'], g.get('blockout', False),g.get('material_version',1)))
        if 'ground_material_refs' in g:
            from building_creator.blender.ground_sources import clone_material
            bound=dict(self.scene.get('bc_ground_materials',{}).items())
            for key in g['ground_material_refs']:
                if not key:mesh.materials.append(None);continue
                if key not in bound:
                    if 'ground_material_resources' in g:
                        from building_creator.application.commands.ground_resources import KEY,inputs
                        from building_creator.blender.material_resources import realize
                        ground=self.ground_document.data['grounds'][g['ground_id']]
                        resources=inputs(ground['extensions'][KEY],ground['material_refs'])
                        if g['ground_material_resources']!=ground['extensions'][KEY]['bindings']:raise ValueError('Ground plan material references differ from their authority')
                        bound[key]=realize(resources[key],name='BC independent ground material')
                    else:
                        if key not in self.material_sources:raise ValueError('복사한 지면 재질 참조가 끊어졌습니다.')
                        bound[key]=clone_material(self.material_sources[key])
                mesh.materials.append(bound[key])
            self.scene['bc_ground_materials']=bound
        if obj is None:
            obj = created('objects',bpy.data.objects.new(change.after.payload['component']['semantic'], mesh))
            self.scene.collection.objects.link(obj)
            self._apply_index.setdefault(change.component_id,[]).append(obj)
            if g.get('cultivation'):obj['bc_cultivation_surface']=g['parcel_id']
        elif 'bc_cultivation_surface' in obj:del obj['bc_cultivation_surface']
        obj.data = mesh
        if g.get('region_annotation') or g.get('parcel_annotation'):obj.show_in_front=True
        if 'facility_asset_binding' in g:obj['bc_facility_asset_copy']=True
        elif 'bc_facility_asset_copy' in obj:del obj['bc_facility_asset_copy']
        if 'boundary_asset_binding' in g:obj['bc_boundary_asset_copy']=True
        elif 'bc_boundary_asset_copy' in obj:del obj['bc_boundary_asset_copy']
        if 'water_identity' in g:
            from building_creator.blender.water_materials import motion
            obj['bc_water_surface']=g['water_identity'];mesh['bc_mesh_layers_contract']=1;motion(obj,g['water_flow_speed'])
        elif 'bc_water_surface' in obj:del obj['bc_water_surface']
        if 'coast_identity' in g:
            from building_creator.blender.coast_materials import motion as coast_motion
            obj['bc_coast_surface']=g['coast_identity'];mesh['bc_mesh_layers_contract']=1;coast_motion(obj,g['coast_profile'],g['expression'])
        elif 'bc_coast_surface' in obj:del obj['bc_coast_surface']
        if g.get('cultivation'):obj['bc_cultivation_surface']=g['parcel_id']
        elif 'bc_cultivation_surface' in obj:del obj['bc_cultivation_surface']
        if g.get('region_annotation') or g.get('parcel_annotation'):
            obj['bc_parcel_boundary' if g.get('parcel_annotation') else 'bc_region_boundary']=True
            obj.hide_render=True
        if 'ground_material_refs' in g:
            obj['bc_ground_copy']=True
            if 'ground_material_resources' in g:obj['bc_ground_resources_version']='1.0.0'
        if g['kind']=='ENV_LIGHT':
            from building_creator.blender.environment_lights import place
            place(obj,g)
        elif frame:
            obj.location=frame['origin'];obj.rotation_mode='XYZ';obj.rotation_euler=(0,0,frame['yaw']);obj.scale=(1,1,1)
        if g['kind'] == 'ENV_SCATTER':
            modifier = next((m for m in obj.modifiers if m.type == 'NODES'), None)
            if modifier is None:
                modifier = obj.modifiers.new('BC Environment plants', 'NODES')
            modifier.node_group = self.scatter_group(g['expression'],g.get('resource_version',1),g.get('resource_base',4),g.get('vegetation_resources'))
        obj['bc_environment_id'] = owner
        obj['bc_environment_component'] = change.component_id
        obj['bc_environment_plan_hash'] = change.after.hash
        is_application=any(ground.get('applications') and (g.get('ground_id')==gid or change.after.component['semantic'].startswith('terrain:'+gid+':')) for gid,ground in (self.ground_document.data['grounds'].items() if self.ground_document else ()))
        if 'ground_material_refs' in g or is_application:
            self.scene.view_layers[0].update()
            self.fresh_grounds[change.component_id]=digest(facts(obj))
        self.touched.append(obj)

    def flush(self):
        for _ in self.flush_steps():pass

    def flush_steps(self,time_budget=.012,evaluate=True):
        main_thread()
        if evaluate:self.scene.view_layers[0].update()
        yield
        from building_creator.blender.environment_curves import verify as verify_curve
        for cid,g in self._curve_expected.items():
            matches=[o for o in self.objects(self.owner) if o not in self.pending_delete and o.get('bc_environment_component')==cid]
            if len(matches)!=1:raise ValueError('전선 Curve의 누락·중복입니다: '+cid)
            verify_curve(matches[0],g,[self.material(r,g['expression'],g.get('blockout',False),g.get('material_version',1)) for r in g['materials']])
        if self.input_validator:
            steps=getattr(self.input_validator,'after_apply_steps',None)
            if steps:yield from steps(self)
            else:
                verify=getattr(self.input_validator,'after_apply',None)
                if verify:verify(self)
                else:self.input_validator()
        start=time.monotonic()
        for obj in self.touched:
            if obj.get('bc_environment_component') in self.fresh_grounds and digest(facts(obj))!=self.fresh_grounds[obj['bc_environment_component']]:
                raise ValueError('적용 중 복사 지면이 변경되었습니다. 사용자 편집을 덮어쓰지 않습니다.')
            obj['bc_environment_realized'] = digest(facts(obj))
            if time.monotonic()-start>=time_budget:
                yield;start=time.monotonic()
        document=self.ground_document or load_environment(self.scene)
        if document:
            from building_creator.blender.ground_sources import validate_links
            validate_links(self.scene,document,self.external_bindings,self.ground_plan)
            from building_creator.blender.yard_runtime import contacts as yard_contacts
            yard_contacts(self.scene,document,self.ground_plan)
            from building_creator.blender.facility_runtime import contacts as facility_contacts
            facility_contacts(self.scene,document,self.ground_plan)
            from building_creator.blender.road_crossing_runtime import contacts as crossing_contacts
            crossing_contacts(self.scene,document,self.ground_plan)
            from building_creator.blender.utility_contacts import contacts as utility_contacts
            utility_contacts(self.scene,document,self.ground_plan)
            from building_creator.blender.water_runtime import contacts as water_contacts
            water_contacts(self.scene,document,self.ground_plan)
            from building_creator.blender.bridge_runtime import contacts as bridge_contacts
            bridge_contacts(self.scene,document,self.ground_plan)
            from building_creator.blender.coast_runtime import contacts as coast_contacts
            coast_contacts(self.scene,document,self.ground_plan)
            from building_creator.blender.cultivation_runtime import contacts as cultivation_contacts
            cultivation_contacts(self.scene,document,self.ground_plan)

    def bindings_steps(self,owner,time_budget=.012):
        from building_creator.blender import environment_observations as observations
        result=[];start=time.monotonic()
        objects=self.objects(owner)
        for i,o in enumerate(objects):
            if o in self.pending_delete:continue
            cid=o['bc_environment_component']
            reuse=self.changed_ids is not None and cid not in self.changed_ids and observations.trusted(owner,o)
            actual=o.get('bc_environment_realized') if reuse else digest(facts(o))
            if not reuse:observations.observe(owner,o,actual)
            result.append({'component_id':cid,'plan_hash':o.get('bc_environment_plan_hash'),
                           'realized_hash':o.get('bc_environment_realized'),'actual_hash':actual})
            if time.monotonic()-start>=time_budget:
                yield i+1,len(objects);start=time.monotonic()
        bindings=self.scene.get('bc_external_grounds',{})
        for cid,item in json.loads(self.scene.get('bc_external_ground_manifest','{}')).items():
            if 'target_ground_id' in item:
                from building_creator.blender.ground_sources import surface
                _,actual=surface(self.scene,self.ground_document or load_environment(self.scene),item['target_ground_id'],self.external_bindings,self.ground_plan)
                result.append({'component_id':cid,**item,'actual_hash':actual});continue
            obj=bindings.get(item['object_id'])
            if obj and obj.name in self.scene.objects:result.append({'component_id':cid,**item,'actual_hash':digest(facts(obj))})
        return result

    def bindings(self, owner, component_ids=None):
        from building_creator.blender import environment_observations as observations
        result=[{'component_id': o['bc_environment_component'], 'plan_hash': o.get('bc_environment_plan_hash'),
                 'realized_hash': o.get('bc_environment_realized'), 'actual_hash': digest(facts(o))}
                for o in self.objects(owner) if o not in self.pending_delete and
                (component_ids is None or o['bc_environment_component'] in component_ids)]
        bindings=self.scene.get('bc_external_grounds',{})
        actuals={r['component_id']:r['actual_hash'] for r in result}
        for obj in self.objects(owner):
            cid=obj['bc_environment_component']
            if cid in actuals:observations.observe(owner,obj,actuals[cid])
        for cid,item in json.loads(self.scene.get('bc_external_ground_manifest','{}')).items():
            if component_ids is not None and cid not in component_ids:continue
            if 'target_ground_id' in item:
                from building_creator.blender.ground_sources import surface
                _,actual=surface(self.scene,self.ground_document or load_environment(self.scene),item['target_ground_id'],self.external_bindings,self.ground_plan)
                result.append({'component_id':cid,**item,'actual_hash':actual});continue
            obj=bindings.get(item['object_id'])
            if obj and obj.name in self.scene.objects:
                result.append({'component_id':cid,**item,'actual_hash':digest(facts(obj))})
        return result

    def persist(self, document, plan):
        previous=json.loads(self.scene.get(PLAN) or '{}')
        if not isinstance(previous,dict) or previous.get('plan_storage',1) not in (1,2):
            raise ValueError('지원하지 않는 환경 계획 저장 형식을 보존합니다.')
        # The plan is derived, but its opaque transport metadata still belongs
        # to the saved file. Replace only fields this writer understands;
        # never infer references or discard future namespace data.
        saved = canonical_json({**previous,'plan_storage':2,'owner': plan.building_id, 'input_hash': plan.input_hash,
                                          'components': [(c.component_id, c.canonical_payload) for c in plan.components]})
        self.scene[DOCUMENT] = document.dumps()
        self.scene[PLAN]=saved
        remember_plan(saved,plan)

    def _release(self):
        # Snapshot records contain Python values, not temporary Blender IDs.
        pass

    def record_committed(self,changes):
        from building_creator.blender.undo_scope import record
        record(self.scene,changes)

    def commit(self, context):
        for _ in self.commit_steps(context):pass

    def commit_steps(self, context,time_budget=.012):
        # Only the replaced meshes can become orphaned in this transaction.
        # Scanning and individually deleting all meshes penalizes remote designs.
        replaced={backup.data for _,backup in self._snapshot['objects']}
        from building_creator.blender.coast_materials import retirement_candidates,release_retired
        coast_resources=retirement_candidates(self.pending_delete)
        from building_creator.blender.environment_materials import cultivation_retirement_candidates
        crop_resources=cultivation_retirement_candidates(self.pending_delete)
        retiring_resources=any(coast_resources.values()) or any(crop_resources.values())
        for obj in self.pending_delete:
            self.scene.collection.objects.unlink(obj)
            if not obj.users:
                bpy.data.objects.remove(obj)
        # Coast resource preflight and retirement are one synchronous commit:
        # a later UI metadata edit cannot land between the exact receipt and
        # disposal. Other commits retain the existing scheduling behavior.
        if not retiring_resources:yield
        self._release()
        if not retiring_resources:yield
        orphaned=[mesh for mesh in replaced if mesh.get('bc_environment_owned') and mesh.users==0]
        if orphaned:bpy.data.batch_remove(orphaned)
        self.coast_retirement_cleanup=release_retired(coast_resources)
        self.cultivation_retirement_cleanup=release_retired(crop_resources)

    def restore(self, snapshot, context):
        for _ in self.restore_steps(snapshot,context):pass

    def restore_steps(self,snapshot,context,time_budget=.012):
        from building_creator.blender.adapters.restoration import properties,scene_property,transform
        self.restore_work={'mesh_writes':0,'transform_writes':0,'property_writes':0,'document_writes':0}
        original = {o for o, _ in snapshot['objects']}
        # An exception may occur after allocation but before persistent component
        # tags are written (e.g. a copied scatter palette fails). Such objects
        # are absent from changed_objects; use exact allocation receipts rather
        # than names or an orphan/global-difference sweep.
        unfinished=[obj for obj in bpy.data.objects if obj.as_pointer() not in self._resource_ids['objects'] and self._created_resources.owns('objects',obj)]
        for obj in unfinished:bpy.data.objects.remove(obj,do_unlink=True)
        for obj in self.changed_objects(snapshot['owner']):
            if obj not in original:
                bpy.data.objects.remove(obj, do_unlink=True)
        for obj, backup in snapshot['objects']:
            if obj.data!=backup.data:obj.data=backup.data;self.restore_work['mesh_writes']+=1
            self.restore_work['transform_writes']+=transform(obj,backup)
            for modifier, (kind,group) in zip(obj.modifiers, backup.modifiers):
                if modifier.type == kind == 'NODES' and modifier.node_group!=group:
                    modifier.node_group = group
            self.restore_work['property_writes']+=properties(obj,backup)
            if obj.name not in self.scene.objects:
                self.scene.collection.objects.link(obj)
        yield
        for key, value in ((DOCUMENT, snapshot['document']), (PLAN, snapshot['plan'])):
            self.restore_work['document_writes']+=scene_property(self.scene,key,value)
        for key,value in (('bc_external_grounds',snapshot['external']),('bc_external_ground_manifest',snapshot['external_manifest'])):
            self.restore_work['document_writes']+=scene_property(self.scene,key,value or None)
        self.restore_work['document_writes']+=scene_property(self.scene,'bc_ground_materials',snapshot['ground_materials'])
        self._release()
        yield
        # Release only resources created by this failed transaction, never user data.
        while True:
            removed=False
            for category in ('objects','collections','meshes','materials','node_groups','images','lights','curves'):
                library=getattr(bpy.data,category)
                orphaned=[item for item in library if item.as_pointer() not in self._resource_ids[category] and not item.users and self._created_resources.owns(category,item)]
                if orphaned:bpy.data.batch_remove(orphaned);removed=True
            yield
            if not removed:break
        self.scene.view_layers[0].update()
