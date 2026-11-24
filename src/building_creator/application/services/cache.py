"""Bounded immutable logical-plan cache; no Blender references or canonical writes."""
from collections import OrderedDict
from copy import deepcopy
from threading import RLock,Event
from contextlib import contextmanager
import json
from building_creator.core.values import canonical_json,digest
from building_creator.core.contracts.generation import GenerationPlan,PlannedComponent
from building_creator.application.services import kit_recipe_transport, tile_transport

_disk_default=(None,'')


def configure_default_disk(store=None,namespace=''):
    global _disk_default
    _disk_default=store,namespace


class PlanCache:
    def __init__(self,max_entries=16,max_components=100000):
        self.max_entries=max_entries; self.max_components=max_components; self._entries=OrderedDict()
        self._lock=RLock()
        self._kit_recipes=OrderedDict()
        self._reuse_counts=dict(full_plan_hits=0,full_plan_misses=0,kit_recipe_hits=0,kit_recipe_misses=0,
                                kit_ram_hits=0,kit_disk_hits=0,kit_bytes_read=0,kit_bytes_stored=0)
        self.disk_store,self.namespace=_disk_default

    def configure_disk(self,store=None,namespace=''):
        with self._lock:
            if store is not self.disk_store or namespace != self.namespace:
                self._kit_recipes.clear()
            self.disk_store,self.namespace=store,namespace

    @property
    def plan_cache_enabled(self):
        return self.max_entries>0 or bool(self.disk_store)

    @property
    def kit_recipe_enabled(self):
        return self.max_components > 0 and (self.max_entries > 0 or (self.disk_store is not None and bool(self.namespace)))

    def reuse_counts(self):
        """Take an atomic observation without warming or clearing either cache."""
        with self._lock:
            return self._reuse_counts.copy()

    def get(self,key):
        if self.max_entries<=0 and not self.disk_store:return None
        with self._lock:
            plan=self._get_plan(key)
            self._reuse_counts['full_plan_hits' if plan is not None else 'full_plan_misses']+=1
            return plan

    def _get_plan(self,key):
        value=self._entries.get(key)
        if value is not None:
            self._entries.move_to_end(key)
            return value
        if self.disk_store:
            token=digest([self.namespace,key])
            try:
                path=self.disk_store.key_path('plan',token,'.json')
                raw=self.disk_store.read(path,token)
                if raw is not None:
                    data=json.loads(raw)
                    if data['version']!=1 or data['key']!=token or len(data['components'])>self.max_components:
                        return None
                    entries=tuple(PlannedComponent(cid,payload) for cid,payload in data['components'])
                    value=GenerationPlan(data['owner'],data['input_hash'],entries)
                    if value.hash!=data['hash']:return None
                    self._remember(key,value)
            except (OSError,ValueError,KeyError,TypeError):
                return None
        return value

    def put(self,key,plan):
        if self.max_entries<=0 and not self.disk_store:return
        with self._lock:
            if len(plan.components)>self.max_components:
                return
            self._remember(key,plan)
            if self.disk_store:
                token=digest([self.namespace,key])
                try:
                    path=self.disk_store.path('plan',token,'.json')
                    data=canonical_json({'version':1,'key':token,'owner':plan.building_id,'input_hash':plan.input_hash,
                        'hash':plan.hash,'components':[[c.component_id,c.canonical_payload] for c in plan.components]}).encode('utf8')
                    self.disk_store.write(path,token,'plan',data)
                except (OSError,ValueError):
                    pass  # Disposable I/O cannot affect the generated result.

    def _remember(self,key,plan):
        if self.max_entries<=0:return
        self._entries[key]=plan; self._entries.move_to_end(key)
        while len(self._entries)>self.max_entries or sum(len(v.components) for v in self._entries.values())>self.max_components:
            self._entries.popitem(last=False)

    def _kit_token(self, key):
        return digest(['built-in-kit-layout', kit_recipe_transport.VERSION, self.namespace, key])

    def _remember_kit(self, key, value):
        if self.max_entries <= 0:
            return
        self._kit_recipes[key] = deepcopy(value)
        self._kit_recipes.move_to_end(key)
        while len(self._kit_recipes) > min(self.max_entries, 8):
            self._kit_recipes.popitem(last=False)

    def kit_recipe(self, key):
        if not self.kit_recipe_enabled:
            return None
        with self._lock:
            if key in self._kit_recipes:
                self._kit_recipes.move_to_end(key)
                self._reuse_counts['kit_ram_hits'] += 1
                self._reuse_counts['kit_recipe_hits'] += 1
                return deepcopy(self._kit_recipes[key])
            if self.disk_store and self.namespace:
                token = self._kit_token(key)
                try:
                    raw = self.disk_store.read(self.disk_store.key_path('plan', token, '.json'), token)
                    if raw is not None:
                        self._reuse_counts['kit_bytes_read'] += len(raw)
                        recipe = kit_recipe_transport.decode(token, raw, min(self.max_components, 2048))
                        self._remember_kit(key, recipe)
                        self._reuse_counts['kit_recipe_hits'] += 1
                        self._reuse_counts['kit_disk_hits'] += 1
                        return recipe
                except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
                    pass
            self._reuse_counts['kit_recipe_misses'] += 1
            return None

    def store_kit_recipe(self, key, value):
        if not self.kit_recipe_enabled or len(value[0]) > min(self.max_components, 2048):
            return
        with self._lock:
            self._remember_kit(key, value)
            if self.disk_store and self.namespace:
                token = self._kit_token(key)
                try:
                    data = kit_recipe_transport.encode(token, value)
                    path = self.disk_store.key_path('plan', token, '.json')
                    if self.disk_store.write(path, token, 'plan', data):
                        self._reuse_counts['kit_bytes_stored'] += len(data)
                except (OSError, ValueError, TypeError, OverflowError, RecursionError):
                    pass

    def clear(self):
        with self._lock:
            self._entries.clear()
            self._kit_recipes.clear()
            for key in self._reuse_counts:self._reuse_counts[key]=0


