"""Thin operator boundaries. Application owns generation; adapters own Blender mutation."""
import json
from pathlib import Path
import bpy
from bpy.props import StringProperty,EnumProperty
from building_creator.blender import runtime
from building_creator.blender.adapters.execution import load_blueprint,load_plan,object_facts
from building_creator.blender.property_groups.settings import parameter_values,synchronize
from building_creator.profiles.authoring import create_blueprint
from building_creator.core.values import canonical_json,digest,new_id
from building_creator.ui.localization.strings import tr


def selected_id(context):
    scene=context.scene
    obj=context.active_object
    if obj and obj.get('bc_city_placement_id') and not obj.get('bc_city_preview'):
        return obj.get('bc_city_design_id')
    preview_source=scene.get('bc_preview_source_id') if scene.get('bc_preview') else None
    if preview_source and load_blueprint(preview_source) is not None:
        return preview_source
    candidates=[]
    obj=context.active_object
    if obj and obj.get('bc_building_id'):
        candidates.append(obj.get('bc_building_id'))
    if hasattr(scene,'bc_settings') and scene.bc_settings.building_id:
        candidates.append(scene.bc_settings.building_id)
    for selected in getattr(context,'selected_objects',()):
        if selected.get('bc_building_id'):
            candidates.append(selected.get('bc_building_id'))
    for bid in dict.fromkeys(candidates):
        if load_blueprint(bid) is not None:
            return bid
    return candidates[0] if candidates else None


def authoring_scene(context,bid=None):
    scene=context.scene
    if bid and scene.get('bc_city_design_id')==bid:
        return scene
    from building_creator.blender.adapters.city import load_city
    city=load_city(scene)
    if city and bid in city.data.get('designs',{}):
        return scene
    if scene.get('bc_preview'):
        source=bpy.data.scenes.get(scene.get('bc_preview_source_scene',''))
        if source is not None:
            return source
    if bid:
        for candidate in bpy.data.scenes:
            if candidate.get('bc_preview'):
                continue
            if hasattr(candidate,'bc_settings') and candidate.bc_settings.building_id==bid:
                return candidate
            if any(obj.get('bc_building_id')==bid for obj in candidate.objects):
                return candidate
    return scene


def selected_component_object(context,bid,scene=None):
    scene=scene or authoring_scene(context,bid)
    obj=context.active_object
    cid=obj.get('bc_component_id') if obj else None
    if cid and scene is not context.scene:
        return next((item for item in scene.objects if item.get('bc_building_id')==bid and item.get('bc_component_id')==cid),None)
    return obj


def component_edit(blueprint, component_id, action, *, roles=(), max_distance=5):
    """Compute a user edit; callers commit through BuildingService and its adapter."""
    from building_creator.core.semantic.spatial import semantic_snap
    document = blueprint.to_dict()
    if component_id not in document['components']:
        raise ValueError('Select a managed component of this building')
    component = document['components'][component_id]
    if component['state']['generation'] == 'DETACHED':
        raise ValueError('Detached content is no longer editable by generators')
    if component['state']['lock'] == 'LOCKED' or component['state']['override'] == 'LOCKED_OVERRIDE':
        raise ValueError('Unlock the selected component before editing')
    stage = component.get('extensions', {}).get('org.buildingcreator.authoring', {}).get('stage')
    if any(node['stage_type'] == stage and node['state'] == 'LOCKED' for node in document['stage_graph']['nodes'].values()):
        raise ValueError('Unlock the selected component stage before editing')
    if action == 'SNAP':
        candidates = [value for key, value in document['components'].items()
                      if key != component_id and value['state']['generation'] != 'DETACHED']
        accepted_roles = set(roles) or {anchor['role'] for value in candidates for anchor in value['anchors']}
        target = semantic_snap(component['transform']['position'], candidates, accepted_roles, max_distance)
        if target is None:
            raise ValueError('No matching semantic anchor within snap distance')
        if component['transform']['space'] not in ('BUILDING', 'WORLD'):
            raise ValueError('Snap requires resolved building/world coordinates')
        def update(value):
            item = value['components'][component_id]
            item['transform']['position'] = list(target[3])
            item['state']['override'] = 'OVERRIDDEN'
            authoring = item.setdefault('extensions', {}).setdefault('org.buildingcreator.authoring', {})
            authoring['snap_target'] = {'component_id': target[1], 'anchor_id': target[2]}
            # Existing facade hosts remain authoritative; move the opening cutout with its object.
            if item['component_type'] == 'OPENING' and item.get('host_id'):
                from mathutils import Matrix, Vector, Quaternion
                host = value['components'][item['host_id']]
                transform = host['transform']
                matrix = Matrix.LocRotScale(Vector(transform['position']), Quaternion(transform['rotation_quaternion']), Vector(transform['scale']))
                local = matrix.inverted() @ Vector(target[3])
                if abs(local.y) > .25:
                    raise ValueError('Opening snap target must remain on its host facade')
                width, height = item['parameters']['width_m'], item['parameters']['height_m']
                item['parameters']['facade_rect'] = [local.x-width/2, local.z-height/2, local.x+width/2, local.z+height/2]
        return blueprint.edited(update)
    if action == 'SEED_LOCK':
        def update(value):
            authoring = value['components'][component_id].setdefault('extensions', {}).setdefault('org.buildingcreator.authoring', {})
            authoring['seed_locked'] = not authoring.get('seed_locked', False)
        return blueprint.edited(update)
    raise ValueError('Unknown component edit')


