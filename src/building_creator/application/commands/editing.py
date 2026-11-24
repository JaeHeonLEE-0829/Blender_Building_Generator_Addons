"""Versioned edits and snapshots remain authoritative Blueprint commands."""
from datetime import datetime,timezone
from building_creator.core.values import new_id,digest


def set_component_lock(blueprint,component_id,locked):
    """Explicitly protect one existing component without altering its contents."""
    if type(locked) is not bool:raise ValueError('Choose an explicit component lock state')
    document=blueprint.to_dict();component=document['components'].get(component_id)
    if component is None:raise ValueError('Select an existing component: '+str(component_id))
    state=component['state']
    if state['generation']=='DETACHED':raise ValueError('Detached components remain independent: '+component_id)
    if state['override']=='LOCKED_OVERRIDE':raise ValueError('Locked override remains protected: '+component_id)
    stage=component.get('extensions',{}).get('org.buildingcreator.authoring',{}).get('stage')
    if any(v['stage_type']==stage and v['state']=='LOCKED' for v in document['stage_graph']['nodes'].values()):
        raise ValueError('Unlock the component stage first / 단계 잠금을 먼저 해제하세요: '+component_id)
    target='LOCKED' if locked else 'UNLOCKED'
    if state['lock']==target:return blueprint
    return blueprint.edited(lambda d:d['components'][component_id]['state'].update(lock=target))


def snapshot(blueprint,reason='MANUAL'):
    if reason not in ('TRANSACTION','MANUAL','BOOKMARK','FINISH','MIGRATION','RECOVERY'):
        raise ValueError('Unknown snapshot reason')
    entry={'snapshot_id':new_id('snap'),'revision':blueprint.revision,
           'created_at':datetime.now(timezone.utc).isoformat(),'reason':reason,
           'blueprint_hash':blueprint.hash,'payload':blueprint.to_dict()}
    entry['payload'].pop('snapshots',None)
    entry['blueprint_hash']=digest(entry['payload'])
    def update(doc):
        doc['snapshots']=(doc.get('snapshots',[])+[entry])[-10:]
    return blueprint.edited(update)
