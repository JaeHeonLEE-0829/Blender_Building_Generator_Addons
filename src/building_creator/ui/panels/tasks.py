"""A compact global monitor; drawing reads bounded runtime values only."""
import bpy
from bpy.props import BoolProperty,IntProperty
from building_creator.blender import runtime
from building_creator.application.jobs.monitor import format_tasks

STAGES={
    'QUEUED':('작업 준비','Queued'),'INPUT':('입력 준비','Input'),
    'PREFLIGHT':('기존 건물 확인','Preflight'),'CAPTURE_ASSETS':('에셋 읽기','Read assets'),
    'VALIDATE_INPUT':('입력 검증','Validate input'),'COMPILE':('건물 구성','Compile'),
    'ASSETS':('에셋 선택','Resolve assets'),'PLAN':('형상·배관 계획','Geometry and routing'),
    'VALIDATE_PLAN':('생성 계획 검증','Validate plan'),'DIFF':('변경 계산','Changes'),
    'SNAPSHOT':('복구 지점 준비','Snapshot'),'APPLY':('형상·재질 적용','Apply geometry and materials'),
    'EVALUATE':('Blender 형상 갱신','Evaluate'),'RECONCILE':('생성 결과 검증','Verify result'),
    'PERSIST':('건물 데이터 저장','Save building data'),'COMMIT':('생성 확정','Commit'),
    'ROLLBACK':('변경 복구 중','Restoring changes'),
    'SAVE.VEGETATION':('식생 원본 자원 복사','Copy vegetation sources'),
    'SAVE.DOCUMENT':('마을 설계 검증','Validate village design'),
    'SAVE.SERIALIZE':('마을 저장 파일 준비','Prepare village file'),
    'IMPORT.READ':('선택한 마을 파일 검증','Validate selected village file'),
    'IMPORT.MERGE':('독립 마을과 참조 준비','Prepare independent village references'),
    'IMPORT.PREVIEW':('마을 미리보기 준비','Prepare village preview'),
    'PREVIEW_SETUP':('미리보기 장면 준비','Prepare preview'),
    'PREVIEW_CLEANUP':('미리보기 정리','Clean up preview')}
STATES={'RUNNING':'진행 중','CANCELLING':'취소 요청됨','SUCCESS':'완료',
        'CANCELLED':'취소 완료','FAILED':'실패','ROLLED_BACK':'실패 · 복구 완료'}
_archive_jobs=set()


def cancel_history_reads():
    for job in tuple(_archive_jobs):
        job.cancel(bpy.context)


def draw_summary(layout,context):
    ko=context.scene.bc_settings.language=='KO'
    tasks=runtime.monitor.recent()
    box=layout.box()
    row=box.row(align=True)
    row.label(text='작업 모니터' if ko else 'Task monitor',icon='TIME')
    counts=runtime.diagnostics().status['counts']
    warnings,errors=counts['WARNING'],counts['ERROR']+counts['CRITICAL']
    label=('작업 기록' if ko else 'History')
    if warnings or errors:
        label+=f' · ⚠ {warnings} / ! {errors}'
    button=row.operator('building_creator.task_history',text=label,icon='TEXT')
    button.alerts_only=bool(warnings or errors)
    if not tasks:
        box.label(text='대기 · 현재 작업 없음' if ko else 'Ready')
        return
    task=tasks[0]; active=task['state'] in ('RUNNING','CANCELLING')
    box.label(text=task['title'],icon='TIME' if active else 'CHECKMARK' if task['state']=='SUCCESS' else 'INFO')
    stage=STAGES.get(task['stage'],(task['stage'],task['stage']))[0 if ko else 1]
    state=STATES.get(task['state'],task['state']) if ko else task['state']
    box.label(text=f"{state} · {stage}" if active else state)
    box.label(text=(f"전체 {task['elapsed']:.1f}초 · 단계 {task['stage_elapsed']:.1f}초" if ko else
                    f"Total {task['elapsed']:.1f}s · Stage {task['stage_elapsed']:.1f}s"))
    total=task.get('total'); done=task.get('completed')
    if active and total and done is not None:
        box.progress(factor=min(1,done/total),type='BAR',text=f'{done} / {total}')
    if active:
        if task['since_update']>=5:
            box.label(text='진행 보고 대기 중' if ko else 'Waiting for progress update',icon='INFO')
        row=box.row()
        row.enabled=task['state']=='RUNNING'
        row.operator('building_creator.task_cancel',text='취소 · Esc' if ko else 'Cancel · Esc',icon='CANCEL')
    elif task.get('message'):
        box.label(text=task['message'][:85])


class BC_OT_task_cancel(bpy.types.Operator):
    bl_idname='building_creator.task_cancel'
    bl_label='Cancel building job / 건물 작업 취소'

    def execute(self,context):
        runtime.monitor.cancel()
        return {'FINISHED'}