def manual_component_edit(blueprint,component_id,values):
    if not isinstance(values,dict) or not values or set(values)-{'semantic','parameters'}:
        raise ValueError('Component edits accept semantic and parameters only')
    document=blueprint.to_dict()
    component=document['components'].get(component_id)
    if component is None:
        raise ValueError('Select a managed component')
    state=component['state']
    if state['generation']=='DETACHED' or state['lock']=='LOCKED' or state['override']=='LOCKED_OVERRIDE':
        raise ValueError('Unlock the attached component before manual editing')
    stage=component.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')
    if any(node['stage_type']==stage and node['state']=='LOCKED' for node in document['stage_graph']['nodes'].values()):
        raise ValueError('Unlock the component stage before manual editing')
    if 'org.buildingcreator.override' in component.get('extensions',{}):
        raise ValueError('Restore generated geometry before editing its procedural parameters')
    if 'parameters' in values and not isinstance(values['parameters'],dict):
        raise ValueError('Component parameters must be an object')
    def update(value):
        item=value['components'][component_id]
        if 'semantic' in values:
            item['semantic']=values['semantic']
        if 'parameters' in values:
            item['parameters']=json.loads(canonical_json(values['parameters']))
        if item['component_type']=='OPENING' and item['parameters'].get('facade_rect'):
            p=item['parameters']; rect=p['facade_rect']; cx=(rect[0]+rect[2])/2; cz=(rect[1]+rect[3])/2
            p['facade_rect']=[cx-p['width_m']/2,cz-p['height_m']/2,cx+p['width_m']/2,cz+p['height_m']/2]
        item['state']['override']='OVERRIDDEN'
    return blueprint.edited(update)


def submit_edit(original,candidate):
    """The existing modal generator owns cancel, linked plots and native Undo."""
    result=bpy.ops.building_creator.generate(new_building=False,target_building=original.building_id,
        expected_hash=original.hash,edit_payload=candidate.dumps())
    return {'FINISHED'} if result=={'RUNNING_MODAL'} else result


