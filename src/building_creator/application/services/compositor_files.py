"""Exclusive output publication and receipt-bound rollback; never cache ownership."""
from pathlib import Path
import hashlib,json,os,uuid


def receipt(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file():raise ValueError('출력 파일이 일반 소유 파일이 아닙니다: '+str(path))
    before=path.stat();sha=hashlib.sha256(path.read_bytes()).hexdigest();after=path.stat()
    if (before.st_ino,before.st_size,before.st_mtime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns):raise ValueError('출력 파일을 검사하는 중 변경됐습니다.')
    return {'sha256':sha,'inode':after.st_ino,'bytes':after.st_size}


class Publication:
    def __init__(self,parent):
        parent=Path(parent).resolve(strict=True)
        if not parent.is_dir():raise ValueError('존재하는 시퀀스 저장 폴더를 명시적으로 선택하세요.')
        self.root=parent/('BC-sequence-'+uuid.uuid4().hex);self.root.mkdir(exist_ok=False);self.identity=self.root.stat().st_ino;self.files={}

    def _check(self):
        if self.root.is_symlink() or not self.root.is_dir() or self.root.stat().st_ino!=self.identity:raise ValueError('생성한 결과 폴더의 실제 소유권이 바뀌었습니다.')

    def write(self,name,data):
        self._check()
        if Path(name).name!=name or name in ('.','..'):raise ValueError('결과 파일 경로가 새 결과 폴더 밖입니다.')
        path=self.root/name
        # Exclusive native creation never replaces a concurrently created file.
        with path.open('xb') as stream:
            identity=os.fstat(stream.fileno()).st_ino
            try:stream.write(data);stream.flush();os.fsync(stream.fileno())
            except BaseException:
                # Partial bytes are not a verified output; preserve them as evidence.
                raise
        record=receipt(path)
        if record['inode']!=identity or record['sha256']!=hashlib.sha256(data).hexdigest():raise ValueError('게시한 출력이 작성 바이트와 다릅니다.')
        self.files[name]=record;return record

    def publish(self,rows,metadata):
        try:
            for row in rows:
                path=Path(row['path']);record=receipt(path)
                if record!=row['receipt'] or path.read_bytes()[:8]!=b'\x89PNG\r\n\x1a\n':raise ValueError('완료한 PNG 바이트가 변경됐습니다: '+str(path))
                self.write(row['name'],path.read_bytes())
            manifest={**metadata,'files':self.files.copy(),'complete':True,'version':1}
            self.write('sequence.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode('utf8'))
            return manifest
        except BaseException:self.rollback();raise

    def rollback(self):
        self._check();retained=[]
        for name,expected in self.files.items():
            path=self.root/name
            if not path.exists():continue
            if not path.is_symlink() and receipt(path)==expected:path.unlink()
            else:retained.append(str(path))
        try:self.root.rmdir()
        except OSError:retained.extend(str(p) for p in self.root.iterdir() if str(p) not in retained)
        return retained
