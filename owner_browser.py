"""Optional generated-only browser acceptance using a disposable lab and mock operator."""
import argparse
import subprocess
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from playwright.sync_api import sync_playwright, expect
import test_owner as check


def lengthen(src):
    """Exercise real range requests with a 30 second study made only from the generated geometry."""
    import cut_engine as w
    plan=w.read(src/"study.json")
    for asset in plan["sources"]:
        path=src/asset["file"]
        extended=src/("long-"+asset["file"])
        subprocess.run(["ffmpeg","-v","error","-nostdin","-stream_loop","2","-i",str(path),
                        "-c","copy",str(extended)],check=True,timeout=30)
        extended.replace(path)
        asset["sha256"]=w.sha(path)
    for cut in plan["observations"]+[b for c in plan["concepts"] for b in c["cuts"]]:
        cut["out"]+=7
    w.save(src/"study.json",plan)


def exercise(browser,src,long):
    home=src.parent/"north"
    check.study(src)
    if long:
        lengthen(src)
    op=check.start_operator(src)
    try:
        job=op.stdout.readline().strip()
        assert job.startswith("desk-")
        versions=[]
        for i,frames in enumerate((900,870,900) if long else (270,240,270)):
            version="v"+str(i+1)
            if i:
                op.stdin.write(version+"\n")
                op.stdin.flush()
            assert op.stdout.readline().strip()==version
            for width,height in ((390,844),(1440,900)):
                app,url=check.launch(home)
                page=browser.new_page(viewport=dict(width=width,height=height))
                errors=[]
                statuses=[]
                page.on("pageerror",lambda err:errors.append(str(err)))
                page.on("response",lambda r:statuses.append(r.status) if r.url.endswith(".mp4") else None)
                try:
                    assert page.request.get(url+"state").status==403
                    page.goto(url)
                    page.locator("input[name=code]").fill((home/"unlock").read_text().strip())
                    page.get_by_text("Open private review").click()
                    expect(page.locator("#versions button")).to_have_count(i+1)
                    expect(page.locator("#poster-play")).to_be_visible()
                    expect(page.locator("#main-edit")).to_be_hidden()
                    expect(page.locator("#versions a")).to_have_count(0)
                    item=page.request.get(url+"state").json()["jobs"][-1]
                    spec=item["spec"]
                    assert spec["frames"]==frames and spec["owner"]
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    page.locator("#poster-play").click()
                    for _ in range(100):
                        if page.locator("#ref-player").evaluate("v=>v.currentTime")>.15:
                            break
                        page.wait_for_timeout(100)
                    else:
                        raise AssertionError(errors)
                    player=page.locator("#ref-player")
                    assert abs(player.evaluate("v=>v.duration")-frames/30)<.05
                    player.evaluate("v=>{v.pause();v.currentTime=v.duration-0.3}")
                    for _ in range(100):
                        if not player.evaluate("v=>v.seeking"):
                            break
                        page.wait_for_timeout(50)
                    assert abs(player.evaluate("v=>v.currentTime")-(frames/30-.3))<.1
                    assert 206 in statuses and 200 not in statuses,statuses
                    media=url+"reference/"+item["id"]+".mp4"
                    body=page.request.get(media).body()
                    assert hashlib.sha256(body).hexdigest()==spec["sha256"]
                    assert not errors,errors
                    print(width,height,version,frames,spec["sha256"],item["reused"],statuses,flush=True)
                    if width==390:
                        versions.append(item)
                        if i:
                            page.locator("#versions button").first.click()
                            expect(page.locator("#active-version")).to_have_text("V1")
                            old=page.locator("#ref-player").evaluate("v=>v.src")
                            assert hashlib.sha256(page.request.get(old).body()).hexdigest()==versions[0]["spec"]["sha256"]
                    elif i<2:
                        action=("trim:1:1000","restore")[i]
                        button=page.locator('[data-action="'+action+'"]')
                        with page.expect_response(lambda r:r.url==url+"submit") as resp:
                            button.click()
                        assert resp.value.status==202
                        expect(page.locator("#progress")).to_contain_text("Request saved")
                        repeat=page.request.post(url+"submit",data=dict(action=action,parent=item["id"]),
                                                 headers={"X-Desk":"1","Origin":url.split("/cut-desk")[0]})
                        decision=home/"jobs"/job/"owner-requests"/(version+".json")
                        saved=json.loads(decision.read_text())
                        canonical=json.dumps(saved,sort_keys=True,ensure_ascii=False).encode()
                        assert repeat.status==202 and repeat.json()["id"]==hashlib.sha256(canonical).hexdigest()
                        assert len(list(decision.parent.iterdir()))==i+1
                    elif i==2:
                        (home/"owner-access.json").unlink()
                        assert page.request.get(media,headers={"Range":"bytes=4-99"}).status==403
                        expect(page.locator("body")).to_contain_text("Private session unavailable",timeout=20000)
                finally:
                    page.close()
                    check.stop(app)
        assert versions[0]["spec"]["sha256"]!=versions[1]["spec"]["sha256"]
        assert versions[0]["spec"]["sha256"]==versions[2]["spec"]["sha256"]
        assert versions[1]["reused"]==[True,False,True] and all(versions[2]["reused"])
    finally:
        check.stop(op)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--long",action="store_true")
    args=cli.parse_args()
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as name, sync_playwright() as manager:
        home=Path(name).resolve()
        (home/"profile.json").write_text(json.dumps(dict(mode="lab",tenant="north",
              project="studio-north",operator="operator-north")))
        os.environ["CUTDESK_HOME"]=str(home)
        browser=manager.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            exercise(browser,home/"generated",args.long)
        finally:
            browser.close()
