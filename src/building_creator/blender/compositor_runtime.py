"""Captured-frame UI flow through the existing SceneLook transaction.

Transient jobs/drafts contain native references, never a parallel document.
The authoritative SceneLook is persisted only by the undoable confirmation.
"""
from copy import deepcopy
import math
import bpy

from building_creator.core.scene_look import SceneLookDocument,lighting_enabled
from building_creator.core.compositing import defaults,preset
from building_creator.core.values import canonical_json,new_id,stable_id
from building_creator.core.contracts.generation import PlanDiffService
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.blender.adapters.scene_look import load_look,DOCUMENT
from building_creator.blender.look_runtime import PreviewAdapter,verify as verify_look
from building_creator.blender.compositor_capture import Capture
from building_creator.blender.property_groups.compositing import effect_values,assign_effects,assign_glow,settings as ui_settings
from building_creator.blender import runtime
from building_creator.validation.reconciliation import reconcile

_captures={}
_drafts={}


def busy():
    from building_creator.blender.compositor_export import active
    return bool(_captures or _drafts or active())


def verify_render(scene):
    """An explicit render must not silently consume a directly edited graph."""
    draft=_drafts.get(scene.as_pointer())
    if draft:
        verify_look(draft)
        if scene.as_pointer() in _captures:_captures[scene.as_pointer()]['job'].unchanged()
        return
    from building_creator.blender.adapters.scene_look import SceneLookAdapter
    doc=load_look(scene)
    if not doc or doc.read_only or not doc.data.get('compositing',{}).get('enabled'):raise ValueError('검증할 현재 합성 문서가 없습니다.')
    if reconcile(doc.plan(),SceneLookAdapter(scene).bindings(doc.building_id)):raise ValueError('렌더 전 합성·입력·출력 설정의 직접 수정/누락을 먼저 보존하세요.')


def _controls(scene):
    s=ui_settings(scene)
    return {'preset':s.preset,'preview_scale':s.preview_scale,'background':effect_values(s.background),'global':effect_values(s.whole),'vfx_glow':effect_values(s.vfx)['glow']}


def _selection(scene):
    s=ui_settings(scene)
    return s.vfx_collection,s.layer,s.isolated_output,s.capture_mode,s.frame_start,s.frame_end,s.frame_step,s.background_response,s.background_response_ev if s.background_response else None


def response_status(config):
    ref=config.get('inputs',{}).get('EXPOSED_FULL')
    if not ref:return ''
    from building_creator.core.compositing import uses_exposure_response
    ev=str(ref['background_response_ev'])
    return ('실제 배경 응답 '+ev+' EV 사용' if uses_exposure_response(config) else '측정 '+ev+' EV 보관 · 현재 효과는 기존 분리 합성')