class BC_OT_action(bpy.types.Operator):
    bl_idname='building_creator.action'
    bl_label='Building Creator'
    bl_options={'REGISTER','UNDO'}
    action: StringProperty()
    target_stage: StringProperty()
    target_property: StringProperty()

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():
            self.report({'WARNING'},'Wait for the active job or cancel it / 진행 중인 작업을 완료하거나 취소하세요')
            return {'CANCELLED'}
        if self.action in ('PREVIEW','SANDBOX'):
            result=bpy.ops.building_creator.generate(preview_mode='PLAN' if self.action=='PREVIEW' else 'SANDBOX')
            # The child owns its modal handler. Keeping this dispatch-only
            # operator RUNNING_MODAL leaks its Blender operator allocation.
            return {'FINISHED'} if result=={'RUNNING_MODAL'} else result
        bid=selected_id(context); work_scene=authoring_scene(context,bid)
        settings=work_scene.bc_settings; diag=runtime.diagnostics()
        try:
            with runtime.MutationGuard():
                if self.action=='RETURN_SOURCE':
                    context.window.scene=work_scene
                    return {'FINISHED'}
                if self.action=='RESET_PROPERTY':
                    from building_creator.blender.property_groups.settings import reset_setting
                    value=reset_setting(settings,self.target_property)
                    settings.last_message='Reset / 초기화: '+self.target_property+' = '+str(value)
                    return {'FINISHED'}
                if self.action=='CREATE':
                    blueprint=create_blueprint(settings.profile,seed=settings.seed)
                    blueprint,plan,receipt=runtime.service(work_scene).generate(blueprint)
                    synchronize(settings,blueprint)
                elif self.action=='CAPTURE':
                    diag.capture(diag.operation(bid or None),{'binding':{'count':len(context.scene.objects)}})
                elif self.action=='REPORT':
                    context.window_manager.clipboard=diag.copy_report()
                elif self.action=='LOGS':
                    sink=diag.sink
                    if sink is None:
                        raise ValueError('Diagnostic storage is unavailable')
                    bpy.ops.wm.path_open(filepath=str(sink.root))
                elif self.action=='OPEN_BOOKMARK':
                    from building_creator.profiles.authoring import STAGES
                    if self.target_stage not in STAGES:
                        raise ValueError('Unknown bookmarked stage')
                    settings.stage=self.target_stage
                elif self.action=='LOAD_PACK':
                    from building_creator.sdk import runtime_packs,load_data_pack
                    pack=load_data_pack(bpy.path.abspath(settings.pack_directory))
                    runtime_packs.register(pack)
                    settings.pack_id=pack.manifest['id']
                    profiles=pack.documents.get('profiles',[])
                    settings.pack_profile_id=profiles[0]['profile_id'] if profiles else ''
                    settings.last_message='Data pack loaded / 데이터 팩 로드됨: '+settings.pack_id
                elif self.action=='UNLOAD_PACK':
                    from building_creator.sdk import runtime_packs
                    runtime_packs.unregister(settings.pack_id)
                    settings.last_message='Data pack unloaded; existing geometry retained / 팩 해제, 기존 형상 유지'
                    settings.pack_id=''
                else:
                    if not bid:
                        raise ValueError(tr('none',settings.language))
                    blueprint=load_blueprint(bid); previous=load_plan(bid)
                    if blueprint is None or previous is None:
                        raise ValueError('Authoritative Blueprint or saved plan is missing')
                    if self.action not in ('HEALTH','BOOKMARK'):
                        from building_creator.blender.design_edit_scope import require
                        require(context,bid)
                    svc=runtime.service(work_scene)
                    if self.action=='REGENERATE':
                        return submit_edit(blueprint,blueprint.edited(lambda d:d['parameters'].update(parameter_values(settings,d['parameters']))))
                    elif self.action=='APPLY_PROFILE':
                        from building_creator.application.services.extensions import profile_documents
                        candidates=[p for p in profile_documents() if p['profile_id']==settings.pack_profile_id]
                        if len(candidates)!=1:
                            raise ValueError('Choose an available unambiguous profile ID')
                        profile=candidates[0]
                        def apply_profile(document):
                            refs=document['profile_stack']
                            refs[:]=[r for r in refs if r['profile_id']!=profile['profile_id']]
                            refs.append({'profile_id':profile['profile_id'],'version':profile['version'],
                                         'enabled':True,'priority':profile.get('priority',100)})
                            # Explicit user application chooses this layer's values over current controls.
                            document['parameters'].update(profile.get('parameters',{}))
                        return submit_edit(blueprint,blueprint.edited(apply_profile))
                    elif self.action=='HEALTH':
                        issues=svc.health(blueprint,previous)
                        settings.last_message=f'{len(issues)} issue(s)'
                    elif self.action=='RESTORE_MISSING':
                        svc.restore_missing(blueprint,previous)
                        settings.last_message='Missing components restored / 누락된 구성 요소 복원됨'
                    elif self.action=='LOCK':
                        def toggle(d):
                            stage=next(s for s in d['stage_graph']['nodes'].values() if s['stage_type']==settings.stage)
                            stage['state']='CONFIGURED' if stage['state']=='LOCKED' else 'LOCKED'
                        return submit_edit(blueprint,blueprint.edited(toggle))
                    elif self.action=='BOOKMARK':
                        values=json.loads(settings.bookmarks)
                        if settings.stage in values:
                            values.remove(settings.stage)
                        else:
                            values.append(settings.stage)
                        settings.bookmarks=canonical_json(values)
                    elif self.action=='COMPONENT_LOCK':
                        from building_creator.application.commands.editing import set_component_lock
                        obj=selected_component_object(context,bid,work_scene)
                        if obj is None or obj.get('bc_building_id')!=bid:
                            raise ValueError('Select a managed component')
                        cid=obj.get('bc_component_id');component=blueprint.component(cid)
                        if component is None:raise ValueError('Selected component has no authoritative identity')
                        candidate=set_component_lock(blueprint,cid,component['state']['lock']!='LOCKED')
                        return submit_edit(blueprint,candidate)
                    elif self.action in ('SNAP','SEED_LOCK'):
                        obj=selected_component_object(context,bid,work_scene)
                        if obj is None or obj.get('bc_building_id')!=bid:
                            raise ValueError('Select a managed component')
                        candidate=component_edit(blueprint,obj.get('bc_component_id'),self.action,
                            roles=[role.strip() for role in settings.snap_roles.split(',') if role.strip()],
                            max_distance=settings.snap_distance)
                        return submit_edit(blueprint,candidate)
                    elif self.action=='ASSIGN_ASSET':
                        from building_creator.blender.adapters.assets import registry
                        obj=settings.asset_target or selected_component_object(context,bid,work_scene)
                        if obj is None or obj.get('bc_building_id')!=bid or obj.type!='MESH':
                            raise ValueError('Select a managed mesh component for asset assignment')
                        cid=obj['bc_component_id']; component=blueprint.to_dict()['components'][cid]
                        stage=component.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')
                        if component['state']['generation']=='DETACHED' or component['state']['lock']=='LOCKED' or component['state']['override']!='NONE' or any(
                                node['stage_type']==stage and node['state']=='LOCKED' for node in blueprint.to_dict()['stage_graph']['nodes'].values()):
                            raise ValueError('Asset assignment requires an attached, unlocked component without a committed override')
                        if settings.asset_choice=='NONE' or '@' not in settings.asset_choice:
                            raise ValueError('Choose a registered asset and version')
                        aid,version=settings.asset_choice.split('@',1)
                        asset=registry().get(aid,version).to_dict()
                        binding={'asset_id':aid,'asset_version':version,'content_hash':asset['content_hash'],'binding_mode':'EXACT'}
                        from building_creator.application.commands import village_assets
                        if village_assets.KEY in blueprint.to_dict().get('extensions',{}):
                            geometry=asset.get('extensions',{}).get('org.buildingcreator.geometry') or svc.asset_realizations.get((aid,version))
                            if geometry is None or 'error' in geometry:raise ValueError('새 에셋의 독립 원본을 읽을 수 없습니다. 기존 복사본을 유지합니다.')
                            candidate=village_assets.assignment(blueprint,cid,asset,geometry)
                        else:candidate=blueprint.edited(lambda value:value['asset_bindings'].update({cid:binding}))
                        return submit_edit(blueprint,candidate)
                    elif self.action=='CAPTURE_SITE':
                        from building_creator.blender.adapters.site import capture_site_boundary
                        if blueprint.to_dict()['parameters'].get('authoring.mode') in ('MANUAL','EXACT'):
                            raise ValueError('Site capture requires AUTO authoring so the boundary can regenerate')
                        if any(node['stage_type']=='SITE' and node['state']=='LOCKED' for node in blueprint.to_dict()['stage_graph']['nodes'].values()):
                            raise ValueError('Unlock the Site stage before importing its boundary')
                        source=settings.site_source or context.active_object
                        if source and source.get('bc_building_id'):
                            raise ValueError('Choose an independent mesh or curve as the site source')
                        captured=capture_site_boundary(source)
                        def update_site(value):
                            value['parameters'].update({'site.polygon':captured['polygon'],'site.width':captured['width'],
                                                        'site.depth':captured['depth'],'site.orientation':0})
                            value['extensions']['org.buildingcreator.site_source']=captured['source']
                        return submit_edit(blueprint,blueprint.edited(update_site))
                    elif self.action=='SNAPSHOT':
                        from building_creator.application.commands.editing import snapshot
                        return submit_edit(blueprint,snapshot(blueprint))
                    elif self.action=='FINALIZE':
                        from building_creator.application.commands.editing import snapshot
                        from building_creator.validation.plans import validate_plan
                        from datetime import datetime,timezone
                        metrics=validate_plan(blueprint,previous)
                        reviewed=blueprint
                        finished=snapshot(blueprint,reason='FINISH')
                        manifest={'version':1,'created_at':datetime.now(timezone.utc).isoformat(),
                                  'reviewed_blueprint_hash':reviewed.hash,'reviewed_revision':reviewed.revision,
                                  'plan_hash':previous.hash,'component_count':metrics['components'],
                                  'vertices':metrics['vertices'],'snapshot_id':finished.to_dict()['snapshots'][-1]['snapshot_id'],
                                  'editable':True}
                        finished=finished.edited(lambda d:d['extensions'].update({'org.buildingcreator.finalization':manifest}))
                        return submit_edit(blueprint,finished)
                    elif self.action=='SIMULATION':
                        from building_creator.application.commands.destruction import build_simulation
                        obj=selected_component_object(context,bid,work_scene)
                        if not obj or obj.get('bc_building_id')!=bid:
                            raise ValueError('Select a managed mesh component')
                        edited=build_simulation(blueprint,previous,obj['bc_component_id'])
                        return submit_edit(blueprint,edited)
                    elif self.action in ('DETACH','ACCEPT','RESTORE'):
                        from building_creator.blender.adapters.editing import resolve_edit
                        blueprint,plan=resolve_edit(work_scene,selected_component_object(context,bid,work_scene),blueprint,previous,self.action,diag)
                    else:
                        raise ValueError('Unknown command: '+self.action)
        except Exception as exc:
            failure_context=getattr(exc,'diagnostic_context',None) or diag.operation(bid or None)
            diag.report('BC.OPERATOR.ACTION_FAILED',failure_context,actual=type(exc).__name__,cause=getattr(exc,'diagnostic_id',None),details={'message':str(exc)})
            self.report({'ERROR'},str(exc)); settings.last_message=str(exc)
            return {'CANCELLED'}
        return {'FINISHED'}


