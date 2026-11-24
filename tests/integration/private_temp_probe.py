"""Read child temp paths and a private sentinel; no user scene is touched."""
from pathlib import Path
import bpy,sys,tempfile,json,os,hashlib
O=Path(sys.argv[sys.argv.index('--')+1]).resolve();temp=O/'private-temp';sentinel=temp/'quit.blend'
actual=Path(tempfile.gettempdir()).resolve();session=Path(bpy.app.tempdir).resolve()
r={'temp':str(actual),'blender_session_temp':str(session),'preferences_temp':bpy.context.preferences.filepaths.temporary_directory,'temp_is_private':actual==temp,'session_is_private':session.is_relative_to(temp),'sentinel_sha256':hashlib.sha256(sentinel.read_bytes()).hexdigest()}
(O/'probe.json').write_text(json.dumps(r,indent=2),encoding='utf8');assert r['temp_is_private'] and r['session_is_private'];sys.stdout.flush();sys.stderr.flush();os._exit(0)
