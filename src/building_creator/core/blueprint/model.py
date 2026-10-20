"""Lossless Blueprint model. Future documents remain read-only and round-trippable."""
import copy
import json
from building_creator.core.values import canonical_json, digest, Transform, validate_id
from building_creator.core.dependency.graph import DependencyGraph


class BuildingBlueprint:
    def __init__(self, document):
        self._document = copy.deepcopy(document)
        versions=document.get('generator',{})
        self.read_only = (document.get('schema_version') != '1.0.0' or
            versions.get('generator_api_version',1)!=1 or
            versions.get('asset_schema_version','1.0.0')!='1.0.0' or
            versions.get('plugin_sdk_version','1.0.0').split('.')[0]!='1' or
            not versions.get('addon_version','0.7.0').startswith('0.7.') or
            any(c.get('generator') and c['generator'].get('api_version',1)!=1
                for c in document.get('components',{}).values()))
        architecture=document.get('extensions',{}).get('org.buildingcreator.architecture')
        if architecture and architecture.get('version')!=1:
            self.read_only=True
        if not self.read_only:
            self.check_references()

    @classmethod
    def loads(cls, text):
        def pairs(items):
            result = {}
            for key, value in items:
                if key in result:
                    raise ValueError('Duplicate JSON key: ' + key)
                result[key] = value
            return result
        return cls(json.loads(text, object_pairs_hook=pairs))

    @property
    def building_id(self):
        return self._document['building_id']

    @property
    def revision(self):
        return self._document['revision']

    @property
    def hash(self):
        return digest(self._document)

    def to_dict(self):
        return copy.deepcopy(self._document)

    def dumps(self):
        return canonical_json(self._document)

    def check_references(self):
        doc = self._document
        validate_id(doc['building_id'], 'bldg')
        nodes = doc['stage_graph']['nodes']
        DependencyGraph({k: v['depends_on'] for k, v in nodes.items()})
        for key, stage in nodes.items():
            validate_id(key, 'stg')
            if stage['stage_id'] != key:
                raise ValueError('Stage key mismatch')
        components = doc['components']
        parents = {}
        for key, component in components.items():
            validate_id(key, 'cmp')
            if key != component['component_id']:
                raise ValueError('Component key mismatch')
            Transform.from_dict(component['transform'])
            deps = {d['target_component_id'] for d in component['dependencies'] if d.get('required', True)}
            if component.get('host_id'):
                deps.add(component['host_id'])
            parents[key] = deps
        DependencyGraph(parents)
        for key, rule in doc['rules'].items():
            if key != rule['rule_id']:
                raise ValueError('Rule key mismatch')
        for key, dist in doc['distributions'].items():
            if key != dist['distribution_id'] or (dist.get('mask_rule_id') and dist['mask_rule_id'] not in doc['rules']):
                raise ValueError('Distribution reference mismatch')
        if set(doc['asset_bindings']) - set(components):
            raise ValueError('Asset binding references missing component')

    def edited(self, mutator):
        if self.read_only:
            raise ValueError('Future Blueprint is read-only; original data preserved')
        document = self.to_dict()
        mutator(document)
        if document == self._document:
            return self
        document['revision'] = self.revision + 1
        changed={key for key in set(document['parameters'])|set(self._document['parameters'])
                 if document['parameters'].get(key)!=self._document['parameters'].get(key)}
        if changed:
            nodes=document['stage_graph']['nodes']
            roots=[key for key,stage in nodes.items() if any(
                parameter==reference or (reference.endswith('.') and parameter.startswith(reference))
                for parameter in changed for reference in stage.get('inputs',[]))]
            if roots:
                DependencyGraph({key:stage['depends_on'] for key,stage in nodes.items()}).dirty(nodes,roots,['GEOMETRY'])
        return BuildingBlueprint(document)