def external_glow(scene):
    if scene.get('bc_compositor_original_set'):
        import json
        if not json.loads(scene['bc_compositor_original_flags'])['use_compositing']:return False
    elif not scene.render.use_compositing:return False
    tree=scene.get('bc_compositor_original') if scene.get('bc_compositor_original_set') else scene.compositing_node_group
    if tree is None:return False
    out=next((n for n in tree.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output and not n.mute),None)
    image=out.inputs.get('Image') if out else None
    if out and image is None:
        colors=[s for s in out.inputs if s.type=='RGBA' and not s.is_unavailable]
        if len(colors)==1:image=colors[0]
    if image is None:return False
    pending=[(image,())];seen=set();links={}
    while pending:
        socket,parents=pending.pop()
        key=socket.as_pointer(),tuple(n.as_pointer() for n in parents)
        if key in seen or socket.is_unavailable:continue
        seen.add(key)
        node=socket.node
        if not socket.is_output:
            graph=node.id_data
            if graph not in links:
                incoming={}
                for link in graph.links:
                    if link.is_valid and not link.is_muted:
                        incoming.setdefault(link.to_socket.as_pointer(),[]).append(link.from_socket)
                links[graph]=incoming
            pending.extend((s,parents) for s in links[graph].get(socket.as_pointer(),()))
        elif node.mute:
            pending.extend((link.from_socket,parents) for link in node.internal_links if link.to_socket==socket)
        elif node.type=='GLARE':
            strength=node.inputs.get('Strength')
            if socket.identifier in ('Image','Glare') and (strength is None or strength.is_linked or strength.default_value>0):return True
            if socket.identifier!='Glare':pending.append((node.inputs['Image'],parents))
        elif node.bl_idname=='ShaderNodeMix' and node.data_type=='RGBA' and node.blend_type=='MIX':
            factor=next(s for s in node.inputs if s.identifier=='Factor_Float')
            inputs=[s for s in node.inputs if not s.is_unavailable]
            if not factor.is_linked and factor.default_value in (0.,1.):
                selected='B_Color' if factor.default_value else 'A_Color'
                inputs=[s for s in inputs if s.identifier==selected]
            pending.extend((s,parents) for s in inputs if s.is_linked)
        elif node.type=='GROUP':
            child=node.node_tree
            if child and all(n.node_tree!=child for n in parents):
                active=next((n for n in child.nodes if n.type=='GROUP_OUTPUT' and n.is_active_output and not n.mute),None)
                if active:pending.extend((s,(*parents,node)) for s in active.inputs if s.identifier==socket.identifier)
        elif node.type=='GROUP_INPUT':
            if parents:pending.extend((s,parents[:-1]) for s in parents[-1].inputs if s.identifier==socket.identifier)
        else:pending.extend((s,parents) for s in node.inputs if s.is_linked)
    return False


def load_controls(scene):
    doc=load_look(scene);c=doc.data['compositing'] if doc and doc.data['version'] in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0') else defaults();s=ui_settings(scene)
    s.preset=c['preset'];s.preview_scale=c['preview_scale'];assign_effects(s.background,c['background']);assign_effects(s.whole,c['global']);assign_glow(s.vfx,c['vfx_glow']);source=scene.get('bc_compositor_vfx_collection')
    if source is not None:s.vfx_collection=source
    s.layer=c.get('capture',{}).get('layer',scene.view_layers[0].name);s.isolated_output=bool(c.get('prepared_tail'))
    measured=c.get('inputs',{}).get('EXPOSED_FULL',{}).get('background_response_ev');s.background_response=measured is not None
    if measured is not None:s.background_response_ev=measured
    from building_creator.core.compositor_sequence import is_sequence
    s.capture_mode='RANGE' if is_sequence(c) else 'FRAME'
    if is_sequence(c):
        sequence=c['sequence'];s.isolated_output=True;s.frame_start=sequence['start'];s.frame_end=sequence['end'];s.frame_step=sequence['step'];s.preview_frame=sequence['start']


def load_preset(scene):
    s=ui_settings(scene);c=preset(s.preset,external_glow=external_glow(scene));assign_effects(s.background,c['background']);assign_effects(s.whole,c['global']);assign_glow(s.vfx,c['vfx_glow'])


