"""Loopback Cut Desk on a new local directory of generated studies only."""
import json
import os
from pathlib import Path
import sys
import threading


def main(home):
    os.umask(0o077)
    home.mkdir(mode=0o700)
    (home/"profile.json").write_text(json.dumps(dict(tenant="paper",project="lab",
                                                 operator="test-owner",mode="lab")))
    os.environ["CUTDESK_HOME"]=str(home)
    import private_desk as desk
    import fixture
    import editorial as e
    src=home/"generated"
    p=fixture.make(src)
    p.pop("fixture");p.update(intent="organic",usage="review",editorial_version=2,observations=[])
    for source in p["sources"]:source["allowed_uses"]=["review"]
    names=["four-sided study","six-spoked study","paper star"]
    for idx, c in enumerate(p["concepts"]):
        c.update(template="detail-reveal",viewer_question=["How does the square differ?","Where do six spokes meet?","Which shape has pointed tips?"][idx],limitation="Synthetic image motion; no real place or person",pacing_decision="Hold the edge until the colored pieces are legible",channel_strategy="save-for-later",ending="Show the contrasting silhouette",review_question="Does the final silhouette answer the opening shape question?")
        for j,b in enumerate(c["cuts"]):
            n=int(b["asset"][-1]);rid="study-"+str(idx)+"-"+str(j);role=e.RECIPES["detail-reveal"][j]
            b.update(observation=rid,beat=role,sound="original",overlay=names[n],evidence=names[n])
            p["observations"].append({"audio_observation":"reviewed-ambient-only","id":rid,"asset":b["asset"],"in":b["in"],"out":b["out"],"subject":"geometric study","visible_or_heard":names[n],"review_reference":"original generator designs in fixture.py","roles":[role]})
            if j==1:
                short=dict(p["observations"][-1],id=rid+"-short",out=b["out"]-1)
                p["observations"].append(short)
    root=home/"desk"
    desk.initialize(root,"study","Generated shape study",p,src)
    app=desk.Desk(root)
    with desk.server(app,desk.assets(),0) as server:
        stop=threading.Event()
        worker=threading.Thread(target=app.work,args=(stop,))
        worker.start()
        url=server.origin+"/cut-desk/"
        (home/"url").write_text(url)
        print("Open",url,"and enter the local one-time code from",root/"unlock",flush=True)
        try:
            server.serve_forever()
        finally:
            stop.set()
            worker.join()
            app.close()


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
