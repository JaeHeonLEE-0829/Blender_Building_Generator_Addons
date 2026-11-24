"""Pure validation of native lossless scanline float32 EXR transport.

Blender5.2 writes flat multilayer passes as multipart EXR. Its Image reports
empty pixels/size and is_float=False before native pass evaluation. Verify
all encoded parts and their exact shared domain; native Blender still decodes
and verifies the declared layer/socket rather than trusting this header alone.
"""
import struct


def header(data):
    if len(data)<12 or data[:4]!=b'v/1\x01':raise ValueError('실제 EXR 헤더가 아닙니다.')
    version=struct.unpack_from('<I',data,4)[0]
    if version&255!=2 or version&~(255|0x400|0x1000):raise ValueError('미지원 타일/deep EXR은 보존합니다.')
    multipart=bool(version&0x1000);offset=8;parts=[];channels={};domain=None;names=set()
    def text():
        nonlocal offset
        end=data.find(b'\0',offset,min(len(data),offset+256))
        if end<0:raise ValueError('잘린 EXR 속성 이름입니다.')
        try:value=data[offset:end].decode('utf8')
        except UnicodeDecodeError as exc:raise ValueError('잘못된 EXR 속성 이름입니다.') from exc
        offset=end+1;return value
    while True:
        attributes={}
        while True:
            name=text()
            if not name:break
            kind=text()
            if offset+4>len(data):raise ValueError('잘린 EXR 속성 크기입니다.')
            length=struct.unpack_from('<I',data,offset)[0];offset+=4
            if length>len(data)-offset or name in attributes:raise ValueError('잘린/중복 EXR 속성입니다.')
            attributes[name]=(kind,data[offset:offset+length]);offset+=length
        if attributes.get('dataWindow',('',b''))[0]!='box2i' or len(attributes['dataWindow'][1])!=16:raise ValueError('EXR 실제 영역이 없습니다.')
        x0,y0,x1,y1=struct.unpack('<4i',attributes['dataWindow'][1]);size=[x1-x0+1,y1-y0+1]
        if x0!=0 or y0!=0 or any(v<1 or v>32768 for v in size) or domain is not None and size!=domain:raise ValueError('EXR 실제 영역이 일치하지 않습니다.')
        domain=size
        if attributes.get('compression')!=('compression',b'\x03'):raise ValueError('손실 없는 ZIP EXR이 필요합니다.')
        if 'type' in attributes and attributes['type']!=('string',b'scanlineimage'):raise ValueError('일반 scanline EXR만 지원합니다.')
        if multipart:
            name=attributes.get('name',('',b''))[1]
            if not name or name in names:raise ValueError('EXR 실제 패스 이름이 누락·중복됐습니다.')
            names.add(name)
        if attributes.get('channels',('',b''))[0]!='chlist':raise ValueError('EXR 채널 형식이 없습니다.')
        values=attributes['channels'][1];position=0;part_channels={}
        while position<len(values) and values[position]!=0:
            end=values.find(b'\0',position)
            if end<0 or len(values)-end-1<16:raise ValueError('잘린 EXR 채널입니다.')
            try:name=values[position:end].decode('utf8')
            except UnicodeDecodeError as exc:raise ValueError('잘못된 EXR 채널 이름입니다.') from exc
            pixel,linear,xsample,ysample=struct.unpack_from('<iB3xii',values,end+1)
            if name in channels or name in part_channels or pixel!=2 or xsample!=1 or ysample!=1:raise ValueError('실제32비트 부동소수점 EXR 채널이 필요합니다.')
            part_channels[name]={'pixel_type':'FLOAT32','linear':bool(linear)};position=end+17
        if position!=len(values)-1 or not part_channels:raise ValueError('EXR 채널 목록이 잘못됐습니다.')
        channels.update(part_channels);parts.append(list(part_channels))
        if not multipart:break
        if offset>=len(data):raise ValueError('잘린 EXR 다중 패스입니다.')
        if data[offset]==0:offset+=1;break
        if len(parts)>256:raise ValueError('EXR 패스 수가 지원 범위를 넘었습니다.')
    if offset>=len(data):raise ValueError('EXR 픽셀 데이터가 없습니다.')
    return {'size':domain,'channels':channels,'parts':parts}
