"""Route the atomic environment+city plan through existing adapters."""
from building_creator.blender.adapters.environment import EnvironmentAdapter
from building_creator.blender.adapters.city import CityAdapter, load_city
from building_creator.core.values import digest


class EnvironmentCityAdapter:
    def __init__(self, scene, city_id):
        self.environment = EnvironmentAdapter(scene)
        self.city = CityAdapter(scene)
        self.city_id = city_id
        self.retiring_designs = frozenset()
        self.retirement_identity = frozenset()

    def snapshot(self, owner):
        a = self.environment.snapshot(owner)
        try:
            b = self.city.snapshot(self.city_id)
            self.city._saved = b
        except Exception:
            self.environment._release()
            raise
        return (a, b)

    def configure_changes(self, changes):
        self.environment.configure_changes(changes)
        self.city.configure_changes(changes)

    def snapshot_steps(self,owner,time_budget=.012):
        a=self.environment.snapshot(owner)
        try:
            yield 1,2
            b=self.city.snapshot(self.city_id);self.city._saved=b
        except BaseException:
            self.environment._release();raise
        return a,b

    def signature(self, snapshot):
        return digest([self.environment.signature(snapshot[0]), self.city.signature(snapshot[1])])

    def snapshot_signature(self, owner):
        return digest([self.environment.snapshot_signature(owner), self.city.snapshot_signature(self.city_id)])

    def begin(self, context):
        self.environment.begin(context); self.city.begin(context)

    def observation_slice(self):
        self.environment.observation_slice()

    def end_observation_slice(self):
        self.environment.end_observation_slice()

    def apply(self, change, context):
        kind = (change.after or change.before).geometry_value('kind')
        if kind.startswith('CITY_'):
            self.environment._in_apply_slice = False
            self.city.apply(change, context)
        else:
            self.environment.apply(change, context)

    def flush(self):
        self.city.flush(); self.environment.flush()

    def flush_steps(self,time_budget=.012):
        self.city.flush()
        yield
        yield from self.environment.flush_steps(time_budget,evaluate=False)

    def bindings_steps(self,owner,time_budget=.012):
        a=yield from self.environment.bindings_steps(owner,time_budget)
        yield len(a),len(a)
        return a+self.city.bindings(self.city_id)

    def bindings(self, owner):
        return self.environment.bindings(owner)+self.city.bindings(self.city_id)

    def _retirement(self, *, final=False):
        from building_creator.blender.source_retirement import prepare, identity
        receipt = prepare(self.retiring_designs, owner_scene=self.city.scene, deleting_roots=self.city.pending_delete,
                          final=final)
        changed = identity(receipt) ^ self.retirement_identity
        if changed:
            raise ValueError("삭제 준비 이후 설계 원본이 변경되었습니다: " + ", ".join(name for _, name, _ in sorted(changed)))
        return receipt

    def persist(self, document, plan):
        if self.retiring_designs:
            self._retirement()
        self.environment.persist(document.environment, self.environment_plan)
        self.city.persist(document.city, document.city.plan(document.environment.data.get('frames')))

    def commit(self, context):
        if self.retiring_designs:
            from building_creator.blender.source_retirement import release
            # Neither placement unlink nor source disposal can precede this final
            # user-graph check. No modal yield separates it from native destruction.
            receipt = self._retirement(final=True)
            self.environment.commit(context)
            release(receipt, self.city.pending_delete)
            self.city.pending_delete.clear()
            self.city._release()
        else:
            self.city.commit(context); self.environment.commit(context)

    def commit_steps(self,context,time_budget=.012):
        if self.retiring_designs:
            self.commit(context)
            return
        self.city.commit(context)
        yield
        yield from self.environment.commit_steps(context,time_budget)

    def record_committed(self,changes):
        from building_creator.blender.undo_scope import record
        record(self.environment.scene,changes)

    def restore(self, snapshot, context):
        self.city.restore(snapshot[1], context,evaluate=False)
        self.environment.restore(snapshot[0], context)

    def restore_steps(self,snapshot,context,time_budget=.012):
        self.city.restore(snapshot[1],context,evaluate=False)
        yield
        yield from self.environment.restore_steps(snapshot[0],context,time_budget)
