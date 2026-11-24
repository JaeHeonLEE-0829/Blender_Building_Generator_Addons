"""Private immutable preparation receipt; authority and native checks stay separate.

This is not document storage or a scene cache. A proposal may carry the plan it
already generated into preview/publication only while exact source/value trees
and immutable plan transport still match. Every native validator still runs.
"""
from dataclasses import dataclass
import json


def _document(document):
    if document is None:return None
    return json.dumps(document.data,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)


def _plan(plan):
    if plan is None:return None
    return (plan.building_id,plan.input_hash,tuple((e.component_id,e.payload_json,e.canonical_payload,e.hash) for e in plan.components))


@dataclass(frozen=True)
class PreparedEnvironment:
    plan: object
    planner: object
    _documents: tuple
    _plans: tuple

    @classmethod
    def capture(cls,previous,desired,previous_plan,plan,planner):
        if desired.read_only or (previous is not None and previous.read_only):
            raise ValueError('읽기 전용 환경의 준비 결과를 재사용할 수 없습니다.')
        if plan.building_id!=desired.building_id or plan.input_hash!=desired.hash:
            raise ValueError('환경 준비 계획의 소유자·권위 입력이 다릅니다.')
        if (previous is None)!=(previous_plan is None):
            raise ValueError('환경 준비의 원본 문서·계획 쌍이 다릅니다.')
        if previous is not None and (previous_plan.building_id!=previous.building_id or previous_plan.input_hash!=previous.hash):
            raise ValueError('환경 준비의 원본 계획이 권위 문서와 다릅니다.')
        return cls(plan,planner,(_document(previous),_document(desired)),(_plan(previous_plan),_plan(plan)))

    def resolve(self,previous,desired,previous_plan):
        if self._documents!=(_document(previous),_document(desired)) or self._plans!=(_plan(previous_plan),_plan(self.plan)):
            raise ValueError('환경 준비 이후 문서·계획이 변경됐습니다. 미리보기를 다시 만드세요.')
        return self.plan,self.planner
