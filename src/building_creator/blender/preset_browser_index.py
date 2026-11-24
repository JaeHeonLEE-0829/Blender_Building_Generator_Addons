"""Building/city providers for the vendored VFX browser. No VFX runtime import."""
from pathlib import Path
from array import array
import hashlib
import time
import uuid
from collections import OrderedDict
import bpy
from building_creator.core.preset_groups import GroupStore
from building_creator.blender import city_catalog, thumbnail_jobs
from building_creator.blender.persistence import presets

_libraries={}


class BrowserLibrary:
    def __init__(self,mode,scene):
        self.mode=mode
        self.scene=scene  # Presentation lifetime only; close_all invalidates across undo/load.
        city_id=scene.get('bc_city_document','')
        if city_id:
            import json
            city_id=json.loads(city_id)['city_id']
        key=('DESIGN' if mode=='LAYOUT' else mode)+(':'+city_id if mode=='CITY' else '')
        self.library_id=str(uuid.uuid5(uuid.NAMESPACE_URL,'building-creator:'+str(presets.directory())+':'+key))
        self.root=presets.directory().parent/'browser'/self.library_id
        self.root.mkdir(parents=True,exist_ok=True)
        self.store=GroupStore(self.root,self.library_id);self.store.reload()
        from building_creator.blender import cache_runtime
        self.cache_store=cache_runtime.derived_store(256*256*4)
        self.cache=self.cache_store.path('rgba','directory').parent
        self.memory_previews=OrderedDict()
        self.leases=[]
        self.error='';self.warnings=[];self.items={};self.process=None;self.generation=0
        self.pending=True;self.previews=[];self.seen={};self.last_poll=0
        self.initialized=False

    def refresh(self):self.pending=True

    def poll(self):
        changed=False
        if self.pending:
            self.pending=False
            try:
                if self.mode=='STARTER':
                    from building_creator.blender.environment_starters import catalog
                    metadata=catalog(self.scene)
                elif self.mode=='LIGHT':
                    from building_creator.blender.persistence import lighting_presets
                    metadata=lighting_presets.entries()
                elif self.mode in ('VILLAGE','ENVIRONMENT'):
                    from building_creator.blender.persistence import villages
                    metadata=villages.entries(self.mode)
                else:metadata=city_catalog.entries(self.scene,True)
                self.items={}
                for key,item in metadata.items():
                    if self.mode in ('DESIGN','LAYOUT') and not key.startswith('preset:'):continue
                    # Folder membership uses provider-independent UUIDs, not enum
                    # strings such as "preset:...json" or Blender object names.
                    # The existing preset filename is its persistent library ID.
                    identity=str(uuid.uuid5(uuid.UUID(self.library_id),key))
                    value=dict(item,identity=identity,preview=None,preview_size=[256,256])
                    self.items[identity]=value
                    path=item.get('thumbnail')
                    if path and not Path(path).is_file():
                        if item.get('village_preset'):thumbnail_jobs.village(item['village_preset'])
                        elif item.get('lighting_preset'):thumbnail_jobs.lighting(item['lighting_preset'])
                        elif item.get('design_id'):thumbnail_jobs.design(item['design_id'])
                        elif item.get('path'):thumbnail_jobs.preset(item['path'])
                if self.store.data is None:self.store.initialize(list(self.items.values()))
                self.initialized=True;changed=True
            except Exception as exc:self.error=str(exc)
        # At most one image decode per input-timer tick, never in draw/mousemove.
        for key,item in self.items.items():
            path=item.get('thumbnail')
            if not path or not Path(path).is_file():continue
            stamp=Path(path).stat().st_mtime_ns
            if self.seen.get(key)==stamp:continue
            name=hashlib.sha256((str(path)+str(stamp)).encode()).hexdigest()+'.rgba'
            dest=self.cache/name
            lease=None
            try:
                data=None
                try:
                    lease=self.cache_store.pin([dest]);data=self.cache_store.read(dest,name)
                except (OSError,ValueError):pass
                if data is None:
                    image=bpy.data.images.load(str(path),check_existing=False)
                    try:
                        image.scale(256,256)
                        values=array('f',[0.])*(256*256*4);image.pixels.foreach_get(values)
                        pixels=bytes(max(0,min(255,round(v*255))) for v in values)
                        try:stored=self.cache_store.write(dest,name,'rgba',pixels)
                        except (OSError,ValueError):stored=False
                        if not stored:
                            self.memory_previews[name]=pixels
                            while len(self.memory_previews)>64:self.memory_previews.popitem(last=False)
                    finally:bpy.data.images.remove(image)
                item.update(preview=name,preview_size=[256,256]);self.seen[key]=stamp;changed=True
                self.leases.append(lease);lease=None
            except Exception as exc:self.error=str(exc)
            finally:
                if lease:self.cache_store.unpin(lease)
            break
        if changed:self.generation+=1
        return changed

    def preview_bytes(self,name):
        if name in self.memory_previews:
            self.memory_previews.move_to_end(name);return self.memory_previews[name]
        try:return (self.cache/name).read_bytes()
        except FileNotFoundError:
            for key,item in self.items.items():
                if item.get('preview')==name:self.seen.pop(key,None)
            raise


def get_library(mode='DESIGN',scene=None):
    scene=scene or bpy.context.scene
    key=(mode,scene.as_pointer())
    if key not in _libraries:_libraries[key]=BrowserLibrary(mode,scene)
    return _libraries[key]


def shutdown():
    for library in _libraries.values():
        for lease in library.leases:
            library.cache_store.unpin(lease)
    _libraries.clear()


def activate(library,item,context):
    if item.get('missing'):raise ValueError('누락된 참조: '+str(item['missing'][0]))
    if library.mode=='LIGHT':
        from building_creator.blender.look_runtime import load_preset
        load_preset(context.scene,item['path'],item['hash'])
    elif library.mode in ('VILLAGE','ENVIRONMENT'):
        if library.mode=='ENVIRONMENT':
            from building_creator.blender.persistence import villages
            preset,_=villages.read(item['path'],item['hash'])
            if preset['payload']['city']['placements']:raise ValueError('건물 배치가 있는 묶음은 마을 브라우저에서 명시적으로 선택하세요.')
        bpy.ops.building_creator.village('INVOKE_DEFAULT',action='IMPORT',filepath=item['path'],expected_file_hash=item['hash'])
    elif library.mode=='LAYOUT':
        from building_creator.blender.parcel_layout import add_presets
        add_presets(context.scene,[item])
        context.scene.bc_environment.message='자동배치 목록에 추가: '+item['name']
    elif library.mode=='STARTER':
        s=context.scene.bc_environment
        if s.busy:raise ValueError('생성이 끝난 뒤 시작 건물을 선택하세요.')
        setattr(s,'starter_'+str(s.starter_slot),item['key'])
        s.message=str(s.starter_slot+1)+'번 건물: '+item['name']+' · 블록아웃 미리보기를 갱신하세요.'
    elif library.mode=='DESIGN':
        from building_creator.operators.building import authoring_scene,selected_id
        settings=authoring_scene(context,selected_id(context)).bc_settings
        settings.building_preset=item['key'].removeprefix('preset:')
        bpy.ops.building_creator.design_transition('INVOKE_DEFAULT',target_profile='',preset_path='',building_id='',expected_hash='')
    else:
        context.scene.bc_city.catalog=item['key']
        bpy.ops.building_creator.city_place('INVOKE_DEFAULT',mode='PLACE')
