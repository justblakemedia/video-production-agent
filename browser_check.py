"""Optional manual CI acceptance with Playwright and a local system Chromium."""
from pathlib import Path
import shutil, subprocess, tempfile, time
from playwright.sync_api import sync_playwright, expect


def run(work):
    with sync_playwright() as manager:
        browser = manager.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport={"width":390,"height":844})
        page.set_default_timeout(120000)
        errors=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        url=(work/"url").read_text().strip()
        assert page.request.get(url+"state").status==403
        page.goto(url)
        page.locator("input[name=code]").fill((work/"desk/unlock").read_text().strip())
        page.get_by_text("Open private review").click()
        page.locator("#choices button").first.click()
        versions = []
        for i, expected in enumerate((270,240,270)):
            if i:
                page.get_by_text("Shorten shot 2 by 1 s" if i==1 else "Restore original timing",exact=True).click()
            expect(page.locator("#versions button")).to_have_count(i+1,timeout=120000)
            expect(page.locator("#poster-play")).to_be_visible(timeout=10000)
            item=page.request.get(url+"state").json()["jobs"][-1]
            assert item["spec"]["frames"]==expected, item["spec"]["frames"]
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.locator("#poster-play").click()
            player=page.locator("#ref-player")
            for _ in range(100):
                if player.evaluate("v=>v.currentTime")>.15:break
                page.wait_for_timeout(100)
            assert player.evaluate("v=>v.currentTime")>.15,errors
            page.locator("#ref-player").evaluate("v=>v.pause()")
            assert abs(page.locator("#ref-player").evaluate("v=>v.duration")-expected/30)<.05
            print("Local generated study",expected,item["spec"]["sha256"],item["reused"],flush=True)
            versions.append(item)
        assert versions[0]["spec"]["sha256"]!=versions[1]["spec"]["sha256"]
        assert versions[0]["spec"]["sha256"]==versions[2]["spec"]["sha256"]
        assert versions[1]["reused"]==[True,False,True] and all(versions[2]["reused"])
        assert not errors,errors
        browser.close()


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as name:
        folder=Path(name)/"generated"
        process=subprocess.Popen(["/usr/bin/python3",Path(__file__).with_name("lab.py"),folder])
        try:
            for _ in range(400):
                if process.poll() is not None:raise RuntimeError("lab startup failed")
                if (folder/"url").is_file():break
                time.sleep(.1)
            run(folder)
        finally:
            process.terminate()
            process.wait(timeout=10)
