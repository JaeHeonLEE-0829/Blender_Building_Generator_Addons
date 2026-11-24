"""Explicit external-edit resolution through the standard transaction boundary."""
from building_creator.core.contracts.generation import PlannedComponent,GenerationPlan,Change,ChangeSet,PlanDiffService
from building_creator.core.values import digest
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.application.services.building import BuildingService
from building_creator.blender.adapters.execution import BlenderExecutionAdapter,object_facts


def resolve_edit(scene,obj,blueprint,previous,action,diagnostics):
    if obj is None or obj.get('bc_building_id')!=blueprint.building_id:
        raise ValueError('Select a component of this building')
    cid=obj.get('bc_component_id')
    if cid not in previous.by_id:
        raise ValueError('Selected component has no authoritative binding')
    if obj.get('bc_detached'):
        raise ValueError('Detached content cannot be regenerated')
    document=blueprint.to_dict()
    component=document['components'].get(cid)
    if component is None:
        raise ValueError('Selected component is absent from the authoritative Blueprint')
    state=component['state']
    if state['generation']=='DETACHED':
        raise ValueError('Detached content cannot be regenerated')
    stage=component.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')
    if (state['lock']=='LOCKED' or state['override']=='LOCKED_OVERRIDE' or any(
            node['stage_type']==stage and node['state']=='LOCKED' for node in document['stage_graph']['nodes'].values())):
        raise ValueError('Unlock the component and its stage before resolving external edits / 잠금을 해제한 뒤 외부 수정을 처리하세요: '+cid)
    adapter=BlenderExecutionAdapter(scene)
    def edit(doc):
        c=doc['components'][cid]
        if action=='DETACH':
            c['state']['generation']='DETACHED'
        elif action=='ACCEPT':
            c['state']['override']='OVERRIDDEN'
            position,rotation,scale=obj.matrix_world.decompose()
            c['transform'].update(position=list(position),rotation_quaternion=list(rotation),scale=list(scale))
            if c['parameters'].get('kit_kind')=='OPENING':
                from mathutils import Matrix,Vector,Quaternion
                host=doc['components'][c['host_id']]['transform']
                matrix=Matrix.LocRotScale(Vector(host['position']),Quaternion(host['rotation_quaternion']),Vector(host['scale']))
                local=matrix.inverted() @ obj.matrix_world
                location,turn,size=local.decompose()
                if abs(location.y)>.02 or abs(abs(turn.w)-1)>1e-5 or any(abs(v-1)>1e-5 for v in size):
                    raise ValueError('Kit openings move along the wall only; use module dimensions to resize.')
                width,height=c['parameters']['width_m'],c['parameters']['height_m']
                c['parameters']['facade_rect']=[location.x-width/2,location.z-height/2,
                                               location.x+width/2,location.z+height/2]
            geometry=previous.by_id[cid].payload['geometry']
            if obj.type=='MESH':
                geometry.update(vertices=[list(v.co) for v in obj.data.vertices],faces=[list(p.vertices) for p in obj.data.polygons],
                                face_materials=[p.material_index for p in obj.data.polygons])
                if obj.data.uv_layers.active:
                    layer=obj.data.uv_layers.active
                    geometry['corner_uvs']=[[list(layer.data[i].uv) for i in face.loop_indices]
                                            for face in obj.data.polygons]
                else:
                    geometry.pop('corner_uvs',None)
                if obj.data.has_custom_normals:
                    geometry['corner_normals']=[[list(obj.data.corner_normals[i].vector) for i in face.loop_indices]
                                                for face in obj.data.polygons]
                else:
                    geometry.pop('corner_normals',None)
                if obj.data.get('bc_smoothing_contract')==1:
                    geometry['smooth_faces']=[p.use_smooth for p in obj.data.polygons]
                if obj.data.get('bc_surface_contract')==2 and obj.data.attributes.get('bc_trim_row'):
                    values=[item.value for item in obj.data.attributes['bc_trim_row'].data]
                    if any(value!=int(value) for value in values):
                        raise ValueError('Trim strip indices must be whole numbers')
                    geometry['surface_trim_rows']=[int(value) for value in values]
            elif obj.type=='LIGHT':
                geometry.update(energy=obj.data.energy,color=list(obj.data.color))
            c.setdefault('extensions',{})['org.buildingcreator.override']={'geometry':geometry}
        elif action=='RESTORE':
            c['state']['override']='NONE'
            c.get('extensions',{}).pop('org.buildingcreator.override',None)
        else:
            raise ValueError('Unknown resolution')
    edited=blueprint.edited(edit)
    from building_creator.blender.adapters.assets import registry,source_snapshots
    assets=registry()
    compiled,desired,changes=BuildingService(adapter,diagnostics,assets=assets,asset_realizations=source_snapshots(assets)).prepare(edited,previous)
    new=desired.by_id[cid]
    if not any(change.component_id==cid for change in changes.changes):
        changes=ChangeSet(blueprint.building_id,previous.hash,desired.hash,
            (*changes.changes,Change('UPDATE',cid,previous.by_id[cid],new)))
    adapter.restore_ids={cid}
    # Accept uses a metadata-only adapter operation, preserving user materials and modifiers.
    if action=='ACCEPT':
        actual_apply=adapter.apply
        def accept(change,ctx):
            if change.component_id!=cid:
                return actual_apply(change,ctx)
            obj['bc_plan_hash']=new.hash; obj['bc_payload']=new.payload_json
            from building_creator.blender.observation import fingerprint
            obj['bc_realized_hash']=fingerprint(obj)
        adapter.apply=accept
    BuildingTransaction(adapter,diagnostics).execute(compiled,previous,desired,changes,diagnostics.operation(blueprint.building_id))
    return compiled,desired
