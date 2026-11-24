"""Live copied lighting preview with a retained transaction rollback boundary."""
import bpy
from building_creator.blender.adapters.scene_look import SceneLookAdapter,load_look,world_facts,source_world_facts,sun_facts,source_binding,DOCUMENT,MANAGED
from building_creator.blender import runtime
from building_creator.core.scene_look import SceneLookDocument,lighting_enabled
from building_creator.core.contracts.generation import PlanDiffService
from building_creator.core.values import digest
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.validation.reconciliation import reconcile

FIELDS=('look_mode','look_hdri','look_strength','look_rotation','look_color','look_sun_enabled','look_sun_energy','look_sun_angle','look_sun_rotation','look_accept_source','look_preset_path','look_preset_hash')
_drafts={}

def inputs(scene):
    s=scene.bc_environment
    return tuple(tuple(getattr(s,k)) if k in ('look_color','look_sun_rotation') else getattr(s,k) for k in FIELDS)

def desired(scene):
    old=load_look(scene);base=old or SceneLookDocument();s=scene.bc_environment
    if base.read_only:raise ValueError('새 조명 형식은 읽기 전용입니다.')
    if old and old.data['version'] in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0') and old.data['compositing']['enabled']:raise ValueError('현재 합성은 캡처한 프레임입니다. 원래 컴포지터를 복원한 뒤 조명을 바꾸고 다시 캡처하세요.')
    if s.look_mode=='RESTORE':
        if not lighting_enabled(old):raise ValueError('복원할 적용 조명이 없습니다.')
        return old,old.restore_lighting()
    if s.look_preset_path:
        from building_creator.blender.persistence import lighting_presets
        from building_creator.core.lighting_presets import BINDING,known_binding
        preset=lighting_presets.read(s.look_preset_path)
        if preset.hash!=s.look_preset_hash:raise ValueError('불러온 조명 프리셋이 변경됐습니다. 명시적으로 다시 선택하세요.')
        resolved=lighting_presets.resolve_hdri(preset,s.look_preset_path);base=preset.apply(base,resolved_hdri=resolved if resolved else None)
        def bind(d):
            prior=d['extensions'].get(BINDING)
            if prior is not None and not known_binding(prior):raise ValueError('미지 조명 프리셋 참조를 덮어쓰지 않습니다.')
            d['extensions'][BINDING]={'version':1,'preset_id':preset.data['preset_id'],'hash':preset.hash}
        base=base.edited(bind)
    values={'preset':s.look_mode,'hdri':bpy.path.abspath(s.look_hdri) if s.look_mode=='HDRI' else '','rotation':s.look_rotation,'strength':s.look_strength,'color':list(s.look_color),'sun_enabled':s.look_sun_enabled,'sun_energy':s.look_sun_energy,'sun_angle':s.look_sun_angle,'sun_rotation':list(s.look_sun_rotation),'hdri_source':None}
    if values['hdri']:
        values['hdri_source']=source_binding(values['hdri']);prior=base.data['lighting']
        if prior.get('hdri')==values['hdri'] and prior.get('hdri_source') and prior['hdri_source']!=values['hdri_source'] and not s.look_accept_source:raise ValueError('동일 HDRI 경로의 원본이 변경됐습니다. 파일을 다시 선택하거나 원본 변경 수락을 명시하세요.')
    doc=base.controls(values)
    if old:
        before=dict(old.data);after=dict(doc.data);before.pop('revision',None);after.pop('revision',None)
        if before==after:raise ValueError('조명 변경이 없습니다.')
    return old,doc

def load_controls(scene,mode=None):
    s=scene.bc_environment;doc=load_look(scene) or SceneLookDocument()
    if mode in ('DAY','NIGHT'):doc=doc.preset(mode)
    light=doc.data['lighting'];s.look_mode=mode or ('HDRI' if light['hdri'] else light.get('preset','DAY'));s.look_hdri=light['hdri'];s.look_strength=light['strength'];s.look_rotation=light['rotation'];s.look_color=light['color'];s.look_sun_enabled=light.get('sun_enabled',True);s.look_sun_energy=light['sun_energy'];s.look_sun_angle=light['sun_angle'];s.look_sun_rotation=light['sun_rotation'];s.look_accept_source=False
    s.look_preset_path='';s.look_preset_hash=''

def load_preset(scene,path,expected_hash=''):
    if scene.as_pointer() in _drafts:raise ValueError('기존 조명 미리보기를 먼저 확정하거나 취소하세요.')
    from building_creator.blender.persistence import lighting_presets
    from pathlib import Path
    preset=lighting_presets.read(path)
    if preset.read_only or (expected_hash and preset.hash!=expected_hash):raise ValueError('조명 프리셋이 변경됐거나 지원하지 않는 새 형식입니다. 목록을 갱신하세요.')
    resolved=lighting_presets.resolve_hdri(preset,path);light=preset.data['look']['lighting'];s=scene.bc_environment;s.look_mode='HDRI' if light['hdri'] else light.get('preset','COLOR');s.look_hdri=resolved;s.look_strength=light['strength'];s.look_rotation=light['rotation'];s.look_color=light['color'];s.look_sun_enabled=light.get('sun_enabled',True);s.look_sun_energy=light['sun_energy'];s.look_sun_angle=light['sun_angle'];s.look_sun_rotation=light['sun_rotation'];s.look_accept_source=False;s.look_preset_path=str(Path(path).resolve());s.look_preset_hash=preset.hash;s.message='조명 프리셋 입력 읽기: '+preset.data['name']+' · 실제 미리보기 후 확정/취소';return preset

