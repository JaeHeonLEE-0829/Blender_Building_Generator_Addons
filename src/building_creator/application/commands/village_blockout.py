"""Versioned marker for optional derived viewport data; unknown extensions round-trip."""
KEY='org.buildingcreator.viewport_blockout'
VERSION=1
# Bump when blockout generation, frame projection, or the native LINES layout changes.
RECIPE='self-village-environment-lines-0320.1'

def known(record):
    if not isinstance(record,dict) or type(record.get('version')) is not int or record['version']!=VERSION:
        return False
    if record.get('recipe')!=RECIPE or set(record)!={
            'version','recipe','payload_sha256','source_pose','source_documents','incoming','destination','sha256'}:
        return False
    fields={'vertex_count','endpoint_count','components','sha256','data'}
    incoming=record['incoming'];dest=record['destination']
    return (isinstance(incoming,dict) and set(incoming)==fields and
            (dest is None or dest=='incoming' or isinstance(dest,dict) and set(dest)==fields))


def without_known(preset):
    if not known(preset.get(KEY)):return preset
    return {k:v for k,v in preset.items() if k!=KEY}
