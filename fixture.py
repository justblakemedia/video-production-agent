"""Generate original geometric source clips (not the owner's footage), then run the private CLI."""
import workspace

from pathlib import Path
import copy, hashlib, json, os, subprocess, sys
from PIL import Image, ImageFont, ImageDraw
import cut_engine as m
HERE=Path(__file__).resolve().parent
def make(folder):
    workspace.bind(folder,lab_only=True)
    folder.mkdir(parents=True,exist_ok=True)
    font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",19)
    weights=[(224,195,134),(204,120,93),(111,152,136)]
    labels=["FIRST SHAPE","SIX SPOKES","A PAPER STAR"]
    for index,label in enumerate(labels):
        cmd=["ffmpeg","-loglevel","error","-nostdin","-y","-f","rawvideo","-pix_fmt","rgb24","-video_size","360x640","-r","15","-i","-","-f","lavfi","-i",f"sine=f={220+index*55}:sample_rate=48000","-t","4","-af","volume=0.70,afade=t=in:d=0.08,afade=t=out:st=3.85:d=0.15","-c:v","libx264","-threads","2","-pix_fmt","yuv420p","-c:a","aac","-shortest",str(folder/f"s{index}.mp4")]
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE)
        for frame in range(60):
            progress=frame/59;im=Image.new("RGB",(360,640),(30,40,41));d=ImageDraw.Draw(im)
            # An original geometric paper study for QA; no third-party footage, music or voice.
            for y in range(0,640,18): d.line((0,y,360,y+4),fill=(35,46,45),width=1)
            d.text((28,40),"PAPER STUDY   /   0"+str(index+1),fill=(218,224,205),font=font)
            d.text((28,550),label,fill=(218,224,205),font=font)
            import math
            count=[4,6,10][index]
            for i in range(count):
                th=2*math.pi*i/count-math.pi/2+progress*.28
                t2=th+2*math.pi/count
                r=90+20*progress
                p=(180+math.cos(th)*r,315+math.sin(th)*r)
                q=(180+math.cos(t2)*r,315+math.sin(t2)*r)
                mid=(180+math.cos((th+t2)/2)*r*(.36 if index==2 else .89),315+math.sin((th+t2)/2)*r*(.36 if index==2 else .89))
                d.polygon([(180,315),p,mid],fill=weights[(i+index)%3]);d.polygon([(180,315),mid,q],fill=tuple(int(c*.76) for c in weights[(i+index)%3]))
            proc.stdin.write(im.tobytes())
        proc.stdin.close();assert proc.wait()==0
    sources=[dict(id=f"s{i}",file=f"s{i}.mp4",client=workspace.CLIENT,sha256=m.sha(folder/f"s{i}.mp4"),rights_reference="Original generated geometric fixture and synthetic tones; internal test only.",private_edit=True,allowed_uses=["organic"]) for i in range(3)]
    openers=["Start with four spokes.","Find the center.","Spot the star?"]
    concepts=[]
    for i,(template,order) in enumerate(zip(["place-first","process-first","reveal-first"],[(0,1,2),(1,0,2),(2,0,1)])):
        cuts=[dict(asset=f"s{idx}",**{"in":.2,"out":3.2},overlay=([openers[i],"Now count the spokes.","The star appears."][j] if i==0 else [openers[i],"Watch the edge.","Count the spokes."][j]),sound="original",evidence="Geometric paper study; visible source shape only",framing="fit",speech=False,captions=[]) for j,idx in enumerate(order)]
        concepts.append(dict(id=template,template=template,story=["Look for a star in three geometric studies.","Track the colored spokes through three shapes.","Start with a star and compare its spokes."][i],rationale="Test a visible detail before explaining it. Synthetic example, not a performance prediction.",platform_treatment="Instagram editorial Reel: hold the finished geometry, leave room for controls.",evidence_status="hypothesis",cuts=cuts))
    p=dict(client=workspace.CLIENT,fixture=True,platform="instagram",usage="organic",sources=sources,concepts=concepts,revision="v1")
    return p
def demo(base):
    src=base/"source";out=base/"private";p=make(src)
    def execute(plan,ref):
        path=base/f"plan-{ref}.json";m.save(path,plan)
        def cli(*args):
            return subprocess.check_output([sys.executable,str(HERE/"cut_engine.py"),*map(str,args)],text=True)
        options=json.loads(cli("concepts",path,src));m.save(base/f"choices-{ref}.json",options)
        s=dict(plan_sha256=options["plan_sha256"],actor="fixture-reviewer",decision="select-for-private-draft",source_reference=f"synthetic-fixture-{ref}",concept="place-first")
        sf=base/f"choice-{ref}.json";m.save(sf,s)
        d=Path(cli("fixture-render",path,src,sf,out).strip());assert d==Path(cli("fixture-render",path,src,sf,out).strip())
        return str(d)
    first=execute(p,"v1");rev=copy.deepcopy(p);rev["revision"]="v2: reviewer requested earlier reveal";rev["concepts"][0]["cuts"][1]["out"]=2.15
    second=execute(rev,"v2");assert first!=second;print(json.dumps({"v1":first,"v2":second}))
if __name__=="__main__":
    base=Path(sys.argv[1]).resolve();base.mkdir(parents=True,exist_ok=True);demo(base)