class PreviewAdapter(SceneLookAdapter):
    """The previous sun object is retained; preview edits use a separate object.

    Python references are not a second lighting authority. Only the desired
    SceneLookDocument is persisted by explicit confirmation.
    """
    def snapshot(self,owner):
        saved=super().snapshot(owner);self.preview_sun=None;self.replaced_sun=None;self.visibility=None;return saved
    def sun(self,owner):
        return self.preview_sun if getattr(self,'preview_sun',None) else super().sun(owner)
    def apply(self,change,context):
        g=(change.after or change.before).payload['geometry']
        if g['kind']=='LOOK_SUN' and change.kind!='CREATE':
            original=super().sun(self.owner)
            if original and self.replaced_sun is None:
                if original.children or any(original in sc.objects[:] for sc in bpy.data.scenes if sc!=self.scene):raise ValueError('기존 태양의 사용자 부착물/다른 장면 연결을 먼저 보존하세요: '+original.name)
                if change.kind!='DELETE':
                    clone=original.copy();self.created_objects.append(clone);self.scene.collection.objects.link(clone);self.preview_sun=clone
                self.replaced_sun=original;self.visibility=(original.hide_viewport,original.hide_render);original['bc_look_preview_retained']=True;original.hide_viewport=True;original.hide_render=True
        # DELETE guard must observe the original pre-preview visibility.
        if g['kind']=='LOOK_SUN' and change.kind=='DELETE' and self.replaced_sun:
            self.pending_delete=self.replaced_sun;return
        super().apply(change,context)
        if g['kind']=='LOOK_SUN' and change.kind=='CREATE':self.preview_sun=self.created_objects[-1]
    def persist(self,doc,plan):pass
    def commit(self,context):pass
    def source_signature(self):
        w=self.saved['world'];sun=self.saved['sun']
        # Own temporary visibility is excluded from the source comparison.
        sf=sun_facts(sun,2) if sun else None
        if sun and self.visibility:sf['hidden'][:2]=list(self.visibility)
        from building_creator.blender.compositor_resource import tree_facts
        from building_creator.blender import compositor_output
        from building_creator.blender.compositor_capture import _pointer
        retained=self.saved['compositor']['target']
        return digest({'world':source_world_facts(w,self.owner),'sun':sf,'document':self.scene.get(DOCUMENT),'compositor_source':tree_facts(self.saved['compositor']['tree'],identity=True),
                       'retained_output':{'identity':_pointer(retained),'tree':_pointer(retained.compositing_node_group),'facts':compositor_output.facts(retained,_pointer,version=4)} if retained is not None else None})
    def restore(self,snapshot,context,*,preserve_edits=False):
        self.compositor.restore(snapshot['compositor'],preserve_edits=preserve_edits)
        # Original Sun rotation/data/properties are never written by preview.
        if preserve_edits:
            # A human may edit/replace the preview while its UI is open. Keep
            # those EXACT resources/references in explicit recovery slots;
            # cancellation must not destroy their edits or save a half-preview.
            items=[self.scene.world,*self.created_objects]
            for item in items:
                if item is None or item==snapshot['world']:continue
                i=1
                while 'bc_look_recovered_'+str(i) in self.scene:i+=1
                self.scene['bc_look_recovered_'+str(i)]=item
                if isinstance(item,bpy.types.Object):
                    item['bc_detached']=True
                    if item in self.scene.collection.objects[:]:self.scene.collection.objects.unlink(item)
        self.scene.world=snapshot['world']
        if self.replaced_sun:
            self.replaced_sun.hide_viewport,self.replaced_sun.hide_render=self.visibility
            if 'bc_look_preview_retained' in self.saved['sun_props']:self.replaced_sun['bc_look_preview_retained']=self.saved['sun_props']['bc_look_preview_retained']
            elif 'bc_look_preview_retained' in self.replaced_sun:del self.replaced_sun['bc_look_preview_retained']
        for obj in self.created_objects:
            if not preserve_edits:bpy.data.objects.remove(obj,do_unlink=True)
        from building_creator.blender.adapters.restoration import scene_property
        for k,v in ((DOCUMENT,snapshot['document']),('bc_original_world',snapshot['binding'])):scene_property(self.scene,k,v)
        for data in self.created_worlds+self.created_lights:
            if not data.users:(bpy.data.worlds if isinstance(data,bpy.types.World) else bpy.data.lights).remove(data)
        for image in self.created_images:
            if not image.users:bpy.data.images.remove(image)
        self.preview_sun=None;self.pending_delete=None
    def finalize(self,doc,plan):
        from building_creator.blender.adapters.restoration import scene_property
        before=self.scene.get(DOCUMENT)
        try:
            SceneLookAdapter.persist(self,doc,plan)
            if self.scene.get(DOCUMENT)!=doc.dumps() or reconcile(plan,self.bindings(doc.building_id)):raise ValueError('조명 확정의 문서/실체 사후 검증이 실패했습니다.')
        except Exception:
            scene_property(self.scene,DOCUMENT,before);raise
        # Confirmation adopts the preview's new native sun under the SAME
        # component ID; the retained previous object is now transaction garbage.
        if self.replaced_sun:bpy.data.objects.remove(self.replaced_sun,do_unlink=True);self.replaced_sun=None
        self.pending_delete=None
        # Base cleanup is source-local and never purges unrelated orphans.
        SceneLookAdapter.commit(self,None)

