# Adapted from the user-owned Anime VFX add-on; source SHA256: 5db82c38bd1dc7fe5b970327384719da0ac5a41dc104c488161814b5dcd2dfa6
"""Scene-independent, transactional virtual preset folders.

Only this module writes the group document. Preset files are never modified.
"""
from contextlib import contextmanager
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import uuid

FILENAME = '.building_creator_groups.json'
ALL = '__ALL__'
UNASSIGNED = '__UNASSIGNED__'


class ConflictError(ValueError):
    pass


@contextmanager
def file_lock(path):
    """An OS lock is released on process exit; no stale lock-file leases."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write(b'\0')
            stream.flush()
        stream.seek(0)
        try:
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ConflictError('다른 Blender에서 그룹을 저장 중입니다. 다시 시도하세요.') from exc
        try:
            yield
        finally:
            stream.seek(0)
            if os.name == 'nt':
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def atomic_write(path, data):
    encoded = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    fd, temporary = tempfile.mkstemp(prefix='.bc_groups_', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf8', newline='\n') as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def validate(data, library_id):
    if not isinstance(data, dict) or data.get('schema_version') != 1:
        raise ValueError('지원하지 않거나 손상된 그룹 파일입니다.')
    if data.get('library_id') != library_id:
        raise ValueError('다른 라이브러리의 그룹 파일입니다.')
    if type(data.get('revision')) is not int or data['revision'] < 0:
        raise ValueError('그룹 변경 번호가 올바르지 않습니다.')
    groups = data.get('groups')
    if not isinstance(groups, list):
        raise ValueError('그룹 목록이 올바르지 않습니다.')
    ids, siblings = set(), set()
    for group in groups:
        if not isinstance(group, dict):
            raise ValueError('그룹 항목이 올바르지 않습니다.')
        identifier = group.get('id')
        if not isinstance(identifier, str):
            raise ValueError('그룹 ID가 올바르지 않습니다.')
        uuid.UUID(identifier)
        if identifier in ids:
            raise ValueError('그룹 ID가 중복됩니다.')
        ids.add(identifier)
        name = clean_name(group.get('name'))
        if name != group['name']:
            raise ValueError('그룹 이름이 올바르지 않습니다.')
        parent = group.get('parent_id')
        if parent is not None and not isinstance(parent, str):
            raise ValueError('부모 그룹이 올바르지 않습니다.')
        key = (parent, name.casefold())
        if key in siblings:
            raise ValueError('같은 위치에 같은 이름의 폴더가 있습니다.')
        siblings.add(key)
        members = group.get('preset_ids')
        if not isinstance(members, list) or any(not isinstance(i, str) for i in members):
            raise ValueError('프리셋 소속 정보가 올바르지 않습니다.')
        if len(members) != len(set(members)):
            raise ValueError('그룹에 중복된 프리셋이 있습니다.')
        for identifier in members:
            uuid.UUID(identifier)
    parents = {g['id']: g['parent_id'] for g in groups}
    for identifier in parents:
        visited = set()
        while identifier is not None:
            if identifier in visited or identifier not in parents:
                raise ValueError('폴더 계층이 순환하거나 부모가 없습니다.')
            visited.add(identifier)
            identifier = parents[identifier]
    return data


def clean_name(name):
    if not isinstance(name, str):
        raise ValueError('폴더 이름을 입력하세요.')
    name = name.strip()
    if not name or len(name) > 64 or any(c in name for c in '/\\\0\n\r'):
        raise ValueError('폴더 이름은 1~64자로 입력하세요. /와 \\는 사용할 수 없습니다.')
    return name


class GroupStore:
    def __init__(self, root, library_id):
        self.path = Path(root) / FILENAME
        self.library_id = library_id
        self.data = None
        self.undo_stack = []
        self.redo_stack = []

    def read(self):
        if not self.path.exists():
            return None
        return validate(json.loads(self.path.read_text(encoding='utf8')), self.library_id)

    def reload(self):
        self.data = self.read()
        self.clear_history()
        return self.data

    def clear_history(self):
        self.undo_stack.clear()
        self.redo_stack.clear()

    def initialize(self, items):
        """Import used VFX catalogs once, including their implicit parents."""
        with file_lock(self.path.with_suffix('.lock')):
            current = self.read()
            if current is not None:
                self.data = current
                return
            data = dict(schema_version=1, library_id=self.library_id, revision=0, groups=[])
            paths = {}
            for item in sorted(items, key=lambda i: (i['name'].casefold(), i['identity'])):
                parts = item.get('catalog', '').split('/')
                if not parts or parts[0] != 'Building Creator':
                    continue
                parent = None
                for depth in range(1, len(parts)):
                    name = clean_name(parts[depth])
                    key = tuple(part.casefold() for part in parts[1:depth + 1])
                    if key not in paths:
                        group = dict(id=str(uuid.uuid4()), name=name,
                                     parent_id=parent, preset_ids=[])
                        data['groups'].append(group)
                        paths[key] = group
                    parent = paths[key]['id']
                if parent:
                    members = paths[tuple(part.casefold() for part in parts[1:])]['preset_ids']
                    if item['identity'] not in members:
                        members.append(item['identity'])
            validate(data, self.library_id)
            atomic_write(self.path, data)
            self.data = data

    def group(self, identifier, data=None):
        return next((g for g in (self.data if data is None else data)['groups']
                     if g['id'] == identifier), None)

    def _commit(self, candidate):
        if self.data is None:
            raise ValueError('그룹 목록을 먼저 불러오세요.')
        with file_lock(self.path.with_suffix('.lock')):
            current = self.read()
            # Compare the document, not only revision, to detect external edits.
            if current != self.data:
                self.data = current
                self.clear_history()
                raise ConflictError('다른 곳에서 그룹이 변경되어 목록을 갱신했습니다. 다시 시도하세요.')
            candidate['revision'] = self.data['revision'] + 1
            validate(candidate, self.library_id)
            atomic_write(self.path, candidate)
        self.data = candidate

    def change(self, action, **args):
        if self.data is None:
            raise ValueError('그룹 목록을 먼저 불러오세요.')
        candidate = deepcopy(self.data)
        group = self.group(args.get('group_id'), candidate)
        identifier = None
        members = []
        if action in {'ADD','REMOVE','TAKE_OUT','REORDER'}:
            members = list(dict.fromkeys(args.get('preset_ids') or [args.get('preset_id')]))
            for member in members:
                try:
                    uuid.UUID(member)
                except (ValueError, TypeError, AttributeError) as exc:
                    raise ValueError('프리셋 ID가 올바르지 않습니다.') from exc
        if action == 'CREATE':
            parent = args.get('parent_id') or None
            if parent and self.group(parent, candidate) is None:
                raise ValueError('부모 폴더가 없습니다.')
            identifier = str(uuid.uuid4())
            candidate['groups'].append(dict(id=identifier, name=clean_name(args['name']),
                                            parent_id=parent, preset_ids=[]))
        else:
            if group is None:
                raise ValueError('폴더가 없습니다. 목록을 갱신하세요.')
            if action == 'RENAME':
                group['name'] = clean_name(args['name'])
            elif action == 'REPARENT':
                group['parent_id'] = args.get('parent_id') or None
            elif action == 'DELETE':
                remove = {group['id']}
                while True:
                    expanded = remove | {g['id'] for g in candidate['groups'] if g['parent_id'] in remove}
                    if expanded == remove:
                        break
                    remove = expanded
                candidate['groups'] = [g for g in candidate['groups'] if g['id'] not in remove]
            elif action == 'ADD':
                group['preset_ids'].extend(i for i in members if i not in group['preset_ids'])
            elif action == 'REMOVE':
                group['preset_ids'] = [i for i in group['preset_ids'] if i not in members]
            elif action == 'TAKE_OUT':
                # One transaction: taking an item out must undo both memberships
                # together, without changing any of its other group memberships.
                if any(i not in group['preset_ids'] for i in members):
                    raise ValueError('현재 그룹에 없는 프리셋입니다.')
                destination = args.get('destination_id') or None
                target = self.group(destination, candidate) if destination else None
                if destination == group['id'] or destination and target is None:
                    raise ValueError('꺼낼 대상 폴더가 올바르지 않습니다.')
                group['preset_ids'] = [i for i in group['preset_ids'] if i not in members]
                if target is not None:
                    target['preset_ids'].extend(i for i in members if i not in target['preset_ids'])
            elif action == 'REORDER':
                if any(i not in group['preset_ids'] for i in members):
                    raise ValueError('현재 그룹에 없는 프리셋입니다.')
                before = args.get('before_id')
                if before in members:
                    return None
                moving = [i for i in group['preset_ids'] if i in members]
                remaining = [i for i in group['preset_ids'] if i not in members]
                if before is not None and before not in remaining:
                    raise ValueError('정렬 대상이 변경되었습니다.')
                position = remaining.index(before) if before else len(remaining)
                remaining[position:position] = moving
                group['preset_ids'] = remaining
            else:
                raise ValueError('지원하지 않는 그룹 작업입니다.')
        if candidate == self.data:
            return identifier
        previous = deepcopy(self.data)
        self._commit(candidate)
        self.undo_stack.append(previous)
        del self.undo_stack[:-20]
        self.redo_stack.clear()
        return identifier

    def history(self, redo=False):
        source, target = (self.redo_stack, self.undo_stack) if redo else (self.undo_stack, self.redo_stack)
        if not source:
            return False
        previous = deepcopy(self.data)
        candidate = deepcopy(source[-1])
        self._commit(candidate)
        source.pop()
        target.append(previous)
        del target[:-20]
        return True

    def forget_preset(self, identifier):
        """Only called after successful explicit file deletion; never on a missing scan result."""
        if self.data is None:
            return
        candidate = deepcopy(self.data)
        for group in candidate['groups']:
            group['preset_ids'] = [i for i in group['preset_ids'] if i != identifier]
        if candidate != self.data:
            self._commit(candidate)
        self.clear_history()

    def tree(self, collapsed=()):
        if self.data is None:
            return []
        children = {}
        for group in self.data['groups']:
            children.setdefault(group['parent_id'], []).append(group)
        output, pending = [], [(None, -1)]
        while pending:
            parent, depth = pending.pop()
            if parent is not None:
                group = self.group(parent)
                output.append((group, depth, bool(children.get(parent))))
                if parent in collapsed:
                    continue
            for child in sorted(children.get(parent, []), key=lambda g: g['name'].casefold(), reverse=True):
                pending.append((child['id'], depth + 1))
        return output

    def items(self, index, group_id=ALL, query=''):
        if group_id in {ALL, UNASSIGNED}:
            members = set()
            if self.data:
                members = {i for g in self.data['groups'] for i in g['preset_ids']}
            items = sorted((v for k, v in index.items() if group_id == ALL or k not in members),
                           key=lambda i: (i['name'].casefold(), i['identity']))
        else:
            group = self.group(group_id) if self.data else None
            items = [index[i] for i in group['preset_ids'] if i in index] if group else []
        query = query.strip().casefold()
        return [i for i in items if not query or query in i['name'].casefold()]
