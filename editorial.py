"""Source-conditioned editor preflight for Cut Desk. No model, network or release authority."""
import itertools
import math

# Order is the viewing sequence, not a bag of labels. Each stage needs an observed select.
RECIPES = {
    "local-discovery": ("setting", "distinctive-detail", "useful-context"),
    "detail-reveal": ("detail", "contrast", "context-reveal"),
    "process-explainer": ("starting-state", "demonstrated-step", "result"),
    "matched-change": ("before", "change-in-progress", "after"),
    "recorded-insight": ("speaker-premise", "supporting-observation", "speaker-payoff"),
    "event-moment": ("arrival", "shared-action", "closing-moment"),
    "offer-demonstration": ("product-in-use", "offer-proof", "action-destination"),
}
PLATFORM = {
    "instagram": {"save-for-later", "share-with-a-local"},
    "tiktok": {"curiosity-payoff", "answer-a-question"},
    "shorts": {"standalone-payoff", "demonstrate-a-result"},
    "facebook": {"local-context", "explain-without-sound"},
    "linkedin": {"professional-takeaway", "demonstrate-a-practice"},
}

def require(test, reason):
    if not test:
        raise ValueError(reason)

def words(value):
    return isinstance(value, str) and bool(value.strip())

def norm(s):
    return " ".join(s.casefold().split())

def time_pair(a, b):
    return all(type(v) in (int, float) and math.isfinite(v) for v in (a, b)) and 0 <= a < b

def reviewed_selects(plan, facts):
    rows = plan.get("observations", [])
    require(isinstance(rows, list) and 0 < len(rows) <= 180, "inspect footage and record timecoded observations first")
    by_id = {}
    for row in rows:
        rid = row["id"]
        require(words(rid) and rid not in by_id, "duplicate/missing observation ID")
        ref = row["asset"]
        require(ref in facts and time_pair(row["in"], row["out"]) and row["out"] <= facts[ref][1]["duration"] + .02, "observation outside inspected source")
        require(words(row["visible_or_heard"]) and words(row["subject"]) and words(row["review_reference"]), "observation needs subject, content, inspection reference")
        require(isinstance(row["roles"], list) and row["roles"] and set(row["roles"]) <= {r for v in RECIPES.values() for r in v}, "unknown observation role")
        by_id[rid] = dict(row, source_identity=facts[ref][1]["sha256"])
    return by_id

def different(a, b):
    # Two notes on overlapping frames are not two independent opening shots.
    return a["source_identity"] != b["source_identity"] or min(a["out"], b["out"]) <= max(a["in"], b["in"]) + .001

def continuous(recipe, seq, beats):
    """All selected cuts (not just one per beat) must support the same claimed continuity."""
    if recipe not in {"matched-change", "process-explainer", "recorded-insight", "event-moment"}:
        return True
    anchor = seq[0]
    chain, subject = anchor.get("continuity_reference"), norm(anchor["subject"])
    if not words(chain):
        return False
    for row, beat in zip(seq, beats, strict=True):
        if row.get("continuity_reference") != chain:
            return False
        contextual = row.get("context_only", False)
        if type(contextual) is not bool or (contextual and row is anchor):
            return False
        if contextual:
            # No B-roll can play the role of a quoted speaker, matched endpoint, or demonstrated process.
            allowed = (recipe == "recorded-insight" and beat == "supporting-observation") or recipe == "event-moment"
            if not allowed or not words(row.get("relationship_reference")):
                return False
        elif norm(row["subject"]) != subject:
            return False
        if recipe == "matched-change" and beat in {"before","after"} and not words(row.get("comparison_basis")):
            return False
        if recipe == "recorded-insight" and beat.startswith("speaker-") and not words(row.get("verbatim")):
            return False
    return True

def coherent(recipe, seq):
    # First cut of each beat: distinct observed spans make a progression, not three labels.
    return (len({r["id"] for r in seq}) == len(seq)
            and all(different(a,b) for a,b in itertools.combinations(seq,2))
            and continuous(recipe, seq, RECIPES[recipe]))

