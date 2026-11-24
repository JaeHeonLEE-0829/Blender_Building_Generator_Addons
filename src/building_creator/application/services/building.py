"""User-visible orchestration; preview is pure and commit is reconciled."""
from building_creator.core.contracts.generation import GenerationContext, GenerationPlan, PlannedComponent, PlanDiffService
from building_creator.generators.building import BuildingGenerator
from building_creator.profiles.authoring import compile_blueprint
from building_creator.application.services.transaction import BuildingTransaction
from building_creator.validation.reconciliation import reconcile
from building_creator.validation.schema import validate
from building_creator.assets import AssetRegistry,AssetResolver
from building_creator.validation.plans import validate_plan
from building_creator.core.semantic.spatial import transform_point,transform_normal
from building_creator.core.blueprint.model import BuildingBlueprint
from building_creator.core.values import digest,stable_id,Transform,canonical_json
from building_creator.application.jobs.monitor import observe
from building_creator.application.services.transaction import Cancelled


def _retain_matching_ids(previous,desired,id_key):
    """Reuse an unambiguous component-local identity for exact unchanged data.

    No role-only, nearest-position or tolerance match. The complete descriptor
    including unknown fields must agree; new/changed/ambiguous descriptors keep
    the resolver's established new-identity path.
    """
    key=lambda item:canonical_json({k:v for k,v in item.items() if k!=id_key})
    old={};counts={}
    for item in previous:old.setdefault(key(item),[]).append(item[id_key])
    for item in desired:counts[key(item)]=counts.get(key(item),0)+1
    for item in desired:
        matches=old.get(key(item),[])
        if len(matches)==1 and counts[key(item)]==1:item[id_key]=matches[0]