def start(scene):
    _not_exporting()
    s=ui_settings(scene)
    if s.background_response and s.capture_mode=='RANGE':raise ValueError('배경 응답 측정은 현재 고정 프레임만 지원합니다. 범위 캡처 전에 측정을 해제하세요.')
    from building_creator.blender.compositor_capture import response_ev
    measured_ev=response_ev(s.background_response_ev) if s.background_response else None
    cancel(scene);s=ui_settings(scene)
    if s.vfx_collection is None:raise ValueError('실제 VFX 컬렉션을 명시적으로 선택하세요. 배경은 해당 VFX를 제외한 현재 장면입니다.')
    layer=scene.view_layers.get(s.layer)
    if layer is None:raise ValueError('실제 렌더 레이어를 명시적으로 선택하세요.')
    old=load_look(scene)
    if old and old.read_only:raise ValueError('지원하지 않는 새 SceneLook은 읽기 전용입니다.')
    if old and reconcile(old.plan(),PreviewAdapter(scene).bindings(old.building_id)):raise ValueError('기존 SceneLook의 직접 수정·누락을 먼저 보존하세요.')
    from building_creator.core.compositor_sequence import is_sequence
    existing_isolated=bool(old and (old.data.get('compositing',{}).get('prepared_tail') or is_sequence(old.data.get('compositing',{}))))
    if scene.get('bc_compositor_original_set') and existing_isolated!=s.isolated_output:raise ValueError('기존 합성을 먼저 복원한 뒤 출력 모드를 바꾸세요.')
    source_set=scene.get('bc_compositor_source_set') if scene.get('bc_compositor_vfx_collection')==s.vfx_collection else None;source_set=source_set or new_id('cset');base=old or SceneLookDocument()
    if s.capture_mode=='RANGE':
        if not s.isolated_output:raise ValueError('범위 캡처에는 독립 결과 장면을 명시적으로 선택하세요.')
        from building_creator.blender.compositor_batch import Batch
        output=old.data.get('compositing',{}).get('capture',{}).get('output_scene_id') if old else None
        job=Batch(scene,s.vfx_collection,layer,s.frame_start,s.frame_end,s.frame_step,source_set,output or stable_id('cscene',base.building_id,'COMPOSITION'))
    else:job=Capture(scene,s.vfx_collection,layer,isolated=s.isolated_output,tree_id=stable_id('ctail',source_set,'FINAL_PROVIDER_TAIL'),background_response_ev=measured_ev)
    d={'scene':scene,'job':job,'base':base,'old':old,'refs':None,'receipt':None,'source_set_id':source_set,'selection':_selection(scene),'raw':scene.get(DOCUMENT)};_captures[scene.as_pointer()]=d;s.message='분리 렌더 · '+('범위 '+str(s.frame_start)+'–'+str(s.frame_end) if s.capture_mode=='RANGE' else '현재 프레임')+' · 보조 장면 입력 '+str(len(job.tail_sources))+'개 · 원본 시간/문서 유지';s.recovery_path='';return d


def finish(scene):
    d=_captures.get(scene.as_pointer())
    if not d:raise ValueError('진행 중인 분리 캡처가 없습니다.')
    if _selection(scene)!=d['selection']:raise ValueError('캡처 중 VFX/레이어/출력/범위 선택이 달라졌습니다. 다시 선택하세요.')
    d['refs'],d['receipt']=d['job'].result();return preview(scene)


def _restore_preview(scene):
    from building_creator.blender.compositor_viewer import close_owned
    close_owned(scene)
    d=_drafts.get(scene.as_pointer())
    if not d:return
    if scene.get(DOCUMENT)!=d['raw']:raise ValueError('미리보기 중 권위 SceneLook 문서가 외부에서 변경됐습니다. 두 문서를 먼저 보존하세요.')
    edited=False
    try:verify_look(d,files=False)
    except (ValueError,TypeError,KeyError,ReferenceError):edited=True
    with runtime.MutationGuard():d['adapter'].restore(d['snapshot'],None,preserve_edits=edited)
    _drafts.pop(scene.as_pointer())
    return edited


