"""Village scope, explicit migration and editable bundle import/export."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json,math,time
import bpy
from building_creator.blender import runtime
from building_creator.blender.adapters.environment import load_environment
from building_creator.blender.adapters.city import load_city
from building_creator.core.city import CityDocument
from building_creator.core.environment import EnvironmentDocument
from building_creator.core.values import canonical_json
from building_creator.application.commands import village

_active=set()
_drafts={}
# Plain-data futures may finish after cancellation; they never write files/RNA.
_save_workers=set()
_backup_reviews={}


def _draw_scene_connections(layout,data,vid,*,moving):
    """Report only explicit memberships. Never infer a road from an unknown link."""
    from building_creator.core.road_connections import known
    road_ids=[];unknown=False
    for cid,link in sorted(data.get('connections',{}).items()):
        if not isinstance(link,dict) or vid not in link.get('village_ids',[]):continue
        if not known(link):
            layout.label(text='미지원 장면 연결 · 자동 해제 불가: '+cid,icon='ERROR')
            unknown=True;continue
        road_ids.append(cid)
        layout.label(text=('이동 차단 · 장면 도로 연결: ' if moving else '장면 도로 연결: ')+cid,icon='LINKED')
        layout.label(text='연결 도로: '+str(link.get('road_id')))
        for other in sorted(set(link['village_ids'])-{vid}):layout.label(text='연결된 다른 마을: '+other)
        for endpoint in link.get('endpoints',[]):
            layout.label(text=('연결된 끝점: ' if moving else '원래 도로 유지 · 끝 마감 변경: ')+str(endpoint.get('road_id'))+' / '+str(endpoint.get('point_id')))
    return road_ids,unknown


def _import_selection(scene):
    settings=scene.bc_environment
    ground=settings.ground
    return (tuple(scene.cursor.location),settings.village_ground_mode,
            ground.session_uid if ground is not None else None,settings.ground_requested)


def _scene_documents(scene):
    return scene.get('bc_environment_document'),scene.get('bc_city_document')


def _read_outlines(path,expected,origin,yaw,raw_documents):
    from building_creator.blender.persistence.villages import read_transport
    from building_creator.blender.environment_preview import import_building_outlines
    stamp=_source_stamp(path)
    preset,binding=read_transport(path,expected)
    outlines=import_building_outlines(preset,origin,yaw)
    if _source_stamp(path)!=stamp:raise ValueError('읽는 동안 마을 원본이 변경됐습니다.')
    from building_creator.blender.village_blockout import complete_points
    points=complete_points(preset,raw_documents,origin,yaw,outlines)
    return preset,binding,outlines,stamp,points


def _source_stamp(path):
    try:
        st=Path(path).stat()
        return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns
    except OSError:
        return None


def _load_import_destination(raw):
    env,city=raw
    return EnvironmentDocument.loads(env) if env else None,CityDocument.loads(city) if city else CityDocument()


def _utility_signature(environment,vid):
    from building_creator.core.values import digest
    records=[]
    for sid,span in sorted(environment.data.get('utility_spans',{}).items()):
        ids=[span.get('source_facility_id'),span.get('target_facility_id')]
        facilities=[environment.data['facilities'].get(fid) for fid in ids]
        if any(f and f.get('owner_id')==vid for f in facilities):records.append([sid,span,facilities])
    return digest(records)


def cancel_all():
    for job in tuple(_active):job.cancel(bpy.context)
    _drafts.clear();_backup_reviews.clear()


class BC_OT_village(bpy.types.Operator):
    bl_idname='building_creator.village'
    bl_label='마을 작업'
    bl_options={'REGISTER','UNDO'}
    action:bpy.props.EnumProperty(items=[(x,x,'') for x in ('GROUP','MOVE','SELECT','DELETE','SAVE','IMPORT','RECOVER','LINK','TERRAIN','UNAPPLY','APPLY','CANCEL','LIGHTING','REVIEW','REBIND_IMAGES')])
    village_id:bpy.props.StringProperty(options={'SKIP_SAVE'})
    name:bpy.props.StringProperty(name='마을 이름',default='마을')
    position:bpy.props.FloatVectorProperty(name='마을 기준점',size=3,subtype='TRANSLATION')
    yaw:bpy.props.FloatProperty(name='수평 회전',subtype='ANGLE')
    filepath:bpy.props.StringProperty(subtype='FILE_PATH')
    directory:bpy.props.StringProperty(subtype='DIR_PATH')
    expected_file_hash:bpy.props.StringProperty(options={'HIDDEN'})
    filter_glob:bpy.props.StringProperty(default='*.json',options={'HIDDEN'})
    remove_owned_attachments:bpy.props.BoolProperty(name='표시된 소유 시설·담장·대문 함께 제거',default=False,
        options={'SKIP_SAVE'},description='이 마을의 개별 시설·담장만 대상으로 합니다. 전선·공유 담장·보존 이력은 별도로 확인합니다')
    remove_terrain:bpy.props.BoolProperty(name='이 마을 전용 지형도 제거',default=False)
    remove_internal_utility:bpy.props.BoolProperty(name='표시된 이 마을 전신주와 내부 전선도 제거',default=False,description='다른 마을의 전신주는 유지합니다. 잠금·수정·부착물은 차단합니다')
    disconnect_cross_utility:bpy.props.BoolProperty(name='표시된 마을 간 전선 연결도 해제',default=False,description='장면 소유 전선만 해제하고 다른 마을의 전신주와 시설은 유지합니다')
    retain_utility:bpy.props.BoolProperty(name='표시된 전선 기록을 장면에 보관',default=False,description='원래 전신주와 포트가 복구된 후 명시적으로 다시 연결할 수 있도록 전선 ID와 기록을 보관합니다')
    retain_retired:bpy.props.BoolProperty(name='보존 담장·시설 이력을 장면에 유지',default=False,description='마을의 정확한 보존 기록을 장면 이력에 남깁니다. 마을과 시설은 자동으로 복구하지 않습니다')
    disconnect_cross_roads:bpy.props.BoolProperty(name='표시된 마을 간 도로 연결도 해제',default=False,description='장면 연결 도로만 해제하고 원래 두 마을의 도로를 유지합니다. 변경될 지면 확인값을 아래에 표시합니다')
    expected_utility_signature:bpy.props.StringProperty(options={'HIDDEN','SKIP_SAVE'})
    expected_removal_documents:bpy.props.StringProperty(options={'HIDDEN','SKIP_SAVE'})
    expected_group_documents:bpy.props.StringProperty(options={'HIDDEN','SKIP_SAVE'})
    show_bridge_targets:bpy.props.BoolProperty(name='교량·기초·도로·수계 대상 ID',default=False,options={'SKIP_SAVE'})
    include_blockout:bpy.props.BoolProperty(name='빠른 전체 미리보기 데이터 포함',default=True,
        description='지원되는 자체 지형 마을의 전체 윤곽을 함께 저장합니다. 가져올 때 현재 장면 결과와 비교합니다')
    include_connections:bpy.props.BoolProperty(name='선택 마을 내부의 장면 소유 전선도 포함',default=False,description='양 끝이 선택 마을에 속한 연결을 포함합니다. 다른 마을 연결은 별도 보관 선택이 필요합니다')
    include_cross_utility:bpy.props.BoolProperty(name='마을 간 전선의 원래 장면 복구 기록 포함',default=False,description='선택 마을과 다른 마을을 잇는 전선 ID·포트를 보존합니다. 다른 장면으로 자동 연결하지 않습니다')
    include_cross_roads:bpy.props.BoolProperty(name='마을 간 도로의 원래 장면 복구 기록 포함',default=False,description='선택 마을과 다른 마을의 도로 연결 ID·끝점·형상을 보존합니다')
    include_lighting:bpy.props.BoolProperty(name='현재 확정 조명·HDRI의 독립 복사본 포함',default=False,description='가져오기는 기존 World를 유지합니다. 포함 조명은 별도 입력 읽기·미리보기·확정으로 적용합니다. HDRI64MiB 이하')
    include_assets:bpy.props.BoolProperty(name='사용 중인 건물 에셋 원본의 독립 스냅샷 포함',default=False,description='실제 선택 버전·형상을 고정한 새 Blueprint 복사본을 저장합니다. 기존 원본·전역 공급부는 바꾸지 않습니다')
    include_vegetation:bpy.props.BoolProperty(name='식생 원본 메시·재질의 독립 정적 복사 포함',default=False,description='선택 마을의 실제 식생 Asset 원본을 복사합니다. 원본은 유지합니다. 변환·수정자·애니메이션·원래 접지/통과 여유 밖 형상은 차단합니다')
    include_linked_ground:bpy.props.BoolProperty(name='연결된 실제 지면 전체의 독립 메시·재질 복사 포함',default=False,description='선택 마을의 연결된 지면 메시·타일 전체를 복사합니다. 원본은 변경하지 않습니다. 지원하지 않는 원본이나 형상 변경은 차단합니다')
    include_textures:bpy.props.BoolProperty(name='건물 표면 텍스처 이미지의 독립 복사본 포함',default=False,description='색상·거칠기·법선·높이 이미지 원본. 한 장16MiB·합계64MiB. 원본을 바꾸지 않습니다')
    recover_link:bpy.props.BoolProperty(name='기록된 원래 지면에 명시적으로 복구',default=False,description='저장된 원래 지면 ID와 지정한 실제 지면이 정확히 같을 때 연결 또는 원래 지형 적용을 복구합니다')
    recover_cross_utility:bpy.props.BoolProperty(name='저장된 마을 간 전선도 복구',default=False,description='원래 두 마을의 전신주와 포트가 일치할 때만 보관된 원래 전선을 복구합니다')

    def invoke(self,context,event):
        if self.action=='IMPORT':
            if self.filepath and self.expected_file_hash:return self.execute(context)
            context.window_manager.fileselect_add(self);return {'RUNNING_MODAL'}
        env=load_environment(context.scene)
        self.village_id=self.village_id or context.scene.bc_environment.village
        if self.action in ('SAVE','RECOVER','REVIEW','REBIND_IMAGES'):
            if self.action=='SAVE' and env and self.village_id in env.data.get('villages',{}):
                self.name=env.data['villages'][self.village_id]['name']
                if not self.filepath:
                    from building_creator.blender.persistence import villages
                    from building_creator.core.values import new_id
                    root=villages.directory();root.mkdir(parents=True,exist_ok=True)
                    self.filepath=str(root/(new_id('vpreset')+'.bcvillage.json'))
            context.window_manager.fileselect_add(self);return {'RUNNING_MODAL'}
        if self.action=='MOVE':
            if not env or self.village_id not in env.data.get('villages',{}):
                self.report({'WARNING'},'대상 마을을 선택하세요.');return {'CANCELLED'}
            frame=env.data['frames'][env.data['villages'][self.village_id]['frame_id']]
            self.position=frame['origin'];self.yaw=frame['yaw']
        if self.action=='GROUP' and env:
            from building_creator.core.values import digest
            self.expected_group_documents=digest([context.scene.get('bc_environment_document'),context.scene.get('bc_city_document')])
        if self.action=='DELETE' and env:
            self.expected_utility_signature=_utility_signature(env,self.village_id)
            from building_creator.core.values import digest
            self._confirmed_owner=self.village_id
            self.expected_removal_documents=digest([context.scene.get('bc_environment_document'),context.scene.get('bc_city_document')])
        if self.action in ('GROUP','MOVE','DELETE'):return context.window_manager.invoke_props_dialog(self)
        return self.execute(context)

    def draw(self,context):
        layout=self.layout;env=load_environment(context.scene)
        if self.action=='SAVE':
            layout.prop(self,'name');layout.prop(self,'include_blockout');layout.prop(self,'include_connections');layout.prop(self,'include_cross_utility');layout.prop(self,'include_cross_roads');layout.prop(self,'include_lighting');layout.prop(self,'include_assets');layout.prop(self,'include_vegetation');layout.prop(self,'include_linked_ground');layout.prop(self,'include_textures')
            layout.label(text='공유 담장은 양쪽 필지 포함 · 기존 파일은 덮어쓰지 않음')
        elif self.action=='RECOVER':
            layout.prop(self,'recover_link')
            if self.recover_link:layout.prop(context.scene.bc_environment,'ground',text='기록된 원래 지면')
            layout.prop(self,'recover_cross_utility')
        elif self.action=='GROUP':
            layout.prop(self,'name')
            if env and any(r['kind']!='RESIDENTIAL' for r in env.data['regions'].values()):
                from building_creator.ui.panels.parcel_layout import wrap
                width=300
                wrap(layout,'환경 프레임 유지 · 기존 프레임과 모든 로컬 좌표/높이·점 ID 유지 · 아래 대상을 함께 묶음',width)
                for key,frame in env.data['frames'].items():wrap(layout,'기존 프레임 '+key+' / '+str(frame['origin'])+' / yaw '+str(frame['yaw']),width)
                for category in ('grounds','regions','parcels','sites','coasts'):
                    for key in env.data.get(category,{}):wrap(layout,category+' '+key,width)
            else:layout.label(text='기존 배치·식생·ID를 보존하여 좌표계를 명시적으로 전환합니다.')
            if env:
                for fid,item in sorted(env.data.get('facilities',{}).items()):
                    layout.label(text='함께 묶을 생활시설: '+fid,icon='OBJECT_DATA')
                    binding=item.get('surface_binding')
                    if isinstance(binding,dict):
                        layout.label(text='유지할 보도 연결: '+str(binding.get('road_id',''))+' / '+str(binding.get('segment_id','')))
                for fid,fence in sorted(env.data.get('fences',{}).items()):
                    layout.label(text='함께 묶을 담장: '+fid,icon='OBJECT_DATA')
                    members=[m['parcel_id'] for m in fence.get('shared',{}).get('members',[])] or [fence['parcel_id']]
                    layout.label(text='필지: '+', '.join(members))
                    if fence.get('gate'):layout.label(text='유지할 대문: '+fence['gate']['gate_id'])
                for sid,span in sorted(env.data.get('utility_spans',{}).items()):
                    layout.label(text='함께 묶을 장면 소유 전선: '+sid,icon='LINKED')
                    layout.label(text='전신주: '+str(span.get('source_facility_id'))+' / '+str(span.get('target_facility_id')))
                    for wire in span.get('channels',{}).values():layout.label(text='유지할 전선: '+str(wire.get('wire_id')))
        elif self.action=='MOVE':
            layout.prop(self,'position');layout.prop(self,'yaw');layout.label(text='배율 1 · 다른 마을과 연결되면 이동을 차단합니다.')
            if env:
                _draw_scene_connections(layout,env.data,self.village_id,moving=True)
                for sid,span in sorted(env.data.get('utility_spans',{}).items()):
                    ends=[env.data['facilities'].get(span.get(key),{}).get('owner_id') for key in ('source_facility_id','target_facility_id')]
                    if self.village_id in ends:
                        layout.label(text=('내부 전선 이동 대상 · 확정 시 보호 검사: ' if ends==[self.village_id,self.village_id] else '다른 마을 연결 · 차단: ')+sid,icon='LINKED')
                        layout.label(text='전신주: '+str(span.get('source_facility_id'))+' / '+str(span.get('target_facility_id')))
                        for wire in span.get('channels',{}).values():layout.label(text='전선: '+str(wire.get('wire_id')))
        elif self.action=='DELETE':
            layout.label(text='선택한 마을의 건물·대지·시설을 제거합니다.')
            layout.prop(self,'remove_terrain')
            has_internal=False;has_cross=False
            if env:
                coasts={key:v for key,v in env.data.get('coasts',{}).items() if v.get('owner_id')==self.village_id}
                if coasts:
                    from building_creator.ui.panels.parcel_layout import wrap
                    wrap(layout,'해안 원본·구역·지면·프레임·마을의 정확한 메타데이터를 장면 이력에 보존 · 자동 복구/재실현 없음',300)
                    wrap(layout,'전용 지형 제거 선택: 아래 해안·구역·지면 함께 제거 / 미선택: 형상·ID를 유지하고 장면 소유로 전환',300)
                    for cid,coast in coasts.items():wrap(layout,cid+' / '+coast['ground_id']+' / '+coast['region_id']+' / '+coast['frame_id'],300)
                from building_creator.application.commands.village_retired_history import archive_fields
                retired=archive_fields(env.data['villages'].get(self.village_id,{}))
                targets=village.attachment_targets(env,self.village_id)
                if targets['facilities'] or targets['fences'] or targets['shared']:
                    layout.prop(self,'remove_owned_attachments')
                    if self.remove_owned_attachments:
                        for fid in targets['facilities']:
                            layout.label(text=('전선 옵션 필요 · 전신주 ' if fid in targets['wired'] else '대상 시설 ')+fid)
                        for fid in targets['fences']:layout.label(text='대상 담장 '+fid)
                        for gid in targets['gates']:layout.label(text='해당 담장의 대문 '+gid)
                        for fid in targets['shared']:layout.label(text='별도 공동 편집 필요 · 공유 담장 '+fid,icon='LOCKED')
                        from building_creator.core.fence_assets import KEY as COPIED_FENCE
                        if not retired and (any(env.data['facilities'][fid].get('asset_copy') for fid in targets['facilities']) or
                                any(COPIED_FENCE in env.data['fences'][fid].get('extensions',{}) for fid in targets['fences'])):
                            layout.prop(self,'retain_retired')
                            layout.label(text='복사 자산의 삭제 기록을 장면에 보존합니다.')
                if retired:
                    for archive in retired.values():
                        if isinstance(archive,dict):
                            for category in ('facilities','fences'):
                                for item in sorted(archive.get(category,{})):layout.label(text='장면에 보관할 '+('시설: ' if category=='facilities' else '담장: ')+item)
                    layout.prop(self,'retain_retired')
                    layout.label(text='마을 전체 복구에는 삭제 전 마을 묶음을 따로 저장하세요.')
                for sid,span in sorted(env.data.get('utility_spans',{}).items()):
                    ends=[env.data['facilities'].get(span.get(key),{}).get('owner_id') for key in ('source_facility_id','target_facility_id')]
                    if self.village_id not in ends:continue
                    internal=ends==[self.village_id,self.village_id];has_internal=True;has_cross|=not internal
                    layout.label(text=('함께 제거할 내부 전선: ' if internal else '선택 시 해제할 마을 간 전선: ')+sid,icon='LINKED')
                    layout.label(text='전신주: '+str(span.get('source_facility_id'))+' / '+str(span.get('target_facility_id')))
                    if not internal:
                        for key,owner in zip(('source_facility_id','target_facility_id'),ends):
                            if owner!=self.village_id:layout.label(text='다른 마을에서 유지할 전신주: '+str(span.get(key)))
                    for wire in span.get('channels',{}).values():layout.label(text='전선: '+str(wire.get('wire_id')))
            if has_internal:layout.prop(self,'remove_internal_utility')
            if has_cross:layout.prop(self,'disconnect_cross_utility')
            if has_internal:
                layout.prop(self,'retain_utility')
                if self.retain_utility:layout.label(text='전선 기록은 보관 · 삭제된 마을과 전신주 복구 후 다시 연결 가능')
            links,unknown=_draw_scene_connections(layout,env.data,self.village_id,moving=False) if env else ([],False)
            if links and not unknown:
                layout.prop(self,'disconnect_cross_roads')
                if self.disconnect_cross_roads:
                    env_raw,city_raw=_scene_documents(context.scene)
                    cache_key=(env_raw,city_raw,self.village_id,self.disconnect_cross_roads)
                    cached=getattr(self,'_cross_road_cache',None)
                    if cached is None or cached[0]!=cache_key:
                        try:
                            from building_creator.application.commands.village_cross_road import prepare
                            cached=(cache_key,'OK',prepare(env,load_city(context.scene) or CityDocument(),self.village_id,links))
                        except (ValueError,KeyError,TypeError) as exc:
                            cached=(cache_key,'ERR',str(exc))
                        self._cross_road_cache=cached
                    if cached[1]=='OK':
                        for item in cached[2]['affected_ground_evidence']:
                            layout.label(text='지면 확인값 변경: '+item['ground_id']+' / '+item['owner_id'])
                            layout.label(text='이전: '+str(item['before']));layout.label(text='이후: '+str(item['after']))
                    else:layout.label(text='해제 차단: '+cached[2],icon='ERROR')
            layout.label(text='적용 지형은 전용 지형 제거를 선택하고 대상 지형 복원을 미리 확인합니다.')
        if env and self.action in ('GROUP','MOVE','DELETE','SAVE'):
            bridges={k:b for k,b in env.data.get('bridges',{}).items() if self.action=='GROUP' or b.get('owner_id')==self.village_id}
            if bridges:
                box=layout.box();box.label(text='명시한 마을의 교량 '+str(len(bridges))+'개 · 도로·수계 연결 유지')
                box.prop(self,'show_bridge_targets')
                if self.show_bridge_targets:
                    from building_creator.core.bridges import shape
                    for bid,b in sorted(bridges.items()):
                        box.label(text='교량 '+bid)
                        for pid in b['point_ids']:box.label(text='진입점 '+pid)
                        for pid in shape(b)['part_ids']:box.label(text='부품 '+pid)
                        for ref in b['road_endpoints']:box.label(text='도로 '+ref['road_id']+' / '+ref['point_id'])
                        for wid in b['water_ids']:box.label(text='수계 '+wid)

    def execute(self,context):
        from building_creator.operators.jobs import generation_running
        if generation_running():return {'CANCELLED'}
        self._scene=context.scene;self._timer=None;self._steps=None;self._guard=None;self._task=None
        try:
            early=(self.action=='IMPORT' and not bpy.app.background and
                   self._scene.bc_environment.village_ground_mode=='SELF' and
                   not (self._scene.bc_environment.ground_requested and self._scene.bc_environment.ground is None))
            old=city=None
            if not early:
                old=load_environment(self._scene);city=load_city(self._scene) or CityDocument()
            from building_creator.operators.environment import _previews
            if self.action in ('IMPORT','RECOVER','LINK','TERRAIN','UNAPPLY','REBIND_IMAGES') and _previews.get(self._scene.as_pointer(),{}).get('owner') not in (None,'VILLAGE'):
                raise ValueError('다른 미리보기를 먼저 확정하거나 취소하세요.')
            vid=self.village_id if early else self.village_id or self._scene.bc_environment.village
            if self.action=='DELETE' and self.expected_utility_signature and (not old or self.expected_utility_signature!=_utility_signature(old,vid)):
                raise ValueError('삭제 확인 이후 전선·전신주가 변경됐습니다. 대상을 다시 확인하세요.')
            if self.action=='DELETE' and (self.disconnect_cross_roads or self.retain_retired or self.remove_owned_attachments) and self.expected_removal_documents:
                from building_creator.core.values import digest
                if self.expected_removal_documents!=digest([self._scene.get('bc_environment_document'),self._scene.get('bc_city_document')]):raise ValueError('삭제 확인 이후 환경·도시가 변경됐습니다. 삭제 대상을 다시 확인하세요.')
            if self.action=='DELETE' and self.remove_owned_attachments:
                if getattr(self,'_confirmed_owner',vid)!=vid:raise ValueError('삭제 확인 이후 대상 마을이 변경됐습니다.')
                self._owned_removal_raw=_scene_documents(self._scene)
            if self.action=='LIGHTING':
                from building_creator.application.commands.village_resources import KEY
                from building_creator.blender.persistence.village_resources import verify
                from building_creator.blender.look_runtime import load_preset
                if not old or vid not in old.data['villages']:raise ValueError('조명 자원이 포함된 마을을 명시적으로 선택하세요.')
                binding=old.data['villages'][vid].get('extensions',{}).get(KEY)
                if not binding:raise ValueError('선택 마을에 포함된 조명 자원이 없습니다.')
                load_preset(self._scene,str(verify(binding)));return {'FINISHED'}
            if self.action=='CANCEL':
                _drafts.pop(self._scene.as_pointer(),None)
                from building_creator.operators.environment import _previews
                if _previews.get(self._scene.as_pointer(),{}).get('owner')=='VILLAGE':_previews.pop(self._scene.as_pointer())
                if context.area:context.area.tag_redraw()
                return {'FINISHED'}
            if self.action=='SELECT':
                from building_creator.blender.adapters.environment import load_environment_plan
                plan=load_environment_plan(self._scene)
                entries=plan.by_id if plan else {}
                for obj in self._scene.objects:
                    pid=obj.get('bc_city_placement_id')
                    component=obj.get('bc_environment_component')
                    own=city.data['placements'].get(pid,{}).get('owner_id') if pid else None
                    if component and old:
                        entry=entries.get(component)
                        own=entry.component.get('owner_id') if entry else None
                    obj.select_set(bool(own and (vid=='SCENE' or own==vid)))
                return {'FINISHED'}
            self._task=runtime.monitor.begin(runtime.diagnostics().operation(),'마을 '+self.action,runtime.diagnostics())
            self._guard=runtime.MutationGuard();self._guard.__enter__()
            if early:
                self._import_selection=_import_selection(self._scene)
                self._import_raw=_scene_documents(self._scene)
                self._import_filepath=self.filepath
                self._import_path=str(Path(self.filepath).resolve())
                self._import_yaw=self.yaw
                self._import_hash=self.expected_file_hash
                self._import_stamp=None
                self._steps=self._import_outlines(vid)
            else:self._steps=self._save(old,city,vid) if self.action=='SAVE' else self._review(old,city,vid) if self.action=='REVIEW' else self._run(old,city,vid)
            self._scene.bc_environment.busy=True;_active.add(self)
            if bpy.app.background:
                for _ in self._steps:pass
                self._finish(context,'SUCCESS');return {'FINISHED'}
            self._timer=context.window_manager.event_timer_add(.016,window=context.window)
            context.window_manager.modal_handler_add(self);return {'RUNNING_MODAL'}
        except Exception as exc:
            self._finish(context,'FAILED',str(exc));self.report({'WARNING'},str(exc));return {'CANCELLED'}

    def _save_wait(self,future):
        while not future.done():
            if self._task.cancelled.is_set():raise ValueError('마을 저장 취소')
            yield 'WAIT'
        if self._task.cancelled.is_set():raise ValueError('마을 저장 취소')
        return future.result()

    def _review(self,env,city,vid):
        from building_creator.blender.adapters.execution import load_blueprint
        from building_creator.blender.village_runtime import verify_capture
        from building_creator.blender.persistence import villages
        from building_creator.application.commands.village_backup_review import compare
        from building_creator.application.commands.vegetation_resources import KEY as VEGETATION
        scene=self._scene;_backup_reviews.pop(scene.as_pointer(),None)
        if env is None or city is None:raise ValueError('기존 환경·도시와 마을을 명시적으로 선택하세요.')
        raw={k:scene.get(k) for k in ('bc_environment_document','bc_city_document','bc_environment_plan','bc_city_plan')}
        preset,binding=villages.read(bpy.path.abspath(self.filepath));pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-village-review')
        def submit(function,*args,**kwargs):
            future=pool.submit(function,*args,**kwargs);_save_workers.add(future);future.add_done_callback(_save_workers.discard);return future
        try:
            snapshot=env;vegetation_check=None;ground_check=None
            saved_vegetation=preset['payload']['environment'].get('vegetation',{})
            with_vegetation=any(VEGETATION in v.get('extensions',{}) for v in saved_vegetation.values())
            if with_vegetation:
                from building_creator.blender.vegetation_resources import capture_steps
                snapshot,vegetation_check=yield from capture_steps(scene,env,vid,submit=submit,cancelled=self._task.cancelled.is_set,progress=self._task.report)
            verify_capture(scene,env,city,vegetation_copy_check=vegetation_check,village_id=vid)
            blueprints={bid:load_blueprint(bid) for bid in city.data['designs']};source_hashes={bid:bp.hash for bid,bp in blueprints.items()}
            from building_creator.application.commands.village_assets import KEY as ASSET_COPIES
            saved=preset['payload']['blueprints'];chosen={bid:blueprints[bid] for bid in saved if bid in blueprints};asset_inputs=None
            if any(ASSET_COPIES in data.get('extensions',{}) and ASSET_COPIES not in chosen[bid].to_dict().get('extensions',{}) for bid,data in saved.items() if bid in chosen):
                from building_creator.blender.village_assets import capture as capture_assets
                asset_inputs=chosen;blueprints.update(capture_assets(chosen));chosen={bid:blueprints[bid] for bid in saved if bid in blueprints}
            textures=None
            if 'texture_resources' in preset['payload']:
                from building_creator.blender.persistence.village_textures import capture as capture_textures
                textures=capture_textures(chosen)
            lighting=None
            if 'resources' in preset['payload']:
                from building_creator.application.commands.village_resources import validate as validate_resources
                from building_creator.blender.persistence.village_resources import capture as capture_lighting
                validate_resources(preset['payload']['resources']);lp=preset['payload']['resources']['lighting']['preset']
                lighting=capture_lighting(scene,preset.get('name') or '',preset_id=lp['preset_id'],preset_name=lp['name'])
            from building_creator.application.commands.ground import PORTABLE_LINK_SOURCE
            saved_grounds={gid for gid,g in preset['payload']['environment'].get('grounds',{}).items() if PORTABLE_LINK_SOURCE in g.get('extensions',{})}
            linked={gid for gid in saved_grounds if env.data['grounds'].get(gid,{}).get('kind')=='LINK'}
            ground_snapshot=None
            if linked:
                from building_creator.blender.village_linked_ground import capture as capture_linked_ground
                if len(linked)!=len(saved_grounds):raise ValueError('저장된 연결 지면과 현재 지면 ID가 일치하지 않습니다: '+', '.join(sorted(saved_grounds)))
                snapshot,ground_check=capture_linked_ground(scene,snapshot,vid);ground_snapshot=snapshot
            result=yield from self._save_wait(submit(compare,env,city,vid,blueprints,preset,textures=textures,lighting=lighting,ground_snapshot=ground_snapshot,environment_snapshot=snapshot,vegetation_checked=with_vegetation))
            if self._task.cancelled.is_set():raise ValueError('마을 백업 비교 취소')
            if raw!={k:scene.get(k) for k in raw} or any(load_blueprint(bid) is None or load_blueprint(bid).hash!=token for bid,token in source_hashes.items()):raise ValueError('비교 중 문서·건물 설계가 변경됐습니다. 다시 비교하세요.')
            verify_capture(scene,env,city,vegetation_copy_check=vegetation_check,village_id=vid)
            if ground_check:ground_check()
            if textures is not None and capture_textures(chosen)!=textures:raise ValueError('비교 중 건물 이미지 원본이 변경됐습니다.')
            if lighting is not None and capture_lighting(scene,preset.get('name') or '',preset_id=lp['preset_id'],preset_name=lp['name'])!=lighting:raise ValueError('비교 중 조명 원본이 변경됐습니다.')
            if asset_inputs is not None:
                captured=capture_assets(asset_inputs)
                if any(captured[bid].hash!=blueprints[bid].hash for bid in asset_inputs):raise ValueError('비교 중 건물 자산 원본이 변경됐습니다.')
            villages.verify(binding)
            if self._task.cancelled.is_set():raise ValueError('마을 백업 비교 취소')
            _backup_reviews[scene.as_pointer()]={'result':result,'binding':binding,'document':raw['bc_environment_document'],'city':raw['bc_city_document']}
        finally:pool.shutdown(wait=False,cancel_futures=True)

    def _save(self,old,city,vid):
        pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-village-save')
        name=self.name;connections=self.include_connections;filepath=self.filepath
        def submit(function,*args,**kwargs):
            future=pool.submit(function,*args,**kwargs)
            _save_workers.add(future);future.add_done_callback(_save_workers.discard)
            return future
        try:
            from building_creator.blender.adapters.execution import load_blueprint
            from building_creator.blender.village_runtime import verify_capture
            from building_creator.blender.persistence import villages
            raw={key:self._scene.get(key) for key in ('bc_environment_document','bc_city_document','bc_environment_plan','bc_city_plan')}
            copied_environment=old;vegetation_check=None;ground_check=None;cross_snapshot=None;cross_road_snapshot=None
            if self.include_vegetation:
                from building_creator.blender.vegetation_resources import capture_steps as capture_vegetation
                copied_environment,vegetation_check=yield from capture_vegetation(self._scene,old,vid,submit=submit,cancelled=self._task.cancelled.is_set,progress=self._task.report)
            if self.include_cross_utility:
                if not self.include_connections:raise ValueError('마을 간 전선 보관에는 전선 포함을 먼저 명시적으로 선택하세요.')
                from building_creator.application.commands.village_cross_utility_bundle import capture as capture_cross
                cross_snapshot=capture_cross(old,vid)
                if not cross_snapshot['spans']:raise ValueError('선택한 마을의 마을 간 전선이 없습니다.')
                ids=set(cross_snapshot['spans'])
                copied_environment=copied_environment.edited(lambda d:[d['utility_spans'].pop(sid) for sid in ids])
            if self.include_cross_roads:
                from building_creator.application.commands.village_cross_road_bundle import capture as capture_cross_roads
                from building_creator.application.commands.village_cross_road import prepare as disconnect_roads
                cross_road_snapshot=capture_cross_roads(old,vid)
                if not cross_road_snapshot['connections']:raise ValueError('선택한 마을의 마을 간 도로 연결이 없습니다.')
                copied_environment=disconnect_roads(copied_environment,city,vid,sorted(cross_road_snapshot['connections']))['environment']
            if self.include_linked_ground:
                from building_creator.blender.village_linked_ground import capture as capture_linked_ground
                copied_environment,ground_check=capture_linked_ground(self._scene,copied_environment,vid)
            verify_capture(self._scene,old,city,vegetation_copy_check=vegetation_check,village_id=vid)
            if ground_check:ground_check()
            blueprints={bid:load_blueprint(bid) for bid in city.data['designs']}
            source_hashes={bid:bp.hash for bid,bp in blueprints.items()}
            self._task.report('SAVE.DOCUMENT',label='독립 마을 문서 검증 · Esc로 취소')
            preset=yield from self._save_wait(submit(village.capture,copied_environment,city,vid,blueprints,name,include_connections=connections,cross_snapshot=cross_snapshot,cross_road_snapshot=cross_road_snapshot))
            from building_creator.application.commands.village_assets import KEY as ASSET_COPIES
            used=preset['payload']['city']['designs']
            if self.include_assets:
                from building_creator.blender.village_assets import capture as capture_assets
                copied=capture_assets({bid:blueprints[bid] for bid in used});preset=yield from self._save_wait(submit(village.capture,copied_environment,city,vid,copied,name,include_connections=connections,cross_snapshot=cross_snapshot,cross_road_snapshot=cross_road_snapshot))
            from building_creator.application.commands.village_resources import export
            from building_creator.blender.persistence.village_resources import capture as capture_lighting
            lighting=capture_lighting(self._scene,self.name) if self.include_lighting else None
            preset=yield from self._save_wait(submit(export,preset,lighting))
            active=[preset['payload']['blueprints'][bid] for bid in preset['payload']['city']['designs']]
            if any(bp.get('asset_bindings') and ASSET_COPIES not in bp.get('extensions',{}) for bp in active):raise ValueError('건물 사용자 에셋의 명시적 독립 스냅샷 포함을 선택하세요. 원본은 유지합니다.')
            if any(ASSET_COPIES in bp.get('extensions',{}) for bp in active):
                from building_creator.core.environment import latest_version
                preset['version']=latest_version(preset['version'],'1.3.0')
            from building_creator.application.commands.village_textures import export as export_textures
            from building_creator.blender.persistence.village_textures import capture as capture_textures
            if self.include_textures:
                from building_creator.core.blueprint.model import BuildingBlueprint
                textures=capture_textures({bid:BuildingBlueprint(preset['payload']['blueprints'][bid]) for bid in preset['payload']['city']['designs']})
            else:textures={}
            preset=yield from self._save_wait(submit(export_textures,preset,textures,include_retained=self.include_textures))
            self._task.report('SAVE.SERIALIZE',label='마을 파일 검증 · 아직 원본 파일을 쓰지 않음 · Esc로 취소')
            if self.include_blockout:
                prepared=yield from self._save_wait(submit(villages.prepare_with_blockout,preset,old,
                    (raw['bc_environment_document'],raw['bc_city_document']),self._task.cancelled.is_set))
            else:
                from building_creator.application.commands.village_blockout import without_known
                prepared=yield from self._save_wait(submit(villages.prepare,without_known(preset)))
            if self._task.cancelled.is_set():raise ValueError('마을 저장 취소')
            # Re-observe native edits after every worker/yield and immediately
            # before publication. No worker can publish a file after cancel.
            if raw!={key:self._scene.get(key) for key in raw} or any(load_blueprint(bid) is None or load_blueprint(bid).hash!=token for bid,token in source_hashes.items()):raise ValueError('마을 저장 준비 중 권위 문서가 변경됐습니다. 다시 명시적으로 저장하세요.')
            verify_capture(self._scene,old,city,vegetation_copy_check=vegetation_check,village_id=vid)
            if ground_check:ground_check()
            if self._task.cancelled.is_set():raise ValueError('마을 저장 취소')
            path=villages.write_prepared(filepath,prepared)
            from building_creator.blender import preset_browser_index,thumbnail_jobs
            warning=''
            self._saved_path=path
            try:
                thumbnail_jobs.village(path,prepared=prepared)
                for library in preset_browser_index._libraries.values():
                    if library.mode in ('VILLAGE','ENVIRONMENT'):library.refresh()
            except Exception as exc:warning=' · 썸네일 대기 실패: '+str(exc)
            self._save_warning=warning;self._saved_path=path
        finally:pool.shutdown(wait=False,cancel_futures=True)

    def _current_import(self):
        # This guard belongs to one active modal request. No worker publishes to a scene.
        from building_creator.operators.environment import _previews
        entry_current=(not hasattr(self,'_import_preview') or
                       _previews.get(self._scene.as_pointer()) is self._import_preview)
        return (self in _active and entry_current and not self._task.cancelled.is_set() and
                self._import_selection==_import_selection(self._scene) and
                self._import_yaw==self.yaw and self._import_filepath==self.filepath and
                self._import_hash==self.expected_file_hash and
                self._import_raw==_scene_documents(self._scene) and
                (self._import_stamp is None or self._import_stamp==_source_stamp(self._import_path)))


    def _import_outlines(self,vid):
        from building_creator.operators.environment import _line_preview,_previews
        key=self._scene.as_pointer()
        # An explicitly superseded draft can never confirm this new source.
        _drafts.pop(key,None)
        if _previews.get(key,{}).get('owner')=='VILLAGE':_previews.pop(key)
        self._import_preview=_previews.get(key)
        pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-village-outlines')
        entry=None
        try:
            self._task.report('IMPORT.READ',label='선택한 마을 원본과 건물 배치 확인')
            future=pool.submit(_read_outlines,self._import_path,self._import_hash,self._import_selection[0],self._import_yaw,self._import_raw)
            while not future.done():
                if self._task.cancelled.is_set():raise ValueError('마을 작업 취소')
                yield 'WAIT'
            preset,binding,outlines,self._import_stamp,complete=future.result()
            if not self._current_import():raise ValueError('마을 원본 또는 배치 입력이 변경됐습니다.')
            if outlines:
                if complete is None:
                    points=[v for box in outlines.values() for v in box]
                    stage='BUILDING_OUTLINES_PENDING'
                    self._task.report('IMPORT.BUILDING_OUTLINES',label='건물 윤곽 · 지면과 마을 전체 미리보기 검증 중')
                else:
                    points=complete
                    stage='TRANSPORT_BLOCKOUT_PENDING'
                    self._task.report('IMPORT.SAVED_BLOCKOUT',label='저장한 전체 윤곽 · 현재 장면의 확정 가능 여부 검증 중')
                entry=_line_preview(self._scene,points,owner='VILLAGE',stage=stage,
                    source_sha256=binding['sha256'],source_placement_ids=tuple(outlines),current=self._current_import)
                self._import_preview=entry
                yield 'WAIT'
            future=pool.submit(_load_import_destination,self._import_raw)
            while not future.done():
                if self._task.cancelled.is_set():raise ValueError('마을 작업 취소')
                yield 'WAIT'
            old,city=future.result()
            if (old is not None and old.read_only) or city.read_only:
                raise ValueError('읽기 전용인 환경 또는 도시에는 마을을 가져올 수 없습니다.')
            if not self._current_import():raise ValueError('마을 원본 또는 배치 입력이 변경됐습니다.')
            yield from self._run(old,city,vid,transport=(preset,binding))
        finally:
            if entry is not None and _previews.get(key) is entry:
                _previews.pop(key)
                for window in bpy.context.window_manager.windows:
                    if window.scene==self._scene:
                        for area in window.screen.areas:
                            if area.type=='VIEW_3D':area.tag_redraw()
            pool.shutdown(wait=False,cancel_futures=True)


    def _run(self,old,city,vid,transport=None):
        pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='bc-village-proposal')
        external_bindings={};import_source=None;resource_package=None;texture_package=None;wire_precheck='NOT_RUN';wire_precheck_reasons=[];recovery_link_id=None;recovery_cross_ids=[];archived_road_ids=[]
        try:
            if self.action=='APPLY':
                draft=_drafts.get(self._scene.as_pointer())
                if not draft:raise ValueError('먼저 마을 추가 미리보기를 만드세요.')
                if draft['before']!=(old.hash if old else None,load_city(self._scene).hash if load_city(self._scene) else None):
                    raise ValueError('미리보기 후 장면 설계가 바뀌었습니다. 미리보기를 다시 만드세요.')
                if draft.get('owned_removal_raw') is not None:self._owned_removal_raw=draft['owned_removal_raw']
                if draft.get('import_selection') is not None and draft['import_selection']!=_import_selection(self._scene):
                    raise ValueError('마을 배치 위치나 지면 선택이 변경됐습니다. 미리보기를 다시 만드세요.')
                if draft.get('ground_selection'):
                    mode,obj=draft['ground_selection']
                    if self._scene.bc_environment.ground!=obj or (draft.get('kind')=='IMPORT' and self._scene.bc_environment.village_ground_mode!=mode):
                        raise ValueError('지면 선택이 변경되었습니다. 마을 미리보기를 다시 만드세요.')
                if draft.get('terrain_blend') is not None and draft['terrain_blend']!=self._scene.bc_environment.terrain_blend:raise ValueError('경계 연결 폭이 변경되었습니다. 적용 미리보기를 다시 만드세요.')
                external_bindings=draft.get('external_bindings',{})
                import_source=draft.get('import_source')
                resource_package=draft.get('resource_package')
                texture_package=draft.get('texture_package')
                guard_binding=draft.get('guard_binding')
                recovery_link_id=draft.get('recovery_link_id')
                if import_source:
                    from building_creator.blender.persistence.villages import verify
                    verify(import_source)
                result=draft['result'];future=None
            elif self.action=='REBIND_IMAGES':
                if old is None or _drafts.get(self._scene.as_pointer()):raise ValueError('기존 미리보기를 먼저 확정하거나 취소하세요.')
                from building_creator.blender.persistence.village_textures import reconnect_guard
                env=reconnect_guard(old,vid,bpy.path.abspath(self.directory));result=(env,city,{},vid);future=None
            elif self.action in ('LINK','TERRAIN','UNAPPLY'):
                if old is None:raise ValueError('연결할 마을이 없습니다.')
                if self.action=='UNAPPLY':
                    from building_creator.blender.terrain_application import unapply_proposal
                    env,desired_city,external_bindings,self._terrain_report=unapply_proposal(self._scene,old,city,vid)
                elif self.action=='TERRAIN':
                    from building_creator.blender.terrain_application import proposal
                    env,desired_city,external_bindings,self._terrain_report=proposal(self._scene,old,city,vid,self._scene.bc_environment.ground,self._scene.bc_environment.terrain_blend)
                else:
                    if old.data['villages'].get(vid,{}).get('ground_mode')=='APPLY_TERRAIN':
                        from building_creator.blender.terrain_application import relink_applied_proposal
                        env,desired_city,external_bindings,self._terrain_report=relink_applied_proposal(self._scene,old,city,vid,self._scene.bc_environment.ground)
                    else:
                        from building_creator.blender.ground_runtime import link_proposal
                        env,desired_city,external_bindings=link_proposal(self._scene,old,city,vid,self._scene.bc_environment.ground)
                result=(env,desired_city,{},vid);future=None
            elif self.action=='GROUP':
                if old is None:raise ValueError('묶을 환경이 없습니다.')
                if self.expected_group_documents:
                    from building_creator.core.values import digest
                    if self.expected_group_documents!=digest([self._scene.get('bc_environment_document'),self._scene.get('bc_city_document')]):
                        raise ValueError('묶을 환경이나 시설이 확인창을 연 뒤 변경됐습니다. 대상 목록을 다시 확인하세요.')
                future=pool.submit(village.group_existing,old,city,self.name)
            elif self.action=='MOVE':
                if old and old.data['villages'].get(vid,{}).get('ground_mode')=='APPLY_TERRAIN':
                    from building_creator.blender.terrain_application import move_applied_proposal
                    result,_,self._terrain_report=move_applied_proposal(self._scene,old,city,vid,list(self.position),self.yaw);future=None
                else:future=pool.submit(village.transform,old,vid,list(self.position),self.yaw)
            elif self.action=='DELETE':
                future=pool.submit(village.remove,old,city,vid,self.remove_terrain,remove_internal_utility=self.remove_internal_utility,disconnect_cross_utility=self.disconnect_cross_utility,disconnect_cross_roads=self.disconnect_cross_roads,retain_utility=self.retain_utility,retain_retired=self.retain_retired,remove_owned_attachments=self.remove_owned_attachments)
            elif self.action=='RECOVER':
                if old is None:raise ValueError('원래 환경과 도시가 있는 장면에서만 복구할 수 있습니다.')
                filepath=self.filepath;expected_hash=self.expected_file_hash;mode='LINK' if self.recover_link else 'SELF';restore_link=self.recover_link;restore_cross=self.recover_cross_utility
                if restore_link and self._scene.bc_environment.ground is None:raise ValueError('기록된 원래 지면을 명시적으로 선택하세요.')
                def read_recovery():
                    from building_creator.blender.persistence.villages import read as read_bundle
                    from building_creator.application.commands.village_exact_recovery import prepare
                    preset,binding=read_bundle(filepath,expected_hash)
                    proposal=prepare(old,city,preset,restore_link=restore_link,restore_cross=restore_cross)
                    return (proposal['environment'],proposal['city'],proposal['blueprints'],proposal['village_id']),binding,proposal['texture_resources'],proposal['resources'],proposal['restored_ground_id'],proposal['restored_cross_ids'],proposal['archived_road_ids']
                future=pool.submit(read_recovery)
            elif self.action=='IMPORT':
                filepath=self.filepath;expected_hash=self.expected_file_hash;origin=tuple(self._scene.cursor.location);yaw=self.yaw
                mode=self._scene.bc_environment.village_ground_mode
                if mode in ('LINK','APPLY_TERRAIN') and self._scene.bc_environment.ground is None:raise ValueError('연결할 기존 지면을 명시적으로 지정하세요. 끊어진 참조는 새 바닥으로 대체하지 않습니다.')
                def read():
                    from building_creator.blender.persistence.villages import merge_transport,read_transport
                    preset,binding=transport if transport is not None else read_transport(filepath,expected_hash)
                    proposal,resources,textures=merge_transport(old,city,preset,list(origin),yaw,validate=mode=='SELF')
                    return (*proposal,binding,resources,textures)
                # Only plain values enter the worker; never retain bpy context.
                if transport is None:
                    self._task.report('IMPORT.READ',label='명시적으로 선택한 마을 파일과 원본 자원 검증 · Esc로 취소')
                else:
                    self._task.report('IMPORT.MERGE',label='건물 윤곽 · 전체 마을·지면 검증 중 · Esc로 취소')
                future=pool.submit(read)
            else:raise ValueError('Unsupported village action')
            if future:
                while not future.done():
                    if self._task.cancelled.is_set():raise ValueError('마을 작업 취소')
                    yield 'WAIT'
                result=future.result()
                if self.action=='RECOVER':
                    result,import_source,textures,resources,recovery_link_id,recovery_cross_ids,archived_road_ids=result
                    if resources:
                        from building_creator.blender.persistence.village_resources import prepare
                        env,desired_city,designs,vid=result
                        env,resource_package=prepare(env,vid,resources,allow_existing=True);result=(env,desired_city,designs,vid)
                    if textures:
                        from building_creator.blender.persistence.village_textures import prepare
                        env,desired_city,designs,vid=result
                        from building_creator.application.commands.village import SOURCE_RECORD
                        record=env.data['villages'][vid].get('extensions',{}).get(SOURCE_RECORD,{})
                        allow_unused=bool(record.get('blueprints_extras')) and record.get('texture_guard',{}).get('resource')==textures
                        designs,texture_package=prepare(designs,vid,textures,allow_existing=True,allow_unused=allow_unused)
                        if allow_unused:
                            from building_creator.blender.persistence.village_textures import bind_guard
                            env=bind_guard(env,vid,texture_package)
                        result=(env,desired_city,designs,vid)
                if self.action=='IMPORT':
                    result,import_source,resources=result[:4],result[4],result[5]
                    if resources:
                        from building_creator.blender.persistence.village_resources import prepare
                        env,desired_city,designs,vid=result
                        env,resource_package=prepare(env,vid,resources);result=(env,desired_city,designs,vid)
                    textures=future.result()[6]
                    if textures:
                        from building_creator.blender.persistence.village_textures import prepare
                        env,desired_city,designs,vid=result
                        from building_creator.application.commands.village import SOURCE_RECORD
                        record=env.data['villages'][vid].get('extensions',{}).get(SOURCE_RECORD,{})
                        allow_unused=bool(record.get('blueprints_extras')) and record.get('texture_guard',{}).get('resource')==textures
                        designs,texture_package=prepare(designs,vid,textures,allow_unused=allow_unused)
                        if allow_unused:
                            from building_creator.blender.persistence.village_textures import bind_guard
                            env=bind_guard(env,vid,texture_package)
                        result=(env,desired_city,designs,vid)
            designs={}
            if self.action=='MOVE':env=result;desired_city=city
            elif self.action=='DELETE':env,desired_city,removed=result
            elif self.action in ('IMPORT','RECOVER','LINK','TERRAIN','UNAPPLY','APPLY','REBIND_IMAGES'):env,desired_city,designs,vid=result
            else:env,desired_city,vid=result
            if self.action=='RECOVER' and recovery_link_id:
                from building_creator.blender.ground_sources import target_objects,validate_links
                target=env.data['grounds'][recovery_link_id]['target_ground_id'];selected=self._scene.bc_environment.ground
                if selected not in target_objects(self._scene,old,target):raise ValueError('지정 지면이 저장된 원래 지면 ID와 다릅니다: '+target)
                if env.data['villages'][vid].get('ground_mode')=='APPLY_TERRAIN':
                    from building_creator.blender.terrain_application import validate_proposal
                    self._terrain_report=validate_proposal(self._scene,old,env)
                    self._terrain_report.update(village_id=vid,ground_pairs=[(target,recovery_link_id)],transition='RECOVER')
                else:validate_links(self._scene,env)
            if self.action=='IMPORT' and mode=='LINK':
                from building_creator.blender.ground_runtime import link_proposal
                env,desired_city,external_bindings=link_proposal(self._scene,env,desired_city,vid,self._scene.bc_environment.ground)
                result=(env,desired_city,designs,vid)
            if self.action=='IMPORT' and mode=='APPLY_TERRAIN':
                from building_creator.blender.terrain_application import proposal
                env,desired_city,external_bindings,self._terrain_report=proposal(self._scene,env,desired_city,vid,self._scene.bc_environment.ground,self._scene.bc_environment.terrain_blend)
                result=(env,desired_city,designs,vid)
            applied_delete=self.action=='DELETE' and old and old.data['villages'].get(vid,{}).get('ground_mode')=='APPLY_TERRAIN'
            applied_move=self.action=='MOVE' and hasattr(self,'_terrain_report')
            if applied_delete:
                from building_creator.blender.terrain_application import validate_proposal
                pairs=[(gid,sid) for gid,g in old.data['grounds'].items() for sid,app in g.get('applications',{}).items() if app.get('owner_id')==vid]
                self._terrain_report=validate_proposal(self._scene,old,env)
                self._terrain_report.update(village_id=vid,ground_pairs=pairs,transition='DELETE')
                result=(env,desired_city,{},vid)
            if applied_move:result=(env,desired_city,{},vid)
            if self.action in ('IMPORT','RECOVER','LINK','TERRAIN','UNAPPLY','REBIND_IMAGES') or applied_delete or applied_move:
                self._task.report('IMPORT.PREVIEW',label='선택 마을 미리보기 준비 · 기존 장면 유지')
                from building_creator.blender.village_runtime import validate_new_ground
                validate_new_ground(self._scene,old,env)
                if self.action=='RECOVER' and env.data.get('utility_spans'):
                    from building_creator.blender.adapters.environment import load_environment_plan
                    from building_creator.blender.environment_runtime import prepare_environment
                    from building_creator.blender.utility_contacts import contacts
                    old_plan=load_environment_plan(self._scene)
                    future_plan=pool.submit(prepare_environment,env,old,old_plan)
                    while not future_plan.done():
                        if self._task.cancelled.is_set():raise ValueError('마을 복구 미리보기 취소')
                        yield 'WAIT'
                    full_plan,_=future_plan.result();old_ids=set(old_plan.by_id) if old_plan else set()
                    additions=[e for e in full_plan.components if e.component_id not in old_ids and e.component['semantic'].startswith(('facility:','road:','junction:')) and e.geometry_value('kind')!='ENV_LIGHT']
                    if all(e.geometry_value('kind')=='ENV_MESH' and (e.component['semantic'].startswith(('road:','junction:')) or e.geometry_value('living_kind')) for e in additions):
                        from contextlib import ExitStack
                        from building_creator.blender.vegetation_wire_preview import recovered_instances as plant_instances,PreviewUnavailable as PlantUnavailable
                        from building_creator.blender.building_wire_preview import prepare as prepare_buildings,recovered_instances as building_instances,PreviewUnavailable as BuildingUnavailable
                        scatter=[e for e in full_plan.components if e.component_id not in old_ids and e.geometry_value('kind')=='ENV_SCATTER']
                        options={'planned':True,'planned_components':[e.component_id for e in additions],'planned_ground_ids':set(env.data['grounds'])-set(old.data['grounds'])}
                        world=desired_city.world_placements(env.data['frames']);new_placements={pid:p for pid,p in world.items() if pid not in city.data['placements']}
                        building_designs={did:designs[did] for did in {p['design_id'] for p in new_placements.values()} if did in designs}
                        future_buildings=pool.submit(prepare_buildings,building_designs,self._task.cancelled.is_set)
                        while not future_buildings.done():
                            if self._task.cancelled.is_set():raise ValueError('마을 복구 건물 미리보기 취소')
                            yield 'WAIT'
                        prepared_buildings=future_buildings.result();checked=[];instances=[]
                        with ExitStack() as stack:
                            try:instances.extend(stack.enter_context(plant_instances(self._scene,env,scatter)));checked.append('PLANTS')
                            except PlantUnavailable as exc:wire_precheck_reasons.append(str(exc))
                            try:instances.extend(stack.enter_context(building_instances(self._scene,prepared_buildings,new_placements)));checked.append('BUILDINGS')
                            except BuildingUnavailable as exc:wire_precheck_reasons.append(str(exc))
                            contacts(self._scene,env,full_plan,planned_instances=instances,**options)
                        wire_precheck='PARTIAL'+''.join('_'+name for name in checked)
                    else:wire_precheck='UNSUPPORTED'
                from building_creator.operators.environment import _preview,_previews
                # The preview draws each local footprint through its owning frame once.
                starters=[{'blueprint':designs[p['design_id']],'placement':p} for p in desired_city.data['placements'].values() if p['design_id'] in designs]
                if applied_move:
                    from building_creator.blender.adapters.execution import load_blueprint
                    starters=[]
                    for p in desired_city.data['placements'].values():
                        if p.get('owner_id')!=vid:continue
                        blueprint=load_blueprint(p['design_id'])
                        if blueprint is None:raise ValueError('이동 미리보기의 건물 설계가 없습니다: '+p['design_id'])
                        starters.append({'blueprint':blueprint,'placement':p})
                if transport is not None:
                    if not self._current_import():raise ValueError('마을 원본 또는 배치 입력이 변경됐습니다.')
                    from building_creator.blender.persistence.villages import verify
                    verify(import_source)
                _preview(self._scene,env,starters)
                _previews[self._scene.as_pointer()].update(owner='VILLAGE',stage='FULL_BLOCKOUT')
                if hasattr(self,'_terrain_report'):_previews[self._scene.as_pointer()].update(affected_bounds=self._terrain_report['affected_bounds'],affected_z=self._terrain_report['affected_z'])
                _drafts[self._scene.as_pointer()]={'before':(old.hash if old else None,load_city(self._scene).hash if load_city(self._scene) else None),'result':result,
                    'owned_removal_raw':getattr(self,'_owned_removal_raw',None),
                    'import_source':import_source,'import_selection':self._import_selection if transport is not None else None,
                    'resource_package':resource_package,
                    'texture_package':texture_package,
                    'external_bindings':external_bindings,'kind':self.action,'wire_precheck':wire_precheck,'wire_precheck_reasons':wire_precheck_reasons,
                    'recovery_link_id':recovery_link_id,
                    'recovery_cross_ids':recovery_cross_ids,
                    'archived_road_ids':archived_road_ids,
                    'terrain_blend':self._scene.bc_environment.terrain_blend if self.action=='TERRAIN' or (self.action=='IMPORT' and mode=='APPLY_TERRAIN') else None,
                    'guard_binding':self.directory if self.action=='REBIND_IMAGES' else None,
                    'ground_selection':None if self.action in ('UNAPPLY','DELETE','MOVE','REBIND_IMAGES') or (self.action=='RECOVER' and not recovery_link_id) else (('LINK' if self.action=='LINK' else 'APPLY_TERRAIN' if self.action=='TERRAIN' else mode),self._scene.bc_environment.ground),
                    'terrain_transition':self._terrain_report if hasattr(self,'_terrain_report') and (self.action=='UNAPPLY' or self._terrain_report.get('transition')) else None}
                return
            from building_creator.blender.village_runtime import commit_steps
            def verify_source():
                if hasattr(self,'_owned_removal_raw') and self._owned_removal_raw!=_scene_documents(self._scene):
                    raise ValueError('시설·담장 삭제 확인 이후 환경이나 도시가 변경됐습니다. 대상 목록을 다시 확인하세요.')
                if import_source:
                    from building_creator.blender.persistence.villages import verify
                    verify(import_source)
                if self.action=='APPLY' and guard_binding:
                    from building_creator.application.commands.village import SOURCE_RECORD
                    from building_creator.blender.persistence.village_textures import verify_guard
                    verify_guard(vid,env.data['villages'][vid]['extensions'][SOURCE_RECORD])
                if self.action=='APPLY' and recovery_link_id:
                    from building_creator.blender.ground_sources import target_objects,validate_links
                    target=env.data['grounds'][recovery_link_id]['target_ground_id']
                    if self._scene.bc_environment.ground not in target_objects(self._scene,old,target):raise ValueError('지정한 원래 지면이 바뀌었습니다: '+target)
                    if env.data['villages'][vid].get('ground_mode')=='APPLY_TERRAIN':
                        from building_creator.blender.terrain_application import validate_proposal
                        validate_proposal(self._scene,old,env)
                    else:validate_links(self._scene,env)
            def verify_after_apply(adapter):
                if import_source:
                    from building_creator.blender.persistence.villages import verify
                    verify(import_source)
                if self.action=='APPLY' and recovery_link_id:
                    from building_creator.blender.ground_sources import target_objects,validate_links
                    target=env.data['grounds'][recovery_link_id]['target_ground_id']
                    if self._scene.bc_environment.ground not in target_objects(self._scene,env,target,plan=adapter.ground_plan):raise ValueError('지정한 원래 지면이 바뀌었습니다: '+target)
                    validate_links(self._scene,env,plan=adapter.ground_plan,accepted={**adapter.accepted_copies,**adapter.fresh_grounds})
                if self.action=='APPLY' and guard_binding:
                    from building_creator.application.commands.village import SOURCE_RECORD
                    from building_creator.blender.persistence.village_textures import verify_guard
                    verify_guard(vid,env.data['villages'][vid]['extensions'][SOURCE_RECORD])
            verify_source.after_apply=verify_after_apply
            yield from commit_steps(self._scene,old,env,load_city(self._scene),desired_city,designs,
                cancelled=self._task.cancelled.is_set,progress=self._task.report,external_bindings=external_bindings,input_validator=verify_source if hasattr(self,'_owned_removal_raw') or import_source or (self.action=='APPLY' and (guard_binding or recovery_link_id)) else None,resource_package=resource_package,texture_package=texture_package)
            self._scene.bc_environment.village='SCENE' if self.action=='DELETE' or (self.action=='APPLY' and draft.get('kind')=='DELETE') else vid
            _drafts.pop(self._scene.as_pointer(),None)
            from building_creator.operators.environment import _previews
            if _previews.get(self._scene.as_pointer(),{}).get('owner')=='VILLAGE':_previews.pop(self._scene.as_pointer())
        finally:pool.shutdown(wait=False,cancel_futures=True)

    def modal(self,context,event):
        if event.type=='ESC' and event.value=='PRESS':
            self._task.request_cancel();return {'RUNNING_MODAL'}
        if event.type!='TIMER':return {'PASS_THROUGH'}
        start=time.monotonic()
        try:
            if hasattr(self,'_import_raw') and not self._current_import():
                self._steps.close()
                raise ValueError('마을 가져오기 취소' if self._task.cancelled.is_set() else '마을 원본 또는 배치 입력이 변경됐습니다.')
            while time.monotonic()-start<.035:
                if next(self._steps)=='WAIT':break
        except StopIteration:
            self._finish(context,'SUCCESS');return {'FINISHED'}
        except Exception as exc:
            self._finish(context,'CANCELLED' if self._task.cancelled.is_set() else 'FAILED',str(exc));return {'CANCELLED'}
        finally:self._task.slow_call('VILLAGE',time.monotonic()-start)
        return {'RUNNING_MODAL'}

    def _finish(self,context,outcome,error=''):
        _active.discard(self)
        if hasattr(self,'_owned_removal_raw'):del self._owned_removal_raw
        if hasattr(self,'_import_preview'):del self._import_preview
        if hasattr(self,'_import_raw'):del self._import_raw
        if self._task:self._task.finish(outcome,error)
        if self._timer:context.window_manager.event_timer_remove(self._timer);self._timer=None
        if self._guard:self._guard.__exit__(None,None,None);self._guard=None
        self._scene.bc_environment.busy=False
        if self.action=='SAVE' and outcome=='SUCCESS':
            self._scene.bc_environment.message='편집 가능한 마을 설계 저장: '+self._saved_path.name+self._save_warning
            return
        if self.action=='REVIEW' and outcome=='SUCCESS':
            self._scene.bc_environment.message='마을 저장 파일 비교 완료 · 삭제 권한은 부여하지 않습니다.'
            return
        self._scene.bc_environment.message=error or ('지형 영향 범위 미리보기 · 보호 높이·식생 유지 · 확정 또는 취소' if hasattr(self,'_terrain_report') else '마을·지면 연결 미리보기 · 확정 또는 취소하세요.' if self.action in ('IMPORT','RECOVER','LINK','REBIND_IMAGES') else '마을 작업 완료 · 다른 마을 유지')

    def cancel(self,context):
        # Properties/file dialogs can be cancelled before execute creates a job.
        # There is no scene mutation, timer, worker or guard to unwind then.
        if not getattr(self,'_scene',None):return
        if self._task:self._task.request_cancel()
        if self._steps:
            try:
                for _ in self._steps:pass
            except Exception:pass
        self._finish(context,'CANCELLED')



class BC_OT_village_backup_review(bpy.types.Operator):
    bl_idname='building_creator.village_backup_review'
    bl_label='마을 저장 파일의 현재 문서 비교'
    filepath:bpy.props.StringProperty(subtype='FILE_PATH')
    village_id:bpy.props.StringProperty(options={'SKIP_SAVE'})
    filter_glob:bpy.props.StringProperty(default='*.json',options={'HIDDEN'})

    def invoke(self,context,event):
        self.village_id=self.village_id or context.scene.bc_environment.village
        context.window_manager.fileselect_add(self);return {'RUNNING_MODAL'}

    def execute(self,context):
        result=bpy.ops.building_creator.village('EXEC_DEFAULT',action='REVIEW',filepath=self.filepath,village_id=self.village_id)
        # The child owns its modal handler, timer and cancellation lifetime.
        return {'FINISHED'} if result=={'RUNNING_MODAL'} else result

CLASSES=(BC_OT_village,BC_OT_village_backup_review)

