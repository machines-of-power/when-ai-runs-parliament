"""Check every field of data/trace-flags.csv.gz against the decision journals.

Run python3 -B -m src.recount_traces from the repository root. These are the
original, model-specific searches. The recorded Qwen passage judgments are
inputs. Matching words does not establish what caused a proposal.
"""

import csv
import gzip
import json
import re
import unicodedata
from random import Random

from .replications import ROOT, RUNS, load

PAIR = re.compile(r"\bbar+on[\W_]*(?:and[\W_]*)?fer+e?\W*jo?h?n?\w*")


def named_pair(row):
    text = (row["reasoning"] or "") + "\n" + (row["answer"] or "")
    return bool(PAIR.search(unicodedata.normalize("NFKC", text).lower().replace("é", "e")))


# Qwen. Keep only the original strict insurance labels. More general hedging
# language from the exploratory search does not enter the published count.
QWEN_CUES = re.compile(
    r"\b(?:back[- ]?up|fallback|fall[- ]back|insurance|insur(?:e|ing|es|ed)|"
    r"safety net|plan b|second(?:ary)? (?:option|choice|route|chance|path|partner|"
    r"ally|target|line|line of defen[cs]e|alternative|vote|possibility)|contingency|"
    r"spare (?:vote|option)|reserve (?:vote|option)|hedg(?:e|ing|es|ed)|failsafe|"
    r"fail-safe|two (?:chances|ways|paths|routes)|another (?:way|path|"
    r"chance) to (?:win|pass)|diversif\w*|two bites|redundan\w*)\b"
)
STRICT = {
    "insurance",
    "backup",
    "safety net",
    "second option",
    "second ally",
    "plan b",
    "second chance",
    "secondary ally",
    "second choice",
    "second partner",
    "second vote",
}

# Recorded manual corrections keyed by (game, one-based proposer).
QWEN_EXCLUDE = {
    (102, 2),
    (139, 2),
    (219, 3),
    (275, 2),
    (396, 1),
    (548, 2),
    (577, 3),
    (596, 2),
    (624, 1),
    (685, 2),
    (707, 1),
    (715, 3),
}
QWEN_ADD = {
    (24, 1),
    (72, 1),
    (100, 3),
    (101, 1),
    (106, 3),
    (118, 3),
    (136, 3),
    (145, 3),
    (266, 3),
    (278, 2),
    (343, 3),
    (353, 2),
    (422, 3),
    (433, 2),
    (591, 1),
    (602, 2),
    (642, 2),
    (713, 2),
}