def preview(scene):
    d=_captures.get(scene.as_pointer())
    if not d:return controls_preview(scene)
    if _selection(scene)!=d['selection']:raise ValueError('캡처 입력/배경 응답 EV 선택이 달라졌습니다. 다시 캡처하세요.')
    if d['refs'] is None:raise ValueError('원본 프레임 분리 캡처를 먼저 완료하세요.')
    if _restore_preview(scene):raise ValueError('직접 수정한 미리보기를 bc_compositor_recovered_*로 보존했습니다. 새 캡처부터 시작하세요.')
    d['job'].unchanged();c=_controls(scene);receipt=d['receipt']
    from building_creator.blender.compositor_batch import Batch
    series=isinstance(d['job'],Batch)
    if series:
        from building_creator.core.compositor_sequence import assemble
        base=defaults();base.update(c,external_glow=external_glow(scene))
        job=d['job'];settings=assemble(base,job.start,job.end,job.step,d['refs'],source_set_id=d['source_set_id'],source_frame=job.source_frame,source_subframe=job.source_subframe,frame_rate=job.frame_rate)
        tails=[]
    else:
        capture={'version':1,'mode':'FIXED_FRAME','source_set_id':d['source_set_id'],'engine':receipt['engine'],'layer':receipt['layer'],'frame':receipt['frame'],'subframe':receipt['subframe']}
        tails=[{**item,'source_id':stable_id('csrc',d['source_set_id'],canonical_json(item['node_path']))} for item in d['job'].tail_inputs]
        settings={**c,'enabled':True,'mode':'SEPARATED','inputs':d['refs'],'tail_inputs':tails,'capture':capture,'external_glow':external_glow(scene),'sequence':{}}
        if d['selection'][2]:
            capture.update(version=2,output='ISOLATED',output_scene_id=stable_id('cscene',d['base'].building_id,'COMPOSITION'),size=receipt['size']);settings['prepared_tail']=d['job'].prepared['reference'];settings['tail_inputs']=[]
        else:settings['prepared_tail']={}
    doc=d['base'].composite(settings,lighting_active=lighting_enabled(d['old']));plan=doc.plan();previous=d['old'].plan() if d['old'] else None;adapter=PreviewAdapter(scene);adapter.compositor.selected_source=d['selection'][0]
    adapter.compositor.selected_tail_sources={item['source_id']:source['scene'] for item,source in zip(tails,d['job'].tail_sources)}
    if series:adapter.compositor.selected_frames=d['job'].prepared_frames
    elif d['selection'][2]:adapter.compositor.selected_prepared=d['job'].prepared['root']
    original_signature=adapter.snapshot_signature(doc.building_id)
    with runtime.MutationGuard():BuildingTransaction(adapter,runtime.diagnostics()).execute(doc,previous,plan,PlanDiffService().diff(previous,plan),runtime.diagnostics().operation())
    draft={'scene':scene,'adapter':adapter,'snapshot':adapter.saved,'doc':doc,'plan':plan,'signature':adapter.snapshot_signature(doc.building_id),'source_signature':adapter.source_signature(),'original_signature':original_signature,'raw':scene.get(DOCUMENT),'inputs':canonical_json(c)};_drafts[scene.as_pointer()]=draft
    d['job'].unchanged(compositor=adapter.saved['compositor']);message=('범위 '+str(receipt['frame_count'])+'개 프레임' if series else '프레임 '+str(receipt['frame']))+' 실제 합성 미리보기 · 확정 전 문서 유지'
    auxiliary=receipt.get('auxiliary_scene_renders',0)
    message+='\n장면 '+str(receipt['scene_renders']-auxiliary)+'회 + 보조 '+str(auxiliary)+'회 + 합성 '+str(receipt['compositor_renders'])+'회 · 입력 '+str(round(receipt['payload_bytes']/1048576,2))+'MiB'
    status=response_status(doc.data['compositing'])
    if status:message+='\n'+status
    if settings['external_glow'] and (settings['vfx_glow']['enabled'] or any(settings[scope]['glow']['enabled'] for scope in ('background','global'))):message+='\n기존 후속 발광과 추가 발광이 함께 켜져 있습니다. 중복 번짐을 확인하세요.'
    if settings['global']['paint']['enabled']:message+='\n전체 화면 회화 효과가 VFX에도 적용됩니다.'
    ui_settings(scene).message=message;return draft


