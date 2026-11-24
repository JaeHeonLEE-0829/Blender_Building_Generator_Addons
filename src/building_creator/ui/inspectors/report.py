"""Read-only inspection from authoritative documents and persisted plan evidence."""
from building_creator.core.profile import resolve_profiles


def stage_overview(blueprint):
    """Read-only DAG order and current progress; disabled is separate from state.

    Depth is the longest prerequisite path, not a replacement hierarchy. A locked
    stage with dirty inputs is preserved but is not counted as up-to-date output.
    """
    from building_creator.core.dependency.graph import DependencyGraph
    from building_creator.profiles.authoring import STAGES
    document = blueprint.project('stage_graph')
    nodes = document['stage_graph']['nodes']
    ranks = {name: index for index, name in enumerate(STAGES)}
    graph = DependencyGraph({key: node['depends_on'] for key, node in nodes.items()},
                            priority={key: ranks.get(node['stage_type'], len(ranks)) for key, node in nodes.items()})
    rows, depths = [], {}
    for key in graph.order:
        node = nodes[key]
        depths[key] = max((depths[parent] + 1 for parent in node['depends_on']), default=0)
        disabled = node.get('extensions', {}).get('org.buildingcreator.profile', {}).get('enabled') is False
        dirty = bool(node.get('dirty_domains')) or node['state'] == 'DIRTY'
        outputs = len(node.get('outputs', []))
        ready = not disabled and not dirty and (node['state'] in ('GENERATED', 'COMPLETE') or
                                                node['state'] == 'LOCKED' and outputs > 0)
        rows.append({'stage_id': key, 'stage_type': node['stage_type'], 'state': node['state'],
                     'depth': depths[key], 'depends_on': list(node['depends_on']),
                     'locked': node['state'] == 'LOCKED', 'disabled': disabled, 'dirty': dirty,
                     'output_count': outputs, 'ready': ready})
    return {'stages': rows, 'total': len(rows), 'enabled': sum(not row['disabled'] for row in rows),
            'ready': sum(row['ready'] for row in rows), 'disabled': sum(row['disabled'] for row in rows)}


def incident_report(diagnostics,incident_id=None):
    incidents=diagnostics.incidents
    incident=next((item for item in incidents if item['incident_id']==incident_id),None) if incident_id else (incidents[-1] if incidents else None)
    if incident is None:
        raise ValueError('No matching diagnostic incident is retained')
    records={item['diagnostic_id']:item for item in diagnostics.records if item['record_type']=='DIAGNOSTIC'}
    root_id=incident.get('root_diagnostic_id')
    root=records.get(root_id)
    consequences=[records[key] for key in incident['diagnostic_ids'] if key!=root_id and key in records]
    unavailable=[key for key in incident['diagnostic_ids'] if key not in records]
    return {'inspection':'INCIDENT','system_status':diagnostics.status,'incident':incident,
            'root_diagnostic':root,'consequences':consequences,
            'unavailable_diagnostic_ids':unavailable,
            'evidence_note':'Evidence may age out under bounded retention; an absent record is not a successful check.'}


