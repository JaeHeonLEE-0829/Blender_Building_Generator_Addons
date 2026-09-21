"""Atomic scene/persistence unit with receipt, cancellation and verified rollback."""
from datetime import datetime, timezone
import time
from building_creator.core.values import new_id
from building_creator.validation.reconciliation import reconcile


class Cancelled(Exception):
    """Explicit user cancellation; transaction owns rollback."""


class TransactionFailure(RuntimeError):
    def __init__(self, message, receipt):
        super().__init__(message)
        self.receipt=receipt
        from building_creator.core.contracts.diagnostics import DiagnosticContext
        self.diagnostic_context=DiagnosticContext.from_dict(receipt['context'])
        self.diagnostic_id=receipt['diagnostic_ids'][0] if receipt['diagnostic_ids'] else None


class BuildingTransaction:
    def __init__(self, adapter, diagnostics):
        self.adapter=adapter; self.diagnostics=diagnostics

    def execute(self, blueprint, previous, plan, changeset, context, cancelled=lambda:False):
        steps=self.execute_steps(blueprint,previous,plan,changeset,context,cancelled)
        while True:
            try:
                next(steps)
            except StopIteration as done:
                return done.value

    def execute_steps(self, blueprint, previous, plan, changeset, context, cancelled=lambda:False,batch_size=8):
        """Yield bounded mutation batches for a modal/main-thread timer caller."""
        ctx=context.child(transaction_id=new_id('txn'))
        if plan.input_hash!=blueprint.hash or plan.building_id!=blueprint.building_id:
            self.diagnostics.report('BC.TXN.SOURCE_MISMATCH',ctx,expected=blueprint.hash,actual=plan.input_hash)
            raise ValueError('Transaction plan does not match authoritative Blueprint')
        started=datetime.now(timezone.utc).isoformat(); clock=time.monotonic()
        applied=0; attempted=0; outcome='SUCCESS' if changeset.changes else 'NO_CHANGE'
        rollback={'attempted':False,'succeeded':None}; diagnostic_ids=[]
        before=self.adapter.snapshot(plan.building_id)
        self.diagnostics.journal('BEGIN',ctx,{'before_hash':previous.hash if previous else None,'after_hash':plan.hash})
        try:
            if not changeset.changes and (previous.hash if previous else '')!=plan.hash:
                diagnostic_ids.append(self.diagnostics.report('BC.DIFF.UNEXPECTED_EMPTY_CHANGESET',ctx))
                raise ValueError('Unexpected empty ChangeSet')
            self.adapter.begin(ctx)
            for change in changeset.changes:
                if cancelled():
                    raise Cancelled('Operation cancelled')
                attempted+=1
                self.adapter.apply(change,ctx)
                applied+=1
                if applied%batch_size==0:
                    yield {'applied':applied,'requested':len(changeset.changes)}
            if hasattr(self.adapter,'flush'):
                self.adapter.flush()
            bindings=self.adapter.bindings(plan.building_id)
            issues=reconcile(plan,bindings)
            for code,cid,expected,actual in issues:
                diagnostic_ids.append(self.diagnostics.report(code,ctx.child(component_id=cid),expected=expected,actual=actual))
            if issues:
                actual={b['component_id']:b for b in bindings}
                applied=sum((change.component_id not in actual) if change.kind=='DELETE' else
                            (actual.get(change.component_id,{}).get('plan_hash')==change.after.hash and
                             actual.get(change.component_id,{}).get('realized_hash')==actual.get(change.component_id,{}).get('actual_hash'))
                            for change in changeset.changes)
                raise ValueError('Realization postcondition failed')
            if cancelled():
                raise Cancelled('Operation cancelled')
            self.adapter.persist(blueprint,plan)
            self.adapter.commit(ctx)
            self.diagnostics.journal('COMMIT',ctx,{'plan_hash':plan.hash})
        except Exception as exc:
            rollback['attempted']=True
            diagnostic_ids.append(self.diagnostics.report('BC.TXN.CANCELLED' if isinstance(exc,Cancelled) else 'BC.TXN.PARTIAL_APPLY',
                                                         ctx,actual=type(exc).__name__,cause=diagnostic_ids[0] if diagnostic_ids else None))
            self.diagnostics.journal('ROLLBACK_BEGIN',ctx)
            try:
                self.adapter.restore(before,ctx)
                if self.adapter.snapshot_signature(plan.building_id) != self.adapter.signature(before):
                    raise RuntimeError('Rollback residue')
                rollback['succeeded']=True
                outcome='CANCELLED' if isinstance(exc,Cancelled) else 'ROLLED_BACK'
                self.diagnostics.journal('ROLLBACK_COMPLETE',ctx)
            except Exception as rollback_error:
                rollback['succeeded']=False; outcome='FAILED'
                diagnostic_ids.append(self.diagnostics.report('BC.TXN.ROLLBACK_FAILED',ctx,actual=type(rollback_error).__name__,
                                                             cause=diagnostic_ids[0]))
                self.diagnostics.journal('ROLLBACK_FAILED',ctx)
            receipt=self._receipt(ctx,started,clock,changeset,applied,outcome,rollback,diagnostic_ids,attempted)
            self.diagnostics.emit(receipt)
            raise TransactionFailure(str(exc),receipt) from exc
        receipt=self._receipt(ctx,started,clock,changeset,applied,outcome,rollback,diagnostic_ids,attempted)
        self.diagnostics.emit(receipt)
        return receipt

    @staticmethod
    def _receipt(ctx,started,clock,changeset,applied,outcome,rollback,ids,attempted):
        requested=len(changeset.changes)
        failed=attempted-applied
        return {'record_type':'EXECUTION_RECEIPT','format_version':'1.0.0','transaction_id':ctx.transaction_id,
                'context':ctx.to_dict(),'outcome':outcome,'started_at':started,
                'finished_at':datetime.now(timezone.utc).isoformat(),'duration_ms':(time.monotonic()-clock)*1000,
                'changes':{'requested':requested,'applied':applied,'failed':failed,'skipped':requested-applied-failed},
                'rollback':rollback,'diagnostic_ids':list(dict.fromkeys(value for value in ids if value)),
                'sample_component_ids':list(dict.fromkeys(c.component_id for c in changeset.changes))[:50]}
