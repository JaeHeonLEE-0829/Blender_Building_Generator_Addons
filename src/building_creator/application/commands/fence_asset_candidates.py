"""Read-only fit check for an explicitly selected fence panel Asset.

This is an inspection prerequisite; it never changes a fence, a document or
the supplied asset. In particular it does not imply replacement is available.
"""
import math
from copy import deepcopy

from building_creator.application.commands.village_assets import validate
from building_creator.assets.spatial import inspect


def piece(record, part):
    if part.get('joint_style') == 'INTEGRAL':
        raise ValueError('이 패널에는 구조 기둥이 일체화되어 있습니다. 독립 기둥 연결로 변경한 뒤 자산을 교체하세요: '+part['part_id'])
    asset=validate(record).to_dict()
    role=part.get('role')
    if role not in ('PANEL','POST','END','CORNER','SWING','SLIDE') or asset.get('semantic')!='BOUNDARY.'+str(role):
        raise ValueError('기존 담장 부품과 동일한 BOUNDARY 용도의 자산을 명시적으로 선택하세요.')
    if record.get('realization',{}).get('kind')!='MESH':
        raise ValueError('실제 메시를 가진 담장 패널 자산이 필요합니다.')
    if set(record['realization'].get('material_resources',{}))!=set(record['realization'].get('materials',[])):
        raise ValueError('패널 메시의 모든 실제 재질 원본이 필요합니다.')
    projected=deepcopy(asset)
    projected.setdefault('extensions',{})['org.buildingcreator.geometry']=deepcopy(record['realization'])
    view=inspect(projected)
    reasons=[r for r in view['reasons'] if not (role=='CORNER' and r=='spatial_linear_port_direction')]
    if reasons:raise ValueError('담장 부품 공간 계약을 확인하세요: '+', '.join(reasons))
    length,height=part['length'],part['height'];bounds=view['bounds']
    if not bounds or abs(bounds[0][0])>1e-4 or abs(bounds[1][0]-length)>1e-4:
        raise ValueError('실제 패널 길이가 선택 부품과 다릅니다. 자동으로 늘이거나 자르지 않습니다: '+part['part_id'])
    if bounds[0][1]<-.1-1e-4 or bounds[1][1]>.1+1e-4 or bounds[0][2]<-1e-4 or bounds[1][2]>height+1e-4:
        raise ValueError('패널 실제 메시가 기존 보호 폭 또는 높이를 벗어납니다: '+part['part_id'])
    if role in ('SWING','SLIDE'):
        from building_creator.core.gate_asset_motion import sweep
        u=[(part['b'][i]-part['a'][i])/length for i in (0,1)];n=part['inward']
        sign=1 if -u[1]*n[0]+u[0]*n[1]>0 else -1
        sweep(record,length,role,sign)
    ports=[p for p in view['ports'] if p['type']=='BOUNDARY.CONNECT']
    if len(ports)!=2:raise ValueError('패널에는 명시적인 시작·끝 연결 포트 두 개가 필요합니다.')
    if role=='CORNER':
        context=part.get('corner_context')
        if not context:raise ValueError('코너의 양쪽 실제 접합을 확인해야 합니다: '+part['part_id'])
        targets=[(context['incoming_position'],context['incoming_direction']),([length,0,0],[1,0,0])]
        matched=[]
        for xyz,direction in targets:
            options=[p for p in ports if math.dist(p['transform']['position'],xyz)<=1e-4 and math.dist(p['direction'],direction)<=1e-4]
            if len(options)!=1:raise ValueError('코너의 실제 양쪽 경계와 연결 포트가 일치하지 않습니다: '+part['part_id'])
            matched.append(options[0])
        if matched[0]['port_id']==matched[1]['port_id']:raise ValueError('코너 양쪽은 서로 다른 포트여야 합니다: '+part['part_id'])
        start,end=matched
    else:
        start,end=sorted(ports,key=lambda p:p['transform']['position'][0])
        for p,xyz,direction in ((start,[0,0,0],[-1,0,0]),(end,[length,0,0],[1,0,0])):
            if math.dist(p['transform']['position'],xyz)>1e-4 or math.dist(p['direction'],direction)>1e-4:
                raise ValueError('패널 연결 포트는 부품 양 끝의 +X 축에 정확히 맞아야 합니다: '+part['part_id'])
    return {'record':deepcopy(record),'part_id':part['part_id'],'asset_id':asset['asset_id'],
            'version':asset['version'],'role':role,'dimensions':view['dimensions'],'bounds':bounds,
            'port_ids':[start['port_id'],end['port_id']],'size_range':view['size_range']}


def panel(record,part):
    if part.get('role')!='PANEL':raise ValueError('기존 담장 패널을 명시적으로 선택하세요.')
    return piece(record,part)
