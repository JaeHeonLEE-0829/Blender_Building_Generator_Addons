"""Building-sized selection, reversible commands and lightweight continuous placement."""
import json
import math
import time
from copy import deepcopy
import bpy
from bpy.props import StringProperty,EnumProperty,FloatVectorProperty,FloatProperty
from mathutils import Vector
from building_creator.core.city import placement,corners,collisions,snap
from building_creator.blender.adapters.city import load_city,root_for,source_collection,source_scene,roots,frames
from building_creator.blender import runtime,city_catalog
from building_creator.operators.city_jobs import commit_city

_placing=set()
_changing=set()
_change_results={}
_keymaps=[]


def selected(context):
    obj=context.active_object
    return obj if obj and obj.get('bc_city_placement_id') and not obj.get('bc_city_preview') else None


def select_root(context,pid):
    obj=root_for(context.scene,pid)
    if obj:
        for other in context.selected_objects: other.select_set(False)
        obj.select_set(True); context.view_layer.objects.active=obj


def shapes(scene,city=None):
    # Geometry queries must not scan or validate the on-disk preset library.
    # This provider reads only the authoritative parameters of registered designs.
    return city_catalog.design_shapes(scene,city)


def bind_world_placement(scene,p,environment=None):
    from building_creator.blender.adapters.environment import load_environment
    from building_creator.core.frames import point,resolve,placement_in_local
    from building_creator.core.environment import contains
    env=environment if environment is not None else load_environment(scene)
    if env is None or env.data['version'] not in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0','1.8.0','1.9.0','1.10.0','1.11.0','1.12.0','1.13.0','1.14.0','1.15.0','1.16.0','1.17.0','1.18.0','1.19.0','1.20.0','1.21.0','1.22.0','1.23.0','1.24.0','1.25.0','1.26.0','1.27.0','1.28.0','1.29.0','1.30.0','1.31.0','1.32.0','1.33.0','1.34.0','1.35.0','1.36.0','1.37.0','1.38.0','1.40.0','1.41.0','1.42.0','1.43.0','1.44.0','1.45.0','1.46.0','1.47.0','1.48.0','1.49.0'):raise ValueError('마을 좌표계가 연결되지 않았습니다.')
    if p.get('frame_id'):
        frame=resolve(env.data['frames'],p['frame_id'])
    else:
        if scene.bc_environment.use_parcel:
            from building_creator.core.parcels import available
            parcel=available(env.data,scene.bc_environment.parcel_selection_id)
            p.update(frame_id=parcel['frame_id'],owner_id=parcel['owner_id'],environment_id=env.building_id)
            return placement_in_local(p,resolve(env.data['frames'],parcel['frame_id']))
        owner=getattr(scene.bc_environment,'village','')
        if owner=='SCENE':owner=''
        candidates=[]
        for ground in env.data['grounds'].values():
            if owner and ground['owner_id']!=owner:continue
            frame=resolve(env.data['frames'],ground['frame_id'])
            local=point(frame,p['position'],inverse=True)
            if contains(ground['bounds'],*local[:2]):candidates.append(ground)
        if len(candidates)!=1:raise ValueError('대상 마을과 지면을 선택하세요. 지면 범위 밖에는 자동 배치하지 않습니다.')
        ground=candidates[0];frame=resolve(env.data['frames'],ground['frame_id'])
        p.update(frame_id=ground['frame_id'],owner_id=ground['owner_id'],environment_id=env.building_id)
    return placement_in_local(p,frame)


def overlap_ids(scene):
    city=load_city(scene)
    if not city or city.read_only: return []
    info=shapes(scene); found=set()
    world=city.world_placements(frames(scene))
    for pid,p in world.items():
        if p['design_id'] in info:
            other={k:v for k,v in world.items() if v['design_id'] in info}
            if collisions(p,info[p['design_id']],other,info,exclude=pid): found.add(pid)
    return sorted(found)