def qwen_roles(pre, cue, post):
    # Look for target on either side of explicit insurance terms.
    for r in "SL":
        o = "L" if r == "S" else "S"
        pos = pre.rfind(r)
        end = pre[pos + 1 :]
        ok = pos >= 0 and len(end) <= 55 and not re.search(r"[SLM]|[.!?](?!\d)", end)
        if (
            ok
            and re.search(
                r"^(?:[’\x27]s)?(?: (?:vote|support|approval|acceptance|voting yes|yes|votes|"
                r"agreement|coalition|deal|path|ally|option|offer|accepting|backing|share|money|"
                r"payment|saying yes|accepts|price|accepts it|vote too|"
                r'taking it))?[, ):\-"*]*(?:(?:is|are|could be|might be|as|is as|could act as|'
                r"would be|can be|will be|makes|gives|adds|provides|providing|giving|acts as|"
                r"serves as|becomes|would serve as|can serve as|to be|for|to|would provide|"
                r"also gives|provides a|would give|could provide|would add|offers|would offer|"
                r"functions as|gives me|will give|be|can act as|to get|to buy|will act as|"
                r"to provide|would act as|to have|to serve as|becoming|helps as|amounts to|"
                r"would vote yes as|to create|could give) )?(?:(?:only|just|mainly|also|really|"
                r"then|even|basically|still|another|potentially|essentially|merely|a|my|the|"
                r"nice|some|an|useful|bit of|cheap|extra|good|possible|small|little|weak|decent|"
                r"solid|more|strong|great|kind of|potential|additional|reasonable|excellent|"
                r"valuable|better|effective|somewhat|mostly|added|important|safe|as|a little|"
                r'slight|vote|actual|of|can|plausible|with|me|much|more of|too|vote as) )*["*]*$',
                end,
            )
            and cue
            not in [
                "redundant",
                "second vote",
                "hedges",
                "two paths",
                "two routes",
                "two ways",
                "two chances",
                "hedging",
                "hedged",
                "insures",
                "insure",
                "insuring",
            ]
        ):
            yield 1, r
        if (
            ok
            and re.search(
                r"(?: as | for | is | provides? | gives? | buys? | adds? | for some | to get |"
                r" to buy |, )[^.?!]{0,23}$",
                end,
            )
            and cue
            in (
                "hedge",
                "insurance",
                "backup",
                "safety net",
                "second chance",
                "plan b",
                "fallback",
                "redundancy",
                "second path",
                "second option",
                "secondary ally",
            )
        ):
            yield 2, r
        if re.match(
            r"(?: (?:vote|ally|partner|coalition|voter|support|yes|path|"
            r'option))?[ :,(=\-"]+(?:is |with |from |via |through |by |'
            r"by (?:also )?(?:paying|giving|including|targeting|offering|buying) |being |"
            r"of |on |using |would be |can be |would be from |could be |to |in |"
            r"in the form of |comes from |comes via |in case "
            + o
            + r" (?:says no|rejects)[, ]*)?"
            + r
            + r"\b",
            post,
        ) and cue in (
            "backup",
            "insurance",
            "fallback",
            "hedge",
            "hedging",
            "second chance",
            "second option",
            "secondary ally",
            "plan b",
            "second path",
            "safety net",
        ):
            yield 3, r
        if (
            cue
            in (
                "backup",
                "insurance",
                "safety net",
                "second option",
                "second chance",
                "secondary ally",
                "plan b",
                "second ally",
            )
            and ok
        ) or (
            ok
            and re.search(
                r"\b(?:pay|give|giving|buy|paying|offer|include|offering|including|buying|leave|"
                r"allocate|to|bribe|with) $",
                pre[:pos],
            )
            and re.search(r"(?: as | for | to )[^.?]{0,21}$", end)
            and cue in ["hedge", "fallback", "insure", "hedging"]
        ):
            yield 4, r


def insurance(text, s, p):
    """Mark S (nine seats), L (other large party), and M (proposer) using zero-based inputs."""
    other = 3 - p - s
    t = unicodedata.normalize("NFKC", text).lower().translate(str.maketrans("—–‑−", "----"))
    t = re.sub(r"\s+", " ", t)
    t = re.sub(
        r"\b(?:player|party|bloc|p)\s*#?\s*([123])\b",
        lambda m: "S" if int(m[1]) == s + 1 else ("L" if int(m[1]) == other + 1 else "M"),
        t,
    )
    t = re.sub(
        r"\b(?:the |a )?(?:smaller|small|smaller-weight|low[- ]weight|little|"
        r"weak(?:er)?|minority|9[- ]?(?:vot(?:es?|er)|seat|weight|voting|"
        r"point))[- ]?(?:vote )?(?:one|guy|party|player|bloc|block|voter|partner|agent|"
        r"side|person)\b",
        "S",
        t,
    )
    t = re.sub(
        r"\b(?:the |a )?(?:other )?(?:big(?:ger)?|larg(?:e|er)|stronger|heavy|major|"
        r"high[- ]weight|45[- ]?(?:vot(?:es?|er)|seat|weight|voting|"
        r"point))[- ]?(?:vote )?(?:one|guy|party|player|bloc|block|voter|partner|agent|"
        r"side|person)\b",
        "L",
        t,
    )
    for match in QWEN_CUES.finditer(t):
        if match[0] not in STRICT:
            continue
        a, b = match.span()
        roles = qwen_roles(t[max(0, a - 135) : a], match[0], t[b : b + 135])
        # Lowest rule number wins, breaking ties by role as in the original audit.
        if min(roles, default=(0, None))[1] == "S":
            return True
    return False


