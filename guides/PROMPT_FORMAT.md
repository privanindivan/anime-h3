# Writing an H3 multi-shot prompt

Start with a change the viewer can describe in one sentence. In [The runaway reel](../examples/S1.txt), a gust tears a reel loose and a second flyer stops it before the kite escapes. That gives the camera a specific object to follow.

## Build the timeline

For a ten-second clip, try three shots, two or three story beats and up to two short lines of speech. Keep the description near 1,400–1,900 characters as a starting point. If the next action requires a missing arrival or recovery, give it another shot.

Use this layout for a text-to-video-and-audio (T2VA) prompt. Times are absolute within the clip. The time after a shot label starts a new view. Each spoken line gets its own time for subtitle extraction.

```text
integrated_multimodal_description: [Shot 1] 2D cel animation. High wide view of a sunlit yard. A baker in a green apron with a silver braid lifts a tray toward the open window on the right.
[Shot 2] At 00:03.500, the camera cuts to a close-up of the baker in a green apron with a silver braid. She looks right into the sunlight, eyes bright with pride. At 00:04.000 the baker says warmly <d>[English] First batch!</d>
[Shot 3] At 00:07.000, the camera cuts to a low view from the sill. The baker in a green apron with a silver braid sets the tray on the sunlit ledge. Steam curls up from the rolls.
overall_soundscape: Sparrows outside, one clear voice, a metal tray touching wood.
non_diegetic_music: N/A
```

The short example shows syntax. In a full prompt, spend the extra space on poses, screen direction and the result of each action. Put ambience and effects in the soundscape. Leave room around speech. Keep the music field at `N/A` when planning a separate score.

## Keep the cast consistent

- Repeat the same role noun, hair, clothing and distinctive color **in every shot where that person appears**. A shot boundary can weaken the earlier description.
- **Never name an absent character in the shot.** Even a negative instruction can call them into frame. Use “the catcher looks down to screen left” for a solo reaction. Keep off-screen sound separate from the visual description.
- Describe the visible result positively. “The open doorway frames empty blue sky” gives the model an image to draw.
- For reference-driven generation (Ref2VA), prepare one clean sheet per look with front, three-quarter, back and face views. Match picture numbers to the loaded inputs. Bind four to six durable features, then repeat the short visual description in the shots.

For a six-section reference workflow, use this order. Keep the style sentence at the start of `detailed_description`, before the first shot.

```text
subject_definitions: <Subject 1> is the catcher in <Picture 1>, copper curls, blue scarf, cream shirt, brown boots.
summary: The catcher spots a loose reel.
retention_analysis: Preserve the copper curls, scarf color, shirt and boots across angles.
detailed_description: 2D cel animation. [Shot 1] A wide view of <Subject 1> ... [Shot 2] At 00:03.500, the camera cuts to ...
overall_soundscape: Wind over grass.
non_diegetic_music: N/A
```

## Check the joins

Write down what the viewer knows at every cut. Track the hand holding each prop, body orientation, location, light and momentum. A close-up may hide a moving prop while time continues.

| Cut | Outgoing state | Incoming view |
| --- | --- | --- |
| Wide to reaction | Reel crosses the stripe moving right | Catcher looks down-left toward its path |
| Reaction to catch | Reel is approaching the windmill | Reel enters from left beyond the stripe |
| Next clip | Right palm pins reel, left knee down | Begin on that grip and knee before standing |

Compare the render with this table. If the frames match the writing but the action feels impossible, repair the missing beat. If a clear instruction disappears, simplify the shot and inspect the result again.

For subtitles, save each prompt as `ID.txt` in UTF-8. Use a dedicated speech timestamp like `At 00:01.250 <Subject 1> (catcher) says <d>[English] Ready!</d>`. The editor uses the scripted time and exact line, so check the rendered voice against the cue.
