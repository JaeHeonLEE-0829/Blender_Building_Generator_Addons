"""Explicit living facility previews and combined atomic publication."""
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city

_active=set()
_drafts={}
_asset_candidates={}
_archive_candidates={}


def inputs(scene):
    from building_creator.blender.facility_runtime import inputs as read
    return read(scene)


def state(scene):return tuple(scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan'))


def cancel_all():
    for job in tuple(_active):job.cancel(bpy.context)
    _drafts.clear()
    _asset_candidates.clear()
    _archive_candidates.clear()
    from building_creator.operators.environment import _previews
    for key in list(_previews):
        if _previews[key].get('owner')=='FACILITY':_previews.pop(key)
    clear_handler()


class BC_OT_facility(bpy.types.Operator):
    bl_idname='building_creator.facility_edit'
    bl_label='생활시설 편집'
    bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(x,x,'') for x in ('PREVIEW','APPLY','CANCEL','LOAD','ASSET_INSPECT','ARCHIVE_INSPECT')])
    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self._scene=context.scene;self._timer=None;self._guard=None;self._steps=None;self._task=None
        try:
            from building_creator.operators.environment import _previews,_preview
            key=self._scene.as_pointer()
            if self.action=='ARCHIVE_INSPECT':
                from building_creator.blender.facility_runtime import inspect_archive
                _archive_candidates.pop(key,None);_archive_candidates[key]=inspect_archive(self._scene)
                self._scene.bc_environment.message='보관 파일 검증 완료 · 원래 시설과 복원할 자산을 확인하세요.'
                return {'FINISHED'}
            if self.action=='ASSET_INSPECT':
                from building_creator.blender.facility_runtime import inspect_asset_candidate
                _asset_candidates.pop(key,None)
                try:_asset_candidates[key]=inspect_asset_candidate(self._scene)
                except Exception as exc:
                    self._scene.bc_environment.message=str(exc);self.report({'WARNING'},str(exc));return {'CANCELLED'}
                self._scene.bc_environment.message='공간 계약 검사 완료 · 시설 변경 미리보기에서 충돌과 받침을 확인하세요.'
                return {'FINISHED'}
            if self.action=='CANCEL':
                _drafts.pop(key,None)
                if _previews.get(key,{}).get('owner')=='FACILITY':_previews.pop(key)
                clear_handler()
                self._scene.bc_environment.message='생활시설 미리보기 취소 · 원래 장면 유지'
                return {'FINISHED'}
            if self.action=='LOAD':
                from building_creator.core.facilities import known
                from building_creator.core.frames import point
                env=load_environment(self._scene);s=self._scene.bc_environment;item=env.data.get('facilities',{}).get(s.facility_selection_id)
                if not known(item):raise ValueError('읽을 기존 생활시설을 명시적으로 선택하세요.')
                frame=env.data['frames'][item['frame_id']];s.facility_upgrade_asset=False;s.facility_region_id=item['region_id'];s.facility_kind=item['asset_kind'];s.facility_position=point(frame,item['position'])[:2];s.facility_yaw=item['yaw']+frame['yaw']
                binding=item.get('surface_binding');s.facility_mount_mode=binding['mode'] if binding else 'GROUND'
                if binding:
                    s.facility_road_id=binding['road_id'];s.facility_segment_id=binding['segment_id'];s.facility_surface_side=binding['side'];s.facility_surface_station=binding['station'];s.facility_surface_inset=binding['inset'];s.facility_surface_facing=binding['facing']
                if item['asset_kind']=='STREETLIGHT':
                    light=item['lighting'];s.facility_light_enabled=light['enabled'];s.facility_light_energy=light['energy'];s.facility_light_color=light['color']
                if 'road_sign' in item:
                    for field in ('rule','travel','speed','arrow','junction_id','crossing_id','exit_road_id'):setattr(s,'facility_sign_'+field,item['road_sign'][field])
                s.message='기존 시설 값 읽기 · 문서·ID·형상 유지';return {'FINISHED'}
            if self.action=='PREVIEW':
                if key in _previews and _previews[key].get('owner')!='FACILITY':raise ValueError('다른 미리보기를 먼저 확정하거나 취소하세요.')
                from building_creator.blender.facility_runtime import proposal as propose,preview
                _drafts.pop(key,None);_previews.pop(key,None)
                proposal=propose(self._scene)
                preview(self._scene,proposal)
                _drafts[key]={'before':state(self._scene),'proposal':proposal,'inputs':inputs(self._scene)}
                self._scene.bc_environment.message='생활시설 미리보기 · 대상 시설·실제 자산·사용 여유를 확인하고 확정 또는 취소하세요.'
                return {'FINISHED'}
            if self.action=='APPLY':
                draft=_drafts.get(key)
                if not draft or (draft['before']!=state(self._scene) or draft['inputs']!=inputs(self._scene)):raise ValueError('장면 문서가 변경됐습니다. 생활시설 미리보기를 다시 만드세요.')
                proposal=draft['proposal']
                if proposal['blocked']:raise ValueError('차단된 생활시설은 확정할 수 없습니다.')
                proposal['validate']()
            self._proposal=proposal;self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'생활시설 '+self.action,runtime.diagnostics())
            self._guard=runtime.MutationGuard();self._guard.__enter__();self._steps=self._run()
            self._scene.bc_environment.busy=True;_active.add(self)
            if bpy.app.background:
                for _ in self._steps:pass
                self._finish(context,'SUCCESS');return {'FINISHED'}
            self._timer=context.window_manager.event_timer_add(.016,window=context.window)
            context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:
            self._finish(context,'FAILED',str(exc));self.report({'WARNING'},str(exc));return {'CANCELLED'}

    def _run(self):
        from building_creator.blender.village_runtime import commit_steps
        p=self._proposal
        yield from commit_steps(self._scene,load_environment(self._scene),p['environment'],load_city(self._scene),p['city'],
            material_sources=p.get('material_sources'),input_validator=p.get('validate'),accepted_copies=p.get('accepted'),
            cancelled=self._task.cancelled.is_set,progress=self._task.report)
        _drafts.pop(self._scene.as_pointer(),None)
        from building_creator.operators.environment import _previews
        if _previews.get(self._scene.as_pointer(),{}).get('owner')=='FACILITY':_previews.pop(self._scene.as_pointer())
        clear_handler()

    def modal(self,context,event):
        if event.type=='ESC' and event.value=='PRESS':self._task.request_cancel();return {'RUNNING_MODAL'}
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:return {'PASS_THROUGH'}
        try:next(self._steps)
        except StopIteration:self._finish(context,'SUCCESS');return {'FINISHED'}
        except Exception as exc:
            self._finish(context,'CANCELLED' if self._task.cancelled.is_set() else 'FAILED',str(exc));return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def _finish(self,context,outcome,error=''):
        _active.discard(self)
        if outcome!='SUCCESS':
            _drafts.pop(self._scene.as_pointer(),None)
            from building_creator.operators.environment import _previews
            if _previews.get(self._scene.as_pointer(),{}).get('owner')=='FACILITY':_previews.pop(self._scene.as_pointer())
            clear_handler()
        if self._task:self._task.finish(outcome,error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        self._scene.bc_environment.busy=False;self._scene.bc_environment.message=error or ('생활시설 반영 완료' if outcome=='SUCCESS' else '생활시설 원복')

    def cancel(self,context):
        if not getattr(self,'_scene',None):return
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self._finish(context,'CANCELLED')


def clear_handler():
    from building_creator.operators import environment
    if not environment._previews and environment._handler is not None:
        bpy.types.SpaceView3D.draw_handler_remove(environment._handler,'WINDOW');environment._handler=None
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type=='VIEW_3D':area.tag_redraw()


class BC_OT_facility_export_assets(bpy.types.Operator):
    bl_idname='building_creator.facility_export_assets'
    bl_label='시설 사용자 자산 보관 파일 내보내기'
    filepath:bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob:bpy.props.StringProperty(default='*.json',options={'HIDDEN'})
    def invoke(self,context,event):
        context.window_manager.fileselect_add(self);return {'RUNNING_MODAL'}
    def execute(self,context):
        import json,os
        from pathlib import Path
        from building_creator.operators.jobs import generation_running
        from building_creator.application.commands.facility_asset_export import capture,capture_retired,validate
        from building_creator.core.values import canonical_json
        s=context.scene.bc_environment
        try:
            if generation_running() or s.busy:raise ValueError('진행 중인 작업을 먼저 완료하세요.')
            env=load_environment(context.scene)
            if env is None:raise ValueError('기존 환경이 없습니다.')
            if s.facility_action=='RESTORE':
                region=env.data['regions'].get(s.facility_region_id)
                if not region:raise ValueError('보존 시설의 구역을 명시적으로 선택하세요.')
                bundle=capture_retired(env,region['owner_id'],s.facility_retired_id)
                if bundle['payload']['region_id']!=s.facility_region_id:raise ValueError('선택 구역과 보존 시설이 다릅니다.')
            else:bundle=capture(env,s.facility_selection_id)
            data=(canonical_json(bundle)+'\n').encode('utf8');target=Path(bpy.path.abspath(self.filepath))
            if not self.filepath or target.name in ('','.','..'):raise ValueError('새 보관 파일 경로를 선택하세요.')
            try:stream=target.open('x+b')
            except FileExistsError:raise ValueError('기존 파일은 덮어쓰지 않습니다: '+str(target))
            identity=None
            try:
                identity=os.fstat(stream.fileno());stream.write(data);stream.flush();os.fsync(stream.fileno());stream.seek(0)
                actual=stream.read()
                if actual!=data or validate(json.loads(actual.decode('utf8')))!=bundle:raise ValueError('보관 파일의 실제 바이트 검증에 실패했습니다.')
            except BaseException:
                try:
                    stream.flush();stream.seek(0);partial=stream.read();current=target.stat()
                    if identity is not None and (current.st_dev,current.st_ino)==(identity.st_dev,identity.st_ino) and data.startswith(partial):stream.close();target.unlink()
                except OSError:pass
                raise
            finally:
                if not stream.closed:stream.close()
            self.report({'INFO'},'시설 사용자 자산 기록을 검증하여 내보냈습니다.');return {'FINISHED'}
        except (ValueError,TypeError,OSError,KeyError) as exc:
            self.report({'ERROR'},str(exc));return {'CANCELLED'}


CLASSES=(BC_OT_facility,BC_OT_facility_export_assets)
