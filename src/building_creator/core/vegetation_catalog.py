"""Ordered built-in family identities. No scene, names or new entity IDs as RNG."""

RESOURCE_VERSION=6
KINDS=('GRASS','ROCK','SHRUB','TREE')
FAMILIES={
    'TREE':(('BROADLEAF','넓은 수관'),('CONIFER','층진 침엽수'),('MULTISTEM','여러 줄기 수목')),
    'SHRUB':(('ROUND','둥근 수풀'),('HEDGE','각진 생울타리')),
    'GRASS':(('TUFT','낮은 풀 군락'),('REED','곧은 갈대 군락')),
    'ROCK':(('BOULDER','둥근 암석'),('SLAB','낮은 판석'),('BLADE','선 암석'),('CLUSTER','암석 무리')),
}


def variants(kind,version=RESOURCE_VERSION):
    if kind not in FAMILIES:raise ValueError('지원하지 않는 식생 종류입니다: '+str(kind))
    if type(version) is not int or version not in (1,2,3,4,5,6):raise ValueError('지원하지 않는 식생 자원 버전입니다.')
    return len(FAMILIES[kind])*3 if version>=5 else 3 if version>=2 else 1


def encode(kind,family,variant):
    if kind not in FAMILIES:raise ValueError('지원하지 않는 식생 종류입니다.')
    if type(family) is not int or type(variant) is not int or not 0<=family<len(FAMILIES[kind]) or not 0<=variant<3:raise ValueError('식생 형태·변형을 명시적으로 선택하세요: '+kind)
    return family*3+variant


def decode(kind,index):
    if type(index) is not int or not 0<=index<variants(kind):raise ValueError('식생 자원 변형 번호가 범위 밖입니다: '+kind)
    return divmod(index,3)


def instance_index(kind,index,version=RESOURCE_VERSION):
    if version==1:
        old=('GRASS','SHRUB','TREE')
        if kind not in old or index!=0:raise ValueError('이전 식생 자원에 없는 종류·변형입니다.')
        return old.index(kind)
    if kind not in KINDS or type(index) is not int or not 0<=index<variants(kind,version):raise ValueError('식생 자원 인덱스가 잘못됐습니다.')
    return sum(variants(k,version) for k in KINDS[:KINDS.index(kind)])+index


def entries():
    return tuple((kind,family,variant) for kind in KINDS for family in range(len(FAMILIES[kind])) for variant in range(3))

def resource_key(expression,version,base=4):
    if version in (5,6) and base not in (2,3,4):raise ValueError('식생 원래 자원 버전을 보존할 수 없습니다.')
    return expression+':'+str(version)+(':base'+str(base) if version in (5,6) else '')