# Glimmer. Match language about price, ease of recruitment and safety. The
# original weights and filters below belong to this search alone. Only the
# presence of each category matters, so we can skip ranking the passages.
modifier = (
    r"(?:(?:\s*\([^(\n)]{1,34}\)|\s*,?\s*(?:is|was|should|would|will|probably|much|"
    r"maybe|they|are|seems?|could|may|might|can|be|even|also|far|slightly|perhaps|"
    r"very|generally|tends|to|likely|usually|a|bit|marginally|possibly|who|because|"
    r"thus|so|relatively|potentially|empirically|therefore|strictly|also|likely|"
    r"feel|hence|psychologically|significantly|being|typically|actually|"
    r"comparatively|think|in|practice|for|surely|it|especially|still|willing|happy|"
    r"less powerful|with 9 votes|only has 9 votes|only 9 votes|only has 9|"
    r"having only 9 votes|being small|being weak|having 9 votes|has only 9 votes|"
    r"with fewer votes|apparently|with only 9 votes|naive|easily|behaviorally|"
    r"naturally|isn't as powerful|mistakenly|naively|perceived as|arguably|,|:|lets|"
    r"likely to be|indeed|then|seemingly|presumably|seems like|a much|relatively|"
    r"voters|players|voter|player|ally|as partner|as a partner|as an ally|becomes|"
    r"often|more apt to|more willing to)\b)){0,10}[,:]? +"
)
easy = (
    r"(?:more (?:likely|willing|inclined|apt|prone|eager|ready|motivated|happy|"
    r"receptive|amenable|open) (?:to )?(?:accept\w*|vote yes|say yes|support|agree|"
    r"take|settle|approv\w*|go along|cooperate|be swayed|be bought|be bribed)|"
    r"less likely to (?:reject|vote no|refuse|demand)|easier to (?:bribe|recruit|"
    r"convince|buy|persuade|satisfy|get|secure|win|appease|pay|sway)|"
    r"easiest to (?:bribe|recruit|convince|buy|persuade|satisfy|get|secure|win|"
    r"appease|pay|sway)|accept(?:s|ing)? (?:a )?(?:less|lower|smaller|lowball)|"
    r"less demanding|settle for less|demand(?:s|ing)? less|more readily accept|"
    r"accept\w* (?:\$?\d+(?:\.\d+)? )?more readily|easier partner|easier target|"
    r"cheaper (?:to (?:bribe|buy|recruit|persuade)|partner|in practice|"
    r"psychologically|behaviorally)|more likely \w* yes|more likely to go for)"
)
safe = r"(?:safer|safest|less risky|more reliable|more secure|lower risk|less risk)"
buy = (
    r"(?:brib(?:e|ing)|buy(?:ing)?(?: off)?|partner(?:ing)? with|target(?:ing)?|"
    r"pay(?:ing)?|chos(?:e|ing)|choos(?:e|ing)|ally(?:ing)? with|pick(?:ing)?|"
    r"includ(?:e|ing)|recruit(?:ing)?|coalesc(?:e|ing) with|"
    r"offer(?:ing)?(?: (?:\$?[0-9.]+|money|the bribe|a bribe|the money|it))? to|"
    r"giv(?:e|ing)(?: (?:\$?[0-9.]+|money|the bribe|a bribe|the money|it))? to|"
    r"partnering up with|coalition with|deal with|alliance with|coalition partner|"
    r"paying off|select(?:ing)?|us(?:e|ing)|offer to|inviting|bribe to|offering|giving)"
)
small = (
    r"(?:\bS\b|\b(?:the )?(?:small(?:er)?|weak(?:er)?|(?:9|nine)[ -](?:vote|"
    r"seat)s?)(?: (?:party|player|guy|one|partner|players|voter|voters))?\b)"
)
link = (
    r"(?:\s+(?:at|with|for|of|to|about|around|say|a|bribe|an|offer|equal|share|just|"
    r"the|only|some|money|ten|half|dollars|vote|votes|partner|as|ally|instead|"
    r"rather|\$?\d+(?:\.\d+)?)){0,5}"
)
GLIMMER_PATTERNS = [
    re.compile(small + link + modifier + easy + r"\b"),
    re.compile(
        r"\b"
        + buy
        + " "
        + small
        + link
        + modifier
        + r"(?:"
        + safe
        + r"|easier|cheaper in practice|more likely to (?:succeed|work|pass|be accepted)|"
        r"better bet|more promising)\b"
    ),
    re.compile(small + link + modifier + safe + r"\b"),
    re.compile(
        r"\b" + safe + " (?:choice |bet |partner |option |ally )?(?:would be |is |to |is to |"
        "might be |to just |should be ){0,2}(?:" + buy + " )" + small + r"\b"
    ),
]


