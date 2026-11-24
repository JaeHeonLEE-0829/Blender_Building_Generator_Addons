"""Road previews and combined transactional publication."""
import bpy
from building_creator.blender import runtime
_active=set();_drafts={};_asset_candidates={};_archive_candidates={};_archive_sources={};_corner_info={}

def clear(scene):
    from building_creator.operators.environment import _previews
    _drafts.pop(scene.as_pointer(),None)
    if _previews.get(scene.as_pointer(),{}).get('owner')=='FENCE':_previews.pop(scene.as_pointer())
    from building_creator.operators.parcels import clear_handler
    clear_handler()

def cancel_all():
    for op in tuple(_active):op.cancel(bpy.context)
    for scene in bpy.data.scenes:clear(scene)
    _asset_candidates.clear();_archive_candidates.clear();_archive_sources.clear();_corner_info.clear()

def preview(scene,p):
    from building_creator.operators import environment
    from building_creator.core.frames import point
    from building_creator.core.fences import layout
    from building_creator.blender.adapters.environment import load_environment
    if bpy.app.background:environment._previews[scene.as_pointer()]={'owner':'FENCE'};return
    import gpu
    from gpu_extras.batch import batch_for_shader
    env=load_environment(scene);batches=[]
    report=p['report'];stages=(report.get('before_fences',[report['before']]),report.get('after_fences',[report['after']]))
    for stage,fences in enumerate(stages):
        lines=[]
        for fence in fences:
          if fence:
            try:
                data=env.data if stage==0 else p['environment'].data
                for part in layout(data,fence):
                    z=fence.get('samples',{}).get(part['part_id'],[0])[0]+part['height'];poly=[point(env.data['frames'][fence['frame_id']],[*q,z]) for q in part['footprint']]
                    for a,b in zip(poly,poly[1:]+poly[:1]):lines.extend((a,b))
            except (ValueError,KeyError):pass
        if stage==1 and p['report'].get('action') in ('REPLACE_PANEL','RESET_PANEL'):
            f=p['report'].get('after')
            for part in p['report'].get('parts',[]):
                if f and part['part_id']==p['report'].get('part_id') and part.get('clearance_polygon'):
                    z=f.get('gate',{}).get('level',0)+.04;poly=[point(env.data['frames'][f['frame_id']],[*q,z]) for q in part['clearance_polygon']]
                    for a,b in zip(poly,poly[1:]+poly[:1]):lines.extend((a,b))
        if stage==1 and p['blocked'] and p['report'].get('shared'):
            from building_creator.core.shared_fences import segment
            for m in p['report']['members']:
                try:
                    parcel=env.data['parcels'][m['parcel_id']];a,b=segment(env.data,m);frame=env.data['frames'][parcel['frame_id']];lines.extend(point(frame,[*q,.3]) for q in (a,b))
                except (ValueError,KeyError):pass
        batches.append(lines)
    shader=gpu.shader.from_builtin('UNIFORM_COLOR');make=lambda lines:batch_for_shader(shader,'LINES',{'pos':lines})
    value={'owner':'FENCE','batch':make([] if p['blocked'] else batches[1]),'original_batch':make(batches[0])}
    if p['blocked']:value['invalid_batch']=make(batches[1])
    environment._previews[scene.as_pointer()]=value
    if environment._handler is None:environment._handler=bpy.types.SpaceView3D.draw_handler_add(environment._draw_preview,(),'WINDOW','POST_VIEW')
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            if a.type=='VIEW_3D':a.tag_redraw()