class ComponentCache:
    """Bounded immutable tile transport with explicit RAM/disk/miss work counts."""
    def __init__(self,max_bytes=64*1024**2):
        self.max_bytes=max_bytes;self._entries=OrderedDict();self._bytes=0;self._lock=RLock()
        self.disk_store,self.namespace=_disk_default
        self._reader=None
        self._packs={};self._pack_data=OrderedDict();self._pack_bytes=0
        self._planning=Event();self._sessions=0
        self._writes=None;self._write_bytes=0
        self.metrics={k:0 for k in ('memory_hits','disk_hits','misses','bytes_read','bytes_written','write_skipped',
                                  'pack_reads','legacy_reads','files_written','transport_bytes')}

    def configure_disk(self,store=None,namespace=''):
        with self._lock:
            if namespace!=self.namespace:self.clear()
            self.disk_store,self.namespace=store,namespace

    @property
    def planning(self):
        """Nonblocking lifecycle observation, including cancelled workers."""
        return self._planning.is_set()

    def _remember(self,key,value):
        size=len(value.payload_json.encode('utf8'))
        if key in self._entries:self._bytes-=self._entries.pop(key)[1]
        if size<=self.max_bytes:
            self._entries[key]=(value,size);self._bytes+=size
        while self._bytes>self.max_bytes:
            _,(_,size)=self._entries.popitem(last=False);self._bytes-=size

    def lookup(self,key):
        with self._lock:
            if key in self._entries:
                value=self._entries[key][0];self._entries.move_to_end(key);self.metrics['memory_hits']+=1
                return value,'memory'
            if self.disk_store:
                if self._writes is None:
                    with self.read_session():return self.lookup(key)
                token=digest(['environment-tile-v1',self.namespace,key])
                try:
                    raw=self._disk_read(token)
                    if raw is not None:
                        self.metrics['transport_bytes']+=len(raw);d=json.loads(raw)
                        value=PlannedComponent.from_canonical(d['component_id'],d['payload'],d['hash'])
                        if d['version']==1 and d['key']==token:
                            self._remember(key,value);self.metrics['disk_hits']+=1;return value,'disk'
                except (OSError,ValueError,KeyError,TypeError):pass
            self.metrics['misses']+=1;return None,'miss'

    def _disk_read(self,token):
        read=self._reader or self.disk_store.read
        for relative,pack_key in self._packs.get(token,()):
            if relative not in self._pack_data:
                values={};size=0
                try:
                    data=read(self.disk_store.root/relative,pack_key)
                    if data is not None:
                        self.metrics['bytes_read']+=len(data);self.metrics['pack_reads']+=1
                        values=tile_transport.unpack(pack_key,data);size=len(data)
                except (OSError,ValueError,KeyError,TypeError):pass
                self._pack_data[relative]=(values,size);self._pack_bytes+=size
                # At most 8 MiB of read transport, or one oversized member pack.
                # Canonical component RAM has its own independent 64 MiB bound.
                while len(self._pack_data)>1 and (self._pack_bytes>8*1024**2 or len(self._pack_data)>16):
                    _,(_,old_size)=self._pack_data.popitem(last=False);self._pack_bytes-=old_size
            self._pack_data.move_to_end(relative)
            raw=self._pack_data[relative][0].get(token)
            if raw is not None:return bytes(raw)
        raw=read(self.disk_store.key_path('tile',token,'.json'),token)
        if raw is not None:self.metrics['bytes_read']+=len(raw);self.metrics['legacy_reads']+=1
        return raw

    def put(self,key,value):
        with self._lock:
            self._remember(key,value)
            if self.disk_store:
                token=digest(['environment-tile-v1',self.namespace,key])
                try:
                    data=canonical_json({'version':1,'key':token,'component_id':value.component_id,
                                         'payload':value.canonical_payload,'hash':value.hash}).encode('utf8')
                    if self._writes is not None:
                        self._writes.append((token,data));self._write_bytes+=len(data)
                        if len(self._writes)>=256 or self._write_bytes>=8*1024**2:self._flush_writes()
                        return
                    if self.disk_store.write(self.disk_store.path('tile',token,'.json'),token,'tile',data):
                        self.metrics['bytes_written']+=len(data);self.metrics['files_written']+=1;return
                except (OSError,ValueError):pass
                self.metrics['write_skipped']+=1

    def _flush_writes(self):
        if not self._writes:return
        batch=self._writes;self._writes=[];self._write_bytes=0
        try:
            key,data=tile_transport.pack(batch)
            result=self.disk_store.write_many([(self.disk_store.key_path('tile',key,'.tilepack'),key,'tile',data)])
            self.metrics['bytes_written']+=result['bytes_written'];self.metrics['write_skipped']+=len(batch)*result['skipped']
            self.metrics['files_written']+=result['written']
        except (OSError,ValueError):self.metrics['write_skipped']+=len(batch)

    def clear(self):
        with self._lock:self._entries.clear();self._bytes=0

    @contextmanager
    def read_session(self):
        with self._lock:
            self._sessions+=1;self._planning.set()
            try:
                with self._read_session():yield
            finally:
                self._sessions-=1
                if not self._sessions:self._planning.clear()

    @contextmanager
    def _read_session(self):
        with self._lock:
            if self._writes is not None or self.disk_store is None:
                yield;return
            session=self.disk_store.read_batch('tile')
            entered=False
            try:self._reader=session.__enter__();entered=True
            except (OSError,ValueError):self._reader=None
            self._packs={};self._pack_data=OrderedDict();self._pack_bytes=0
            if self._reader:
                for relative,key in self._reader.inventory:
                    if not relative.endswith('.tilepack'):continue
                    try:
                        for token in tile_transport.members(key):self._packs.setdefault(token,[]).append((relative,key))
                    except (ValueError,TypeError):continue
            self._writes=[];self._write_bytes=0
            try:yield
            finally:
                try:self._flush_writes()
                finally:
                    self._writes=None;self._reader=None;self._packs={};self._pack_data.clear();self._pack_bytes=0
                    if entered:
                        try:session.__exit__(None,None,None)
                        except (OSError,ValueError):pass
