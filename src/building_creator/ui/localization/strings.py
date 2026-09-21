"""Stable message keys with first-class Korean and English display text."""
STRINGS={
 'title':('Building Creator','빌딩 크리에이터'), 'profile':('Building type','건물 유형'),
 'create':('Create building','건물 생성'), 'regenerate':('Apply changes','변경 적용'),
 'preview':('Preview change counts','변경량 미리보기'), 'preview_scene':('Open preview scene','미리보기 장면 열기'),
 'detail_settings':('Detail settings','디테일 설정'), 'expert_json':('Expert JSON','전문가 JSON'),
 'health':('Run health check','상태 검사'),
 'capture':('Capture problem now','현재 문제 기록'), 'report':('Copy report','보고서 복사'),
 'bundle':('Export diagnostic bundle','진단 묶음 내보내기'), 'logs':('Open log folder','로그 폴더 열기'),
 'stage':('Authoring stage','작업 단계'), 'floors':('Floors','층수'), 'height':('Floor height (m)','층 높이 (m)'),
 'width':('Width (m)','폭 (m)'), 'depth':('Depth (m)','깊이 (m)'), 'bays':('Facade bays','입면 베이 수'),
 'seed':('Seed','시드'), 'slope':('Roof slope','지붕 경사'), 'balcony':('Balconies','발코니'),
 'vegetation':('Plant count','식재 수'), 'aging':('Surface aging','표면 노후도'), 'energy':('Light energy','조명 밝기'),
 'color':('Wall color','외벽 색상'), 'damage':('Damage layer','손상 레이어'),
 'detach':('Detach selected','선택 요소 생성 분리'), 'accept':('Accept selected edit','선택 요소 편집 수락'),
 'restore':('Restore selected','선택 요소 생성 상태 복원'), 'lock':('Toggle stage lock','단계 잠금 전환'),
 'advanced':('Detail settings','디테일 설정'), 'inspect':('Inspect selected component','선택 구성 요소 검사'),
 'export':('Export building','건물 내보내기'), 'snapshot':('Save editable snapshot','편집 가능 스냅샷 저장'),
 'search':('Search parameters','매개변수 검색'), 'favorite':('Bookmark stage','단계 즐겨찾기'),
 'assets':('Register selected asset','선택 에셋 등록'), 'none':('Create or select a managed building first.','건물을 생성하거나 관리되는 건물을 선택하세요.'),
 'help':('Parameters are applied explicitly. Preview does not change the Blueprint.','매개변수는 적용 버튼으로 반영됩니다. 미리보기는 Blueprint를 변경하지 않습니다.'),
 'SETUP':('00 Setup','00 기본 설정'),'SITE':('01 Site & footprint','01 대지와 평면'),
 'MASSING':('02 Massing & structure','02 매스와 구조'),'FACADE':('03 Facade grammar','03 입면 규칙'),
 'DOORS':('04 Entrances & doors','04 출입구와 문'),'OPENINGS':('05 Windows & openings','05 창과 개구부'),
 'EXTERIOR':('06 Exterior structures','06 외부 구조물'),'ROOF':('07 Roof & drainage','07 지붕과 배수'),
 'FIXTURES':('08 Attachments & fixtures','08 부착물과 설비'),'MEP':('09 Pipes & wires','09 배관과 배선'),
 'MATERIALS':('10 Materials & palette','10 재질과 색상'),'AGING':('11 Aging & decals','11 노후와 데칼'),
 'VEGETATION':('12 Vegetation & dressing','12 식생과 외부 장식'),'LIGHTING':('13 Lighting','13 조명'),
 'DESTRUCTION':('14 Destruction layer','14 파괴 레이어'),'FINISH':('15 Review & finish','15 검토와 마무리'),
}


def tr(key,language='KO'):
    if key in STRINGS:
        return STRINGS[key][language=='KO']
    from building_creator.application.services.extensions import localized_document
    return localized_document('localization',key,language) or key


def search(query):
    query=query.casefold().strip()
    return [key for key,values in STRINGS.items() if query in key.casefold() or any(query in v.casefold() for v in values)]
