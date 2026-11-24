"""Pure frame-range and atomic publication rules for SceneLook capture.

These helpers do not own another document. The existing SceneLook will own the
published settings; incomplete worker results are never an acceptable sequence.
"""
from copy import deepcopy
from building_creator.core.values import validate_id,stable_id


def frame_numbers(start,end,step=1):
    if any(type(v) is not int for v in (start,end,step)):
        raise ValueError('시퀀스 시작·끝·간격은 정수로 명시하세요.')
    if step<=0 or end<start:raise ValueError('시퀀스 프레임 범위와 양수 간격을 확인하세요.')
    return range(start,end+1,step)


def completed_frames(start,end,step,records):
    """Validate every requested fixed-frame result before one publication.

    Worker completion order has no effect. Never accept a partial, duplicate,
    guessed frame or a different engine/layer/domain. Existing fixed-frame
    contracts perform the actual image/alpha/prepared-tail validation.
    """
    from building_creator.core.compositing import validate
    wanted=frame_numbers(start,end,step)
    if not isinstance(records,list):raise ValueError('완료한 프레임 결과 목록이 필요합니다.')
    found={};domain=None;output_ids=set()
    for row in records:
        if not isinstance(row,dict) or type(row.get('frame')) is not int or row['frame'] not in wanted:
            raise ValueError('요청하지 않은 시퀀스 프레임을 대체하지 않습니다.')
        frame=row['frame']
        if frame in found:raise ValueError('시퀀스 프레임 결과가 중복됐습니다: '+str(frame))
        settings=row.get('settings')
        if not isinstance(settings,dict):raise ValueError('프레임의 실제 합성 설정이 없습니다: '+str(frame))
        validate(settings)
        capture=settings.get('capture',{})
        if not settings.get('enabled') or capture.get('mode')!='FIXED_FRAME' or capture.get('frame')!=frame or capture.get('subframe')!=0.:
            raise ValueError('실제 완료 프레임과 요청 프레임이 다릅니다: '+str(frame))
        if capture.get('version')!=2 or not settings.get('prepared_tail'):
            raise ValueError('시퀀스는 원본을 보존하는 독립 결과 입력이 필요합니다: '+str(frame))
        current=(capture['engine'],capture['layer'],tuple(capture['size']))
        if domain is not None and current!=domain:raise ValueError('프레임별 엔진·레이어·영역이 다릅니다: '+str(frame))
        domain=current;output_ids.add(capture['output_scene_id']);found[frame]=row
    count=(end-start)//step+1
    if len(found)!=count:
        from itertools import islice
        missing=list(islice((frame for frame in wanted if frame not in found),32))
        raise ValueError('시퀀스가 미완료입니다. 누락 프레임: '+', '.join(map(str,missing))+' / 누락 합계 '+str(count-len(found)))
    if len(output_ids)!=1:raise ValueError('시퀀스의 결과 장면 ID가 프레임별로 다릅니다.')
    return [deepcopy(found[frame]) for frame in wanted]


def is_sequence(config):
    return config.get('composition_version')=='1.5.0' and bool(config.get('sequence'))


def frame_config(config,frame):
    """Derived fixed-frame settings; no second editable control authority."""
    sequence=config['sequence'];wanted=frame_numbers(sequence['start'],sequence['end'],sequence['step'])
    if type(frame) is not int or frame not in wanted:raise ValueError('캡처하지 않은 프레임을 추측으로 대체하지 않습니다: '+str(frame))
    matches=[row for row in sequence['frames'] if row.get('frame')==frame]
    if len(matches)!=1:raise ValueError('완료 프레임의 참조가 누락·중복됐습니다: '+str(frame))
    row=matches[0];result=deepcopy(config);result['sequence']={}
    result['capture'].update(version=2,mode='FIXED_FRAME',frame=frame,subframe=0.,source_set_id=row['source_set_id'])
    result['capture']['sequence_frame']={'version':1,'source_set_id':config['capture']['source_set_id'],'frame':frame}
    result['capture']['frame_rate']=deepcopy(sequence['frame_rate'])
    result['inputs']=deepcopy(row['inputs']);result['prepared_tail']=deepcopy(row['prepared_tail'])
    return result


