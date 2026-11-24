import bpy
from building_creator.blender.display_environment import load_environment, display_panel
from building_creator.ui.panels.parcel_layout import wrap
@display_panel
class BC_PT_road_junctions(bpy.types.Panel):
    bl_label='도로 연결 · T자·십자';bl_idname='BC_PT_road_junctions';bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='Building Creator';bl_order=-13
    @classmethod
    def poll(cls,c):return load_environment(c.scene) is not None
    def draw(self,c):
        s=c.scene.bc_environment;col=self.layout.column();col.enabled=not s.busy;col.prop(s,'junction_selection')
        if not s.junction_id:
            for key in ('junction_kind','junction_region','junction_road_a','junction_segment_a','junction_road_b','junction_segment_b'):col.prop(s,key)
            if s.junction_kind=='T':col.prop(s,'junction_point_b')
        col.operator('building_creator.road_junction',text='선택 도로·교차로 값 읽기').action='LOAD'
        col.prop(s,'junction_height')
        row=col.row();row.prop(s,'junction_width_a');row.prop(s,'junction_walk_a')
        row=col.row();row.prop(s,'junction_width_b');row.prop(s,'junction_walk_b')
        col.prop(s,'junction_coedit_crossings')
        col.operator('building_creator.road_junction',text='교차로 연결·편집 미리보기',icon='HIDE_OFF').action='PREVIEW'
        from building_creator.operators.road_junctions import _drafts
        p=_drafts.get(c.scene.as_pointer())
        if p:
            row=col.row(align=True);button=row.row();button.enabled=not p['blocked'];button.operator('building_creator.road_junction',text='교차로 확정',icon='CHECKMARK').action='APPLY';row.operator('building_creator.road_junction',text='교차로 취소',icon='X').action='CANCEL'
            r=p['report'];box=col.box();wrap(box,('차단' if p['blocked'] else '확정 가능')+' · '+r['junction_id'],c.region.width)
            wrap(box,'영향 도로망 · '+', '.join(r['road_ids']),c.region.width)
            for key in r.get('junction_ids',[r['junction_id']]):
                value=r.get('after_junctions',{}).get(key,r['after_junction']);wrap(box,'연결 교차로 · '+key+' · 높이 '+str(value['center'][2]),c.region.width)
            wrap(box,'접합 '+str(r['after_junction']['center'])+' · 원본 파랑 / 결과 주황 / 차단 빨강',c.region.width)
            for ref in r['references']:wrap(box,'보존 참조 · '+str(ref),c.region.width)
            for change in r.get('crossing_changes',[]):
                wrap(box,'공동 편집 대상 · '+change['junction_id']+' / '+change['crossing_id']+' · '+str(change['road_id'])+' / '+str(change['segment_id']),c.region.width)
                a=change['before']['junction_binding'];b=(change['after'] or {}).get('junction_binding')
                wrap(box,'횡단보도 기존 접합 '+str(a.get('center'))+' → '+str(b.get('center') if b else '차단')+' · 치수·방향·자산·ID 유지',c.region.width)
                if b:
                    for old,new in zip(a['members'],b['members']):wrap(box,old['road_id']+' · 도로/보도 '+str((old['width'],old['sidewalk']))+' → '+str((new['width'],new['sidewalk'])),c.region.width)
            for change in r.get('ground_changes',[]):wrap(box,'지면 변경 · '+change['semantic']+' · '+str(change['vertices'])+' 정점',c.region.width)
            for reason in r['reasons']:wrap(box,reason,c.region.width)
        wrap(col,'90° 직교 · 같은 구역/지면/소유 프레임 · 복수 교차부 사이 여유 ≥1m / 경사 ≤10%',c.region.width)
        if s.message:wrap(col,s.message,c.region.width)