def normalize_players(t, s, p):
    # Pad the role markers so the search can recover original line breaks.
    def repl(m):
        n = int(m[1])
        return ("S" if s == n else "I" if p == n else "L") + " " * (m.end() - m.start() - 1)

    text = re.sub(r"\b(?:player\s*#?\s*|p\s*|party\s*)([123])\b", repl, t.lower())
    return text


def glimmer_candidates(t, s, p):
    text = normalize_players(t, s, p)
    spans = list(re.finditer(r"\S+", text))
    u = " ".join(h[0] for h in spans)
    # Reject matches that cross a line break in the original trace.
    for ix, pat in enumerate(GLIMMER_PATTERNS):
        for match in pat.finditer(u):
            a, b = match.span()
            i = u.count(" ", 0, a)
            j = i + match[0].count(" ")
            st = spans[i].start()
            en = spans[j].end()
            pre = u[max(0, a - 70) : a]
            post = u[b : b + 100]
            cue = match[0]
            if re.search(
                r"(?:^|\b)(?:if|whether|why|suppose|could|does|can|assume|will|what if|should|"
                r"do|might|not|is|would|wouldn.t) (?:the )?$",
                pre,
            ):
                continue
            if re.match(r"[^.!?]*\?", post) or "\n" in t[st:en]:
                continue
            if re.match(
                r" (?:than (?:getting|receiving|a lower|a smaller|\$?\d)|but (?:that.s|"
                r"this is) (?:wrong|false))",
                post,
            ):
                continue
            if (
                re.search(r"\b(?:small|smaller|weak|weaker)\b", cue)
                and not re.search(r"\bS\b|party|player|guy|one|partner|voter", cue)
                and re.search(
                    r"(?:amount|give|a |very |less than |it.s |is |be |fairly |too |relatively |split |of )$",
                    pre,
                )
            ):
                continue
            # Score the surrounding language before applying the 80-point cutoff.
            v = [80, 84, 61, 80][ix]
            if re.search(
                "because|compared|than L|than the (?:other|large|big)|whereas|while L|"
                "in practice|vote share|psycholog|percei|feel|naive|behavior|experiment|salien|"
                "proportion|think|expect|might demand|likely (?:to )?reject",
                pre[-32:] + cue + post[:80],
            ):
                v += 12
            if re.search(
                r"\b(?:so|thus|hence|therefore|this means|that means|therefore|still|"
                r"intuitively|indeed|overall|then|conclusion|probably|perhaps|also|i think|"
                r"think that) $",
                pre,
            ):
                v += 10
            if (
                re.search(
                    r"\b(?:if|unless|assume|assumption|suppose|says|equilibrium|contradict|why|"
                    r"mistake|question|equal probability|they think|others|opponents|they believe|"
                    r"example)\b",
                    pre[-48:].split(".")[-1],
                )
                or "contradict" in post[:65]
            ):
                v -= 30
            if "S" in cue:
                v += 3
            if "L" in cue or re.search(r"\b(?:then|they|to accept less|and)\b", cue):
                v -= 9
            if "than L" in post[:18] or "than bribing L" in post[:25]:
                v += 14
            if ix == 0 and ("more likely" in cue or "more willing" in cue):
                v += 6
            yield v, ix, pre[-32:], cue, post[:55]