def validate_sequence(config,*,require_inputs=True):
    from building_creator.core.compositing import validate,_number
    sequence=config.get('sequence');capture=config.get('capture',{})
    if config.get('composition_version')!='1.5.0' or not isinstance(sequence,dict) or sequence.get('version')!=1:
        raise ValueError('시퀀스 입력에는 명시적 새 공개 합성 형식이 필요합니다.')
    rate=sequence.get('frame_rate')
    if not isinstance(rate,dict) or not {'fps','fps_base'}<=set(rate) or type(rate['fps']) is not int or rate['fps']<=0 or type(rate['fps_base']) not in (int,float) or not 0.<rate['fps_base']<1e6:
        raise ValueError('시퀀스의 실제 FPS와 FPS 기준값이 필요합니다.')
    if capture.get('version')!=3 or capture.get('mode')!='FRAME_SEQUENCE':raise ValueError('명시적 시퀀스 캡처 기록이 필요합니다.')
    validate_id(capture.get('source_set_id'),'cset');validate_id(capture.get('output_scene_id'),'cscene')
    if type(capture.get('source_frame')) is not int:raise ValueError('원본 시간 기준을 명시하세요.')
    _number(capture,'source_subframe',0.,1.)
    if config.get('inputs') or config.get('prepared_tail') or config.get('tail_inputs'):
        raise ValueError('시퀀스와 별도 고정 프레임 입력을 병렬로 저장하지 않습니다.')
    wanted=frame_numbers(sequence.get('start'),sequence.get('end'),sequence.get('step'))
    rows=sequence.get('frames')
    if not isinstance(rows,list):raise ValueError('시퀀스 완료 프레임 목록이 필요합니다.')
    count=(wanted.stop-1-wanted.start)//wanted.step+1
    if len(rows)!=count:raise ValueError('시퀀스 프레임이 미완료·중복됐습니다.')
    seen=set();trees=set()
    for row in rows:
        if not isinstance(row,dict) or type(row.get('frame')) is not int or row['frame'] not in wanted or row['frame'] in seen:raise ValueError('시퀀스 프레임이 범위 밖·누락·중복됐습니다.')
        frame=row['frame'];seen.add(frame)
        if row.get('source_set_id')!=stable_id('cset',capture['source_set_id'],str(frame)):raise ValueError('프레임의 안정적 소스 참조가 다릅니다: '+str(frame))
        fixed=frame_config(config,frame);validate(fixed,require_inputs=require_inputs)
        tree=fixed['prepared_tail']['tree_id']
        if tree in trees:raise ValueError('서로 다른 프레임의 준비 자원 ID가 중복됐습니다.')
        trees.add(tree)


def assemble(base,start,end,step,records,*,source_set_id,source_frame,source_subframe=0.,frame_rate=None):
    """Assemble one authoritative range after all existing frame contracts pass."""
    from building_creator.core.compositing import VERSION,validate,defaults
    rows=completed_frames(start,end,step,records);result=deepcopy(base)
    known=set(defaults())|{'capture'}
    for row in rows:
        if set(row['settings'])-known or row['settings'].get('extensions',{})!=base.get('extensions',{}):
            raise ValueError('프레임 설정의 미지 데이터를 시퀀스 조립 중 버리지 않습니다.')
    common=deepcopy(rows[0]['settings']['capture'])
    known_capture={'version','mode','source_set_id','engine','layer','frame','subframe','output','output_scene_id','size'}
    extras={k:v for k,v in common.items() if k not in known_capture}
    if any({k:v for k,v in row['settings']['capture'].items() if k not in known_capture}!=extras for row in rows):
        raise ValueError('프레임별 미지 캡처 데이터를 공통 값으로 덮어쓰지 않습니다.')
    common.pop('frame');common.pop('subframe')
    common.update(version=3,mode='FRAME_SEQUENCE',source_set_id=source_set_id,source_frame=source_frame,source_subframe=source_subframe)
    frames=[]
    for row in rows:
        settings=row['settings']
        frame=deepcopy(row);del frame['settings']
        frame.update(source_set_id=stable_id('cset',source_set_id,str(row['frame'])),inputs=deepcopy(settings['inputs']),prepared_tail=deepcopy(settings['prepared_tail']))
        frames.append(frame)
    result.update(composition_version=VERSION,enabled=True,capture=common,inputs={},prepared_tail={},tail_inputs=[],
                  sequence={'version':1,'start':start,'end':end,'step':step,'frame_rate':deepcopy(frame_rate),'frames':frames})
    validate(result);return result