class BC_OT_city_change(bpy.types.Operator):
    bl_idname='building_creator.city_change'
    bl_label='도시 배치 변경 / City placement change'
    bl_options={'REGISTER','UNDO'}
    action: EnumProperty(items=[(k,k,'') for k in ('PLACE','MOVE','DELETE','REPLACE','DUPLICATE','ACCEPT_TRANSFORM')])
    placement_id: StringProperty()
    design_id: StringProperty()
    position: FloatVectorProperty(size=3)
    yaw: FloatProperty()
    clearance: FloatProperty(default=.5,min=0)

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running(): return {'CANCELLED'}
        try:
            old=load_city(context.scene)
            if old is None: raise ValueError('Add a building to the catalog first')
            # Read/project once in this synchronous invocation, never across yields.
            from building_creator.blender.adapters.environment import load_environment
            environment=load_environment(context.scene)
            frame_data=environment.data.get('frames') if environment else None
            world=old.world_placements(frame_data)
            pid=self.placement_id or (selected(context).get('bc_city_placement_id') if selected(context) else '')
            p=None
            if self.action in ('MOVE','DELETE','REPLACE','DUPLICATE','ACCEPT_TRANSFORM'):
                if pid not in old.data['placements']: raise ValueError('Select one city building')
                p=deepcopy(world[pid])
            if self.action=='PLACE':
                p=placement(self.design_id,self.position,self.yaw,self.clearance); pid=p['placement_id']
            elif self.action=='MOVE':
                p.update(position=list(self.position),yaw=self.yaw)
                if not context.scene.bc_city.follow_terrain:
                    p['position'][2]=world[pid]['position'][2]
            elif self.action=='REPLACE':
                p['design_id']=self.design_id
            elif self.action=='DUPLICATE':
                copied=p
                p=placement(p['design_id'],self.position,p['yaw'],p['clearance']); pid=p['placement_id']
                p.update({k:copied[k] for k in ('frame_id','owner_id','environment_id') if k in copied})
            elif self.action=='ACCEPT_TRANSFORM':
                obj=root_for(context.scene,pid)
                position,rotation,scale=obj.matrix_world.decompose()
                angles=rotation.to_euler('XYZ')
                if max(abs(angles.x),abs(angles.y))>1e-5 or max(abs(v-1) for v in scale)>1e-5:
                    raise ValueError('도시 건물은 수평 회전과 이동만 지원합니다')
                p.update(position=list(position),yaw=angles.z)
            if p is not None and self.action!='DELETE':
                info=shapes(context.scene,old)
                if p['design_id'] not in info: raise ValueError('Design is not ready')
                overlap=collisions(p,info[p['design_id']],world,info,exclude=pid)
                if overlap and context.scene.bc_city.block_overlap:
                    raise ValueError('다른 건물과 겹칩니다 / Building footprint overlaps')
            if p is not None and self.action!='DELETE' and old.data['version']=='1.2.0':
                p=bind_world_placement(context.scene,p,environment)
            def change(d):
                if self.action=='DELETE': del d['placements'][pid]
                else: d['placements'][pid]=p
            desired=old.edited(change)
            movement=None
            if self.action=='MOVE' and environment and environment.data['sites'].get(p.get('site_id'),{}).get('parcel_id') and abs(self.yaw-world[pid]['yaw'])<1e-7 and any(abs(self.position[i]-world[pid]['position'][i])>1e-7 for i in (0,1)):
                from building_creator.blender.parcel_movement import proposal
                movement=proposal(context.scene,mode='HOUSE',placement_id=pid,delta=[self.position[i]-world[pid]['position'][i] for i in (0,1)],follow=context.scene.bc_city.follow_terrain)
                if movement['blocked']:raise ValueError(' / '.join(movement['report']['reasons']))
            if not bpy.app.background and context.scene.get('bc_environment_document') and self.action!='ACCEPT_TRANSFORM':
                from building_creator.blender.environment_runtime import commit_linked_steps
                self._scene=context.scene;self.placement_id=pid
                self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'건물·대지 이동',runtime.diagnostics())
                self._guard=runtime.MutationGuard();self._guard.__enter__()
                if movement:
                    from building_creator.blender.village_runtime import commit_steps
                    self._steps=commit_steps(self._scene,environment,movement['environment'],old,movement['city'],input_validator=movement['validate'],cancelled=self._task.cancelled.is_set,progress=self._task.report)
                else:
                    self._steps=commit_linked_steps(self._scene,old,desired,threaded=True,
                        cancelled=self._task.cancelled.is_set,progress=self._task.report)
                self._timer=context.window_manager.event_timer_add(.008,window=context.window)
                _change_results[self._scene.as_pointer()]=('RUNNING',pid)
                _changing.add(self);context.window_manager.modal_handler_add(self)
                return {'RUNNING_MODAL'}
            if movement:
                from building_creator.blender.village_runtime import commit_steps
                with runtime.MutationGuard():
                    for _ in commit_steps(context.scene,environment,movement['environment'],old,movement['city'],input_validator=movement['validate']):pass
            else:
                commit_city(context.scene,old,desired,
                            accepted_placements=(pid,) if self.action=='ACCEPT_TRANSFORM' else ())
            if self.action!='DELETE': select_root(context,pid)
            context.scene.bc_city.message='배치 완료' if self.action=='PLACE' else '변경 완료'
            self.placement_id=pid
            return {'FINISHED'}
        except Exception as exc:
            context.scene.bc_city.message=str(exc); self.report({'WARNING'},str(exc)); return {'CANCELLED'}

    def modal(self,context,event):
        if event.type=='ESC' and event.value=='PRESS':
            self._task.request_cancel();return {'RUNNING_MODAL'}
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:return {'PASS_THROUGH'}
        start=time.monotonic()
        previous_stage=self._task.snapshot()['stage']
        try:
            while True:
                status=next(self._steps)
                if status=='WAIT' or (isinstance(status,dict) and status.get('stage')=='JOURNAL'):break
                stage=self._task.snapshot()['stage']
                if stage!=previous_stage:break
                if time.monotonic()-start>=.035:break
        except StopIteration:
            self._finish_change(context,'SUCCESS');return {'FINISHED'}
        except Exception as exc:
            self._finish_change(context,'CANCELLED' if self._task.cancelled.is_set() else 'FAILED',str(exc))
            return {'CANCELLED'}
        finally:self._task.slow_call('CITY_CHANGE',time.monotonic()-start)
        return {'RUNNING_MODAL'}

    def _finish_change(self,context,outcome,error=''):
        _changing.discard(self)
        self._task.finish(outcome,error)
        self._scene.bc_city.message=error or ('변경 완료' if outcome=='SUCCESS' else '변경 취소 · 이전 상태 유지')
        _change_results[self._scene.as_pointer()]=(outcome,self.placement_id)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        self._steps=None
        if outcome=='SUCCESS' and self.action!='DELETE' and context.scene==self._scene:select_root(context,self.placement_id)

    def cancel(self,context):
        self._task.request_cancel()
        try:
            for _ in self._steps:pass
        except Exception:pass
        self._finish_change(context,'CANCELLED')


