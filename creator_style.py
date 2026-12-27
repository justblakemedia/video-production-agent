"""Summarize owner-selected reference posts from a private annotated export."""
from collections import Counter
import math
import re
from common import need

OPTIONS = {
    "format": {"a-roll-spine-plus-broll","voiceover-montage","talking-head-punch-in","music-montage"},
    "hook": {"question","cold-open","payoff-first","demonstration","statement"},
    "caption_placement": {"lower","center","none"},
    "audio_mix": {"licensed-bed","native-ig-audio","voice-nat-sound"},
}


def summarize(rows):
    need(isinstance(rows,list) and 3 <= len(rows) <= 5, "select three to five top posts")
    ids = set()
    pacing, density, views = [], [], {}
    for row in rows:
        key = row["post_id"]
        need(isinstance(key,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,100}",key)
             and key not in ids, "duplicate or invalid source post")
        ids.add(key)
        need(all(row[k] in choices for k,choices in OPTIONS.items()), "invalid reference annotation")
        seconds,shots,words = row["duration_seconds"],row["shot_count"],row["caption_words"]
        need(type(seconds) in (int,float) and math.isfinite(seconds) and 0 < seconds <= 600
             and type(shots) is int and 1 <= shots <= 1000 and type(words) is int
             and 0 <= words <= 3000,"invalid reference measurements")
        pacing.append(round(seconds/shots,3))
        density.append(round(words/seconds,3))
        count = row.get("views")
        need(count is None or type(count) is int and count >= 0,"invalid reported views")
        views[key] = count
    def dominant(field):
        counts = Counter(row[field] for row in rows)
        return next(iter(counts)) if len(counts)==1 else (
            counts.most_common()[0][0] if counts.most_common()[0][1]>counts.most_common()[1][1] else None)
    modes = {field:dominant(field) for field in OPTIONS}
    # A within-sample pattern is descriptive. No comparison to the creator's entire feed.
    unusual = [dict(post_id=row["post_id"],views=views[row["post_id"]],
                    differences={k:row[k] for k,v in modes.items() if v and row[k]!=v})
               for row in rows if any(v and row[k]!=v for k,v in modes.items())]
    return dict(dominant_format=modes["format"],hook_style=modes["hook"],
                caption_placement=modes["caption_placement"],audio_mix=modes["audio_mix"],
                shot_seconds_range=[min(pacing),max(pacing)],caption_words_per_second=[min(density),max(density)],
                views_by_post=views,within_sample_outliers=unusual,account_baseline=None)