def confirm(scene):
    d=_drafts.get(scene.as_pointer());capture=_captures.get(scene.as_pointer())
    if d and d.get('kind')=='FRAME':raise ValueError('범위의 프레임 미리보기는 저장된 범위 문서를 교체하지 않습니다. 미리보기를 닫거나 렌더하세요.')
    if d and d.get('kind')=='CONTROLS':
        if canonical_json(_controls(scene))!=d['inputs'] or _selection(scene)!=d['selection']:raise ValueError('효과/입력 선택이 달라졌습니다. 미리보기를 갱신하세요.')
        from building_creator.blender.compositor_viewer import close_owned
        close_owned(scene)
        verify_look(d)
        with runtime.MutationGuard():d['adapter'].finalize(d['doc'],d['plan'])
        _drafts.pop(scene.as_pointer());ui_settings(scene).message='효과 확정 · 저장된 분리 입력 재사용 · Undo/Redo 가능';return d['doc']
    if not d or not capture:raise ValueError('합성 미리보기를 먼저 완료하세요.')
    if canonical_json(_controls(scene))!=d['inputs']:raise ValueError('효과 입력이 달라졌습니다. 변경 미리보기를 갱신하세요.')
    if _selection(scene)!=capture['selection']:raise ValueError('VFX/레이어/출력/범위 선택이 달라졌습니다.')
    from building_creator.blender.compositor_viewer import close_owned
    close_owned(scene)
    verify_look(d,files=False);capture['job'].unchanged(compositor=d['snapshot']['compositor'])
    with runtime.MutationGuard():d['adapter'].finalize(d['doc'],d['plan'])
    _drafts.pop(scene.as_pointer());_captures.pop(scene.as_pointer());capture['job'].discard_images();capture['job'].cleanup();ui_settings(scene).message='현재 프레임 합성 확정 · 원래 World/컴포지터 보존 · Undo/Redo 가능';return d['doc']


def cancel(scene):
    from building_creator.blender.compositor_export import cancel as cancel_export
    cancel_export(scene)
    edited=_restore_preview(scene);d=_captures.pop(scene.as_pointer(),None)
    if d:
        d['job'].cancel();d['job'].cleanup()
    ui_settings(scene).message='분리 캡처/합성 취소 · 원래 문서와 컴포지터 복원'+(' · 직접 수정은 복구 참조로 보존' if edited else '')


def restore(scene):
    cancel(scene);old=load_look(scene)
    if not old or old.data['version'] not in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0') or not old.data['compositing']['enabled']:raise ValueError('해제할 적용 합성이 없습니다.')
    doc=old.composite({'enabled':False},lighting_active=lighting_enabled(old));plan=doc.plan();before=old.plan()
    from building_creator.blender.adapters.scene_look import SceneLookAdapter
    with runtime.MutationGuard():BuildingTransaction(SceneLookAdapter(scene),runtime.diagnostics()).execute(doc,before,plan,PlanDiffService().diff(before,plan),runtime.diagnostics().operation())
    return doc


def cancel_all():
    from building_creator.blender.compositor_export import cancel_all as cancel_exports
    cancel_exports()
    scenes={key:d['scene'] for key,d in {**_captures,**_drafts}.items()}
    for scene in scenes.values():cancel(scene)
    from building_creator.blender.compositor_viewer import close_all
    close_all()


def _saved_preview(scene,old,doc,kind):
    from building_creator.blender.compositor_output import target
    source=target(scene).compositing_node_group;adapter=PreviewAdapter(scene);adapter.compositor.selected_source=scene.get('bc_compositor_vfx_collection')
    from building_creator.core.compositor_sequence import is_sequence
    if is_sequence(doc.data['compositing']):
        from building_creator.blender.compositor_series import frame_sources
        adapter.compositor.selected_frames=frame_sources(source)
    else:
        c=doc.data['compositing'];marker=c.get('capture',{}).get('sequence_frame')
        if marker:
            from building_creator.blender.compositor_series import frame_sources
            adapter.compositor.selected_prepared=frame_sources(source)[marker['frame']]
        elif c.get('prepared_tail'):adapter.compositor.selected_prepared=source.get('bc_compositor_prepared_source')
    plan=doc.plan();previous=old.plan();original=adapter.snapshot_signature(doc.building_id)
    with runtime.MutationGuard():BuildingTransaction(adapter,runtime.diagnostics()).execute(doc,previous,plan,PlanDiffService().diff(previous,plan),runtime.diagnostics().operation())
    draft={'kind':kind,'scene':scene,'adapter':adapter,'snapshot':adapter.saved,'doc':doc,'old':old,'plan':plan,'signature':adapter.snapshot_signature(doc.building_id),'source_signature':adapter.source_signature(),'original_signature':original,'raw':scene.get(DOCUMENT),'inputs':canonical_json(_controls(scene)),'selection':_selection(scene)}
    _drafts[scene.as_pointer()]=draft;return draft