class BC_OT_json(bpy.types.Operator):
    bl_idname='building_creator.edit_json'
    bl_label='Expert JSON / 전문가 JSON'
    bl_options={'REGISTER','UNDO'}
    payload: StringProperty()
    component_id: StringProperty()
    building_id: StringProperty()
    target: EnumProperty(items=[('PARAMETERS','Parameters / 매개변수',''),('RULES','Rules / 규칙',''),
                               ('DISTRIBUTIONS','Distributions / 분포',''),('COMPONENT','Selected component / 선택 구성 요소','')],default='PARAMETERS')

    def invoke(self,context,event):
        blueprint=load_blueprint(selected_id(context))
        if not blueprint or blueprint.read_only:
            self.report({'ERROR'},'No editable Blueprint'); return {'CANCELLED'}
        self.building_id=blueprint.building_id
        if self.target=='COMPONENT':
            obj=context.active_object
            self.component_id=obj.get('bc_component_id','') if obj and obj.get('bc_building_id')==blueprint.building_id else ''
            component=blueprint.to_dict()['components'].get(self.component_id)
            if component is None:
                self.report({'ERROR'},'Select a managed component'); return {'CANCELLED'}
            self.payload=canonical_json({'semantic':component['semantic'],'parameters':component['parameters']})
        else:
            self.payload=canonical_json(blueprint.to_dict()[self.target.lower()])
        return context.window_manager.invoke_props_dialog(self,width=700)

    def draw(self,context):
        self.layout.prop(self,'payload',text='JSON')

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():
            self.report({'WARNING'},'Wait for the active job or cancel it / 진행 중인 작업을 완료하거나 취소하세요')
            return {'CANCELLED'}
        bid=self.building_id or selected_id(context)
        try:
            values=json.loads(self.payload)
            if not isinstance(values,dict):
                raise ValueError('Edited JSON must be an object')
            def update(document):
                if self.target=='PARAMETERS':
                    document['parameters'].update(values)
                else:
                    document[self.target.lower()]=values
            original=load_blueprint(bid)
            if original is None:
                raise ValueError('Authoritative Blueprint is missing')
            from building_creator.blender.design_edit_scope import require
            require(context,bid)
            if self.target=='COMPONENT':
                obj=context.active_object
                cid=self.component_id or (obj.get('bc_component_id') if obj and obj.get('bc_building_id')==bid else None)
                blueprint=manual_component_edit(original,cid,values)
            else:
                blueprint=original.edited(update)
            return submit_edit(original,blueprint)
        except (ValueError,RuntimeError,TypeError,KeyError) as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}
        return {'FINISHED'}