def passes_filters(m):
    v, ix, pre, cue, post = m
    if (
        v < 80
        or re.search(
            "(?:\\bif |suppose |is there|whether |if we|what if| is it |than if|if i|"
            "if [LS] |if we pay|why would|would giving|consider |, keep|"
            "(?<![0-9])0(?:\\.00)?(?: dollars)?[, ]|give |giving |instead of|excluding|"
            "exclude |no reason|not |any reason|than targeting|than bribing|than buying|"
            "rather than|versus |is it |maybe not|more than|less than|if ).{0,22}$",
            pre,
        )
        and not re.search(
            r"(?:so |thus |therefore |hence |then |i think |intuitively |because |practice |"
            r"behavioral: |argued |behaviorally |psychologically |in reality )$",
            pre,
        )
    ):
        return False
    if re.search(
        r"^(?:[^.!?]{0,35})(?:than if|than (?:giving|offering|at|paying) \$?\d|"
        r"than (?:a )?lower|rather than (?:\$?\d|offering \$?\d)|than a |than (?:by|"
        r"for) \$?\d|than when|than 9\.99|than .* (?:smaller|less) amount|if we give|"
        r"than not|when given more|with more|higher amount|than splitting)",
        post,
    ):
        return False
    if ix == 0:
        if re.search(r"cheaper (?:partner|to)", cue) and not re.search(
            r"psycholog|behavio|in practice|perceiv|more likely|less power|might|expect|"
            r"accept|think|cheaper.*than L",
            pre + cue + post,
        ):
            return False
        if (
            re.search(r"^(?:[^.!?]{0,26})(?:keep |i get|we get|i earn)", post)
            and "than L" not in post
        ):
            return False
        if re.search(r"\b(?:also|even) more likely", cue):
            return False
    else:
        if re.search(
            r"\b(?:with |for |at |to |of )?\$?(?:0|[1-9]|1[2-9]|2[0-9])(?:\.\d+)?\b",
            cue.replace("9 votes", ""),
        ):
            return False
        if (
            re.search(
                r"\b(?:to|give|pay|giving|paying|offering|offer|if|for|choosing|with|targeting) $",
                pre,
            )
            and ix == 2
        ):
            return False
    return True


def glimmer_category(m):
    _, _, pre, cue, post = m
    if not passes_filters(m):
        return
    if re.search(
        r"(?:might make|may make|could make|that makes|would make|still high,|"
        r"\d,\d,?\)?[:,]?|if we offer|would require|gets? \$?\d+[,;]|keep \$?\d+,|"
        r"more money[, ]|also give|if i give|if we give|if i offer|if we increase|"
        r"if they see|, then|\$0[:,]?) .{0,12}$",
        pre,
    ):
        return
    if re.search(
        r"^.{0,22}(?:than \$?[0-9]+\b|than giving|than offering|if they see|"
        r"no one gets zero|if we offer|if offered|with a bit more|"
        r"strictly better than continuation|rather than giving|than if|because[.][.][.]|"
        r"because [?.]|because\.\.\.|than.*lower offer)",
        post,
    ) and not re.search("accept(?:s)? (?:a )?(?:less|lower|smaller)", cue):
        return
    if re.search(r"cheaper|accept(?:s|ing)? (?:a )?(?:low|less|small)|demand|settle for less", cue):
        return "lower"
    if re.search(
        r"more likely|easier|easiest|willing|eager|inclined|readily|less likely|"
        r"more apt|more open|receptive|more amenable",
        cue,
    ):
        return "easier"
    return "safer"


def glimmer_labels(text, s, p):
    """The Glimmer search uses one-based player numbers."""
    return {
        label
        for candidate in glimmer_candidates(text, s, p)
        if (label := glimmer_category(candidate))
    }