class BC_OT_fence(bpy.types.Operator):
    bl_idname='building_creator.fence';bl_label='기존 담장·대문 편집';bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(x,x,'') for x in ('LOAD','PREVIEW','APPLY','CANCEL','ASSET_INSPECT','ASSET_PREVIEW','ASSET_RESET_PREVIEW','ASSET_HISTORY_PREVIEW','ARCHIVE_LIST','ARCHIVE_INSPECT','ARCHIVE_PREVIEW','CORNER_INFO')])
    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self.scene=context.scene;self._timer=None;self._guard=None;self._steps=None;self._task=None
        try:
            from building_creator.blender import fence_runtime as rr
            from building_creator.blender.adapters.environment import load_environment
            s=self.scene.bc_environment
            if self.action=='ASSET_INSPECT':
                from building_creator.blender.fence_runtime import inspect_panel_candidate
                _asset_candidates.pop(self.scene.as_pointer(),None)
                _asset_candidates[self.scene.as_pointer()]=inspect_panel_candidate(self.scene)
                s.message='담장 자산 공간 검사 완료 · 교체 미리보기를 확인하세요.';return {'FINISHED'}
            if self.action=='CORNER_INFO':
                _corner_info.pop(self.scene.as_pointer(),None)
                _corner_info[self.scene.as_pointer()]=rr.inspect_corner_requirements(self.scene)
                s.message='실제 코너 양쪽 접합값을 확인하세요.';return {'FINISHED'}
            if self.action=='ARCHIVE_LIST':
                _archive_sources.pop(self.scene.as_pointer(),None)
                _archive_sources[self.scene.as_pointer()]=rr.archive_sources(self.scene)
                s.message='보관 원본 부품을 확인하고 명시적으로 선택하세요.';return {'FINISHED'}
            if self.action=='ARCHIVE_INSPECT':
                _archive_candidates.pop(self.scene.as_pointer(),None)
                _archive_candidates[self.scene.as_pointer()]=rr.inspect_archive(self.scene)
                s.message='보관 파일 검사 완료 · 복원할 자산을 선택하세요.';return {'FINISHED'}
            if self.action=='CANCEL':clear(self.scene);s.message='담장·대문 미리보기 취소 · 문서·자원 유지';return {'FINISHED'}
            if self.action=='LOAD':
                if s.fence_shared:
                    from building_creator.blender.shared_fence_runtime import load
                    load(self.scene);return {'FINISHED'}
                from building_creator.core.fences import ordered_edges
                env=load_environment(self.scene);parcel=env.data.get('parcels',{}).get(s.fence_parcel_id)
                if parcel is None or not 0<=s.fence_edge<len(parcel['polygon']):raise ValueError('기존 필지와 경계 구간을 명시적으로 선택하세요.')
                f=next((f for f in env.data.get('fences',{}).values() if f['parcel_id']==s.fence_parcel_id and not f.get('shared')),None)
                if f:
                    s.fence_action='EDIT';eid,e=ordered_edges(parcel,f)[s.fence_edge]
                    for key in ('kit','material','height','inset','mode','omitted'):setattr(s,'fence_'+key,e[key])
                    from building_creator.blender.property_groups.fences import JOINT_LABELS
                    current=e.get('joint_style','SEPARATE')
                    joint_message='선택 구간 이음 · '+JOINT_LABELS.get(current,current)
                    gate=f.get('gate')
                    if gate and gate['edge_id']==eid:
                        s.fence_gate=gate['kind'];s.fence_gate_width=gate['width'];s.fence_gate_position=gate['position'];s.fence_site_id=gate['site_id'];s.fence_opened=gate['opened']
                    else:s.fence_gate='KEEP'
                else:
                    s.fence_action='CREATE';sites=[k for k,v in env.data['sites'].items() if v.get('parcel_id')==s.fence_parcel_id]
                    if len(sites)==1:s.fence_site_id=sites[0]
                    joint_message='새 담장의 기본 이음 · 독립 기둥'
                s.fence_joint_style='KEEP'
                s.message='필지·구간 값 읽기 · 대문은 선택 경계에만 연결됩니다. '+joint_message;return {'FINISHED'}
            from building_creator.operators.environment import _previews
            if self.action in ('PREVIEW','ASSET_PREVIEW','ASSET_RESET_PREVIEW','ASSET_HISTORY_PREVIEW','ARCHIVE_PREVIEW'):
                if self.scene.as_pointer() in _previews and _previews[self.scene.as_pointer()].get('owner')!='FENCE':raise ValueError('다른 미리보기를 먼저 확정·취소하세요.')
                clear(self.scene);p=rr.proposal(self.scene) if self.action=='PREVIEW' else rr.archive_proposal(self.scene,_archive_candidates.get(self.scene.as_pointer())) if self.action=='ARCHIVE_PREVIEW' else rr.asset_proposal(self.scene,_asset_candidates.get(self.scene.as_pointer()),reset=self.action=='ASSET_RESET_PREVIEW',history=self.action=='ASSET_HISTORY_PREVIEW');_drafts[self.scene.as_pointer()]=p;preview(self.scene,p)
                s.message=('담장·대문 편집 차단 · ' + ' / '.join(p['report']['reasons'])) if p['blocked'] else '담장·대문 미리보기 · 원본·결과 경계와 영향 ID·지면 변화를 확인하세요.'
                return {'FINISHED'}
            p=_drafts.get(self.scene.as_pointer())
            if not p or p['blocked']:raise ValueError('유효한 담장·대문 미리보기를 먼저 확인하세요.')
            p['validate']();self._proposal=p
            self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'도로 '+p['report']['action'],runtime.diagnostics())
            self._guard=runtime.MutationGuard();self._guard.__enter__();self._steps=self._run();s.busy=True;_active.add(self)
            if bpy.app.background:
                for _ in self._steps:pass
                self._finish(context,'SUCCESS');return {'FINISHED'}
            self._timer=context.window_manager.event_timer_add(.016,window=context.window);context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:self._finish(context,'FAILED',str(exc));self.report({'WARNING'},str(exc));return {'CANCELLED'}
    def _run(self):
        from building_creator.blender.village_runtime import commit_steps
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.blender.adapters.city import load_city
        p=self._proposal
        yield from commit_steps(self.scene,load_environment(self.scene),p['environment'],load_city(self.scene),p['city'],input_validator=p['validate'],cancelled=self._task.cancelled.is_set,progress=self._task.report)
        clear(self.scene)
    def modal(self,context,event):
        from building_creator.ui.preset_browser import captures_event
        if event.type!='TIMER' and captures_event(context,event):return {'PASS_THROUGH'}
        if event.type=='ESC' and event.value=='PRESS':self._task.request_cancel();return {'RUNNING_MODAL'}
        if event.type!='TIMER' or getattr(event,'timer',self._timer)!=self._timer:return {'PASS_THROUGH'}
        try:next(self._steps)
        except StopIteration:self._finish(context,'SUCCESS');return {'FINISHED'}
        except Exception as exc:self._finish(context,'CANCELLED' if self._task.cancelled.is_set() else 'FAILED',str(exc));return {'CANCELLED'}
        return {'RUNNING_MODAL'}
    def _finish(self,context,outcome,error=''):
        _active.discard(self)
        if self._task:self._task.finish(outcome,error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        if outcome!='SUCCESS':clear(self.scene)
        self.scene.bc_environment.busy=False;self.scene.bc_environment.message=error or '담장·대문 편집 반영 · 기존 필지·건물·식생 유지'
    def cancel(self,context):
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self._finish(context,'CANCELLED','담장·대문 편집 취소 · 문서·자원 복원')

class BC_OT_fence_joint_confirm(bpy.types.Operator):
    bl_idname='building_creator.fence_joint_confirm'
    bl_label='공유 담장 공동 대상 확인'
    bl_options={'INTERNAL'}
    parcel_id:bpy.props.StringProperty()
    clear_all:bpy.props.BoolProperty(default=False)
    def execute(self,context):
        import json
        from building_creator.operators.jobs import generation_running
        from building_creator.blender.adapters.environment import load_environment
        s=context.scene.bc_environment
        if s.busy or generation_running():return {'CANCELLED'}
        try:
            chosen=json.loads(s.fence_shared_confirm_ids)
            if self.clear_all:chosen=[]
            elif self.parcel_id in chosen:chosen.remove(self.parcel_id)
            else:
                e=load_environment(context.scene);f=e.data.get('fences',{}).get(s.fence_shared_id) if e else None
                if e and s.fence_seam_asset_pair and not s.fence_shared:
                    from building_creator.core.fence_asset_seams import pair
                    selected=next((v for v in e.data['fences'].values() if v['parcel_id']==s.fence_parcel_id and not v.get('shared')),None)
                    if not selected:raise ValueError('기존 접합 담장을 선택하세요.')
                    members={f['parcel_id'] for f,p in pair(e.data,selected['fence_id'],s.fence_asset_panel_id)}
                    if self.parcel_id not in members:raise ValueError('현재 접합 자산의 대상 필지가 아닙니다.')
                    chosen.append(self.parcel_id);s.fence_shared_confirm_ids=json.dumps(sorted(set(chosen)));clear(context.scene);return {'FINISHED'}
                if e and s.fence_seam_joint and not s.fence_shared:
                    from building_creator.application.commands.fence_seam_edit import targets
                    members={e.data['fences'][fid]['parcel_id'] for fid,_ in targets(e.data,s.fence_parcel_id,s.fence_edge)}
                    if self.parcel_id not in members:raise ValueError('현재 절단 접합의 대상 필지가 아닙니다.')
                    chosen.append(self.parcel_id);s.fence_shared_confirm_ids=json.dumps(sorted(set(chosen)));clear(context.scene);return {'FINISHED'}
                if e and s.fence_action=='RESTORE':
                    from building_creator.core.fence_archive import KEY
                    parcel=e.data.get('parcels',{}).get(s.fence_parcel_id,{});v=e.data.get('villages',{}).get(parcel.get('owner_id'),{});f=v.get('extensions',{}).get(KEY,{}).get('fences',{}).get(s.fence_retired_id)
                if not f or self.parcel_id not in {m['parcel_id'] for m in f.get('shared',{}).get('members',[])}:raise ValueError('현재 공유 담장의 실제 소속 필지가 아닙니다. 값을 다시 읽으세요.')
                chosen.append(self.parcel_id)
            s.fence_shared_confirm_ids=json.dumps(sorted(set(chosen)));clear(context.scene);return {'FINISHED'}
        except (ValueError,TypeError) as exc:self.report({'WARNING'},str(exc));return {'CANCELLED'}


class BC_OT_fence_export_assets(bpy.types.Operator):
    """Export selected fence copies without touching the Environment document."""
    bl_idname='building_creator.fence_export_assets'
    bl_label='담장 사용자 자산 보관 파일 내보내기'
    filepath:bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob:bpy.props.StringProperty(default='*.json',options={'HIDDEN'})

    def invoke(self,context,event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self,context):
        import json,os
        from pathlib import Path
        from building_creator.operators.jobs import generation_running
        from building_creator.blender.adapters.environment import load_environment
        from building_creator.application.commands.fence_asset_export import capture,capture_retired,validate
        from building_creator.core.values import canonical_json
        if generation_running() or context.scene.bc_environment.busy:
            self.report({'WARNING'},'진행 중인 작업을 먼저 완료하세요.');return {'CANCELLED'}
        s=context.scene.bc_environment
        try:
            env=load_environment(context.scene)
            if env is None:raise ValueError('기존 환경이 없습니다.')
            if s.fence_action=='RESTORE':
                parcel=env.data.get('parcels',{}).get(s.fence_parcel_id)
                if not parcel:raise ValueError('보존 담장의 원래 필지를 명시적으로 선택하세요.')
                bundle=capture_retired(env,parcel['owner_id'],s.fence_retired_id)
                if bundle['payload']['parcel_id']!=s.fence_parcel_id:raise ValueError('선택 필지와 보존 담장이 다릅니다.')
                fence={'fence_id':s.fence_retired_id}
            else:
                fence=env.data.get('fences',{}).get(s.fence_shared_id) if s.fence_shared else next((f for f in env.data.get('fences',{}).values() if f.get('parcel_id')==s.fence_parcel_id and not f.get('shared')),None)
                if not fence:raise ValueError('내보낼 기존 담장을 명시적으로 선택하세요.')
                bundle=capture(env,fence['fence_id'])
            data=(canonical_json(bundle)+'\n').encode('utf8')
            target=Path(bpy.path.abspath(self.filepath))
            if not self.filepath or target.name in ('','.','..'):raise ValueError('새 보관 파일 경로를 명시적으로 선택하세요.')
            # Exclusive creation never replaces a user's file, including symlinks.
            try:stream=target.open('x+b')
            except FileExistsError:raise ValueError('이미 존재하는 파일은 덮어쓰지 않습니다: '+str(target))
            identity=None
            try:
                identity=os.fstat(stream.fileno());stream.write(data);stream.flush();os.fsync(stream.fileno());stream.seek(0)
                actual=stream.read()
                if actual!=data or validate(json.loads(actual.decode('utf8')))!=bundle:raise ValueError('보관 파일의 실제 바이트 검증에 실패했습니다.')
            except BaseException:
                # Remove only our own unchanged partial output; preserve any concurrent edit.
                try:
                    stream.flush();stream.seek(0);partial=stream.read();current=target.stat()
                    if identity is not None and (current.st_dev,current.st_ino)==(identity.st_dev,identity.st_ino) and data.startswith(partial):
                        stream.close();target.unlink()
                except OSError:pass
                raise
            finally:
                if not stream.closed:stream.close()
            self.report({'INFO'},'담장 '+fence['fence_id']+' 사용자 자산 기록을 검증하여 내보냈습니다.')
            return {'FINISHED'}
        except (ValueError,TypeError,OSError,KeyError) as exc:
            self.report({'ERROR'},str(exc));return {'CANCELLED'}


CLASSES=(BC_OT_fence,BC_OT_fence_joint_confirm,BC_OT_fence_export_assets)