def screen(plan, facts):
    """Candidate structures only. Never authorize a render or invent a missing beat."""
    obs = reviewed_selects(plan, facts)
    result = {}
    for recipe, roles in RECIPES.items():
        if recipe == "offer-demonstration" and plan.get("intent") != "paid":
            result[recipe] = "not a paid brief"
            continue
        pools = [[r for r in obs.values() if role in r["roles"]] for role in roles]
        missing = [role for role, pool in zip(roles,pools) if not pool]
        if missing:
            result[recipe] = "missing: " + ", ".join(missing)
        elif math.prod(map(len,pools)) > 10000:
            result[recipe] = "too many candidate combinations; shortlist the observed selects"
        elif not any(coherent(recipe, seq) for seq in itertools.product(*pools)):
            result[recipe] = "need distinct, comparable or continuous source observations"
        else:
            result[recipe] = "candidate; editor must design and critique"
    return result

def validate(plan, facts):
    """Validate actual EDL and evidence; no filename, flag or metric proves semantic truth."""
    require(type(plan.get("editorial_version")) is int and plan["editorial_version"] == 2, "run the existing editor's v2 source-conditioned preflight")
    intent = plan.get("intent")
    require(intent in {"organic","paid"} and plan["usage"] in {intent,"review"}, "intent/usage mismatch")
    obs = reviewed_selects(plan, facts)
    by_asset = {s["id"]:s for s in plan["sources"]}
    concepts = plan["concepts"]
    require(len(concepts) == 3, "insufficient material or concepts: request a pickup, do not pad the menu")
    leads, fingerprints, takeaways, angles = [], set(), set(), set()
    for c in concepts:
        recipe = c["template"]
        angle = c.get("viewer_question")
        for line in [c.get("story"),angle,*[b.get("overlay") for b in c["cuts"]]]:
            clean = str(line).casefold().replace("’","'").strip()
            require(not clean.startswith(("you won't believe", "wait for it", "game changer",
                                          "stop scrolling", "the ultimate guide")),
                    "generic hook needs a specific source detail")
        require(words(angle) and norm(angle) not in angles, "each choice needs a different viewer question")
        angles.add(norm(angle))
        require(recipe in RECIPES, "unknown editorial recipe")
        require(recipe != "offer-demonstration" or intent == "paid", "offer recipe requires paid brief")
        cuts = c["cuts"]
        require(c.get("channel_strategy") in PLATFORM[plan["platform"]] and words(c.get("platform_treatment")), "choose a native treatment for this platform")
        require(all(words(c.get(k)) for k in ("story","rationale","pacing_decision","ending","review_question","limitation")), "missing creative decision")
        require(c["evidence_status"] == "hypothesis", "an unposted concept is a hypothesis; put measured references in benchmark")
        bm = c.get("benchmark")
        if bm is not None:
            require(isinstance(bm, dict) and all(words(bm.get(k)) for k in ("reference","platform","metric","window","comparison_limit")) and type(bm.get("value")) in (int,float) and math.isfinite(bm["value"]) and bm["value"] >= 0, "benchmark needs measured source, value, window and explicit comparison limit")
        roles = RECIPES[recipe]
        sequence, anchors, prev = [], [], -1
        for b in cuts:
            r = obs.get(b.get("observation"))
            require(r is not None and r["asset"] == b["asset"] and r["in"] <= b["in"] < b["out"] <= r["out"] + .001, "cut outside cited observation")
            role = b.get("beat")
            require(role in roles and role in r["roles"], "cut does not demonstrate its recipe beat")
            idx = roles.index(role)
            require(prev <= idx <= prev+1, "recipe beats must progress in order, starting at the hook")
            if idx != prev:
                anchors.append(r)
            sequence.append(r); prev = idx
            if intent == "paid":
                require("paid" in by_asset[r["asset"]].get("allowed_uses", []), "paid concept lacks paid-use evidence")
            if b["sound"] == "original" and not b.get("speech"):
                require(r.get("audio_observation") == "reviewed-ambient-only" and not r.get("verbatim"), "original audio needs a reviewed ambient-only span or verified speech")
            if b.get("speech"):
                require(abs(b["in"]-r["in"]) < .001 and abs(b["out"]-r["out"]) < .001, "spoken cut must match the verified transcript span")
                require(b["sound"] == "original" and facts[b["asset"]][1]["audio"] and words(r.get("verbatim")), "speech must be original and source-transcribed")
                cap = b.get("captions", [])
                require(cap and norm(" ".join(v["text"] for v in cap)) == norm(r["verbatim"]), "captions differ from the reviewed transcript span")
                require(all(v["in"] >= (cap[i-1]["out"] if i else 0) for i,v in enumerate(cap)), "overlapping or unsorted captions")
            elif b.get("captions"):
                require(False, "do not subtitle speech not present in the cut; use overlay for labels")
            if role.startswith("speaker-"):
                require(b.get("speech"), "speaker beats need verified audible lines")
        require(prev == len(roles)-1 and coherent(recipe, anchors), "missing or noncomparable payoff/continuity")
        if recipe in {"matched-change","process-explainer","recorded-insight","event-moment"}:
            spans = [dict(r, **{"in":b["in"],"out":b["out"]}) for r,b in zip(sequence,cuts,strict=True)]
            require(all(different(a,b) for a,b in itertools.combinations(spans,2)), "do not reuse overlapping source frames as sequential events")
        require(continuous(recipe, sequence, [b["beat"] for b in cuts]), "all contributing cuts need verified continuity and subject/relationship evidence")
        if intent == "paid":
            approved = plan.get("paid_brief", {})
            require(all(words(approved.get(k)) for k in ("offer_text","cta_text","evidence_reference","destination_reference","rights_scope")), "paid concept held: verify offer, CTA, destination and rights scope")
            allowed = [approved["offer_text"], approved["cta_text"], *approved.get("additional_approved_copy", [])]
            require(all(words(v) for v in allowed), "invalid paid copy ledger")
            allowed = {norm(v) for v in allowed}
            for b in cuts:
                require(not b["overlay"].strip() or norm(b["overlay"]) in allowed, "unreviewed paid overlay")
                if b.get("speech"):
                    require(norm(obs[b["observation"]]["verbatim"]) in allowed, "unreviewed paid spoken claim")
            require(norm(approved["cta_text"]) == norm(cuts[-1]["overlay"]), "closing CTA must match approved words")
            require(any(norm(approved["offer_text"]) == norm(b["overlay"]) or (b.get("speech") and norm(approved["offer_text"]) in norm(obs[b["observation"]]["verbatim"])) for b in cuts), "no approved offer in this cut")
        lead = sequence[0]
        require(all(different(lead,other) for other in leads), "same opening footage with a new overlay is not a distinct concept")
        leads.append(lead)
        signature = tuple(r["id"] for r in anchors)
        require(signature not in fingerprints and norm(c["story"]) not in takeaways, "duplicate narrative evidence/takeaway")
        fingerprints.add(signature);takeaways.add(norm(c["story"]))


