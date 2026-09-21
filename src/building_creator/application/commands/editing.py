"""Versioned edits and snapshots remain authoritative Blueprint commands."""
from datetime import datetime,timezone
from building_creator.core.values import new_id,digest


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