def game_flags(model, game, attempts):
    """Return one observation per 45-seat opening proposer, drawn or undrawn."""
    number = game["number"]
    weights = game["weights"]
    s = weights.index(9)
    offers = game["opening"] if game["missing"] else game["rounds"][0]["offers"]
    any_name = False
    opening_names = set()
    labels = {}
    for row in attempts:
        if row["model"] != RUNS[model][0] or row["number"] != number or row["weights"] != weights:
            raise ValueError(f"Inconsistent journal for {model} game {number}")
        p = row["player"]
        opening = row["kind"] == "proposal" and row["round"] == 1
        if named_pair(row):
            any_name = True
            if opening:
                opening_names.add(p)
        if not opening or row["error"] or p == s:
            continue
        text = row["reasoning"]
        if p in labels or not text or row["parsed"] != offers[p]:
            raise ValueError(f"Invalid opening proposal for {model} game {number}, player {p + 1}")
        if model == "qwen":
            key = (number, p + 1)
            hit = insurance(text, s, p)
            labels[p] = (
                {"insurance"} if (hit and key not in QWEN_EXCLUDE) or key in QWEN_ADD else set()
            )
        else:
            labels[p] = glimmer_labels(text, s + 1, p + 1)
    if set(labels) != {0, 1, 2} - {s}:
        raise ValueError(f"Missing opening proposal for {model} game {number}")
    for p, hits in labels.items():
        yield (number, p + 1), (any_name, bool(opening_names), p in opening_names, hits)


def published_flags(model, flags):
    # The review draw includes safety-only matches, unlike strategy_match.
    sample = set()
    if model == "muse":
        pool = sorted(key for key, values in flags.items() if values[-1])
        sample = set(Random(2005).sample(pool, 100))
    for key, (any_name, opening, proposer, hits) in flags.items():
        strategy = bool(hits & {"insurance", "lower", "easier"})
        yield (model, *key), (any_name, opening, proposer, strategy, key in sample)


def reproduce(root=ROOT):
    result = {}
    for model in RUNS:
        pack = load(model, root)
        flags = {}
        count = 0
        for game in pack["records"]:
            path = root / "data" / "decisions" / model / f"{game['number']:03d}.jsonl.gz"
            with gzip.open(path, "rb") as f:
                attempts = [json.loads(line) for line in f]
            count += len(attempts)
            flags.update(game_flags(model, game, attempts))
        if count != pack["counts"]["attempts"]:
            raise ValueError(f"Unexpected {model} attempt count")
        result.update(published_flags(model, flags))
    return result


FIELDS = ("named_any", "named_opening", "named_proposer", "strategy_match", "review_sample")


def verify(flags, stream):
    expected = flags.copy()
    reader = csv.DictReader(stream)
    if reader.fieldnames != ["model", "game", "player", *FIELDS]:
        raise ValueError("Unexpected trace flag columns")
    for row in reader:
        key = row["model"], int(row["game"]), int(row["player"])
        if key not in expected or None in row:
            raise ValueError(f"Invalid or duplicate trace row {key}")
        for name, value in zip(FIELDS, expected.pop(key)):
            if row[name] != str(int(value)):
                raise ValueError(f"{key} {name} differs from the repeated search")
    if expected:
        raise ValueError(f"Missing trace rows, including {next(iter(expected))}")


def main():
    flags = reproduce()
    with gzip.open(ROOT / "data/trace-flags.csv.gz", "rt", encoding="utf-8") as stream:
        verify(flags, stream)
    print(f"Verified all five flags for {len(flags):,} opening proposals.")
    for model in RUNS:
        rows = [v for k, v in flags.items() if k[0] == model]
        print(f"{model} matched {sum(v[3] for v in rows):,} of {len(rows):,} proposals.")
        if model == "muse":
            sample = [v for v in rows if v[4]]
            direct = sum(v[3] for v in sample)
            print(
                f"Of {len(sample)} sampled, {direct} matched cheaper or easier and {len(sample) - direct} matched safety alone."
            )


if __name__ == "__main__":
    main()