def inspector_report(blueprint, plan=None, component_id=None, kind='COMPONENT'):
    document = blueprint.to_dict()
    result = {'building_id': blueprint.building_id, 'blueprint_revision': blueprint.revision,
              'blueprint_hash': blueprint.hash, 'inspection': kind}
    component = document['components'].get(component_id)
    if kind == 'COMPONENT':
        if component is None:
            raise ValueError('Select a managed component to inspect')
        result['component'] = component
        if plan is not None and component_id in plan.by_id:
            result['realized_plan'] = plan.by_id[component_id].payload
    elif kind == 'PROVENANCE':
        profiles = document.get('extensions', {}).get('org.buildingcreator.profiles', {}).get('documents', [])
        overrides = {key: entry['value'] for key, entry in document['overrides'].items()}
        if profiles:
            resolved = resolve_profiles(profiles, stack=document['profile_stack'], parameters=document['parameters'],
                                        property_overrides=overrides)
            result['parameters'] = {key: {'resolved_value': value,
                'sources': [{'source': item.source, 'value': item.value} for item in resolved.provenance[key]]}
                for key, value in resolved.parameters.items()}
            result['profiles'] = list(resolved.profile_ids)
        else:
            result['parameters'] = {key: {'resolved_value': overrides.get(key, value),
                'sources': ([{'source': 'BLUEPRINT', 'value': document['parameters'][key]}] if key in document['parameters'] else []) +
                           ([{'source': 'PROPERTY_OVERRIDE', 'value': overrides[key]}] if key in overrides else [])}
                for key, value in {**document['parameters'],**overrides}.items()}
        if component:
            result['component_state'] = component['state']
            result['component_parameters'] = component['parameters']
            result['component_seed'] = component.get('seed')
    elif kind == 'DEPENDENCIES':
        nodes = document['stage_graph']['nodes']
        result['stages'] = {key: {'stage_type': stage['stage_type'], 'state': stage['state'],
            'depends_on': stage['depends_on'],
            'dependents': sorted(other for other, node in nodes.items() if key in node['depends_on']),
            'dirty_domains': stage['dirty_domains'], 'outputs': stage.get('outputs', [])}
            for key, stage in nodes.items()}
        if component:
            result['component_id'] = component_id
            result['host_id'] = component.get('host_id')
            result['dependencies'] = component['dependencies']
            result['dependents'] = sorted(key for key, other in document['components'].items()
                if other.get('host_id') == component_id or any(d['target_component_id'] == component_id for d in other['dependencies']))
    elif kind == 'RULES':
        result['rules'] = document['rules']
        result['distributions'] = document['distributions']
        if plan is not None:
            result['plan_input_hash'] = plan.input_hash
            result['plan_matches_blueprint'] = plan.input_hash == blueprint.hash
            result['saved_rule_results'] = {planned.component_id: planned.payload['component']['parameters'].get('rule_values', {})
                for planned in plan.components if component_id is None or planned.component_id == component_id}
    elif kind == 'PERFORMANCE':
        from building_creator.validation.plans import validate_plan
        from building_creator.core.values import canonical_json,digest
        if plan is None:
            raise ValueError('Performance review requires a saved generated plan')
        result['validation_metrics']=validate_plan(blueprint,plan)
        meshes=[]; groups={}; lights=0; payload_bytes=0
        for planned in plan.components:
            payload=planned.payload; geometry=payload['geometry']
            payload_bytes+=len(planned.payload_json.encode('utf-8'))
            if geometry['kind']=='LIGHT':
                lights+=1; continue
            faces=geometry['faces']; vertices=geometry['vertices']
            meshes.append({'component_id':planned.component_id,'semantic':payload['component']['semantic'],
                           'vertices':len(vertices),'faces':len(faces),'estimated_triangles':sum(len(face)-2 for face in faces)})
            signature=digest({key:geometry[key] for key in ('vertices','faces','materials','face_materials')})
            groups.setdefault(signature,[]).append(planned.component_id)
        repeated=[{'mesh_hash':key,'count':len(ids),'sample_component_ids':ids[:10]} for key,ids in sorted(groups.items()) if len(ids)>1]
        result['metrics']={'mesh_components':len(meshes),'light_components':lights,
            'faces':sum(item['faces'] for item in meshes),'estimated_triangles':sum(item['estimated_triangles'] for item in meshes),
            'plan_payload_bytes':payload_bytes,'blueprint_bytes':len(canonical_json(document).encode('utf-8')),
            'repeated_geometry_groups':len(repeated)}
        result['largest_components']=sorted(meshes,key=lambda item:(-item['vertices'],item['component_id']))[:20]
        result['instance_candidates']=repeated[:20]
        guidance=[]
        if result['validation_metrics']['warnings']:
            guidance.append('Object budget exceeded: reduce optional instances or evaluate shared-instance/LOD exports. / 오브젝트 예산 초과: 선택적 인스턴스를 줄이거나 공유 인스턴스·LOD 내보내기를 검토하세요.')
        if result['validation_metrics']['vertices']>1000000:
            guidance.append('More than one million vertices: inspect the largest components before export. / 정점 백만 개 초과: 내보내기 전에 큰 구성 요소를 확인하세요.')
        if repeated:
            guidance.append('Repeated local meshes are candidates for instancing; material and modifier compatibility still require review. / 반복 로컬 메시의 인스턴싱을 검토하세요. 재질·모디파이어 호환성 확인이 필요합니다.')
        guidance.append('Counts measure the saved logical plan, not evaluated modifier geometry, GPU memory or render time. / 수치는 저장된 논리 계획 기준이며 모디파이어 결과·GPU 메모리·렌더 시간은 측정하지 않습니다.')
        result['guidance']=guidance
    else:
        raise ValueError('Unknown inspector view')
    return result
