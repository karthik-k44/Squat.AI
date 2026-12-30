# Build note

**Actual time spent:** _to be filled in_

Nothing in the app is mocked. The only manual step is optional: clicking the plate on the first frame.

## Architecture and choices

| Part | Choice | Why |
|---|---|---|
| Frontend | React, Vite, Tailwind | Markings are drawn on a canvas over the original video, so there is no slow re-rendering and each layer can be switched off. |
| Joints | MediaPipe Pose | Free, runs locally on a CPU, no training needed. |
| Bar | OpenCV circle detection linked across frames | A plate is the one part of a barbell reliably visible from the side. |
| Verdicts | Plain Python reading limits from the rulebook | The same measurements always give the same verdict, and each verdict can be traced to a number. |
| Coaching text | Gemini `gemini-3.5-flash-lite` | Turns results into readable advice. Low cost, and the app still works without it. |
| Rulebook | One YAML file, read on every run | Rules can be changed without touching code. |

**Main trade-off:** the app prefers "cannot assess" to a doubtful verdict. On the common sample that means depth, bar path and back angle are all reported as too close to call.

**Hosting:** the app runs locally. Pose tracking needs steady CPU time and memory, and jobs are held in memory, which does not suit free hosting tiers.

## Cost

- Video analysis runs locally at no charge. An 8 to 11 second clip took about 20 to 35 seconds on the development laptop, including the Gemini call.
- Gemini: about 5,500 input tokens (counted for the two-rep common sample) and roughly 2,000 output tokens (estimated) per video. Multiply by the current price of the chosen model.
- **Build cost:** _to be filled in (AI tool subscriptions or credits used)_

## What was tested

| Video | Result |
|---|---|
| Common sample (2 reps) | Both reps found. The plate was measured in 96% of frames. Depth is "cannot assess": enlarged frames show the hip crease almost exactly level with the top of the knee. [Screenshot](docs/evidence/common-sample.png) |
| Difficult: the plate hides the knee | The bar is tracked. Depth, bar path, pause, heels and knee position are "cannot assess" because the leg is hidden. [Screenshot](docs/evidence/plate-hides-knee.png) |
| Unsuitable: no barbell (3 reps) | Reports that no barbell was found. All three reps are marked high, which matches the frames. [Screenshot](docs/evidence/no-barbell.png) |
| Unsuitable: no barbell (2 reps) | Reports that no barbell was found. Depth meets the standard. |
| Common sample with the feet cropped out | Every rule that needs the feet is "cannot assess". |
| Common sample as iPhone-style HEVC MOV and as AVI | Converted, analyzed and played. |
| Corrupt file, wrong file type, broken rulebook | Each gives a clear message. |
| Rule changed while the app was running | Bar path limit lowered: the common sample's verdict changed on the next run. |

Landmarks and bar path were compared by eye with frames at the start, bottom and end of reps. All 16 quotes in the rulebook were matched word for word against the reference text.

## Known limits

1. **Accuracy is checked by eye on four clips**, not against motion-capture data.
2. **Depth** uses the document's landmarks (shorts crease and top of kneecap), but the pose model only gives joint centers. The offsets between them were set by eye on three clips.
3. **Most numeric limits are the app's own.** The document gives a clear geometric rule only for depth. Results say so wherever it applies.
4. **The bar needs a visible round plate.** An empty bar or very small plates need a click on the first frame. If no plate is found, the app also cannot tell which joints a plate may be hiding.
5. **Bar drift** is measured at the plate nearest the camera, so a close or tilted camera exaggerates it.
6. **The camera-angle check** has not been tested on a real front-view video.
7. **Page numbers are not cited.** Rules cite sections and quotes, because page numbers have not been checked against the PDF.
8. **Jobs are lost on restart**, and uploaded videos stay in `backend/uploads` until deleted.

## How AI was used

**Delegated:** the first full-stack scaffold, the MediaPipe and OpenCV integration, UI iterations, and a later audit against the brief that led to a rewrite of bar tracking, assessment and the folder structure.

**Inspected:** results were compared with video frames, not only with the app's own confidence scores. That is how the most serious mistake was found.

**Main mistake caught: the bar tracker was not tracking the bar.** It reported 86% to 100% "tracked", but drawing its points on the frames showed it following the lifter's shoulder on the common sample, a T-shirt on another clip, and an ear on a video with no barbell. It matched whatever image patch it started from and never checked that the patch was a plate. It now requires a clear circular outline that moves with the lifter. Real plates scored 0.83 to 0.89 on outline strength and false matches at most 0.58, so the cut-off is 0.70.

**Others found and fixed:**

- Gemini read the depth sign backwards and passed high squats. Measurements now decide.
- Gemini judged "knees a little past the toes" inconsistently, passing 0.25 and failing 0.10. That rule is now measured.
- The skeleton was drawn off the lifter on portrait videos, because the player's black side bars were ignored.
- The pose model reported about 97% confidence for a head fully hidden behind the plate. Hidden joints are now treated as estimates.
- The bottom of the rep was picked slightly late, because the smoothing lagged behind the movement.