def preview(scene):
    if scene.as_pointer() in _drafts:cancel(scene)
    old,doc=desired(scene);plan=doc.plan();previous=old.plan() if old else None;adapter=PreviewAdapter(scene);original_signature=adapter.snapshot_signature(doc.building_id);source_before=None
    if old and reconcile(previous,SceneLookAdapter(scene).bindings(old.building_id)):raise ValueError('기존 조명의 실체·잠금·직접 수정·누락을 먼저 해결하세요.')
    with runtime.MutationGuard():
        BuildingTransaction(adapter,runtime.diagnostics()).execute(doc,previous,plan,PlanDiffService().diff(previous,plan),runtime.diagnostics().operation())
    source_before=adapter.source_signature();draft={'scene':scene,'adapter':adapter,'snapshot':adapter.saved,'doc':doc,'plan':plan,'inputs':inputs(scene),'signature':adapter.snapshot_signature(doc.building_id),'source_signature':source_before,'original_signature':original_signature,'raw':scene.get(DOCUMENT)};_drafts[scene.as_pointer()]=draft;return draft

def verify(draft,*,files=True):
    scene=draft['scene'];adapter=draft['adapter'];doc=draft['doc']
    if scene.get(DOCUMENT)!=draft['raw'] or adapter.snapshot_signature(doc.building_id)!=draft['signature'] or adapter.source_signature()!=draft['source_signature']:raise ValueError('미리보기 이후 조명·원본·문서가 직접 변경됐습니다. 변경을 보존하고 다시 미리보기하세요.')
    light=doc.data['lighting']
    if files and doc.data.get('active',True) and light.get('hdri_source'):
        actual=source_binding(light['hdri'])
        if any(actual[k]!=light['hdri_source'].get(k) for k in ('sha256','size')):raise ValueError('미리보기 이후 HDRI 파일이 변경됐습니다.')
    if files and doc.data.get('active',True) and scene.bc_environment.look_preset_path:
        from building_creator.blender.persistence import lighting_presets
        if lighting_presets.read(scene.bc_environment.look_preset_path).hash!=scene.bc_environment.look_preset_hash:raise ValueError('미리보기 이후 조명 프리셋이 변경됐습니다.')
    if reconcile(draft['plan'],adapter.bindings(doc.building_id)):raise ValueError('실제 조명 미리보기의 누락/직접 편집을 먼저 해결하세요.')

def confirm(scene):
    d=_drafts.get(scene.as_pointer())
    if not d:raise ValueError('조명 미리보기가 필요합니다.')
    if inputs(scene)!=d['inputs']:raise ValueError('미리보기 이후 조명 입력이 달라졌습니다.')
    verify(d)
    with runtime.MutationGuard():d['adapter'].finalize(d['doc'],d['plan'])
    _drafts.pop(scene.as_pointer());return d['doc']

def cancel(scene):
    d=_drafts.get(scene.as_pointer())
    if not d:return
    if scene.get(DOCUMENT)!=d['raw']:raise ValueError('미리보기 중 권위 조명 문서를 외부에서 변경했습니다. 두 문서와 미리보기를 보존한 상태에서 먼저 해결하세요.')
    edited=False
    try:verify(d,files=False)
    except ValueError:edited=True
    with runtime.MutationGuard():d['adapter'].restore(d['snapshot'],None,preserve_edits=edited)
    if not edited and d['adapter'].snapshot_signature(d['doc'].building_id)!=d['original_signature']:raise ValueError('조명 취소 원복 사후 검증이 실패했습니다.')
    if 'view' in d:
        space,kind,world,lights=d['view']
        try:
            if space.shading.type=='MATERIAL' and space.shading.use_scene_world and space.shading.use_scene_lights:space.shading.type=kind;space.shading.use_scene_world=world;space.shading.use_scene_lights=lights
        except ReferenceError:pass
    _drafts.pop(scene.as_pointer())
    scene.bc_environment.message='조명 취소 · 원래 World 복원'+(' · 직접 수정한 미리보기는 bc_look_recovered_* 자원으로 별도 보존' if edited else '')

def cancel_all():
    for d in tuple(_drafts.values()):cancel(d['scene'])
