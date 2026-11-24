"""Atomic scene/persistence unit with receipt, cancellation and verified rollback."""
from datetime import datetime, timezone
import time
from building_creator.core.values import new_id
from building_creator.validation.reconciliation import reconcile
from building_creator.application.jobs.monitor import observe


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

    def execute(self, blueprint, previous, plan, changeset, context, cancelled=lambda:False,*,progress=None):
        steps=self.execute_steps(blueprint,previous,plan,changeset,context,cancelled,progress=progress)
        while True:
            try:
                next(steps)
            except StopIteration as done:
                return done.value

    def execute_steps(self, blueprint, previous, plan, changeset, context, cancelled=lambda:False,
                      batch_size=128,*,time_budget=.012,progress=None,validate=None):
        """Yield bounded mutation batches for a modal/main-thread timer caller."""
        ctx=context.child(transaction_id=new_id('txn'))
        if plan.input_hash!=blueprint.hash or plan.building_id!=blueprint.building_id:
            self.diagnostics.report('BC.TXN.SOURCE_MISMATCH',ctx,expected=blueprint.hash,actual=plan.input_hash)
            raise ValueError('Transaction plan does not match authoritative Blueprint')
        started=datetime.now(timezone.utc).isoformat(); clock=time.monotonic()
        applied=0; attempted=0; outcome='SUCCESS' if changeset.changes else 'NO_CHANGE'
        rollback={'attempted':False,'succeeded':None}; diagnostic_ids=[]
        def status(stage,completed=None,total=None,label=''):
            observe(progress,stage,completed=completed,total=total,label=label)
            return {'stage':stage,'applied':applied,'requested':len(changeset.changes)}
        def journal(state,details=None):
            self.diagnostics.journal(state,ctx,details)
            if hasattr(self.diagnostics,'flush_steps'):
                for _ in self.diagnostics.flush_steps():yield status('JOURNAL',label=state)
        if hasattr(self.adapter,'configure_blueprint'):self.adapter.configure_blueprint(blueprint)
        if hasattr(self.adapter,'configure_changes'):self.adapter.configure_changes(changeset)
        if validate:validate()
        yield status('SNAPSHOT')
        try:
            if cancelled():
                raise Cancelled('Operation cancelled before snapshot')
            if hasattr(self.adapter,'snapshot_steps'):
                steps=self.adapter.snapshot_steps(plan.building_id,time_budget)
                try:
                    while True:
                        if cancelled():
                            raise Cancelled('Operation cancelled before scene changes')
                        try:
                            completed,total=next(steps)
                            yield status('SNAPSHOT',completed,total)
                        except StopIteration as done:
                            before=done.value
                            break
                finally:
                    steps.close()
            else:
                before=self.adapter.snapshot(plan.building_id)
        except Cancelled as exc:
            # No scene change has begun; partial backup copies have been released.
            diagnostic_ids.append(self.diagnostics.report('BC.TXN.CANCELLED',ctx,severity='INFO'))
            receipt=self._receipt(ctx,started,clock,changeset,0,'CANCELLED',rollback,diagnostic_ids,0)
            self.diagnostics.emit(receipt)
            raise TransactionFailure(str(exc),receipt) from exc
        yield from journal('BEGIN',{'before_hash':previous.hash if previous else None,'after_hash':plan.hash})
        try:
            if cancelled():
                raise Cancelled('Operation cancelled before scene changes')
            if validate:validate()
            if not changeset.changes and (previous.hash if previous else '')!=plan.hash:
                diagnostic_ids.append(self.diagnostics.report('BC.DIFF.UNEXPECTED_EMPTY_CHANGESET',ctx))
                raise ValueError('Unexpected empty ChangeSet')
            self.adapter.begin(ctx)
            yield status('APPLY',0,len(changeset.changes))
            if hasattr(self.adapter,'observation_slice'):self.adapter.observation_slice()
            batch_clock=time.monotonic()
            try:
                for change in changeset.changes:
                    if cancelled():
                        raise Cancelled('Operation cancelled')
                    attempted+=1
                    self.adapter.apply(change,ctx)
                    applied+=1
                    if applied%batch_size==0 or time.monotonic()-batch_clock>=time_budget:
                        if hasattr(self.adapter,'end_observation_slice'):self.adapter.end_observation_slice()
                        yield status('APPLY',applied,len(changeset.changes))
                        if hasattr(self.adapter,'observation_slice'):self.adapter.observation_slice()
                        batch_clock=time.monotonic()
            finally:
                if hasattr(self.adapter,'end_observation_slice'):self.adapter.end_observation_slice()
            yield status('EVALUATE')
            if cancelled():
                raise Cancelled('Operation cancelled')
            if hasattr(self.adapter,'flush'):
                if hasattr(self.adapter,'flush_steps'):
                    for _ in self.adapter.flush_steps(time_budget):
                        yield status('EVALUATE')
                else:
                    self.adapter.flush()
            yield status('RECONCILE')
            if hasattr(self.adapter,'bindings_steps'):
                steps=self.adapter.bindings_steps(plan.building_id,time_budget)
                while True:
                    if cancelled():
                        raise Cancelled('Operation cancelled')
                    try:
                        completed,total=next(steps)
                        yield status('RECONCILE',completed,total)
                    except StopIteration as done:
                        bindings=done.value
                        break
            else:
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
            if validate:validate()
            yield status('PERSIST')
            if cancelled():
                raise Cancelled('Operation cancelled')
            if hasattr(self.adapter,'persist_steps'):
                for completed,total in self.adapter.persist_steps(blueprint,plan):
                    yield status('PERSIST',completed,total)
                    if cancelled():
                        raise Cancelled('Operation cancelled')
            else:
                self.adapter.persist(blueprint,plan)
            yield status('COMMIT')
            if cancelled():
                raise Cancelled('Operation cancelled')
            if validate:validate()
            if hasattr(self.adapter,'commit_steps'):
                # Commit is the point of no return. Finish cleanup even if another
                # cancellation arrives after this point.
                for _ in self.adapter.commit_steps(ctx,time_budget):
                    yield status('COMMIT')
            else:
                self.adapter.commit(ctx)
            if hasattr(self.adapter,'record_committed'):
                self.adapter.record_committed(changeset)
            yield from journal('COMMIT',{'plan_hash':plan.hash})
        except Exception as exc:
            rollback['attempted']=True
            diagnostic_ids.append(self.diagnostics.report('BC.TXN.CANCELLED' if isinstance(exc,Cancelled) else 'BC.TXN.PARTIAL_APPLY',
                                                         ctx,actual=type(exc).__name__,severity='INFO' if isinstance(exc,Cancelled) else 'ERROR',
                                                         cause=diagnostic_ids[0] if diagnostic_ids else None))
            yield from journal('ROLLBACK_BEGIN')
            yield status('ROLLBACK')
            try:
                if hasattr(self.adapter,'restore_steps'):
                    for _ in self.adapter.restore_steps(before,ctx,time_budget):
                        yield status('ROLLBACK')
                else:
                    self.adapter.restore(before,ctx)
                if hasattr(self.adapter,'snapshot_signature_steps'):
                    steps=self.adapter.snapshot_signature_steps(plan.building_id,time_budget)
                    while True:
                        try:
                            completed,total=next(steps)
                            yield status('ROLLBACK',completed,total)
                        except StopIteration as done:
                            signature=done.value
                            break
                else:
                    signature=self.adapter.snapshot_signature(plan.building_id)
                if signature != self.adapter.signature(before):
                    raise RuntimeError('Rollback residue')
                rollback['succeeded']=True
                outcome='CANCELLED' if isinstance(exc,Cancelled) else 'ROLLED_BACK'
                yield from journal('ROLLBACK_COMPLETE')
            except Exception as rollback_error:
                rollback['succeeded']=False; outcome='FAILED'
                diagnostic_ids.append(self.diagnostics.report('BC.TXN.ROLLBACK_FAILED',ctx,actual=type(rollback_error).__name__,
                                                             cause=diagnostic_ids[0]))
                yield from journal('ROLLBACK_FAILED')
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