class BC_OT_city_action(bpy.types.Operator):
    bl_idname='building_creator.city_action'
    bl_label='도시 작업 / City action'
    bl_options={'REGISTER','UNDO'}
    action: EnumProperty(items=[(k,k,'') for k in ('ADD','REFRESH','PREPARE','REPLACE','SAVE','SELECT','THUMBNAIL')])

    def execute(self,context):
        from building_creator.operators.building import selected_id
        from building_creator.blender.adapters.execution import load_blueprint
        try:
            if self.action=='REFRESH':
                city_catalog.invalidate(); city_catalog.entries(context.scene,True); return {'FINISHED'}
            if self.action=='ADD':
                return bpy.ops.building_creator.city_prepare(mode='REGISTER',design_id=selected_id(context) or '')
            key=context.scene.bc_city.catalog
            item=city_catalog.entries(context.scene).get(key)
            if not item: raise ValueError('건물 목록에서 설계를 선택하세요')
            if item['missing']: raise ValueError('누락된 참조: '+'; '.join(item['missing']))
            if self.action=='SELECT':
                city=load_city(context.scene)
                pid=next((pid for pid,p in city.data['placements'].items() if p['design_id']==item.get('design_id')),None)
                if pid: select_root(context,pid)
            elif self.action=='THUMBNAIL':
                from building_creator.blender import thumbnail_jobs
                thumbnail_jobs.design(item['design_id'],force=True)
                context.scene.bc_city.message='미리보기 갱신 중 · 건물은 그대로 유지됩니다'
            elif self.action=='SAVE':
                from building_creator.blender.persistence import presets
                from building_creator.application.commands.designs import capture_preset
                import shutil
                bp=load_blueprint(item.get('design_id',''))
                if not bp: raise ValueError('Prepare this design in the project first')
                path=presets.save(capture_preset(bp,item['name']))
                thumb=city_catalog.thumbnail_path(bp)
                if thumb.is_file(): shutil.copy2(thumb,path.with_suffix('.png'))
                else:
                    from building_creator.blender import thumbnail_jobs
                    thumbnail_jobs.preset(path)
                city_catalog.invalidate(); context.scene.bc_city.message='사용자 프리셋 저장: '+path.name
            elif self.action in ('PREPARE','REPLACE'):
                obj=selected(context)
                pid=obj['bc_city_placement_id'] if self.action=='REPLACE' and obj else ''
                if self.action=='REPLACE' and not pid: raise ValueError('교체할 건물을 선택하세요')
                if not item['ready']:
                    return bpy.ops.building_creator.city_prepare(mode='PRESET',catalog_key=key,placement_id=pid)
                if self.action=='REPLACE':
                    return bpy.ops.building_creator.city_change(action='REPLACE',placement_id=pid,design_id=item['design_id'])
            return {'FINISHED'}
        except Exception as exc:
            self.report({'WARNING'},str(exc)); return {'CANCELLED'}