class BuildingService:
    def __init__(self,adapter,diagnostics,generator=None,assets=None,events=None,cache=None,asset_realizations=None,monitor=None,reuse_village_kit=False):
        self.adapter=adapter; self.diagnostics=diagnostics
        self.monitor=monitor
        self.reuse_village_kit=reuse_village_kit
        from building_creator.application.services.extensions import generator as extension_generator,asset_providers
        self.generator=generator or extension_generator()
        self.assets=assets or AssetRegistry()
        asset_providers(self.assets)
        import copy
        self.asset_realizations=copy.deepcopy(asset_realizations or {})
        from building_creator.application.services.cache import PlanCache
        from building_creator.application.events.bus import EventBus
        self.cache=cache if cache is not None else PlanCache()
        self.events=events if events is not None else EventBus()
        # Arbitrary plugin generators own their own dependency/cache contracts.
        from building_creator.sdk import runtime_registry
        self._cacheable=generator is None and not runtime_registry.implementations('GENERATOR')

    def prepare(self,blueprint,previous=None,*,progress=None,cancelled=lambda:False):
        if self.monitor is None or progress is not None:
            return self._prepare(blueprint,previous,progress=progress,cancelled=cancelled)
        task=self.monitor.begin(self.diagnostics.job(self.diagnostics.operation(blueprint.building_id)),
                                '변경 계획 미리보기 / Plan preview',self.diagnostics)
        try:
            result=self._prepare(blueprint,previous,progress=task.report,cancelled=cancelled)
        except Exception as exc:
            task.finish('CANCELLED' if isinstance(exc,Cancelled) else 'FAILED',str(exc))
            raise
        task.finish('SUCCESS')
        return result

    def _prepare(self,blueprint,previous=None,*,progress=None,cancelled=lambda:False):
        from building_creator.core.design_identity import KEY,rebase,mapping,metadata
        origin=blueprint.to_dict().get('extensions',{}).get(KEY,{})
        if not blueprint.read_only and blueprint.to_dict()['generator'].get('generator_api_version') in (2,3,4,5) and origin['building_id']!=blueprint.building_id:
            projected=rebase(blueprint,origin['building_id'])
            restore={v:k for k,v in mapping(blueprint.to_dict(),origin['building_id']).items()}
            prior=rebase(blueprint,origin['building_id'],previous)[1] if previous else None
            compiled,plan,_=self._prepare(projected,prior,progress=progress,cancelled=cancelled)
            # A compiler may rebuild local metadata IDs in the RNG namespace.
            # Restore the physical IDs already present in the authoritative
            # input when the entire metadata descriptor is exactly unchanged.
            source=blueprint.project('components')['components']
            physical_ids=mapping(compiled.to_dict(),blueprint.building_id);physical_ids.update(restore)
            for cid,part in compiled.project('components')['components'].items():
                physical_cid=physical_ids.get(cid,cid)
                if physical_cid not in source:continue
                for field,key in (('anchors','anchor_id'),('ports','port_id'),('clearances','clearance_id')):
                    canonical=part.get(field,[]);current=metadata(part,physical_ids)[field];retained=[dict(v) for v in current]
                    # Compare in the physical input namespace. An immutable
                    # Asset's opaque capacity data must not be interpreted as
                    # an owner reference just to find a metadata identity.
                    _retain_matching_ids(source[physical_cid].get(field,[]),retained,key)
                    for original,now,old in zip(canonical,current,retained):
                        if old[key]==now[key]:continue
                        if original[key] in restore and restore[original[key]]!=old[key]:
                            raise ValueError('Local metadata identity restoration conflicts: '+original[key])
                        restore[original[key]]=old[key]
            compiled,plan=rebase(compiled,blueprint.building_id,plan,restore=restore)
            validate_plan(compiled,plan)
            return compiled,plan,PlanDiffService().diff(previous,plan)
        def phase(stage):
            if cancelled():
                raise Cancelled('Operation cancelled')
            observe(progress,stage)
        phase('VALIDATE_INPUT')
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
        phase('COMPILE')
        if self.reuse_village_kit and self._cacheable and getattr(self.cache,'kit_recipe_enabled',False):
            compiled=compile_blueprint(blueprint,kit_cache=self.cache)
        else:
            compiled=compile_blueprint(blueprint)
        phase('ASSETS')
        compiled,asset_geometry=self.resolve_assets(compiled,metadata_source=blueprint)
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
        cacheable=self._cacheable and getattr(self.cache,'plan_cache_enabled',True)
        cache_key=digest([compiled.hash,asset_geometry]) if cacheable else None
        plan=self.cache.get(cache_key) if cacheable else None
        if plan is None:
            phase('PLAN')
            plan=self.generator.generate(GenerationContext(compiled,asset_geometry=tuple(
                (cid,canonical_json(geometry)) for cid,geometry in sorted(asset_geometry.items()))))
            if cacheable:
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
        phase('VALIDATE_PLAN')
        validate_plan(compiled,plan)
        copied=compiled.to_dict().get('extensions',{}).get('org.buildingcreator.asset_realizations')
        from building_creator.application.commands.village_assets import material_pool
        resources=material_pool(copied['records']) if copied else {}
        for part in plan.components:
            refs=part.geometry_value('material_resources') or {}
            if not isinstance(refs,dict) or any(key not in resources for key in refs.values()):raise ValueError('Plan static shader has no authoritative copied resource')
        phase('DIFF')
        changes=PlanDiffService().diff(previous,plan)
        if cancelled():
            raise Cancelled('Operation cancelled')
        return compiled,plan,changes

    def resolve_assets(self,blueprint,*,metadata_source=None):
        """Resolve semantic ports before route planning; instance IDs never alias asset IDs."""
        import copy,math
        document=blueprint.to_dict(); geometries={}; port_remap={};assets=self.assets;realizations=self.asset_realizations
        # Profile compilation can rebuild procedural anchors before exact
        # Asset resolution. Read identities from the authoritative input, never
        # a cache or a semantic/position guess; the complete descriptor still
        # has to match the newly resolved Asset value below.
        metadata=(metadata_source or blueprint).project('components')['components']
        from building_creator.application.commands.material_resources import geometry_resources,SUPPORTED_CAPABILITIES
        copied_records={};chosen_bindings={};static_materials=False;asset_documents={};source_geometries={}
        from building_creator.application.commands import village_assets
        copied=document.get('extensions',{}).get(village_assets.KEY)
        if copied is not None:
            if blueprint.read_only or copied.get('version') not in village_assets.SUPPORTED:raise ValueError('새 버전 복사 에셋은 읽기 전용입니다.')
            assets,frozen=village_assets.inputs(copied['records'],assets);realizations={**realizations,**frozen}
            for cid,binding in document['asset_bindings'].items():
                if binding['binding_mode']!='EXACT' or (binding['asset_id'],binding['asset_version']) not in frozen:raise ValueError('선택한 에셋의 독립 원본을 같은 편집에서 명시적으로 복사하세요: '+cid)
        for cid,binding in document['asset_bindings'].items():
            component=document['components'][cid]
            parameters=document['parameters']; local=component['parameters']
            host=document['components'].get(component.get('host_id'),{})
            from building_creator.application.services.asset_dimensions import slot_dimensions
            dimensions=slot_dimensions(component,document)
            resolution=AssetResolver(assets).resolve({'semantic':component['semantic'],
                'building_type':parameters.get('building.type'),'host':host.get('semantic'),
                'architectural_style':parameters.get('building.style',parameters.get('architectural.style')),
                'region':parameters.get('building.region',parameters.get('region')),
                'era':parameters.get('building.era',parameters.get('era')),
                'render_style':parameters.get('material.mode',parameters.get('material.style','HYBRID')),
                'dimensions':dimensions,'capabilities':[*document['capabilities'],*SUPPORTED_CAPABILITIES]},binding=binding,seed=component.get('seed',0))
            if not resolution.ok:
                raise ValueError('Asset resolution failed: '+','.join(resolution.reasons))
            source_key=(resolution.binding['asset_id'],resolution.binding['asset_version'])
            if source_key not in asset_documents:asset_documents[source_key]=resolution.asset.to_dict()
            asset=asset_documents[source_key]
            if source_key not in source_geometries:
                original_geometry=asset.get('extensions',{}).get('org.buildingcreator.geometry')
                if original_geometry is None:original_geometry=realizations.get(source_key)
                if original_geometry and 'error' in original_geometry:raise ValueError('Asset source unavailable: '+original_geometry['error'])
                if original_geometry is None:raise ValueError('Asset source requires a registered realization provider')
                source_resources={}
                if copied is not None:
                    source_record=next(r for r in copied['records'] if (r['asset']['asset_id'],r['asset']['version'])==source_key)
                    source_resources=source_record.get('resources',{})
                    copied_records[source_key]=source_record
                else:copied_records[source_key]=(asset,original_geometry)
                if original_geometry.get('material_resources'):
                    normalized,_,used=geometry_resources(asset,original_geometry,source_resources)
                else:normalized,used=original_geometry,set()
                source_geometries[source_key]=(normalized,used)
            normalized,used_resources=source_geometries[source_key];geometry=copy.deepcopy(normalized)
            static_materials=static_materials or bool(used_resources)
            chosen_bindings[cid]=resolution.binding
            geometry['asset_binding']=resolution.binding
            adapter=asset.get('adapter_transform') or Transform(space='ASSET').to_dict()
            if geometry.get('kind')=='MESH':
                geometry['vertices']=[transform_point(v,adapter) for v in geometry['vertices']]
                if 'corner_normals' in geometry:
                    geometry['corner_normals']=[[transform_normal(n,adapter) for n in face] for face in geometry['corner_normals']]
                if math.prod(adapter['scale'])<0:
                    for key in ('faces','corner_uvs','corner_normals'):
                        if key in geometry:geometry[key]=[list(reversed(face)) for face in geometry[key]]
                    for name,values in geometry.get('uv_maps',{}).items():geometry['uv_maps'][name]=[list(reversed(face)) for face in values]
                    lengths=list(map(len,geometry['faces']))
                    for attr in geometry.get('attributes',[]):
                        if attr['domain']=='CORNER':
                            start=0;values=[]
                            for length in lengths:values.extend(reversed(attr['values'][start:start+length]));start+=length
                            attr['values']=values
            geometries[cid]=geometry
            if (component['state']['generation']=='DETACHED' or component['state']['lock']=='LOCKED' or
                    component['state']['override']!='NONE'):
                continue
            for source,target,id_key,prefix in [('anchors','anchors','anchor_id','anc'),
                    ('ports','ports','port_id','port'),('clearance','clearances','clearance_id','clr')]:
                if not asset[source]:
                    continue
                values=copy.deepcopy(asset[source])
                for item in values:
                    item[id_key]=stable_id(prefix,cid,asset['asset_id'],item[id_key])
                    if target=='clearances':
                        from building_creator.core.semantic.spatial import clearance_bounds
                        low,high=clearance_bounds({'transform':adapter},item)
                        item['shape']='BOX'
                        item['dimensions']=[high[i]-low[i] for i in range(3)]
                        item['transform']=Transform(tuple((low[i]+high[i])/2 for i in range(3)),space='LOCAL').to_dict()
                    else:
                        item['transform']=self.compose_asset_transform(adapter,item['transform'])
                    if target=='ports':
                        origin=transform_point((0,0,0),adapter)
                        endpoint=transform_point(item['direction'],adapter)
                        direction=[endpoint[i]-origin[i] for i in range(3)]
                        length=sum(v*v for v in direction)**.5
                        if length<1e-12:
                            raise ValueError('Asset adapter collapses port direction')
                        item['direction']=[v/length for v in direction]
                _retain_matching_ids(metadata.get(cid,component).get(target,[]),values,id_key)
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
        result=BuildingBlueprint(document)
        if static_materials and copied is None:
            records=[village_assets.record(asset,geometry) for asset,geometry in copied_records.values()]
            frozen=village_assets.attach(result,records,chosen_bindings)
            return self.resolve_assets(frozen)
        return result,geometries

    @staticmethod
    def compose_asset_transform(adapter,local):
        from building_creator.core.semantic.spatial import compose_asset_transform
        return compose_asset_transform(adapter,local)

    def generate(self,blueprint,previous=None,cancelled=lambda:False):
        ctx=self.diagnostics.operation(blueprint.building_id)
        task=(self.monitor.begin(ctx,'건물 작업 / Building operation',self.diagnostics)
              if self.monitor is not None else None)
        try:
            result=self._generate(blueprint,previous,ctx,cancelled,task.report if task else None)
        except Exception as exc:
            if task:
                outcome=getattr(exc,'receipt',{}).get('outcome')
                task.finish('CANCELLED' if isinstance(exc,Cancelled) or outcome=='CANCELLED' else
                            'ROLLED_BACK' if outcome=='ROLLED_BACK' else 'FAILED',str(exc))
            raise
        if task:
            task.finish('SUCCESS')
        return result

    def _generate(self,blueprint,previous,ctx,cancelled,progress):
        self.diagnostics.trace('GENERATION.BEGIN',ctx,{'blueprint_hash':blueprint.hash})
        if previous:
            observe(progress,'PREFLIGHT')
            issues=reconcile(previous,self.adapter.bindings(blueprint.building_id))
            if issues:
                root=None
                for code,cid,expected,actual in issues:
                    did=self.diagnostics.report(code,ctx.child(component_id=cid),expected=expected,actual=actual)
                    root=root or did
                error=ValueError('Existing realization needs explicit reconciliation before regeneration')
                error.diagnostic_context=ctx; error.diagnostic_id=root
                raise error
        try:
            # The synchronous API returns cancellation through a transaction receipt.
            # Modal callers use prepare() directly for cancellation before scene work.
            compiled,plan,changes=self._prepare(blueprint,previous,progress=progress)
            self.diagnostics.trace('GENERATION.PLAN',ctx,{'hash':plan.hash,'count':len(plan.components)})
            receipt=BuildingTransaction(self.adapter,self.diagnostics).execute(compiled,previous,plan,changes,ctx,cancelled,progress=progress)
            try:
                self.events.publish('building.committed',{'building_id':compiled.building_id,
                    'blueprint_hash':compiled.hash,'plan_hash':plan.hash,'receipt':receipt})
            except Exception as exc:
                self.diagnostics.report('BC.EVENT.SUBSCRIBER_FAILED',ctx,actual=type(exc).__name__,severity='WARNING')
            return compiled,plan,receipt
        except Exception as exc:
            failure_context=getattr(exc,'diagnostic_context',ctx)
            did=self.diagnostics.report('BC.GEN.OPERATION_FAILED',failure_context,actual=type(exc).__name__,
                cause=getattr(exc,'diagnostic_id',None),details={'message':str(exc)})
            exc.diagnostic_context=failure_context; exc.diagnostic_id=did
            raise

    def health(self,blueprint,plan):
        ctx=self.diagnostics.operation(blueprint.building_id)
        issues=reconcile(plan,self.adapter.bindings(blueprint.building_id))
        if blueprint.hash!=plan.input_hash or blueprint.building_id!=plan.building_id:
            issues.insert(0,('BC.RECONCILIATION.SOURCE_MISMATCH',None,blueprint.hash,plan.input_hash))
        for code,cid,expected,actual in issues:
            self.diagnostics.report(code,ctx.child(component_id=cid),expected=expected,actual=actual)
        return issues

    def restore_missing(self,blueprint,plan):
        """Explicit guided repair from the validated saved plan, preserving surviving objects."""
        from building_creator.core.contracts.generation import Change,ChangeSet
        validate_plan(blueprint,plan)
        issues=reconcile(plan,self.adapter.bindings(blueprint.building_id))
        if any(issue[0]!='BC.BINDING.MISSING' for issue in issues):
            raise ValueError('Resolve duplicates, orphans and external edits before restoring missing components')
        missing=sorted({issue[1] for issue in issues})
        changes=ChangeSet(plan.building_id,plan.hash,plan.hash,
                         tuple(Change('CREATE',cid,None,plan.component_index[cid]) for cid in missing))
        return BuildingTransaction(self.adapter,self.diagnostics).execute(
            blueprint,plan,plan,changes,self.diagnostics.operation(blueprint.building_id))
