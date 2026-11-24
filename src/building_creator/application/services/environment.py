"""Pure preparation and reuse of the existing atomic transaction protocol."""
from building_creator.generators.environment import EnvironmentGenerator
from building_creator.application.commands.environment import validate_change
from building_creator.core.contracts.generation import PlanDiffService
from building_creator.application.services.transaction import BuildingTransaction


class EnvironmentService:
    def __init__(self, adapter, diagnostics, generator=None):
        self.adapter = adapter
        self.diagnostics = diagnostics
        self.generator = generator or EnvironmentGenerator()

    def prepare(self, previous, desired, previous_plan=None, blockout=False):
        validate_change(previous, desired)
        plan = self.generator.generate(desired, blockout=blockout)
        return plan, PlanDiffService().diff(previous_plan, plan)

    def execute_steps(self, previous, desired, previous_plan=None, cancelled=lambda: False, progress=None):
        plan, changes = self.prepare(previous, desired, previous_plan)
        self.adapter.ground_document=desired;self.adapter.ground_plan=plan
        self.adapter.configure_changes(changes)
        yield from BuildingTransaction(self.adapter, self.diagnostics).execute_steps(
            desired, previous_plan, plan, changes, self.diagnostics.operation(),
            cancelled=cancelled, progress=progress)
        return plan
