"""Validate existing City edit intent; no new authority or implicit forking."""
import bpy
from building_creator.blender.adapters.city import load_city


def require(context,bid):
    scene=context.scene
    if scene.get('bc_preview'):raise ValueError('미리보기 장면에서는 건물 원본을 편집하지 않습니다.')
    references=[]
    for target in bpy.data.scenes:
        city=load_city(target)
        if not city or bid not in city.data.get('designs',{}):continue
        if city.read_only:raise ValueError('공유 설계의 새 버전 도시 참조는 읽기 전용입니다: '+city.building_id)
        references.extend({'city_id':city.building_id,'placement_id':pid,'scene_name':target.name} for pid,p in city.data['placements'].items() if p['design_id']==bid)
    city=load_city(scene)
    if city and bid in city.data.get('designs',{}):
        settings=scene.bc_city;edit=city.data['placements'].get(settings.editing_placement);obj=context.active_object
        selected=obj.get('bc_city_placement_id') if obj and not obj.get('bc_city_preview') else None
        if scene.bc_settings.building_id!=bid or not edit or edit['design_id']!=bid or (selected and selected!=settings.editing_placement):
            raise ValueError('도시 패널에서 이 건물만/공유 설계 전체 범위를 먼저 선택하세요: '+bid)
        mode=settings.edit_scope
        if mode=='ONE' and len(references)!=1:
            raise ValueError('이 건물만 편집하려면 기존 설계 분리를 먼저 완료하세요. 공유 대상: '+', '.join(r['placement_id'] for r in references))
    elif references:
        if scene.get('bc_city_design_id')!=bid:raise ValueError('연결된 공유 설계는 선택 배치의 수정 범위 또는 명시적으로 연 원본 장면에서 편집하세요: '+bid)
        mode='ALL'
    else:mode='STANDALONE'
    return {'building_id':bid,'scope':mode,'placements':references}
