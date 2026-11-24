"""One transaction over a design source and every environment using its plots."""
from building_creator.core.contracts.generation import ChangeSet
from building_creator.core.values import digest


class LinkedDesignAdapter:
    def __init__(self, building, environments, document, plans, previous_plans, changes):
        self.adapters = [building, *environments]
        self.documents = [document.blueprint, *document.environments]
        self.plans = plans
        self.owners = [d.building_id for d in self.documents]
        self.routes = {c.component_id: i for sequence in (previous_plans, plans)
                       for i, p in enumerate(sequence) for c in p.components}
        self.changes = []
        for i, adapter in enumerate(self.adapters):
            subset = ChangeSet(self.owners[i], changes.before_hash, changes.after_hash,
                               tuple(c for c in changes.changes if self.routes[c.component_id] == i))
            self.changes.append(subset)
            if hasattr(adapter, 'configure_changes'): adapter.configure_changes(subset)

    def snapshot_steps(self, owner, time_budget=.012):
        snapshots = []
        try:
            for adapter, key in zip(self.adapters, self.owners):
                snapshots.append((yield from adapter.snapshot_steps(key, time_budget)))
        except BaseException:
            # No mutation has begun. Release completed sibling backups as well.
            for adapter in self.adapters[:len(snapshots)]:
                if hasattr(adapter, '_release_snapshot'): adapter._release_snapshot()
                else: adapter.city._release(); adapter.environment._release()
            raise
        return snapshots

    def configure_blueprint(self,document):
        if hasattr(self.adapters[0],'configure_blueprint'):
            self.adapters[0].configure_blueprint(self.documents[0])

    def signature(self, snapshots):
        return digest([a.signature(s) for a, s in zip(self.adapters, snapshots)])

    def snapshot_signature_steps(self, owner, time_budget=.012):
        values = []
        for a, key in zip(self.adapters, self.owners):
            if hasattr(a, 'snapshot_signature_steps'):
                value = yield from a.snapshot_signature_steps(key, time_budget)
            else: value = a.snapshot_signature(key)
            values.append(value); yield len(values), len(self.adapters)
        return digest(values)

    def begin(self, context):
        for a in self.adapters: a.begin(context)

    def apply(self, change, context):
        index = self.routes[change.component_id]
        self.adapters[index].apply(change, context)

    def flush(self):
        for a in self.adapters: a.flush()

    def flush_steps(self, time_budget=.012):
        for a in self.adapters: yield from a.flush_steps(time_budget)

    def bindings_steps(self, owner, time_budget=.012):
        bindings = []
        for index, (a, key) in enumerate(zip(self.adapters, self.owners)):
            rows = yield from a.bindings_steps(key, time_budget)
            if index:
                # The new source is not persisted yet. Validate membership against
                # its proposed plan, excluding transaction-pending deletions.
                from building_creator.blender.adapters.city import source_facts
                facts = source_facts(self.owners[0], self.plans[0], self.adapters[0].pending_delete)
                design_ids = {c.component_id for c in self.plans[index].components
                              if c.payload['geometry'].get('kind') == 'CITY_DESIGN'
                              and c.payload['geometry']['design_id'] == self.owners[0]}
                for row in rows:
                    if row['component_id'] in design_ids: row['actual_hash'] = digest(facts)
            bindings.extend(rows)
        return bindings

    def persist_steps(self, document, plan):
        for a, d, p in zip(self.adapters, self.documents, self.plans):
            if hasattr(a, 'persist_steps'): yield from a.persist_steps(d, p)
            else: a.persist(d, p); yield 1, 1

    def commit_steps(self, context, time_budget=.012):
        for a in self.adapters:
            yield from a.commit_steps(context, time_budget)

    def record_committed(self, changes):
        for a, subset in zip(self.adapters, self.changes): a.record_committed(subset)

    def restore_steps(self, snapshots, context, time_budget=.012):
        for a, key, saved in reversed(list(zip(self.adapters, self.owners, snapshots))):
            yield from a.restore_steps(saved, context, time_budget)