class BC_OT_city_edit(bpy.types.Operator):
    bl_idname='building_creator.city_edit'
    bl_label='건물 설정 편집 / Edit building design'
    scope: EnumProperty(items=[('ONE','이 건물만 변경',''),('ALL','같은 설계 전체 변경','')])
    save_before: EnumProperty(name='현재 편집 중인 변경',items=[
        ('SAVE','전체 프리셋으로 저장 후 전환',''),('DISCARD','저장하지 않고 전환','')],default='SAVE')
    preset_name: StringProperty(name='프리셋 이름',default='City design')

    def invoke(self,context,event):
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.blender.property_groups.settings import parameter_values
        obj=selected(context)
        if not obj: return {'CANCELLED'}
        self._pid=obj['bc_city_placement_id']; self._did=obj['bc_city_design_id']
        from building_creator.blender.design_edit_scope import preview_scope
        try:self._impact=preview_scope(context.scene,load_city(context.scene),self._pid,self._did,self.scope)
        except ValueError as exc:self.report({'WARNING'},str(exc));return {'CANCELLED'}
        settings=context.scene.bc_settings; old=load_blueprint(settings.building_id)
        self._pending=None
        if old:
            p=old.to_dict()['parameters']
            values=parameter_values(settings,p)
            if any(v!=p.get(k) for k,v in values.items()):
                self._editing=(settings.building_id,old.hash,values)
                self._pending=old.edited(lambda d:d['parameters'].update(values))
                self.preset_name=old.to_dict()['metadata']['display_name']
                return context.window_manager.invoke_props_dialog(self,width=440)
        if self.scope=='ALL' and len(self._impact['placements'])>1:return context.window_manager.invoke_props_dialog(self,width=440)
        return self.execute(context)

    def draw(self,context):
        from building_creator.blender.design_edit_scope import impact_label
        self.layout.label(text=impact_label(self._impact),icon='LINKED')
        if self._pending is None:return
        self.layout.label(text='설계를 전환하기 전에 적용 전 변경을 보관할 수 있습니다.')
        self.layout.prop(self,'save_before',expand=True)
        if self.save_before=='SAVE': self.layout.prop(self,'preset_name')
        self.layout.label(text='취소하면 현재 편집 상태를 유지합니다.')

    def execute(self,context):
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.blender.property_groups.settings import synchronize
        from building_creator.operators.jobs import generation_running
        if generation_running(): return {'CANCELLED'}
        obj=selected(context)
        if not obj: return {'CANCELLED'}
        if hasattr(self,'_pid') and (obj['bc_city_placement_id']!=self._pid or obj['bc_city_design_id']!=self._did):
            self.report({'WARNING'},'선택이 변경되었습니다'); return {'CANCELLED'}
        from building_creator.blender.design_edit_scope import preview_scope,_references
        city=load_city(context.scene)
        pid=obj['bc_city_placement_id']; did=obj['bc_city_design_id']
        try:
            impact=preview_scope(context.scene,city,pid,did,self.scope)
            all_refs=_references(context.scene,city,did) if self.scope=='ONE' else None
        except ValueError as exc:self.report({'WARNING'},str(exc));return {'CANCELLED'}
        if hasattr(self,'_impact') and impact!=self._impact:
            self.report({'WARNING'},'영향받는 마을 또는 배치가 변경됐습니다. 수정 범위를 다시 확인하세요.');return {'CANCELLED'}
        if getattr(self,'_pending',None) is not None:
            from building_creator.blender.property_groups.settings import parameter_values
            bid,expected,values=self._editing
            current=load_blueprint(bid); settings=context.scene.bc_settings
            if (settings.building_id!=bid or current is None or current.hash!=expected or
                    parameter_values(settings,current.to_dict()['parameters'])!=values):
                self.report({'WARNING'},'편집 상태가 변경되었습니다. 수정 범위를 다시 선택하세요.')
                return {'CANCELLED'}
        if getattr(self,'_pending',None) is not None and self.save_before=='SAVE':
            from building_creator.operators.presets import save_design
            save_design(self._pending,self.preset_name)
        if self.scope=='ONE':
            bp=load_blueprint(did)
            design=city.data['designs'].get(did,{})
            placed=city.data['placements'].get(pid,{})
            other_scene=any(
                target!=context.scene and (
                    ((other:=load_city(target)) is not None and did in other.data.get('designs',{})) or
                    (target.get('bc_city_design_id')!=did and any(o.get('bc_building_id')==did for o in target.objects))
                )
                for target in bpy.data.scenes
            )
            if (bp is not None and source_scene(did) is not None and len(all_refs)==1 and
                    all_refs[0]['placement_id']==pid and all_refs[0]['scene_uid']==context.scene.session_uid and
                    not other_scene and design.get('owner_id')==placed.get('owner_id')):
                synchronize(context.scene.bc_settings,bp)
                context.scene.bc_city.editing_placement=pid; context.scene.bc_city.edit_scope='ONE'
                return {'FINISHED'}
            return bpy.ops.building_creator.city_prepare(mode='FORK',design_id=did,placement_id=pid)
        synchronize(context.scene.bc_settings,load_blueprint(did))
        context.scene.bc_city.editing_placement=pid; context.scene.bc_city.edit_scope='ALL'
        return {'FINISHED'}


