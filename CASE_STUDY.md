# When does an animation render earn its cost?

For an anime scene, a shot can render successfully and still need another take. A character might appear too early, or a line of Japanese dialogue might run past the cut. With anime-h3, I check the plan before renting a 24 GB GPU for MiniMax H3 and measure the cost of the footage I can use.

## One decision

I chose to validate the shot plan before sending it to a GPU. A text check is cheap, repeatable and easy to explain. Visual quality remains a human decision.

Take the [station example](examples/parts.json). Kai is alone. If a prompt mentions a second named character who is in the cast list but absent from the frame, a model may draw that person too. The checker flags the mismatch before submission. The creator can move the information into a production note, or explicitly put that character on screen.

Try it from the project root with Python 3.10 or newer. These commands use only the standard library.

```sh
python -m m2a.lint examples/parts.json
python -m m2a.lint examples/blocked.json
python benchmarks/reproduce.py
```

The second command intentionally returns exit code 1. Compare the two inputs. The checker can catch a contradiction in the plan. It cannot see a duplicated person in the generated frames.

## What changed when I counted usable seconds

| Question | Result from one RTX 3090 batch |
|---|---:|
| How many renders passed a technical check? | 109 of 118 (92.4%) |
| How much raw footage was recorded? | 947.540 seconds |
| How much runtime was classified as usable? | 862.665 seconds (91.0%) |
| How much footage was excluded? | 84.875 seconds |
| How much more does a usable minute cost than a raw minute? | 9.8% |

The difference is a denominator choice: counting only usable runtime makes each minute about 9.8% more expensive than counting raw output. A technical pass is not a viewer preference, and the dataset contains no control group. I cannot attribute the pass rate or savings to the checker.

## Product trade-offs

- **Block contradictions.** Reject obvious cast and subtitle mismatches before a job starts. Leave subjective pacing as a warning because a rapid cut may be deliberate.
- **Preserve finished work.** Check the part, backend and output against the local ledger before reusing it. A placeholder must never substitute for the requested animation.
- **Keep creative review with the creator.** A contact sheet makes review quicker. Watch playback and listen to dialogue before accepting a cut.

## What I would test next

Give creators the same rights-cleared four-shot scene and compare a checklist with inline lint feedback. Measure first accepted sequence time, rejected seconds, false alarms and total billed cost per approved minute. Record why each shot was rejected. Include failed rentals and setup time in billing. Ask a reviewer who did not see the workflow to judge continuity.

A second experiment would let creators preview one shot before rendering the full scene. Show the estimated charge and reuse the planned cast and references. Track how often creators keep the first take, request another take or continue to the next shot.

[Inspect the measurements](COSTS.md) · [Read the rules](m2a/lint_rules.json) · [See the implementation](m2a/render.py)
