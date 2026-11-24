"""Validate existing City edit intent; no new authority or implicit forking."""
import bpy
from building_creator.blender.adapters.city import load_city


def _references(scene,city,bid,one=None):
    rows=[]
    for target in ((scene,) if one is not None else bpy.data.scenes):
        doc=city if target==scene else load_city(target)
        if not doc:continue
        if doc.read_only:raise ValueError('공유 설계의 새 버전 도시 참조는 읽기 전용입니다: '+str(doc.data.get('city_id',target.name)))
        if bid not in doc.data.get('designs',{}):continue
        for pid,p in doc.data['placements'].items():
            if p['design_id']!=bid or (one is not None and pid!=one):continue
            owner=p.get('owner_id') if doc.data['version']=='1.2.0' else None
            rows.append(dict(city_id=doc.building_id,placement_id=pid,scene_name=target.name,scene_uid=target.session_uid,
                             village_id=owner if owner!=p.get('environment_id') else None))
    return sorted(rows,key=lambda r:(r['scene_uid'],r['city_id'],r['placement_id']))


def preview_scope(scene,city,pid,bid,mode):
    if mode not in ('ONE','ALL') or not city or city.read_only or city.data['placements'].get(pid,{}).get('design_id')!=bid or not bid:
        raise ValueError('도시 문서와 선택 배치의 설계가 일치하지 않습니다. 대상을 다시 선택하세요.')
    return dict(building_id=bid,scope=mode,placements=_references(scene,city,bid,pid if mode=='ONE' else None))


def impact_label(scope,ko=True):
    rows=scope['placements'];villages=len({(r['scene_uid'],r['village_id']) for r in rows if r['village_id']});unowned=sum(not r['village_id'] for r in rows)
    if ko:return f'영향: 마을 {villages}개 · 배치 {len(rows)}채'+(f' (마을 미소속 {unowned}채)' if unowned else '')
    return f'Affects {villages} village(s), {len(rows)} placement(s)'+(f' ({unowned} outside villages)' if unowned else '')


def require(context,bid):
    scene=context.scene
    if scene.get('bc_preview'):raise ValueError('미리보기 장면에서는 건물 원본을 편집하지 않습니다.')
    city=load_city(scene)
    references=_references(scene,city,bid)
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
