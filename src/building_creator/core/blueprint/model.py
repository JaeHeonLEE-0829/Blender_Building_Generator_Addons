"""Lossless Blueprint model. Future documents remain read-only and round-trippable."""
import copy
import json
from functools import cached_property
from building_creator.core.values import canonical_json, digest, Transform, validate_id
from building_creator.core.dependency.graph import DependencyGraph


class BuildingBlueprint:
    def __init__(self, document):
        self._document = copy.deepcopy(document)
        versions=document.get('generator',{})
        self.read_only = (document.get('schema_version') != '1.0.0' or
            versions.get('generator_api_version',1) not in (1,2,3,4,5) or
            versions.get('asset_schema_version','1.0.0')!='1.0.0' or
            versions.get('plugin_sdk_version','1.0.0').split('.')[0]!='1' or
            not versions.get('addon_version','0.7.0').startswith('0.7.') or
            any(c.get('generator') and c['generator'].get('api_version',1)!=1
                for c in document.get('components',{}).values()))
        architecture=document.get('extensions',{}).get('org.buildingcreator.architecture')
        rng=document.get('extensions',{}).get('org.buildingcreator.identity_rng')
        if versions.get('generator_api_version',1) in (2,3,4,5):
            if not isinstance(rng,dict) or rng.get('version')!='1.0.0':self.read_only=True
            elif not self.read_only:validate_id(rng.get('building_id'),'bldg')
        copied=document.get('extensions',{}).get('org.buildingcreator.asset_realizations')
        if versions.get('generator_api_version',1) in (3,4,5) or copied is not None:
            expected={3:('1.0.0',),4:('2.0.0',),5:('1.0.0','2.0.0')}.get(versions.get('generator_api_version'),())
            if not isinstance(copied,dict) or set(copied)!={'version','records'} or copied.get('version') not in expected or not isinstance(copied.get('records'),list):self.read_only=True
        if versions.get('generator_api_version',1)==5:
            try:
                from building_creator.core.asset_image_aliases import aliases
                if not aliases(document):self.read_only=True
            except (ValueError,TypeError,KeyError):self.read_only=True
        elif 'org.buildingcreator.asset_image_aliases' in document.get('extensions',{}):self.read_only=True
        if architecture and architecture.get('version') not in (1,2):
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

    @cached_property
    def hash(self):
        return digest(self._document)

    @property
    def parameters(self):
        return copy.deepcopy(self._document['parameters'])

    def project(self,*fields):
        return {key:copy.deepcopy(self._document[key]) for key in fields}

    def extension(self,key,default=None):
        """Read one defensive extension without copying unrelated resources."""
        return copy.deepcopy(self._document.get('extensions',{}).get(key,default))

    def component(self,component_id):
        return copy.deepcopy(self._document['components'].get(component_id))

    @property
    def component_ids(self):
        return frozenset(self._document['components'])

    @property
    def component_generators(self):
        return tuple(c.get('generator',{}).get('id','') for c in self._document['components'].values() if c.get('generator'))

    def with_generated_parameters(self,values,stage_inputs):
        """Reuse immutable structure after a service proves geometry unchanged.

        Public reads remain defensive copies. No source-owned container is
        mutated; subsequent edited()/to_dict() calls also own their copies.
        """
        if self.read_only:raise ValueError('Future Blueprint is read-only')
        canonical_json(values)
        if stage_inputs:canonical_json(stage_inputs)
        document=dict(self._document)
        document['parameters']={**self._document['parameters'],**copy.deepcopy(values)}
        document['stage_graph']=copy.deepcopy(self._document['stage_graph'])
        nodes=document['stage_graph']['nodes']
        for key,value in stage_inputs.items():nodes[key]['input_hash']=copy.deepcopy(value)
        document['revision']=self.revision+1
        result=object.__new__(type(self));result._document=document;result.read_only=False
        return result

    def to_dict(self):
        return copy.deepcopy(self._document)

    def dumps(self):
        return canonical_json(self._document)

    def pretty_dumps(self):
        return json.dumps(self._document,ensure_ascii=False,indent=1)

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
