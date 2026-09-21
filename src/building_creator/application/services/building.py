"""User-visible orchestration; preview is pure and commit is reconciled."""
from building_creator.core.contracts.generation import GenerationContext, GenerationPlan, PlannedComponent, PlanDiffService
from building_creator.generators.building import BuildingGenerator
from building_creator.profiles.authoring import compile_blueprint
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.validation.reconciliation import reconcile
from building_creator.validation.schema import validate
from building_creator.assets import AssetRegistry,AssetResolver
from building_creator.validation.plans import validate_plan
from building_creator.core.semantic.spatial import transform_point
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.values import digest,stable_id,Transform,canonical_json


class BuildingService:
    def __init__(self,adapter,diagnostics,generator=None,assets=None,events=None,cache=None):
        self.adapter=adapter; self.diagnostics=diagnostics
        from building_creator.application.services.extensions import generator as extension_generator,asset_providers
        self.generator=generator or extension_generator()
        self.assets=assets or AssetRegistry()
        asset_providers(self.assets)
        from building_creator.application.services.cache import PlanCache
        from building_creator.application.events.bus import EventBus
        self.cache=cache if cache is not None else PlanCache()
        self.events=events if events is not None else EventBus()
        # Arbitrary plugin generators own their own dependency/cache contracts.
        from building_creator.sdk import runtime_registry
        self._cacheable=generator is None and not runtime_registry.implementations('GENERATOR')

    def prepare(self,blueprint,previous=None):
        if blueprint.read_only:
            raise ValueError('Future Blueprint is read-only')
        validate(blueprint.to_dict(),'blueprint')
        from building_creator.application.services.extensions import validate_extensions,profile_documents,rule_documents,distribution_documents
        validate_extensions(blueprint)
        document=blueprint.to_dict()
        profiles=document.get('extensions',{}).get('org.buildingcreator.profiles')
        if profiles:
            known={(p['profile_id'],p['version']) for p in profiles['documents']}
            profiles['documents'].extend(p for p in profile_documents() if (p['profile_id'],p['version']) not in known)
        for rule in rule_documents():
            document['rules'].setdefault(rule['rule_id'],rule)
        for distribution in distribution_documents():
            document['distributions'].setdefault(distribution['distribution_id'],distribution)
        blueprint=BuildingBlueprint(document)
        compiled=compile_blueprint(blueprint)
        compiled,asset_geometry=self.resolve_assets(compiled)
        if 'org.buildingcreator.authoring' in compiled.to_dict().get('extensions',{}):
            document=compiled.to_dict()
            for stage in document['stage_graph']['nodes'].values():
                outputs=[cid for cid,c in document['components'].items() if
                         c.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')==stage['stage_type']]
                if stage['state']!='LOCKED':
                    stage['state']='GENERATED'
                    stage['dirty_domains']=[]
                    stage['outputs']=sorted(outputs)
                    stage['input_hash']=digest({key:value for key,value in document['parameters'].items() if any(
                        key==ref or (ref.endswith('.') and key.startswith(ref)) for ref in stage.get('inputs',[]))})
            compiled=BuildingBlueprint(document)
        validate(compiled.to_dict(),'blueprint')
        cache_key=digest([compiled.hash,asset_geometry])
        plan=self.cache.get(cache_key) if self._cacheable else None
        if plan is None:
            plan=self.generator.generate(GenerationContext(compiled,asset_geometry=tuple(
                (cid,canonical_json(geometry)) for cid,geometry in sorted(asset_geometry.items()))))
            if self._cacheable:
                self.cache.put(cache_key,plan)
        # Locked/overridden/detached realization carries forward unchanged geometry.
        if previous:
            old=previous.by_id
            stages=compiled.to_dict()['stage_graph']['nodes'].values()
            locked={s['stage_type'] for s in stages if s['state']=='LOCKED'}
            protected=[]
            for c in plan.components:
                component=c.payload['component']; state=component['state']
                stage=component.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')
                if c.component_id in old and (state['generation']=='DETACHED' or state['lock']=='LOCKED' or stage in locked or
                                              (state['override']!='NONE' and component==old[c.component_id].payload['component'])):
                    geometry=old[c.component_id].payload['geometry']
                    if component.get('extensions',{}).get('org.buildingcreator.simulation',{}).get('hidden'):
                        geometry['visible']=False
                    c=PlannedComponent.create(component,geometry)
                protected.append(c)
            plan=GenerationPlan(plan.building_id,plan.input_hash,tuple(protected))
        validate_plan(compiled,plan)
        return compiled,plan,PlanDiffService().diff(previous,plan)

    def resolve_assets(self,blueprint):
        """Resolve semantic ports before route planning; instance IDs never alias asset IDs."""
        import copy
        document=blueprint.to_dict(); geometries={}; port_remap={}
        for cid,binding in document['asset_bindings'].items():
            component=document['components'][cid]
            resolution=AssetResolver(self.assets).resolve({'semantic':component['semantic'],
                'building_type':document['parameters'].get('building.type'),
                'capabilities':document['capabilities']},binding=binding,seed=component.get('seed',0))
            if not resolution.ok:
                raise ValueError('Asset resolution failed: '+','.join(resolution.reasons))
            asset=resolution.asset.to_dict()
            geometry=copy.deepcopy(asset.get('extensions',{}).get('org.buildingcreator.geometry'))
            if geometry is None:
                raise ValueError('Asset source requires a registered realization provider')
            geometry['asset_binding']=resolution.binding
            adapter=asset.get('adapter_transform') or Transform(space='ASSET').to_dict()
            if geometry.get('kind')=='MESH':
                geometry['vertices']=[transform_point(v,adapter) for v in geometry['vertices']]
            geometries[cid]=geometry
            if component['state']['generation']=='DETACHED' or component['state']['lock']=='LOCKED':
                continue
            for source,target,id_key,prefix in [('anchors','anchors','anchor_id','anc'),
                    ('ports','ports','port_id','port'),('clearance','clearances','clearance_id','clr')]:
                if not asset[source]:
                    continue
                values=copy.deepcopy(asset[source])
                for item in values:
                    item[id_key]=stable_id(prefix,cid,asset['asset_id'],item[id_key])
                    item['transform']=self.compose_asset_transform(adapter,item['transform'])
                    if target=='clearances':
                        item['dimensions']=[abs(adapter['scale'][i])*v for i,v in enumerate(item['dimensions'])]
                    if target=='ports':
                        origin=transform_point((0,0,0),adapter)
                        endpoint=transform_point(item['direction'],adapter)
                        direction=[endpoint[i]-origin[i] for i in range(3)]
                        length=sum(v*v for v in direction)**.5
                        item['direction']=[v/length for v in direction]
                if target=='ports':
                    for old in component['ports']:
                        matches=[p for p in values if p['type']==old['type']]
                        if len(matches)==1:
                            port_remap[old['port_id']]=matches[0]['port_id']
                component[target]=values
        for component in document['components'].values():
            if component['component_type']=='MEP_ROUTE':
                for key in ('source_port','target_port'):
                    old=component['parameters'].get(key)
                    if old in port_remap:
                        component['parameters'][key]=port_remap[old]
        return BuildingBlueprint(document),geometries

    @staticmethod
    def compose_asset_transform(adapter,local):
        a,b=adapter['rotation_quaternion'],local['rotation_quaternion']
        w,x,y,z=a; W,X,Y,Z=b
        rotation=[w*W-x*X-y*Y-z*Z,w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W]
        return Transform(tuple(transform_point(local['position'],adapter)),tuple(rotation),
                         tuple(local['scale']),space='LOCAL').to_dict()

    def generate(self,blueprint,previous=None,cancelled=lambda:False):
        ctx=self.diagnostics.operation(blueprint.building_id)
        self.diagnostics.trace('GENERATION.BEGIN',ctx,{'blueprint_hash':blueprint.hash})
        if previous:
            issues=reconcile(previous,self.adapter.bindings(blueprint.building_id))
            if issues:
                for code,cid,expected,actual in issues:
                    self.diagnostics.report(code,ctx.child(component_id=cid),expected=expected,actual=actual)
                raise ValueError('Existing realization needs explicit reconciliation before regeneration')
        try:
            compiled,plan,changes=self.prepare(blueprint,previous)
            self.diagnostics.trace('GENERATION.PLAN',ctx,{'hash':plan.hash,'count':len(plan.components)})
            receipt=BuildingTransaction(self.adapter,self.diagnostics).execute(compiled,previous,plan,changes,ctx,cancelled)
            try:
                self.events.publish('building.committed',{'building_id':compiled.building_id,
                    'blueprint_hash':compiled.hash,'plan_hash':plan.hash,'receipt':receipt})
            except Exception as exc:
                self.diagnostics.report('BC.EVENT.SUBSCRIBER_FAILED',ctx,actual=type(exc).__name__,severity='WARNING')
            return compiled,plan,receipt
        except Exception as exc:
            self.diagnostics.report('BC.GEN.OPERATION_FAILED',ctx,actual=type(exc).__name__)
            raise

    def health(self,blueprint,plan):
        ctx=self.diagnostics.operation(blueprint.building_id)
        issues=reconcile(plan,self.adapter.bindings(blueprint.building_id))
        for code,cid,expected,actual in issues:
            self.diagnostics.report(code,ctx.child(component_id=cid),expected=expected,actual=actual)
        return issues