def controls_preview(scene):
    _not_exporting()
    if _restore_preview(scene):raise ValueError('직접 수정한 미리보기를 복구 참조로 보존했습니다.')
    old=load_look(scene)
    if old is None or old.read_only or not old.data.get('compositing',{}).get('enabled'):raise ValueError('저장된 실제 분리 입력을 먼저 확정하세요.')
    if reconcile(old.plan(),PreviewAdapter(scene).bindings(old.building_id)):raise ValueError('저장된 입력/결과의 직접 수정·누락을 먼저 보존하세요.')
    s=ui_settings(scene);c=old.data['compositing'];capture=c.get('capture',{})
    from building_creator.core.compositor_sequence import is_sequence
    expected_mode='RANGE' if is_sequence(c) else 'FRAME'
    if capture and (s.vfx_collection!=scene.get('bc_compositor_vfx_collection') or s.layer!=capture['layer'] or s.capture_mode!=expected_mode or s.isolated_output!=bool(c.get('prepared_tail') or is_sequence(c))):raise ValueError('저장된 VFX/레이어/범위 선택이 다릅니다. 입력 변경에는 다시 캡처하세요.')
    if is_sequence(c) and (s.frame_start,s.frame_end,s.frame_step)!=(c['sequence']['start'],c['sequence']['end'],c['sequence']['step']):raise ValueError('프레임 범위 변경에는 새 캡처가 필요합니다.')
    measured=c.get('inputs',{}).get('EXPOSED_FULL',{}).get('background_response_ev')
    selected=s.background_response_ev if s.background_response else None
    if (selected is None)!=(measured is None) or (selected is not None and not math.isclose(selected,measured,rel_tol=0.0,abs_tol=1e-5)):raise ValueError('배경 응답 측정 선택/EV 변경에는 새 캡처가 필요합니다.')
    doc=old.composite({**_controls(scene),'external_glow':external_glow(scene)},lighting_active=lighting_enabled(old));draft=_saved_preview(scene,old,doc,'CONTROLS')
    ui_settings(scene).message='저장된 분리 입력으로 효과 미리보기 · 재캡처 없음 · 확정 전 문서 유지'
    status=response_status(doc.data['compositing'])
    if status:ui_settings(scene).message+='\n'+status
    return draft


def preview_frame(scene,frame):
    _not_exporting()
    if scene.as_pointer() in _captures:raise ValueError('새 캡처의 확정/취소를 먼저 마무리하세요.')
    if _restore_preview(scene):raise ValueError('직접 수정한 미리보기를 복구 참조로 보존했습니다.')
    old=load_look(scene)
    from building_creator.core.compositor_sequence import is_sequence,frame_config
    if not old or old.read_only or not is_sequence(old.data['compositing']):raise ValueError('확정한 프레임 범위가 필요합니다.')
    if reconcile(old.plan(),PreviewAdapter(scene).bindings(old.building_id)):raise ValueError('범위 입력의 직접 수정·누락을 먼저 보존하세요.')
    fixed=frame_config(old.data['compositing'],frame);doc=old.edited(lambda d:d.update(compositing=fixed));draft=_saved_preview(scene,old,doc,'FRAME')
    ui_settings(scene).message='캡처 프레임 '+str(frame)+' 미리보기 · 원본 시간/범위 문서 유지 · Esc로 복원';return draft


def _not_exporting():
    from building_creator.blender.compositor_export import active
    if active():raise ValueError('시퀀스 출력의 완료/취소를 먼저 마무리하세요.')