class BC_OT_city_place(bpy.types.Operator):
    bl_idname='building_creator.city_place'
    bl_label='도시 배치 / Place buildings'
    mode: EnumProperty(items=[(k,k,'') for k in ('PLACE','MOVE','ROTATE','DUPLICATE')],default='PLACE')

    @classmethod
    def poll(cls,context):
        return context.area and context.area.type=='VIEW_3D' and not context.scene.get('bc_city_design_id')

    def invoke(self,context,event):
        if _placing: return {'CANCELLED'}
        self._scene=context.scene; self._area=context.area
        self._region=next(r for r in context.area.regions if r.type=='WINDOW')
        self._rv3d=context.area.spaces.active.region_3d
        self._ghost=None; self._alive=True; self._valid=False; self._candidate=None
        self._overlap=[]; self._key=''; self._yaw=0.; self._pid=None; self._item=None
        self._others={}; self._shapes={}; self._failed_keys=set()
        self._environment=None;self._environment_raw=None;self._env_index=None;self._environment_issue='';self._plot_preview=[]
        self._pending_commit=False
        if self.mode!='PLACE':
            obj=selected(context)
            if not obj:
                self.report({'WARNING'},'건물 한 채를 선택하세요'); return {'CANCELLED'}
            self._pid=obj['bc_city_placement_id']
            self._original=deepcopy(load_city(context.scene).world_placements(frames(context.scene))[self._pid])
            self._yaw=self._original['yaw']; self._key=self._original['design_id']
            self._item=city_catalog.entries(context.scene)[self._key]
        self._timer=context.window_manager.event_timer_add(.1,window=context.window)
        self._handler=bpy.types.SpaceView3D.draw_handler_add(self._draw,(),'WINDOW','POST_VIEW')
        _placing.add(self); context.scene.bc_city.active=True
        context.window_manager.modal_handler_add(self)
        self._refresh(context); self._motion(context,event)
        return {'RUNNING_MODAL'}

    def _remove_ghost(self):
        if self._ghost is not None:
            try: bpy.data.objects.remove(self._ghost,do_unlink=True)
            except ReferenceError: pass
            self._ghost=None

    def _refresh(self,context):
        self._scene.bc_city.active=True
        if self.mode=='PLACE':
            key=self._scene.bc_city.catalog
            if key!=self._key:
                self._remove_ghost(); self._key=key
                # Suggest only the initial pose of a newly selected design.
                if self._scene.bc_environment.use_parcel:
                    from building_creator.blender.adapters.environment import load_environment
                    from building_creator.core.road_frontage import KEY,SUPPORTED
                    env=load_environment(self._scene);parcel=env.data.get('parcels',{}).get(self._scene.bc_environment.parcel_selection_id,{}) if env else {}
                    entry=parcel.get('extensions',{}).get(KEY,{})
                    item=city_catalog.entries(self._scene).get(key)
                    if entry.get('version') in SUPPORTED and item:
                        v=entry['entry']['direction'];shape=item['shape']
                        self._yaw=math.atan2(v[1],v[0])+env.data['frames'][parcel['frame_id']]['yaw']-shape.get('angle',0)-shape.get('front',-math.pi/2)
                    elif item:
                        from building_creator.core.water_frontage import KEY as WATER,VERSION as WATER_VERSION,initial_yaw
                        water=parcel.get('extensions',{}).get(WATER,{})
                        if water.get('version')==WATER_VERSION:self._yaw=initial_yaw(env.data,parcel,item['shape'])
            self._item=city_catalog.entries(self._scene).get(key)
        city=load_city(self._scene)
        self._others=city.world_placements(frames(self._scene)) if city and not city.read_only else {}
        self._shapes=shapes(self._scene)
        raw=self._scene.get('bc_environment_document')
        if raw!=self._environment_raw:
            from building_creator.blender.adapters.environment import load_environment
            from building_creator.core.environment import SpatialIndex,bounds_of
            self._environment_raw=raw;self._environment=load_environment(self._scene);self._env_index=SpatialIndex()
            if self._environment:
                from building_creator.core.environment import world_geometry
                self._world_environment=world_geometry(self._environment)
                for sid,site in self._world_environment['sites'].items():self._env_index.insert(('site',sid),bounds_of(site['polygon']))
                for rid,road in self._world_environment['roads'].items():self._env_index.insert(('road',rid),bounds_of(road['points'],road['width']/2+road.get('sidewalk',0)))
        if self._item and not self._item['ready'] and not self._item['missing']:
            from building_creator.operators.jobs import generation_running
            if not generation_running() and self._key not in self._failed_keys:
                self._failed_keys.add(self._key)
                bpy.ops.building_creator.city_prepare(mode='PRESET',catalog_key=self._key)
        from building_creator.operators.city_jobs import running as preparing
        if self._item and self._item['ready'] and self._ghost is None and not preparing():
            self._ghost=bpy.data.objects.new('BC Placement preview',None)
            self._ghost['bc_city_preview']=True
            self._ghost.instance_type='COLLECTION'; self._ghost.instance_collection=source_collection(self._item['design_id'])
            self._ghost.hide_select=True; self._ghost.hide_render=True
            self._scene.collection.objects.link(self._ghost)
        self._area.header_text_set('도시 배치 · 클릭 확정 · R/Q/E 회전 · Esc 종료 · 중간버튼/휠 탐색')

    def _point(self,context,event):
        from bpy_extras import view3d_utils
        coord=(event.mouse_x-self._region.x,event.mouse_y-self._region.y)
        origin=view3d_utils.region_2d_to_origin_3d(self._region,self._rv3d,coord)
        direction=view3d_utils.region_2d_to_vector_3d(self._region,self._rv3d,coord)
        if not self._rv3d.is_perspective and self._rv3d.view_perspective=='CAMERA':
            # Orthographic camera helpers can choose the ray origin behind
            # visible ground. Rebase the same line onto the camera-eye plane;
            # keep the forward-ray check and all ground/parcel validation.
            eye=self._rv3d.view_matrix.inverted().translation
            origin+=direction*(eye-origin).dot(direction)
        ground=self._scene.bc_city.ground
        if ground:
            evaluated=ground.evaluated_get(context.evaluated_depsgraph_get())
            inv=evaluated.matrix_world.inverted()
            hit,point,normal,index=evaluated.ray_cast(inv@origin,(inv.to_3x3()@direction).normalized())
            return evaluated.matrix_world@point if hit else None
        if abs(direction.z)<1e-8: return None
        t=(self._scene.bc_city.plane_z-origin.z)/direction.z
        return origin+direction*t if t>=0 else None

    def _motion(self,context,event):
        if self._item is None:
            self._valid=False; return
        point=self._point(context,event)
        if point is None: self._valid=False; return
        settings=self._scene.bc_city
        p=placement(self._item.get('design_id',self._key),point,self._yaw,settings.clearance)
        if self.mode!='PLACE':
            p['clearance']=self._original['clearance']
        if self.mode=='ROTATE':
            p['position']=self._original['position']
            delta=point-Vector(p['position'])
            step=math.radians(settings.rotation_step)
            p['yaw']=round(math.atan2(delta.y,delta.x)/step)*step
        else:
            p=snap(p,self._item['shape'],self._others,self._shapes,settings.grid,
                   settings.align_distance if settings.align else 0,
                   exclude=self._pid if self.mode in ('MOVE','ROTATE') else None)
            if self.mode=='MOVE' and not settings.follow_terrain:
                p['position'][2]=self._original['position'][2]
            elif settings.ground:
                # Snapping changes X/Y. Project that final point onto the ground
                # again while preserving an upright building and yaw-only pose.
                ground=settings.ground.evaluated_get(context.evaluated_depsgraph_get())
                top=max((ground.matrix_world@Vector(v)).z for v in ground.bound_box)+1
                origin=Vector((p['position'][0],p['position'][1],top))
                inv=ground.matrix_world.inverted()
                hit,point,_,_=ground.ray_cast(inv@origin,(inv.to_3x3()@Vector((0,0,-1))).normalized())
                if not hit:
                    self._valid=False; return
                p['position'][2]=(ground.matrix_world@point).z
        self._environment_issue='';self._plot_preview=[]
        if self._environment:
            from building_creator.core.environment import contains,bounds_of,road_strips
            from building_creator.core.city import overlaps
            from building_creator.generators.environment import raw_height
            env=self._world_environment;plot=corners({**p,'clearance':0},self._item['shape'],extra=3.)
            from building_creator.core.environment import polygon_distance
            grounds=[(gid,g) for gid,g in env['grounds'].items() if all(
                polygon_distance(*v[:2],g['world_polygon'])<=1e-6 if 'world_polygon' in g else contains(g['bounds'],*v[:2]) for v in plot)]
            # A duplicate is a new placement. Only moves/rotations retain the
            # original site's parcel; a duplicate uses the explicitly selected
            # target parcel and never inherits its source occupancy.
            old_site=env['sites'].get(getattr(self,'_original',{}).get('site_id'),{}) if self.mode in ('MOVE','ROTATE') else {}
            if old_site:grounds=[item for item in grounds if item[0]==old_site['ground_id']]
            parcel_id=old_site.get('parcel_id') or (self._scene.bc_environment.parcel_selection_id if self._scene.bc_environment.use_parcel and not old_site else None)
            if parcel_id:
                try:
                    from building_creator.core.parcels import available,contains_polygon,world_polygon
                    parcel=available(self._environment.data,parcel_id,getattr(self,'_original',{}).get('site_id'))
                    grounds=[item for item in grounds if item[0]==parcel['ground_id']]
                    if not contains_polygon(world_polygon(self._environment.data,parcel),[list(v[:2]) for v in plot]):self._environment_issue='보호 대지가 필지 범위 밖 · 건물을 축소하지 않습니다.'
                except ValueError as exc:self._environment_issue=str(exc)
            if len(grounds)!=1:self._environment_issue='대지 범위 밖 · 환경 확장 또는 지면 재연결 필요'
            else:
                gid,ground=grounds[0]
                if ground['kind']=='EXTERNAL':self._environment_issue='외부 지면 자동 평탄화 미지원 · 연결 도구 필요'
                elif settings.follow_terrain:
                    local=self._environment.data['grounds'][gid]
                    if local.get('frame_id'):
                        from building_creator.core.frames import point as frame_point,resolve
                        frame=resolve(env['frames'],local['frame_id']);xy=frame_point(frame,p['position'],inverse=True)
                        p['position'][2]=raw_height(local,*xy[:2],[s for s in env['strokes'] if s['ground_id']==gid])+frame['origin'][2]
                    else:p['position'][2]=raw_height(ground,*p['position'][:2],[s for s in env['strokes'] if s['ground_id']==gid])
                for kind,identifier in self._env_index.query(bounds_of(plot)):
                    if kind=='site':
                        site=env['sites'][identifier]
                        if site.get('placement_id')==self._pid and self.mode in ('MOVE','ROTATE'):continue
                        if site['ground_id']==gid and overlaps(plot,site['polygon']):self._environment_issue='보호된 대지와 충돌 · 건물 이동 또는 대지 편집'
                    else:
                        road=env['roads'][identifier]
                        if road['ground_id']==gid and any(overlaps(plot,strip) for strip in road_strips(road)):
                            self._environment_issue='도로·보도와 충돌 · 경로·폭 또는 건물 위치 수정'
            self._plot_preview=[Vector((v[0],v[1],p['position'][2]+.04)) for v in plot]
        self._candidate=p
        self._overlap=collisions(p,self._item['shape'],self._others,self._shapes,
                                exclude=self._pid if self.mode in ('MOVE','ROTATE') else None)
        self._valid=self._item['ready'] and not self._item['missing'] and not self._environment_issue
        if self._ghost:
            self._ghost.location=p['position']; self._ghost.rotation_euler=(0,0,p['yaw'])
        self._scene.bc_city.message=('준비 중 · 임시 점유 영역' if not self._item['ready'] else
            '참조 누락' if self._item['missing'] else
            self._environment_issue if self._environment_issue else
            f'겹침 {len(self._overlap)}채' if self._overlap else
            ('배치 가능 · 지형 추종 높이 %.2fm'%p['position'][2] if settings.follow_terrain else '배치 가능 · 높이 유지 · 대지 경계 확인'))
        self._area.tag_redraw()

    def modal(self,context,event):
        if not self._alive: return {'CANCELLED'}
        from building_creator.ui.preset_browser import captures_event
        if event.type!='TIMER' and captures_event(context,event):return {'PASS_THROUGH'}
        if context.scene!=self._scene:
            self._finish(context); return {'CANCELLED'}
        if event.type in ('ESC','RIGHTMOUSE') and event.value=='PRESS':
            self._finish(context); return {'FINISHED'}
        if event.type=='TIMER' and getattr(event,'timer',self._timer)==self._timer:
            if self._pending_commit:
                result=_change_results.get(self._scene.as_pointer(),('RUNNING',''))
                if result[0]=='RUNNING':return {'PASS_THROUGH'}
                self._pending_commit=False
                if result[0]=='SUCCESS':
                    # The child modal transaction has its own native Undo step.
                    # Pushing again here makes the first Ctrl+Z a no-op.
                    if self.mode!='PLACE':self._finish(context);return {'FINISHED'}
            self._refresh(context); return {'PASS_THROUGH'}
        if self._pending_commit:return {'PASS_THROUGH'}
        inside=(self._region.x<=event.mouse_x<self._region.x+self._region.width and
                self._region.y<=event.mouse_y<self._region.y+self._region.height)
        # Overlapping sidebars occupy part of WINDOW's rectangle. Let their
        # controls receive clicks instead of placing a building behind the UI.
        if any(r.type in ('UI','TOOLS') and r.width>1 and
               r.x<=event.mouse_x<r.x+r.width and r.y<=event.mouse_y<r.y+r.height
               for r in self._area.regions):
            inside=False
        if not inside: return {'PASS_THROUGH'}
        if event.type in ('MIDDLEMOUSE','WHEELUPMOUSE','WHEELDOWNMOUSE','NDOF_MOTION') or event.alt:
            return {'PASS_THROUGH'}
        if event.ctrl and event.type in ('Z','Y') and event.value=='PRESS':
            self._finish(context); return {'PASS_THROUGH'}
        if event.type in ('R','Q','E') and event.value=='PRESS':
            self._yaw+=math.radians(90 if event.shift else self._scene.bc_city.rotation_step)*(-1 if event.type=='Q' else 1)
            self._motion(context,event); return {'RUNNING_MODAL'}
        if event.type=='MOUSEMOVE':
            self._motion(context,event); return {'PASS_THROUGH'}
        if event.type=='LEFTMOUSE' and event.value=='PRESS':
            self._motion(context,event)
            if not self._valid or (self._overlap and self._scene.bc_city.block_overlap):
                return {'RUNNING_MODAL'}
            self._remove_ghost()
            p=self._candidate
            action='MOVE' if self.mode in ('MOVE','ROTATE') else 'PLACE'
            self._scene.bc_city.active=False
            result=bpy.ops.building_creator.city_change(action=action,placement_id=self._pid or '',
                design_id=p['design_id'],position=p['position'],yaw=p['yaw'],clearance=p['clearance'])
            if result=={'RUNNING_MODAL'}:
                self._pending_commit=True;return {'RUNNING_MODAL'}
            if result=={'FINISHED'}:
                # Nested operators in a modal session do not create undo steps.
                # The transient preview is absent from every saved undo state.
                bpy.ops.ed.undo_push(message='City '+action.lower())
            self._scene.bc_city.active=True
            if self.mode!='PLACE' and result=={'FINISHED'}:
                self._finish(context); return {'FINISHED'}
            self._refresh(context); return {'RUNNING_MODAL'}
        return {'PASS_THROUGH'}

    def _draw(self):
        if not self._alive or self._candidate is None or bpy.context.area!=self._area: return
        import gpu
        from gpu_extras.batch import batch_for_shader
        p=self._candidate; shape=self._item['shape']
        points=[Vector(v)+Vector((0,0,.06)) for v in corners(p,shape)]
        lines=[]
        for a,b in zip(points,points[1:]+points[:1]): lines.extend((a,b))
        for a,b in zip(self._plot_preview,self._plot_preview[1:]+self._plot_preview[:1]):lines.extend((a,b))
        angle=p['yaw']+shape.get('angle',0)+shape['front']
        start=Vector(p['position'])+Vector((0,0,.12))
        direction=Vector((math.cos(angle),math.sin(angle),0))
        end=start+direction*max(2,min(shape['width'],shape['depth'])*.7)
        side=Vector((-direction.y,direction.x,0))
        lines.extend((start,end,end,end-direction+side*.5,end,end-direction-side*.5))
        if not self._item['ready']:
            for a in points: lines.extend((a,a+Vector((0,0,shape['height']))))
        color=(1,.18,.1,1) if self._overlap or self._item['missing'] or self._environment_issue else (1,.7,.1,1) if not self._valid else (.15,1,.4,1)
        shader=gpu.shader.from_builtin('UNIFORM_COLOR')
        shader.bind(); shader.uniform_float('color',color)
        batch_for_shader(shader,'LINES',{'pos':lines}).draw(shader)

    def _finish(self,context):
        if not self._alive: return
        self._alive=False; _placing.discard(self); self._remove_ghost()
        if self._item and not self._item['ready']:
            from building_creator.operators.city_jobs import _active
            for job in tuple(_active):
                if job.mode=='PRESET' and job.catalog_key==self._key:
                    job._task.request_cancel()
        context.window_manager.event_timer_remove(self._timer)
        bpy.types.SpaceView3D.draw_handler_remove(self._handler,'WINDOW')
        self._area.header_text_set(None); self._area.tag_redraw()
        self._scene.bc_city.active=False

    def cancel(self,context):
        self._finish(context)


