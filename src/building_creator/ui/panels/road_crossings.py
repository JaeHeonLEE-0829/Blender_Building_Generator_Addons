import bpy
from building_creator.blender.display_environment import load_environment, display_panel
@display_panel
class BC_PT_road_crossings(bpy.types.Panel):
    bl_label='도로 · 횡단보도 연결';bl_idname='BC_PT_road_crossings';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator'
    @classmethod
    def poll(cls,context):return context.region and context.region.type=='UI' and load_environment(context.scene) is not None
    def draw(self,context):
        from building_creator.operators.road_crossings import _drafts
        from building_creator.ui.panels.parcel_layout import wrap
        s=context.scene.bc_environment;e=load_environment(context.scene);col=self.layout.column();col.enabled=not s.busy and not e.read_only
        col.prop(s,'crossing_junction');col.prop(s,'crossing_action')
        if s.crossing_action!='CREATE':
            col.prop(s,'crossing_selection');col.operator('building_creator.road_crossing_edit',text='기존 연결 값 읽기').action='LOAD'
        if s.crossing_action!='REMOVE':
            for key in ('crossing_road','crossing_leg','crossing_offset','crossing_band','crossing_ramp','crossing_rule'):col.prop(s,key)
        wrap(col,'직교 T·십자 · 기존 보도 안에서만 연결 · 경사 10% 이하 · 보도 자동 확장 없음',context.region.width)
        col.operator('building_creator.road_crossing_edit',text='횡단보도 미리보기').action='PREVIEW'
        draft=_drafts.get(context.scene.as_pointer())
        if draft:
            p=draft['proposal'];r=p['report'];box=col.box();wrap(box,'교차로 '+r['junction_id']+' · 연결 '+r['crossing_id'],context.region.width)
            for label,v in (('이전',r['before']),('변경',r['after'])):
                if v:wrap(box,label+' · '+v['road_id']+' / '+v['segment_id']+' · 방향 '+str(v['leg'])+' · 위치/폭/경사 '+str([v['offset'],v['band_width'],v['ramp_length']]),context.region.width)
            wrap(box,'영향: 교차부 보도 경사·연석 개구부·흰색 도색. 유지: '+', '.join(r['fixed']),context.region.width)
            for ref in r['references']:wrap(box,'참조 · '+ref['road_id']+' / '+ref['segment_id'],context.region.width)
            for cid in r['changed_components']+r['removed_components']:wrap(box,'변경 ID · '+cid,context.region.width)
            for reason in r['reasons']:wrap(box,'차단 · '+reason,context.region.width)
            row=box.row(align=True);apply=row.row();apply.enabled=not p['blocked'];apply.operator('building_creator.road_crossing_edit',text='횡단보도 확정').action='APPLY';row.operator('building_creator.road_crossing_edit',text='횡단보도 취소').action='CANCEL'
        if s.message:wrap(self.layout,s.message,context.region.width)
