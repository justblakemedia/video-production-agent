"""Operator-only handoff from an authorized connector mirror to one sealed private shoot."""
import argparse
from datetime import datetime, timezone
import json
import os
import sys

sys.dont_write_bytecode = True
import cut_engine as w
import drive_batch
import host_route
import workspace


class LocalDrop:
    """Read two independent provider captures around an authorized mirror download.

    Never infer provider permissions, observation times or file identity from local names.
    A live connector can implement this same observe/chunks interface in its own host.
    """
    def __init__(self, folder, *, metadata_only=False):
        self.folder = folder
        self.metadata_only = metadata_only
        self.before = None
        self.ids = set()

    def observe(self, binding, ids):
        capture = host_route.load_record(self.folder, "before" if self.before is None else "after")
        w.need(set(capture) == {"event", "folder", "listing"}, "invalid connector capture")
        stamp = drive_batch.instant(capture["listing"]["observed_at"])
        if self.before is not None:
            w.need(stamp > self.before, "supply a separate provider observation after download")
        self.before = stamp
        if not self.metadata_only:
            self.check_files(ids, capture["listing"]["files"])
        return capture["event"], capture["folder"], capture["listing"]

    def check_files(self, ids, rows):
        self.ids = set(ids)
        for fid in ids:
            drive_batch.asset_id(fid)
        root = self.folder/"files"
        w.need(root.is_dir() and not root.is_symlink() and {p.name for p in root.iterdir()} == self.ids,
               "local drop must contain only the assigned file IDs")
        w.need(isinstance(rows, list) and len(rows) == len(ids), "incomplete local drop")
        for row in rows:
            fid = row["id"]
            w.need(fid in self.ids, "unassigned file in drop")
            path = root/fid
            st = path.lstat()
            w.need(path.is_file() and not path.is_symlink() and st.st_nlink == 1
                   and st.st_size == int(row["size"])
                   and datetime.fromtimestamp(st.st_mtime, timezone.utc) == drive_batch.instant(row["modified_time"]),
                   "local size or modification time differs from provider")

    def chunks(self, file_id):
        w.need(file_id in self.ids, "unassigned download")
        with (self.folder/"files"/file_id).open("rb") as source:
            while chunk := source.read(1024 * 1024):
                yield chunk


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="action", required=True)
    cmds.add_parser("manifest").add_argument("drop")
    stage = cmds.add_parser("stage")
    stage.add_argument("drop")
    stage.add_argument("job")
    stage.add_argument("version")
    args = parser.parse_args()
    w.need(not workspace.LAB, "private workspace required")
    home = workspace.bind(workspace.HOME)
    folder = home/"intake"/w.key(args.drop)
    driver = LocalDrop(folder, metadata_only=args.action == "manifest")
    if args.action == "manifest":
        assignment = host_route.load_record(folder, "assignment")
        return drive_batch.candidate(assignment["binding"], assignment["docs"], driver)
    w.need(args.version != "current", "supply an exact revision")
    return drive_batch.stage(home, args.job, args.version, driver)


if __name__ == "__main__":
    try:
        print(json.dumps(main()))
    except (ValueError, KeyError, OSError, TypeError, AttributeError, OverflowError) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else "check the assigned drop and provider records"
        print(json.dumps(dict(state="held", reason=reason, publication_authorized=False)))
        sys.exit(1)
