"""Native first-run cards rendered from the shipped environment recipes."""
from pathlib import Path
_previews=None
_items=[]


def start_items(self,context):
    global _previews
    if _previews is None:
        import bpy.utils.previews
        _previews=bpy.utils.previews.new()
        for index,(key,label,help_text) in enumerate((
                ('SINGLE','단일 구역 시작','비탈진 지형·도로·식생 · 건물은 이미지 브라우저에서 직접 선택'),
                ('HILLSIDE','여러 구역을 조합한 시작 장면','비탈진 거주지 · 주택 2채·아파트 1채 · 포함 항목 선택'))):
            path=Path(__file__).parents[1]/'resources'/'environments'/(key+'.png')
            icon=_previews.load(key,str(path),'IMAGE').icon_id if path.is_file() else 0
            _items.append((key,label,help_text,icon,index))
    return _items


def clear():
    global _previews
    if _previews is not None:
        import bpy.utils.previews
        bpy.utils.previews.remove(_previews);_previews=None
    _items.clear()
