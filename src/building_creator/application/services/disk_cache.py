"""Disposable file cache. Nothing outside its verified manifest may be evicted.

The caller chooses persistence explicitly. A temporary session store uses the same
protocol but is removed by its owner on shutdown. Presets and recovery journals
must never be registered here. Leases survive crashes and are conservative when
the owning process cannot be inspected.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import uuid

FORMAT = 'org.buildingcreator.managed-cache'
ORDER = ('scratch', 'invalid', 'rgba', 'thumbnail', 'plan', 'tile')


def _atomic(path, data):
    temp = path.with_name('.' + path.name + '.' + uuid.uuid4().hex)
    try:
        temp.write_text(json.dumps(data, sort_keys=True), encoding='utf8')
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def process_alive(pid):
    """None means unknown, which protects the lease rather than expiring it."""
    if pid == os.getpid():
        return True
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        api.OpenProcess.restype = wintypes.HANDLE
        handle = api.OpenProcess(0x1000, False, pid)
        if not handle:
            return False if ctypes.get_last_error() == 87 else None
        try:
            code = wintypes.DWORD()
            api.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            if not api.GetExitCodeProcess(handle, ctypes.byref(code)):
                return None
            return code.value == 259
        finally:
            api.CloseHandle.argtypes = [wintypes.HANDLE]
            api.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return None


class ManagedCache:
    def __init__(self, root, quota=10 * 1024**3, reserve=2 * 1024**3, alive=process_alive):
        self.root = Path(root).expanduser().resolve() / 'managed-v1'
        self.quota, self.reserve, self.alive = int(quota), int(reserve), alive
        if self.quota < 0 or self.reserve < 0:
            raise ValueError('Negative cache budget')
        self.root.parent.mkdir(parents=True, exist_ok=True)
        marker = self.root / 'owner.json'
        try:
            self.root.mkdir()
        except FileExistsError:
            if self.root.is_symlink() or not marker.is_file():
                raise ValueError('기존 managed-v1 폴더의 소유권을 확인할 수 없습니다. 다른 폴더를 선택하세요.')
        else:
            _atomic(marker, {'format': FORMAT, 'version': 1, 'id': str(uuid.uuid4()), 'path': str(self.root)})
            _atomic(self.root / 'index.json', {'version': 1, 'entries': {}})
        self.owner = json.loads(marker.read_text(encoding='utf8'))
        if (self.owner.get('format') != FORMAT or self.owner.get('version') != 1 or
                self.owner.get('path') != str(self.root)):
            raise ValueError('Cache ownership/version/path mismatch')
        uuid.UUID(self.owner['id'])
        self._read()
        (self.root / 'leases').mkdir(exist_ok=True)

    def _read(self):
        index = json.loads((self.root / 'index.json').read_text(encoding='utf8'))
        if index.get('version') != 1 or not isinstance(index.get('entries'), dict):
            raise ValueError('Unsupported cache index; original files retained')
        return index

    @contextmanager
    def _locked(self):
        # No waiting on the UI thread, and never steal a possibly live lock.
        if json.loads((self.root/'owner.json').read_text(encoding='utf8'))!=self.owner:
            raise ValueError('Cache ownership changed; all files retained')
        lock = self.root / '.write-lock'
        try:
            lock.mkdir()
        except FileExistsError:
            raise OSError('Cache index is busy; skip this disk write')
        try:
            yield
        finally:
            lock.rmdir()

    def _file(self, relative):
        path = self.root / relative
        if (path.is_symlink() or not path.resolve().is_relative_to(self.root) or
                any(p.is_symlink() for p in path.parents if p != self.root.parent)):
            raise ValueError('Cache path escapes its managed directory')
        if path.parts[len(self.root.parts)] not in ORDER:
            raise ValueError('Only disposable cache categories are allowed')
        return path

    def key_path(self, category, key, suffix=''):
        """Pure addressing; the read/write boundary validates live containment."""
        if category not in ORDER or suffix not in ('', '.json', '.png', '.rgba', '.blend', '.log', '.tilepack'):
            raise ValueError('Unsupported cache category or extension')
        token = hashlib.sha256(str(key).encode()).hexdigest()
        return self.root/category/(token+suffix)

    def path(self, category, key, suffix=''):
        path=self.key_path(category,key,suffix)
        path=self._file(path.relative_to(self.root).as_posix())
        path.parent.mkdir(exist_ok=True)
        return path

    def record(self, path, key, category):
        path = Path(path)
        relative = path.relative_to(self.root).as_posix()
        if self._file(relative) != path or relative.split('/')[0] != category:
            raise ValueError('Cache category/path mismatch')
        entry = {'key': str(key), 'category': category, 'size': path.stat().st_size,
                 'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'used': time.time()}
        with self._locked():
            index = self._read()
            index['entries'][relative] = entry
            _atomic(self.root / 'index.json', index)

    def read(self, path, key):
        with self.verified_read(path,key) as (data,_):
            return data

    @contextmanager
    def verified_read(self,path,key,*,expected=None,skip_busy=False):
        """Capture evidence and pin atomically; hold the lease through the caller.

        Migration can require its original manifest snapshot and skip files
        leased since enumeration. Last-use changes alone do not invalidate data.
        """
        relative = Path(path).relative_to(self.root).as_posix()
        token=None;entry=None;busy=False;data=None
        with self._locked():
            current=self._read()['entries'].get(relative)
            if current and current['key']==str(key) and (expected is None or self._same_entry(current,expected)):
                protected=self._protected() if skip_busy else set()
                busy=protected is None or relative in protected
                if not busy:
                    self._file(relative)
                    token=self.root/'leases'/(uuid.uuid4().hex+'.json')
                    _atomic(token,{'owner':self.owner['id'],'pid':os.getpid(),'paths':[relative]})
                    entry=current
        try:
            if entry:
                try:data=self._file(relative).read_bytes()
                except FileNotFoundError:pass
                if data is not None and (len(data)!=entry['size'] or hashlib.sha256(data).hexdigest()!=entry['sha256']):data=None
            yield data,busy
        finally:
            if token:
                try:
                    if data is not None:
                        with self._locked():
                            index=self._read()
                            if self._same_entry(index['entries'].get(relative),entry):
                                index['entries'][relative]['used']=time.time()
                                _atomic(self.root/'index.json',index)
                except (OSError,ValueError):pass
                finally:self.unpin(token)

    @staticmethod
    def _same_entry(first,second):
        return (first is not None and second is not None and
                {k:v for k,v in first.items() if k!='used'}=={k:v for k,v in second.items() if k!='used'})

    @contextmanager
    def read_batch(self,category):
        """One lease/index snapshot per pure planning batch; verify every byte.

        Last-use metadata is merged once after the batch. Concurrent edits never
        replace the captured evidence, and changed user files are not repaired.
        """
        if category not in ORDER:raise ValueError('Invalid batch category')
        token=self.root/'leases'/(uuid.uuid4().hex+'.json');used=set()
        with self._locked():
            entries={k:dict(v) for k,v in self._read()['entries'].items() if v['category']==category}
            _atomic(token,{'owner':self.owner['id'],'pid':os.getpid(),'paths':list(entries)})
        def read(path,key):
            relative=Path(path).relative_to(self.root).as_posix();entry=entries.get(relative)
            if not entry or entry['key']!=str(key):return None
            file=self._file(relative)
            try:
                if file.stat().st_size!=entry['size']:return None
                data=file.read_bytes()
            except FileNotFoundError:return None
            if len(data)!=entry['size'] or hashlib.sha256(data).hexdigest()!=entry['sha256']:return None
            used.add(relative);return data
        # Address/key snapshot only; each payload still needs live read checks.
        read.inventory=tuple((relative,entry['key']) for relative,entry in entries.items())
        try:yield read
        finally:
            try:
                if used:
                    with self._locked():
                        index=self._read()
                        for relative in used:
                            if index['entries'].get(relative)==entries[relative]:index['entries'][relative]['used']=time.time()
                        _atomic(self.root/'index.json',index)
            except (OSError,ValueError):pass
            finally:self.unpin(token)

    def pin(self, paths):
        paths = [self._file(Path(p).relative_to(self.root).as_posix()).relative_to(self.root).as_posix() for p in paths]
        lease = self.root / 'leases' / (uuid.uuid4().hex + '.json')
        with self._locked():
            _atomic(lease, {'owner': self.owner['id'], 'pid': os.getpid(), 'paths': paths})
        return lease

    def unpin(self, token):
        token = Path(token)
        if token.parent != self.root / 'leases' or token.is_symlink():
            raise ValueError('Invalid lease token')
        token.unlink(missing_ok=True)

    @contextmanager
    def lease(self, *paths):
        token = self.pin(paths)
        try:
            yield
        finally:
            self.unpin(token)

    def _protected(self):
        protected = set()
        for file in (self.root / 'leases').glob('*.json'):
            if file.is_symlink():
                return None
            try:
                d = json.loads(file.read_text(encoding='utf8'))
                if d['owner'] != self.owner['id']:
                    return None
                if self.alive(d['pid']) is not False:
                    protected.update(d['paths'])
                else:
                    file.unlink()
            except (ValueError, KeyError, OSError):
                return None  # Unknown owner/job state: do not evict anything.
        return protected

    def collect(self, incoming=0):
        """Return whether a write fits, without deleting unregistered files."""
        with self._locked():
            index = self._read()
            before_count=len(index['entries'])
            fits=self._collect_entries(index,incoming)
            if len(index['entries'])!=before_count:_atomic(self.root/'index.json',index)
            return fits

    def _collect_entries(self,index,incoming=0,physical_incoming=None):
        """Caller holds the index lock through admission AND publication."""
        protected=self._protected()
        if protected is None:return False
        entries=index['entries'];total=sum(e['size'] for e in entries.values())
        free=shutil.disk_usage(self.root).free
        physical=incoming if physical_incoming is None else physical_incoming
        def fits():return total+incoming<=self.quota and free-physical>=self.reserve
        for relative,entry in sorted(entries.copy().items(),key=lambda p:(ORDER.index(p[1]['category']),p[1]['used'])):
            if fits():break
            if relative in protected:continue
            path=self._file(relative)
            if path.exists():
                if path.stat().st_size!=entry['size'] or hashlib.sha256(path.read_bytes()).hexdigest()!=entry['sha256']:continue
                path.unlink();free+=entry['size']
            total-=entry['size'];del entries[relative]
        return fits()

    def write_many(self,items):
        """Publish bounded immutable payloads with one lease/collection/index write.

        Existing bytes are verified, never blindly replaced. Failure before the
        manifest commit removes only newly created, still-identical unregistered
        payloads. File errors remain disposable-cache failures for the caller.
        """
        report={'written':0,'reused':0,'skipped':0,'bytes_written':0}
        entries=[]
        for path,key,category,data in items:
            relative=Path(path).relative_to(self.root).as_posix();file=self._file(relative)
            if relative.split('/')[0]!=category:raise ValueError('Cache category/path mismatch')
            entries.append((relative,file,str(key),category,data,hashlib.sha256(data).hexdigest()))
        if not entries:return report
        if len({r for r,*_ in entries})!=len(entries):raise ValueError('Duplicate batch path')
        created=[]
        with self.lease(*(file for _,file,*_ in entries)):
            with self._locked():
                index=self._read()
                new={relative for relative,file,*_ in entries if not file.exists()}
                physical=sum(len(data) for relative,_,_,_,data,_ in entries if relative in new)
                net=physical-sum(index['entries'].get(relative,{}).get('size',0) for relative in new)
                before_count=len(index['entries'])
                fits=self._collect_entries(index,net,physical) if physical else True
                if len(index['entries'])!=before_count:_atomic(self.root/'index.json',index)
                if not fits:report['skipped']=len(entries);return report
                try:
                    parents=set()
                    for relative,_,key,category,data,sha in entries:
                        file=self._file(relative);known=index['entries'].get(relative)
                        if file.exists():
                            existing=file.read_bytes()
                            if (not known or len(existing)!=known['size'] or
                                    hashlib.sha256(existing).hexdigest()!=known['sha256'] or
                                    known['key']!=key or known['category']!=category or existing!=data):
                                report['skipped']+=1;continue
                            report['reused']+=1
                        else:
                            # An externally removed existing file was not part
                            # of admission. Never allocate unreserved bytes.
                            if relative not in new:report['skipped']+=1;continue
                            if file.parent not in parents:file.parent.mkdir(exist_ok=True);parents.add(file.parent)
                            # Do not repeat a full content-addressed filename in
                            # its staging name. On Windows this can exceed the
                            # process path limit even when the payload fits.
                            temp=file.with_name('.bc-write-'+uuid.uuid4().hex)
                            try:
                                temp.write_bytes(data)
                                stat=temp.stat();identity=stat.st_dev,stat.st_ino
                                # Publish without replacing a file created after
                                # the existence check, including an external edit.
                                try:os.link(temp,file)
                                except FileExistsError:report['skipped']+=1;continue
                            finally:temp.unlink(missing_ok=True)
                            created.append((relative,file,sha,identity))
                            report['written']+=1;report['bytes_written']+=len(data)
                        index['entries'][relative]={'key':key,'category':category,'size':len(data),'sha256':sha,'used':time.time()}
                    if report['written'] or report['reused']:_atomic(self.root/'index.json',index)
                except BaseException:
                    # An uncertain atomic replace may already have committed.
                    # Keep registered entries and anything a user changed later.
                    try:registered=self._read()['entries']
                    except (OSError,ValueError):registered=None
                    if registered is not None:
                        for relative,file,sha,identity in created:
                            file=self._file(relative)
                            if relative not in registered and file.exists():
                                stat=file.stat()
                                if (stat.st_dev,stat.st_ino)==identity and hashlib.sha256(file.read_bytes()).hexdigest()==sha:file.unlink()
                    raise
        return report

    def write(self, path, key, category, data):
        # All cache payloads are immutable. Refreshes publish a new content key;
        # identical registered bytes may be reused even when quota is full.
        result=self.write_many([(path,key,category,data)])
        return bool(result['written'] or result['reused'])

    def migrate_from(self,source_root,*,cancelled=lambda:False):
        """Copy verified disposable entries; never move/delete/adopt source files.

        Untagged pre-managed directories cannot establish ownership and are
        refused. Changed files, live jobs and unknown lease owners stay untouched.
        Cancellation stops between entries; completed verified copies remain cache.
        """
        base=Path(source_root).expanduser().resolve()
        if base.name=='managed-v1':base=base.parent
        if not (base/'managed-v1'/'owner.json').is_file():
            raise ValueError('검증 가능한 캐시 소유권·목록이 없습니다. 원본을 보존하고 다시 생성하세요.')
        source=ManagedCache(base,reserve=0)
        if source.root==self.root:raise ValueError('원본과 대상 캐시가 같습니다.')
        with source._locked():
            protected=source._protected();entries=source._read()['entries']
        if protected is None:raise ValueError('기존 캐시의 실행 중 작업 소유권을 확인할 수 없습니다.')
        result={'copied':0,'changed_or_missing':0,'protected':0,'excluded':0,'full':0,'cancelled':False}
        for relative,entry in entries.items():
            if cancelled():result['cancelled']=True;break
            category=entry['category']
            suffixes={'plan':('.json',),'tile':('.json','.tilepack'),'thumbnail':('.png','.json'),'rgba':('.rgba',)}
            if category not in suffixes or Path(relative).suffix not in suffixes[category] or entry['size']>128*1024**2:
                result['excluded']+=1;continue
            if relative in protected:result['protected']+=1;continue
            with source.verified_read(source._file(relative),entry['key'],expected=entry,skip_busy=True) as (data,busy):
                if busy:result['protected']+=1;continue
                if data is None:result['changed_or_missing']+=1;continue
                target=self._file(relative);target.parent.mkdir(exist_ok=True)
                with self.lease(target):
                    if not self.write(target,entry['key'],category,data):result['full']+=1;continue
                    if self.read(target,entry['key'])!=data:raise OSError('Migrated cache verification failed')
                    result['copied']+=1
        return result
