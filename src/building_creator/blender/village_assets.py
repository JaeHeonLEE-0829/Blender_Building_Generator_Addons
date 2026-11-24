"""Capture exact existing asset inputs, preserving source IDs and native data."""
from building_creator.application.commands import village_assets as portable
from building_creator.application.services.building import BuildingService
from building_creator.assets import AssetRegistry
from building_creator.blender.adapters.assets import registry,source_snapshots
from building_creator.blender.adapters.execution import load_plan,main_thread
from building_creator.blender import runtime


def capture(blueprints):
    main_thread();live=registry();result={}
    for bid,bp in blueprints.items():
        data=bp.to_dict();bindings=data['asset_bindings']
        if not bindings:result[bid]=bp;continue
        previous=load_plan(bid)
        if previous is None:raise ValueError('사용자 에셋 건물의 실제 계획이 없습니다: '+bid)
        frozen=data.get('extensions',{}).get(portable.KEY)
        if frozen is not None:
            if frozen.get('version') not in portable.SUPPORTED:raise ValueError('새 버전 복사 에셋을 자동 변환하지 않습니다: '+bid)
            records=frozen['records'];assets,snapshots=portable.inputs(records,live)
        else:
            chosen={}
            for cid in bindings:
                component=previous.component_index.get(cid);binding=component.geometry_value('asset_binding') if component else None
                if not binding:raise ValueError('실제 선택 에셋 버전 기록이 없습니다: '+cid)
                chosen[cid]=binding
            assets=AssetRegistry()
            for binding in chosen.values():assets.register(live.get(binding['asset_id'],binding['asset_version']),owner='capture')
            snapshots=source_snapshots(assets);records=[]
            for asset in assets.all():
                doc=asset.to_dict();key=(doc['asset_id'],doc['version']);geometry=doc.get('extensions',{}).get('org.buildingcreator.geometry') or snapshots.get(key)
                if geometry is None or 'error' in geometry:raise ValueError('사용자 에셋 원본을 읽을 수 없습니다. 다른 소스로 대체하지 않습니다: '+'@'.join(key))
                records.append(portable.record(asset,geometry))
        _,actual,_=BuildingService(None,runtime.diagnostics(),assets=assets,asset_realizations=snapshots).prepare(bp)
        old=previous.component_index;changed=[c.component_id for c in actual.components if c.component_id not in old or c.hash!=old[c.component_id].hash]
        changed.extend(set(old)-set(actual.component_index))
        if changed:raise ValueError('원본 변경·보호 형상의 복사 재생성이 실제 계획과 다릅니다. 기존 파일을 유지하고 먼저 명시적으로 보존하세요: '+', '.join(sorted(set(changed))))
        result[bid]=bp if frozen is not None else portable.attach(bp,records,chosen)
    return result