def picture_track(concept, assets, frames, observations, private):
    """Validate frame-addressed picture overrides against the continuous spoken edit."""
    if "audio_spine" not in concept:
        require("picture_track" not in concept, "picture track needs an audio spine")
        return
    cuts = concept["cuts"]
    cursor = cuts[0]["in"]
    for beat in cuts:
        require(beat["asset"] == concept["audio_spine"] and beat["in"] == cursor
                and beat["sound"] == "original" and not beat.get("hold_last"),
                "spine beats must partition one continuous cleared recording")
        cursor = beat["out"]
    rows = concept.get("picture_track", [])
    require(isinstance(rows, list) and len(rows) <= 25, "invalid picture track")
    end = 0
    for row in rows:
        start, stop, offset = row["start_frame"], row["end_frame"], row.get("offset_frames", 0)
        require(all(type(n) is int for n in (start, stop, offset))
                and (offset == 0 or 5 <= abs(offset) <= 10)
                and end <= start+offset < stop+offset <= frames, "invalid picture interval")
        end = stop+offset
        asset, source = row["asset"], row["source_in"]
        require(asset in assets and type(source) in (int, float) and 0 <= source
                and source+(stop-start)/30 <= assets[asset][1]["duration"], "cutaway outside media")
        if private:
            require(any(r["id"] == row.get("observation") and r["asset"] == asset
                        and r["in"] <= source and r["out"] >= source+(stop-start)/30
                        for r in observations), "cutaway needs a reviewed source interval")