def cancel_all():
    for operator in tuple(_placing): operator.cancel(bpy.context)


class BC_OT_city_shortcut(bpy.types.Operator):
    """Fall through to Blender unless a city instance is the active object."""
    bl_idname='building_creator.city_shortcut'
    bl_label='도시 건물 조작'
    action: StringProperty()

    @classmethod
    def poll(cls,context):
        return selected(context) is not None and not _placing

    def execute(self,context):
        if self.action=='DELETE':
            result=bpy.ops.building_creator.city_change(action='DELETE')
            if result=={'FINISHED'}: bpy.ops.ed.undo_push(message='City delete')
            return result
        return bpy.ops.building_creator.city_place('INVOKE_DEFAULT',mode=self.action)


def register_keymaps():
    if bpy.app.background or _keymaps: return
    config=bpy.context.window_manager.keyconfigs.addon
    if config:
        # Object Mode is dispatched ahead of the generic 3D View map.
        km=config.keymaps.new(name='Object Mode',space_type='EMPTY')
        for key,action,shift in (('G','MOVE',False),('R','ROTATE',False),('D','DUPLICATE',True),
                                  ('X','DELETE',False),('DEL','DELETE',False)):
            item=km.keymap_items.new('building_creator.city_shortcut',key,'PRESS',shift=shift,head=True)
            item.properties.action=action; _keymaps.append((km,item))
    else:
        if not bpy.app.timers.is_registered(register_keymaps):
            bpy.app.timers.register(register_keymaps,first_interval=.1)
        return .1


def unregister_keymaps():
    if bpy.app.timers.is_registered(register_keymaps):
        bpy.app.timers.unregister(register_keymaps)
    for km,item in _keymaps: km.keymap_items.remove(item)
    _keymaps.clear()


CLASSES=(BC_OT_city_change,BC_OT_city_action,BC_OT_city_edit,BC_OT_city_place,BC_OT_city_shortcut)
