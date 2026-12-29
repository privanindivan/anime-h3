# anime-h3

**Catch shot-planning mistakes before renting a GPU, then measure what each usable minute of animation costs.**

anime-h3 is a Python pipeline for anime scenes on a local GPU. Write a shot plan, lint it locally and render with the open MiniMax H3 model on your own 24 GB card (or a rented one). You can test the workflow and reproduce the cost estimate without a GPU, API account or model download.

Genre-agnostic: the pipeline does not restrict content; this repo ships SFW examples only.

![Saitama catches Flashy Flash's sword, then they sprint side by side: fan-made One-Punch Man scene rendered with MiniMax H3](assets/demo.gif)

*From "Saitama meets Flashy Flash" ([56K views on YouTube](https://youtu.be/aiTF0XPBsDA)), rendered with the open MiniMax H3 model, native Japanese audio and English subtitles. Fan-made, non-commercial; One-Punch Man © ONE / Yusuke Murata / Shueisha. [Clip with audio](assets/demo.mp4).*

[Product case study](CASE_STUDY.md) · [Benchmark data](benchmarks/gpu_costs.csv) · [Cost methodology](COSTS.md) · [Example shot plan](examples/parts.json)

| One historical RTX 3090 batch | Result |
|---|---:|
| Technical passes | 109 / 118 renders |
| Usable runtime | 862.665 of 947.540 seconds |
| GPU time per usable second | ~51 s on an RTX 3090 |
| Estimated electricity cost on a local RTX 3090 | **~USD 0.0002–0.0017 per usable second** (USD 0.05–0.35/kWh) — [details](COSTS.md#running-on-your-own-gpu) |

Estimates, not bills: they assume ~350 W and exclude the card itself, setup, idle time, unrecorded failures and creative work. It is not an invoice or the production budget for a finished episode.

## Try the core decision in 60 seconds

From the project root using Python 3.10 or newer, run these commands separately. They only use the standard library.

```sh
python -m m2a.lint examples/parts.json
python benchmarks/reproduce.py
python -m m2a.lint examples/blocked.json
```

The first check passes. The last command **intentionally exits with status 1**. The shot lists only Kai on screen but names Ren in the prompt. The preflight rule flags a potential unwanted character before anything is submitted.

```text
ERROR station_cast_conflict  [absent-character] ...
```

The [ten editable rules](m2a/lint_rules.json) also check speaker presence, language, subtitle counts, reference counts, pacing and duration. Errors block the batch. Warnings leave the decision to the creator.

## Style LoRA used in the latest clips

The newest fan clips (Tokyo Ghoul season 2 fights, The Promised Neverland season 2 PV) add the community **Teruaki** anime style LoRA on top of MiniMax H3 text-to-video at strength 1.0. Earlier One-Punch Man episodes use plain H3 Ref2V with character sheets and no style LoRA. The LoRA is not bundled here; get it from its author's page and check its licence. Examples of both setups are in [anime-h3-lab](https://github.com/privanindivan/anime-h3-lab).

Precision: H3 was tested in several quantized builds (INT8, FP4 W4A8 and others). From experience INT8 is the recommended default, and the demo video uses INT8 renders.

## Guides

- [Shot pacing](guides/SHOT_PACING.md) covers how to time an exchange and check contact frame by frame. [View the fight example](assets/fight.gif).
- [Cinematography](guides/CINEMATOGRAPHY.md) shows how to keep screen direction clear as the camera moves.
- [H3 prompt format](guides/PROMPT_FORMAT.md) explains shot and dialogue timestamps using [The runaway reel](examples/S1.txt).

## Run the local media workflow

Install FFmpeg and ffprobe on PATH, with H.264 and AAC encoding support. Use a virtual environment, then run these commands from the repository root.

```sh
python -m pip install -e ".[dev]"
python -m pytest -q
python -m m2a.render examples/parts.json out/demo --backend dry-run
python -m m2a.review out/sheet.jpg out/demo/demo_p001.mp4 out/demo/demo_p002.mp4
python -m m2a.post out/cut.mp4 out/demo/demo_p001.mp4 out/demo/demo_p002.mp4
```

The dry run produces two six-second test patterns with a tone. It checks orchestration, file handling and the delivery path. It does not synthesize anime or speech. Run the render command again to verify both matching files are skipped.

### Split and reassemble a multi-scene render

For a constant-frame-rate clip with two planned six-second scenes, run the installed commands below. You can also use `python -m m2a.chain_cut` and `python -m m2a.post_cut`.

```sh
h3-chain-cut out/cut.mp4 --durations 6 6 --out out/split
h3-post-cut --scenes out/split/scenes --order S1 S2 --out out/finished.mp4
```

Check `out/split/sheet.jpg` and `out/split/scene_bounds.json` before joining the scenes at 24 fps. Use `--window 0` for exact scripted splits. To generate subtitles, pass `--prompts` to the second command with a folder containing one timed text file per scene, such as `S1.txt` and `S2.txt`. Burning in subtitles requires FFmpeg with libass. Use `--no-subs` to keep the SRT separate.

## From shot plan to finished scene

1. Start with [the station example](examples/parts.json). Define the characters, shots, Japanese dialogue and English subtitles. Give each part a stable ID. List character references in the same order as `on_screen`, followed by an optional location reference.
2. Run `m2a.lint` before renting a GPU. Check camera direction, character identity and continuity between shots yourself.
3. Render with `comfy`, or test locally with `dry-run`. Use a separate folder for each backend or creative version. Rerun the same command to resume after an interruption.
4. Use `m2a.review` to make a contact sheet. Inspect the frames and play the clips to check motion and dialogue.
5. Generate English SRT cues with [the subtitle helper](m2a/subs.py). It estimates timings unless you supply speech onsets. Pass the SRT to `m2a.post` with `--srt` and watch the finished cut.
6. Check `ledger.jsonl` in the render folder for timings and estimated costs. Use [the cost methodology](COSTS.md) to calculate the cost per usable minute.

## Optional GPU backends

These routes use your infrastructure and can incur charges. Configure a private server and prepare your own references first. The demo JSON names `examples/refs/kai_sheet.png` and `examples/refs/station_plate.png`. Those images are deliberately omitted.

- **ComfyUI** — [graph builder](m2a/comfy.py) for MiniMax H3 Ref2VA INT8, a four-step adapter and audio/video decoding. [Linux setup](worker/setup.sh) and [Dockerfile](worker/Dockerfile) are starting points. Review the scripts and model terms before use. They download external dependencies. Run it on a rented GPU (e.g. Vast.ai or RunPod, 24 GB VRAM) or your own card. Use a private connection to your own server. Set `COMFY_URL` in a local `.env` based on [.env.example](.env.example), then use `--backend comfy`.

Use `GPU_USD_PER_HOUR` to estimate cost. If unset, the ledger defaults to zero even on a paid service. The local tests use a mock ComfyUI server. They do not prove compatibility with every model release, GPU or provider.

## Resume boundaries

A nonempty existing clip must match its recorded backend, input fingerprint and output bytes. The ComfyUI check also reads local reference bytes. Conflicts and legacy outputs without matching records halt the batch. Keep originals and use a fresh directory to request a different result.

Use one writer per output directory. Model files on the remote host and changes to the server workflow are outside the local fingerprint. After a timeout, check the remote job before retrying. The client does not cancel outstanding jobs, reclaim rented machines or guarantee exactly-once billing.

## About the author

Built by **Josh Li**, a 4th-year BSIT student in the Philippines. **Open to joining a startup or company:** AI video or backend, remote friendly (internship / OJT welcome). Reach me on X [@JoshLi66](https://x.com/JoshLi66). More of my experiments: [anime-h3-lab](https://github.com/privanindivan/anime-h3-lab). Films: [YouTube @anene001](https://www.youtube.com/@anene001).

## Contributing

A useful contribution starts with a tiny, rights-cleared reproducer. Add a failing test and show how the change handles both a valid plan and a blocked one. Keep keys, original media, model weights and generated results out of commits.

[MIT license](LICENSE) for this code. Model weights, third-party tools and artwork have their own terms.