class BC_OT_bundle(bpy.types.Operator):
    bl_idname='building_creator.export_bundle'
    bl_label='Diagnostic bundle / 진단 묶음'
    filepath: StringProperty(subtype='FILE_PATH',default='building-diagnostics.zip')

    def invoke(self,context,event):
        context.window_manager.fileselect_add(self); return {'RUNNING_MODAL'}

    def execute(self,context):
        try:
            bid=selected_id(context); plan=load_plan(bid) if bid else None
            runtime.diagnostics().export(self.filepath,manifests={'plan':plan.manifest() if plan else {}},
                                         environment={'blender_version':bpy.app.version_string},
                                         blender_version=bpy.app.version_string,addon_version='0.7.8')
            self.report({'INFO'},'Diagnostic ZIP exported; attach the ZIP directly / 진단 ZIP을 내보냈습니다. 메모장으로 열지 말고 ZIP 그대로 첨부하세요')
        except (OSError,ValueError) as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}
        return {'FINISHED'}


class BC_OT_inspect(bpy.types.Operator):
    bl_idname='building_creator.inspect'
    bl_label='Component inspector / 구성 요소 검사'
    kind: EnumProperty(items=[('COMPONENT','Component / 구성 요소',''),('PROVENANCE','Parameter sources / 매개변수 출처',''),
                             ('DEPENDENCIES','Dependencies / 의존성',''),('RULES','Rules / 규칙',''),
                             ('PERFORMANCE','Performance review / 성능 검토',''),('INCIDENT','Incident / 문제 원인','')],default='COMPONENT')
    incident_id: StringProperty()

    def execute(self,context):
        from building_creator.ui.inspectors.report import inspector_report,incident_report
        try:
            if self.kind=='INCIDENT':
                report=incident_report(runtime.diagnostics(),self.incident_id or None)
            else:
                bid=selected_id(context); blueprint=load_blueprint(bid)
                if blueprint is None:
                    raise ValueError('Select a building to inspect')
                obj=context.active_object
                cid=obj.get('bc_component_id') if obj and obj.get('bc_component_id') in blueprint.to_dict()['components'] else None
                report=inspector_report(blueprint,load_plan(bid),cid,self.kind)
            text=next((item for item in bpy.data.texts if item.get('bc_inspector_kind')==self.kind),None)
            if text is None:
                text=bpy.data.texts.new('Building Creator '+self.kind.title()+' Inspector')
                text['bc_inspector_kind']=self.kind
            text.clear(); text.write(json.dumps(report,ensure_ascii=False,indent=2))
            context.scene.bc_settings.last_message=text.name+' (Text Editor / 텍스트 편집기)'
            if context.area and context.area.type=='TEXT_EDITOR':
                context.space_data.text=text
            self.report({'INFO'},context.scene.bc_settings.last_message)
        except (ValueError,KeyError,TypeError) as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}
        return {'FINISHED'}


class BC_OT_export(bpy.types.Operator):
    bl_idname='building_creator.export'
    bl_label='Export building / 건물 내보내기'
    filepath: StringProperty(subtype='FILE_PATH')
    format: EnumProperty(items=[('GLB','GLB',''),('FBX','FBX',''),('BLEND','Blender','')])

    def invoke(self,context,event):
        context.window_manager.fileselect_add(self); return {'RUNNING_MODAL'}

    def execute(self,context):
        from building_creator.blender.adapters.export import export_building
        from building_creator.operators.jobs import generation_running
        if generation_running():
            self.report({'WARNING'},'Wait for the active job or cancel it / 진행 중인 작업을 완료하거나 취소하세요')
            return {'CANCELLED'}
        try:
            export_building(context.scene,selected_id(context),self.filepath,self.format,runtime.diagnostics())
        except Exception as exc:
            self.report({'ERROR'},str(exc)); return {'CANCELLED'}
        return {'FINISHED'}