class BC_OT_task_history(bpy.types.Operator):
    bl_idname='building_creator.task_history'
    bl_label='작업 기록 / Task history'
    alerts_only: BoolProperty(name='경고·오류 우선 / Alerts',default=False)
    page: IntProperty(name='페이지 / Page',default=1,min=1)

    def invoke(self,context,event):
        return context.window_manager.invoke_props_dialog(self,width=640)

    def draw(self,context):
        layout=self.layout
        layout.label(text='현재 Blender 실행 / Current Blender session')
        layout.prop(self,'alerts_only')
        tasks=runtime.monitor.recent()
        if self.alerts_only:
            tasks=[t for t in tasks if t['state'] in ('FAILED','ROLLED_BACK')]
            records=[r for r in runtime.diagnostics().records
                     if r.get('record_type')=='DIAGNOSTIC' and r.get('severity') in ('WARNING','ERROR','CRITICAL')]
            for record in records[-5:]:
                box=layout.box()
                box.label(text=record['severity']+' · '+record['code'])
                message=record.get('details',{}).get('message','')
                if message:
                    box.label(text=str(message)[:90])
        layout.prop(self,'page')
        for task in tasks[(self.page-1)*5:self.page*5]:
            box=layout.box()
            box.label(text=f"{task['title']} · {STATES.get(task['state'],task['state'])} · {task['elapsed']:.2f}s")
            for stage,seconds in task['timings'].items():
                if seconds>=.01:
                    box.label(text=f"{STAGES.get(stage,(stage,stage))[0]}: {seconds:.3f}s")
            if task['message']:
                box.label(text=task['message'][:90])
        if not tasks:
            layout.label(text='해당 작업 없음 / No matching jobs')
        layout.operator('building_creator.task_copy',text='이 실행의 전체 기록 복사 / Copy this run',icon='COPYDOWN')
        layout.operator('building_creator.task_archive',text='이전 실행 포함 기록 열기 / Open saved history',icon='FILE_FOLDER')

    def execute(self,context):
        return {'FINISHED'}


class BC_OT_task_copy(bpy.types.Operator):
    bl_idname='building_creator.task_copy'
    bl_label='Copy current run / 현재 실행 기록 복사'

    def execute(self,context):
        context.window_manager.clipboard=(format_tasks(runtime.monitor.recent())+'\n\n'+runtime.diagnostics().copy_report())
        self.report({'INFO'},'현재 실행의 기록을 복사했습니다 / Current run copied')
        return {'FINISHED'}


class BC_OT_task_archive(bpy.types.Operator):
    bl_idname='building_creator.task_archive'
    bl_label='Open saved task history / 저장된 작업 기록'

    def execute(self,context):
        # Read history in a worker; disk access never happens in draw().
        from concurrent.futures import ThreadPoolExecutor
        if _archive_jobs:
            self.report({'INFO'},'기록을 읽는 중입니다 / History is loading')
            return {'CANCELLED'}
        sink=runtime.diagnostics().sink
        if sink is None or not hasattr(sink,'task_history'):
            self.report({'WARNING'},'저장된 기록을 읽을 수 없습니다 / History storage unavailable')
            return {'CANCELLED'}
        self._pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-history')
        self._future=self._pool.submit(sink.task_history)
        self._timer=context.window_manager.event_timer_add(.1,window=context.window)
        context.window_manager.modal_handler_add(self)
        _archive_jobs.add(self)
        return {'RUNNING_MODAL'}

    def modal(self,context,event):
        if self not in _archive_jobs:
            return {'CANCELLED'}
        if event.type=='ESC':
            self.cancel(context)
            return {'CANCELLED'}
        if event.type!='TIMER' or not self._future.done():
            return {'PASS_THROUGH'}
        try:
            records,limited=self._future.result()
            text=bpy.data.texts.new('Building Creator Task History')
            text['bc_task_history']=True
            content=format_tasks(records)
            if limited:
                content+='\n\n최근 기록만 표시됩니다 / History limited to recent retained records.'
            text.from_string(content)
            if context.area:
                context.area.type='TEXT_EDITOR'
                context.area.spaces.active.text=text
            self.report({'INFO'},text.name)
        except Exception as exc:
            self.report({'ERROR'},str(exc))
        finally:
            self.cancel(context)
        return {'FINISHED'}

    def cancel(self,context):
        _archive_jobs.discard(self)
        if self._timer is not None:
            context.window_manager.event_timer_remove(self._timer)
            self._timer=None
        self._pool.shutdown(wait=False,cancel_futures=True)


CLASSES=(BC_OT_task_cancel,BC_OT_task_history,BC_OT_task_copy,BC_OT_task_archive)
