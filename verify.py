"""Run tests with disposable lab-only state and no connector configuration."""
from pathlib import Path
import json, os, subprocess, sys, tempfile


if __name__ == "__main__":
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as work:
        (Path(work)/"profile.json").write_text(json.dumps(dict(
            mode="lab",tenant="north",project="studio-north",operator="operator-north")))
        env=dict(PATH=os.environ["PATH"],HOME=work,TMPDIR=work,CUTDESK_HOME=work,
                 PYTHONDONTWRITEBYTECODE="1",LANG="C.UTF-8")
        args = sys.argv[1:] or ["discover","-p","test_*.py","-v"]
        raise SystemExit(subprocess.call([sys.executable, "-m", "unittest", *args],
                        cwd=Path(__file__).resolve().parent, env=env))
