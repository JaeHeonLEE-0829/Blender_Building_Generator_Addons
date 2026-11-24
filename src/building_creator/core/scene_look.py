"""Scene lighting/compositing authority; display transforms stay independent."""
from copy import deepcopy
import json
import math
from building_creator.core.values import new_id, stable_id, digest, canonical_json, validate_id
from building_creator.core.contracts.generation import GenerationPlan, PlannedComponent

FORMAT='org.buildingcreator.scene_look'


def lighting_enabled(document):
    return bool(document and document.data.get('active',True) and document.data.get('lighting_active',True))


class SceneLookDocument:
    def __init__(self, data=None):
        self.data=deepcopy(data) if data is not None else {
            'format':FORMAT,'version':'1.1.0','look_id':new_id('look'),'revision':0,'active':True,
            'lighting':{'preset':'DAY','hdri':'','rotation':0.,'strength':.5,'sun_energy':2.,
                        'sun_angle':.12,'sun_rotation':[.45,-.5,-.6],'sun_enabled':True,'hdri_source':None,'color':[.63,.75,.9,1.]},
            'compositing':{'enabled':False,'scope':'BACKGROUND'},'extensions':{}}
        self.read_only=self.data.get('format')!=FORMAT or self.data.get('version') not in ('1.0.0','1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0')
        if not self.read_only and self.data['version'] in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0'):
            from building_creator.core.compositing import SUPPORTED_VERSIONS,validate
            comp=self.data.get('compositing',{})
            sequence=comp.get('sequence',{})
            if comp.get('composition_version') not in (None,*SUPPORTED_VERSIONS) or comp.get('composition_version')=='1.5.0' and isinstance(sequence,dict) and sequence and sequence.get('version')!=1:self.read_only=True
            else:
                if type(self.data.get('lighting_active')) is not bool or type(self.data.get('active')) is not bool:raise ValueError('조명·합성의 독립 활성 상태가 필요합니다.')
                validate(comp)
        if not self.read_only:
            validate_id(self.building_id,'look');canonical_json(self.data)
            light=self.data['lighting']
            if light['strength']<0 or light['sun_energy']<0 or not 0<=light['sun_angle']<=math.pi:
                raise ValueError('Invalid lighting energy/angle')
            if len(light['sun_rotation'])!=3 or len(light['color'])!=4:
                raise ValueError('Invalid lighting vectors')
            scalars=[light[k] for k in ('strength','rotation','sun_energy','sun_angle')]+list(light['sun_rotation'])+list(light['color'])
            if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in scalars):raise ValueError('Lighting values must be finite numbers')
            if any(v<0 for v in light['color']) or light['color'][3]>1:raise ValueError('Invalid lighting color')
            if self.data['version'] in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0'):
                if not isinstance(light['sun_enabled'],bool):raise ValueError('Invalid independent sun switch')
                source=light['hdri_source']
                if light['hdri']:
                    if not isinstance(source,dict) or not isinstance(source.get('sha256'),str) or len(source['sha256'])!=64 or any(c not in '0123456789abcdef' for c in source['sha256']) or not isinstance(source.get('size'),int) or source['size']<=0:raise ValueError('HDRI requires an explicit verified source binding')
                elif source is not None:raise ValueError('HDRI source binding without a file')

    @property
    def building_id(self):return self.data['look_id']
    @property
    def hash(self):return digest(self.data)
    def dumps(self):return canonical_json(self.data)
    @classmethod
    def loads(cls,text):return cls(json.loads(text))
    def edited(self,change):
        if self.read_only:raise ValueError('Newer scene look is read-only')
        d=deepcopy(self.data);change(d);d['revision']+=1
        return SceneLookDocument(d)
    def controls(self,lighting,*,active=True):
        """Explicit authoring upgrades1.0; reading never inserts new fields."""
        def change(d):
            if d['version'] in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0'):d['lighting_active']=active;d['active']=bool(active or d['compositing']['enabled'])
            else:d['version']='1.1.0';d['active']=active
            d['lighting'].setdefault('sun_enabled',True);d['lighting'].setdefault('hdri_source',None);d['lighting'].update(deepcopy(lighting))
        return self.edited(change)

    def composite(self,settings,*,lighting_active):
        """Explicit authoring only; reading1.0/1.1 never upgrades their bytes.

        The boundary must say whether lighting is already realized. Adding
        compositing to a user's unowned World must not install default lighting.
        """
        from building_creator.core.compositing import defaults,validate,EXPOSURE_VERSION,VERSION,SUPPORTED_VERSIONS
        if type(lighting_active) is not bool:raise ValueError('기존 조명 적용 여부를 명시하세요.')
        def merge(target,values):
            previous_version = target.get('composition_version')
            for k,v in values.items():
                if k=='capture' and isinstance(v,dict):
                    previous=target.get(k,{})
                    if previous and ('version' in v and v['version']!=previous.get('version') or 'mode' in v and v['mode']!=previous.get('mode')):
                        known={'version','mode','source_set_id','engine','layer','frame','subframe','output','output_scene_id','size','source_frame','source_subframe','sequence_frame','frame_rate'}
                        if any(key not in v or v[key]!=item for key,item in previous.items() if key not in known):raise ValueError('캡처 방식 변경 전에 미지 데이터를 보존하세요.')
                        marker=previous.get('sequence_frame',{})
                        if isinstance(marker,dict) and set(marker)-{'version','source_set_id','frame'} and marker!=v.get('sequence_frame'):raise ValueError('파생 프레임의 미지 데이터를 먼저 보존하세요.')
                        target[k]=deepcopy(v);continue
                if k=='sequence':
                    previous=target.get(k,{})
                    known={'version','start','end','step','frame_rate','frames','extensions'}
                    row_keys={'frame','source_set_id','inputs','prepared_tail','extensions'}
                    ref_keys={'image_id','sha256','size','space','alpha','layer','channel'}
                    def opaque(sequence):
                        if not sequence:return False
                        if not isinstance(sequence,dict) or set(sequence)-known or sequence.get('extensions'):return True
                        if set(sequence.get('frame_rate',{}))-{'fps','fps_base'}:return True
                        for row in sequence.get('frames',[]):
                            if set(row)-row_keys or row.get('extensions'):return True
                            prepared=row.get('prepared_tail',{})
                            if set(prepared)-{'version','tree_id','sha256','inputs'}:return True
                            if any(set(ref)-ref_keys for ref in [*row.get('inputs',{}).values(),*prepared.get('inputs',{}).values()]):return True
                        return False
                    if previous!=v and opaque(previous):raise ValueError('시퀀스의 미지 데이터를 먼저 보존하세요.')
                    target[k]=deepcopy(v);continue
                if k=='prepared_tail':
                    known={'version','tree_id','sha256','inputs'}
                    previous=target.get(k,{})
                    if previous!=v and (set(previous)-known or any(set(ref)-{'image_id','sha256','size','space','alpha','layer','channel'} for ref in previous.get('inputs',{}).values())):raise ValueError('준비된 합성의 미지 데이터를 먼저 보존하세요.')
                    target[k]=deepcopy(v);continue
                if k=='tail_inputs':
                    known={'source_id','node_path','layer','inputs'}
                    if target.get(k,[])!=v and any(set(item)-known or any(set(ref)-{'image_id','sha256','size','space','alpha','layer','channel'} for ref in item.get('inputs',{}).values()) for item in target.get(k,[])):raise ValueError('보조 합성 입력의 미지 데이터를 먼저 보존하세요.')
                    target[k]=deepcopy(v);continue
                if k=='inputs' and isinstance(v,dict):
                    known={'image_id','sha256','size','space','alpha','layer','channel'}
                    for role,oldref in target.get(k,{}).items():
                        declared = known | {'background_response_ev'} if role == 'EXPOSED_FULL' and previous_version == EXPOSURE_VERSION else known
                        if oldref!=v.get(role) and set(oldref)-declared:raise ValueError('합성 입력의 미지 데이터를 먼저 보존하세요: '+role)
                    target[k]=deepcopy(v);continue
                if isinstance(v,dict):
                    if k in target and not isinstance(target[k],dict):raise ValueError('합성의 미지 데이터 형식 충돌을 덮어쓰지 않습니다: '+k)
                    merge(target.setdefault(k,{}),v)
                else:target[k]=deepcopy(v)
        def change(d):
            old=d.get('compositing',{})
            if old.get('composition_version') not in (None,*SUPPORTED_VERSIONS):raise ValueError('미지원 합성 기록은 보존합니다.')
            if old.get('composition_version')!='1.5.0' and 'sequence' in old and old['sequence']!={}:raise ValueError('이전 합성의 미지 sequence 데이터를 새 기능으로 채택하지 않습니다.')
            if 'EXPOSED_FULL' in old.get('inputs', {}) and old.get('composition_version') != EXPOSURE_VERSION:
                raise ValueError('이전 문서의 미지 EXPOSED_FULL 입력을 먼저 보존하세요.')
            merged=defaults();merge(merged,old);merge(merged,settings)
            merged['composition_version']=EXPOSURE_VERSION if 'EXPOSED_FULL' in merged['inputs'] else VERSION
            validate(merged)
            d.update(version='1.7.0',lighting_active=lighting_active,active=bool(lighting_active or merged['enabled']),compositing=merged)
            d['lighting'].setdefault('sun_enabled',True);d['lighting'].setdefault('hdri_source',None)
        return self.edited(change)

    def restore_lighting(self):
        if self.data['version'] not in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0'):return self.edited(lambda d:d.update(active=False))
        return self.edited(lambda d:d.update(lighting_active=False,active=bool(d['compositing']['enabled'])))
    def preset(self,kind):
        if kind not in ('DAY','NIGHT'):raise ValueError('Unknown lighting preset')
        def change(d):
            d['lighting'].update(preset=kind,strength=.5 if kind=='DAY' else .045,sun_energy=2. if kind=='DAY' else .18,
                hdri='',**({'hdri_source':None} if d['version'] in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0') else {}),
                color=[.63,.75,.9,1] if kind=='DAY' else [.14,.21,.48,1],sun_rotation=[.45,-.5,-.6] if kind=='DAY' else [.9,.25,-1.2])
            if d['version'] in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0'):d.update(lighting_active=True,active=True)
        return self.edited(change)
    def plan(self):
        if self.read_only:raise ValueError('Newer scene look cannot be realized')
        if not self.data.get('active',True):return GenerationPlan(self.building_id,self.hash,())
        if self.data['compositing']['enabled'] and self.data['version'] not in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0'):
            raise ValueError('배경·VFX 분리 입력과 합성 연결 검증이 먼저 필요합니다. 현재 조명만 적용합니다.')
        light=self.data['lighting']
        result=[]
        for kind,keys in (('LOOK_WORLD',('hdri','rotation','strength','color')),('LOOK_SUN',('sun_energy','sun_angle','sun_rotation'))):
            if not lighting_enabled(self):continue
            if kind=='LOOK_SUN' and not light.get('sun_enabled',True):continue
            cid=stable_id('cmp',self.building_id,kind)
            extra={'hdri_source':light['hdri_source']} if kind=='LOOK_WORLD' and self.data['version'] in ('1.1.0','1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0') else {}
            result.append(PlannedComponent.create({'component_id':cid,'state':{'generation':'GENERATED'}},
                {'kind':kind,**{k:light[k] for k in keys},**extra}))
        if self.data['version'] in ('1.2.0','1.3.0','1.4.0','1.5.0','1.6.0','1.7.0') and self.data['compositing']['enabled']:
            from building_creator.generators.compositing import compile_graph
            config=self.data['compositing'];cid=stable_id('cmp',self.building_id,'LOOK_COMPOSITOR')
            result.append(PlannedComponent.create({'component_id':cid,'state':{'generation':'GENERATED'}},{'kind':'LOOK_COMPOSITOR','graph':compile_graph(self.building_id,config),'settings':config}))
        return GenerationPlan(self.building_id,self.hash,tuple(result))
