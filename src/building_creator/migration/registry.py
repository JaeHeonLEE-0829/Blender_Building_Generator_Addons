"""Explicit version graph; preserve originals when no approved migration exists."""
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.validation.schema import validate


class MigrationRegistry:
    def __init__(self):
        self.steps={}

    def register(self,source,target,migrate):
        if source==target or source in self.steps or not callable(migrate):
            raise ValueError('Invalid or duplicate migration')
        self.steps[source]=(target,migrate)

    def upgrade(self,blueprint,target='1.0.0'):
        original=blueprint.to_dict(); document=blueprint.to_dict(); visited=set()
        while document['schema_version']!=target:
            current=document['schema_version']
            if current in visited:
                raise ValueError('Migration cycle')
            visited.add(current)
            if current not in self.steps:
                return BuildingBlueprint(original)
            version,step=self.steps[current]
            candidate=step(document)
            if not isinstance(candidate,dict) or candidate.get('schema_version')!=version:
                raise ValueError('Migration did not produce the declared version')
            if candidate.get('building_id')!=original['building_id']:
                raise ValueError('Migration changed stable building identity')
            for namespace,payload in original.get('extensions',{}).items():
                if namespace not in candidate.get('extensions',{}):
                    raise ValueError('Migration discarded extension data')
            document=candidate
        validate(document,'blueprint')
        return BuildingBlueprint(document)
