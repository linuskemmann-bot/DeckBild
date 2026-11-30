"""Fetch CC0 texture maps through official Poly Haven API, with bounded verified downloads.
Powered by Poly Haven — https://polyhaven.com/
"""
import hashlib,json,urllib.request
from urllib.parse import urlparse
from pathlib import Path
import bpy
ASSETS={'Fabric':'denim_fabric','Leather':'fabric_leather_01','Metal':'metal_plate'}
USER_AGENT='DeckBildResearch/0.8.1 (https://github.com/linuskemmann-bot/DeckBild)'
def get(url,limit):
    def allowed(u):
        p=urlparse(u);return p.scheme=='https' and p.hostname in ('api.polyhaven.com','dl.polyhaven.org','cdn.polyhaven.com') and not p.username and not p.password
    if not allowed(url):raise ValueError('unapproved URL')
    class SafeRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            if not allowed(newurl):raise ValueError('unapproved redirect')
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    opener=urllib.request.build_opener(SafeRedirect())
    with opener.open(urllib.request.Request(url,headers={'User-Agent':USER_AGENT}),timeout=60) as r:data=r.read(limit+1)
    if len(data)>limit:raise ValueError('download exceeds limit')
    return data
def maps(asset,root):
    root.mkdir(parents=True,exist_ok=False)
    response=get('https://api.polyhaven.com/files/'+asset,4*1024*1024);files=json.loads(response)
    records={}
    for kind in ('diff','rough','nor_gl'):
        aliases={'diff':('Diffuse','diff'),'rough':('Rough','rough'),'nor_gl':('nor_gl',)}[kind]
        key=next((k for k in aliases if k in files),None)
        options=files.get(key,{}).get('1k',{})
        fmt=next((k for k in ('png','jpg') if k in options),None)
        if fmt is None:raise ValueError(f'{asset} missing {kind}; available maps: {list(files)}')
        info=options[fmt];data=get(info['url'],16*1024*1024)
        if 'size' in info and len(data)!=info['size']:raise ValueError('size mismatch')
        if 'md5' not in info or hashlib.md5(data).hexdigest()!=info['md5'].lower():raise ValueError('API checksum missing or mismatched')
        p=root/(kind+'.'+fmt);p.write_bytes(data);records[kind]={'url':info['url'],'sha256':hashlib.sha256(data).hexdigest(),'md5':info['md5'],'bytes':len(data),'file':p.name}
    (root/'provenance.json').write_text(json.dumps({'asset':asset,'source':'https://polyhaven.com/a/'+asset,'license':'CC0-1.0','credit':'Powered by Poly Haven','api_response_sha256':hashlib.sha256(response).hexdigest(),'maps':records},indent=2))
    return {k:root/v['file'] for k,v in records.items()}
def apply(mat,paths):
    n=mat.node_tree.nodes;links=mat.node_tree.links;p=n.get('Principled BSDF')
    coords=n.new('ShaderNodeTexCoord')
    # UVs provided by built-in primitives; unchanged in both render profiles.
    for kind,path in paths.items():
        tex=n.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(path),check_existing=True)
        tex.image.colorspace_settings.name='sRGB' if kind=='diff' else 'Non-Color'
        links.new(coords.outputs['UV'],tex.inputs['Vector'])
        if kind=='diff':links.new(tex.outputs['Color'],p.inputs['Base Color'])
        elif kind=='rough':links.new(tex.outputs['Color'],p.inputs['Roughness'])
        else:
            normal=n.new('ShaderNodeNormalMap');normal.inputs['Strength'].default_value=.5
            links.new(tex.outputs['Color'],normal.inputs['Color']);links.new(normal.outputs['Normal'],p.inputs['Normal'])
