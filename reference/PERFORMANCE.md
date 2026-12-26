# Frame rate: the plan, the tools and how a capture is read

The plan for raising Star Citizen's frame rate on the owner's PC, with the measuring tools it uses.
The tools table was written on 2026-12-11; the plan was added the same day by the crew's Architect.

**What it is for:** find where the frame rate is lost, change one thing at a time, and keep only the
changes a capture shows to help. **What it is not:** a list of tweaks to apply on trust. Nothing on
the list below is applied before the baseline is read.

The PC's own parts, its settings and every measured number are not in this public repo. They are
kept privately (the session's memory note on the PC's performance set-up, section *Frame-rate plan,
this PC*), and the PC is set up by a separate, private kit: a PC setting is changed through that
kit, not by hand, or a later run of its scripts sets it back.

**How each thing here is known:** `[game]` read from the game's own files, `[seen]` read from files
or tools on the PC (with the date), `[ref]` from documentation or a community source, `[inferred]`
reasoning that no capture has confirmed yet.

## Where it stands

*Kept current. Last change: 2026-12-26.*

- **Done:** the tools are installed; the game's settings and logs are read (below). The reading
  helper and the automatic capture are built and live (the dashboard's switch on since 2026-12-11).
  The comparison by group (decision 6, `frames compare`) is built (2026-12-12), and the same day
  each group was split by **activity** too (mining, flying, EVA, on-foot combat, jump-point
  transit and the rest: *Reading a capture*).
- **Decided (2026-12-11):** the first five questions in *Decisions for the owner* are answered
  (the sixth, judging by group, is the owner's own of 2026-12-12). The
  owner wants the work as automatic as possible: the dashboard captures every session by itself, and
  Claude reads the captures afterward, so the owner presses nothing.
- **Baseline read (2026-12-12), steps 1 and 2 of *The order after the baseline*:** two sessions with
  nothing changed (2026-12-11 evening and 2026-12-12 morning), both runs read cleanly. Every place
  reads **GPU-bound**, capped 0 % `[seen, the dashboard's reading]`. The figures per place are in
  the private note.
- **Change 2 made (step 4), 2026-12-12, on the owner's OK: NVIDIA DLSS at the same preset.** The
  owner's captures of the graphics menu that morning `[seen]`: with *Upscaling Technique* on CIG
  TSR (Recommended) the menu has **no Upscaling Model row**, so change 2 is its other branch, the
  GPU maker's technique at the same preset. The technique list reads CIG TSR (Recommended), AMD
  FSR, NVidia DLSS/DLAA; the *Upscaling* list reads Native AA, Auto, Quality (66%), Balanced (57%),
  Performance (50%), and the file's `Upscaling` 4 is the fifth, Performance (50%) `[seen]`, so a
  value is the item's place in the list counted from 0 `[inferred for the technique list]`.
  `UpscalingTechnique` 2 was written to `attributes.xml` with the game closed, a dated copy kept
  outside the game's folders. **It took** `[seen]`: the owner's capture at the start of the next
  session (2026-12-12, 7:28 AM) shows *Upscaling Technique* NVidia DLSS/DLAA and a new *Upscaling
  Model* row on "Convolutional Neural Network", the first of its list (no value written for it, so
  the default 0), the lighter of DLSS's models on this GPU `[ref]`; `attributes.xml` after that
  session's quit still holds `UpscalingTechnique` 2. That session (7:27 AM) is the first of the two
  that measure the change against the baseline; CIG TSR comes back if no real gain shows.
- **Change 2 after its two sessions, read place by place (2026-12-12, 7:27 AM and 9:36 AM; replaced
  the same day by the reading by group below, decision 6).** Seated at the Pyro Gateway (Nyx side)
  the median frame time fell from 22.4 ms to 17.5 and 16.7 ms, about 24 % in both sessions against
  noise of 9 %; on foot there it was unchanged, and seated in open space about 8 % worse `[seen, the
  dashboard's reading]`. Every place read GPU-bound (78 to 94 %), capped 0 %.
- **Change 2 read by group (2026-12-12, decision 6): no real gain shown where like meets like; the
  owner decides between taking it back and two more sessions.** `frames compare` on the two
  baseline runs against the two DLSS runs `[seen, the dashboard's reading]`, the median frame time
  before and after, pooled:
  - The one row with a minute or more on both sides and the same ship on both is *Nyx stations, in
    a seat, the C8R Pisces*: 18.4 to 16.7 ms (-9 %; 626 s in two runs before, 194 s in one after),
    under the 10 % bar. In the Pisces with no place (flying between places) it was -5 %.
  - *Nyx stations, in a seat* (every ship): -9 %, two runs on each side: no gain shown.
  - *Stanton stations, on foot*: -36 %, a real gain on the rule, but on one run each side, Port
    Tressler before and MIC-L5 after, no ship channel open before and the Golem's after.
  - *Stanton stations, in a seat*: 0 % (the Pisces before, the Golem after).
  - *No place, in a seat*: +10 %, a loss on the rule, but the ships differ (the Pisces before; the
    M80 and the Golem after).
  - *Nyx stations, on foot*: +28 %, one run after against noise of 22 %: not enough samples.
    *Stanton cities, on foot*: +48 % on 67 s after.

  Read with the rule: no group shows a real gain with the same ship and situation on both sides,
  and every gain or loss that shows rests on one run or on rows whose ships differ. The rule takes a
  change back when it shows no real gain; whether that is now or after two more DLSS sessions that
  fill the busy groups (stations and cities, in the Pisces, the M80 and the Golem) is the owner's
  call. Every group read GPU-bound, capped 0 %. The next change waits for that call. The medians
  are read from 5 % bands (*The two helpers*, A3), so a change under about 5 % is inside the
  reading's own step.
- **Change 2 read again with the activity rows (2026-12-12, the same four runs): still no real gain
  where like meets like.** `[seen, the dashboard's reading]`, median frame time before and after:
  - *Nyx stations, in a seat*, **flying**: 18.4 to 16.7 ms (-9 %; 500 s in two runs before, 153 s in
    two after) against noise of 18 %: no gain shown. **Seated, rig idle** there: 18.4 to 17.5 ms
    (-5 %; 126 s, 84 s).
  - *No place, in a seat*, **seated, rig idle** (hands off between places, quantum travel among it),
    the largest row with two runs on each side: 14.4 to 15.1 ms (+5 %; 574 s, 918 s): no gain shown.
  - **Jump-point transits** (a group of their own): 16.7 to 17.5 ms (+5 %; 101 s in one transit
    before, the C8R Pisces; 194 s in two after, the Pisces at 16.7 ms and the Golem Teach's Special
    at 24.7 ms): no gain shown, on one run a side.
  - *Stanton stations, in a seat*, **flying**: 21.3 to 16.7 ms (-22 %) against noise of 32 %: no gain
    shown. *Stanton stations, on foot, other*: -36 %, the real gain of the reading by group, still
    on one run a side at different stations.
  - The two states did different things: the baseline's play was the search jobs (2,540 s of
    **EVA** at mission sites, none after), the DLSS runs' Idea for Isaac (444 s of **on-foot combat
    job**, none before) and mining at Adir (1,620 s **mining** and 697 s **scanning**, none before).
    None of those activities has seconds on both sides, so none can speak for or against the change.

  The call is unchanged: no group shows a real gain with the same activity on both sides.
- **Change 5 made (2026-12-12, about 11:45 AM, on the owner's word): Motion Blur, Film Grain and
  Chromatic Aberration off,** while change 2 is still being measured: two changes stacked, the
  owner's choice. `MotionBlur`, `FilmGrain` and `ChromaticAberration` 0 were written to
  `attributes.xml` with the game closed; all three were absent before, the game's default, on
  `[game, the table above]`; a dated copy is kept outside the game's folders. `frames compare`
  counts the three as **one change, "film effects"** (*What counts as a real gain*), so from the
  next session on it judges the newest state, DLSS with the film effects off, against the
  **DLSS-only state** (the 7:27 and 9:36 AM runs): that is change 5 alone. Change 2 stays judged
  against the TSR baseline from its own two runs (the two readings above); `frames compare` judges
  only the two newest states, so it no longer prints that comparison once a change-5 run exists.
  The next session's first check: the three values held after the quit.

- **Change 5 kept by preference (the owner, 2026-12-12, about 3:16 PM):** Motion Blur, Film Grain and Chromatic
  Aberration stay off whatever the frames show ("its the normal gaming settings most people do and is what i
  prefer also"); its measurement is information only, never a reason to turn them back on.
- **FOV made 2026-12-12, about 3:15 PM, on the owner's word ("yes i think we should update the FOV now"),
  before change 5's verdict:** `FOV` 55 to 49 in `attributes.xml` (the file keeps the vertical angle: 49 is
  about 78 horizontal at 16:9, was about 86), the game closed, a dated copy kept. The owner's screen and
  distance (in the private note) give a real angle of about 50 to 70 degrees; 78 is the compromise. From the
  next session the settings differ from the DLSS-only runs in the film effects AND the FOV, so the two are
  judged together as one step, `frames compare` names it "film effects + FOV" (T675); runs recorded before T675 carry no FOV.
- **The first session with the film effects off and FOV 49 (2026-12-12, 3:41 to 4:37 PM).** The settings
  held `[seen]`: `FOV` 49 was written at 3:15 PM with the game closed, and no launch came between the 11:03 AM
  quit and 3:41 PM; the file the game rewrote at its 4:37 PM quit still holds `FOV` 49, `MotionBlur`, `FilmGrain`
  and `ChromaticAberration` 0 and `UpscalingTechnique` 2. The game's log does not record the FOV; it shows "DLSS
  initialized successfully" at the start. The owner's report afterward (2026-12-12, about 4:40 PM): with the film
  effects off the image looks much sharper, and they prefer it; the FOV change from 55 to 49 made little
  difference they could see. `frames compare`, for information only (both settings stay by the owner's choice),
  the step "film effects + FOV" against the two DLSS-only runs, one run after `[seen, the dashboard's reading]`,
  median frame time before and after:
  - *Stanton stations, in a seat*, the Golem Teach's Special at MIC-L5: 17.5 to 17.5 ms (+0 %; 357 s, 236 s);
    **flying** 16.7 to 16.7 ms. *On foot* there: 16.7 to 16.7 ms (+0 %; 210 s, 622 s). No gain shown.
  - *No place, in a seat*: 15.9 to 14.4 ms (-9 %; 1,555 s in two runs before, 198 s in one after); the Golem
    alone -5 %, **seated, rig idle** -5 %: no gain shown.
  - New, with nothing before: *Stanton planets and moons*, mining at Clio in the Golem, 2,183 s at a median of
    16.7 ms (**mining** 1,268 s, 16.7 ms). The DLSS-only mining at Adir (*Pyro planets and moons*, another
    group) read the same median.
  - Every place read GPU-bound, capped 0 %, but 107 s of loading. One run after, at one station and one moon, is
    thin: the medians step in 5 % bands, and no group has a second run on the new side.
- **With the next two sessions (2026-12-12, 4:48 and 5:58 PM; three runs after, against the same two DLSS-only runs).**
  The settings held at every quit `[seen]` (the 6:43 PM rewrite: `FOV` 49, the three film effects 0, `UpscalingTechnique` 2). `frames compare`, for information only `[seen, the dashboard's reading]`:
  - *Stanton stations, in a seat* (the Golem Teach's Special at MIC-L5): 17.5 to 17.5 ms (+0 %; 357 s before, 653 s after); *on foot* there 16.7 to 16.7 ms (+0 %; 210 s, 1,474 s). No gain shown.
  - *No place, in a seat*: 15.9 to 15.1 ms (-5 %, inside the 5 % noise; 1,555 s, 616 s). No gain shown.
  - *Stanton planets and moons* (mining at Clio, Euterpe and Lyria), new with nothing before: 5,630 s in a seat at a median of 16.7 ms, mining alone 3,464 s at 16.7 ms.
  - Read: the film effects off and FOV 49 neither cost nor gained frame rate where like meets like; the change is the image the owner prefers. Nyx and Pyro have no run on the new side.
- **Change 6, for picture, made 2026-12-12 at 7:12 PM on the owner's choice: the DLSS model Transformer** (`UpscalingModel` 1, written with the game closed; a dated copy, `attributes.2026-12-12-1912.before-dlss-transformer.xml`, kept outside the game's folders). The owner asked for higher picture quality (about 7:10 PM) and picked this from four offered (the model; the Balanced or the Quality preset; the overall preset High), the recommended one. Its aim is picture, not frames: the menu's model list was seen to start with "Convolutional Neural Network" (0) `[seen, the owner's capture of 2026-12-12 7:28 AM]`, so 1 is taken to be the Transformer model `[inferred: the list's second item; its names are in neither the game's text file nor its settings defaults]`. To check after the next session: the value after the quit (a value the game does not accept would not stay `[inferred]`), and the menu's Upscaling Model row if the owner captures it. `frames compare` names the step `UpscalingModel` and reads it against the film effects + FOV runs; the expected cost is about 5 % of the frame rate on recent GPUs and more on older ones `[ref, GamersNexus]`, unmeasured on this one. The owner judges the picture.
- **Change 6 checked and kept (2026-12-12, the 7:13 to 7:24 PM session).** The owner's capture of the graphics menu at 7:14 PM shows *Upscaling Model* **Transformer**, *Upscaling* Performance (50%), *Upscaling Technique* NVidia DLSS/DLAA, VSync Yes, Window Mode Fullscreen, HDR Enabled, the preset Custom (Medium), and *Video Memory Usage* 9.0 GB against the game's "Recommended [9.3 GB]" `[seen]`; so `UpscalingModel` 1 is the Transformer model (the inference above, now seen). The file the game rewrote at the 7:24 PM quit still holds it `[seen]`. `frames compare`, one run of 8 minutes at MIC-L5: on foot 16.7 to 15.9 ms (-5 %, inside the noise) `[seen, the dashboard's reading]`: no cost shown, thin. The owner, about 7:25 PM: the Transformer setting "was fine"; kept.
- **Change 7, for picture, made 2026-12-12 at 7:25 PM on the owner's choice: the DLSS preset Balanced (57%)** (`Upscaling` 4 to 3, the Transformer model kept; written with the game closed, a dated copy `attributes.2026-12-12-1925.before-dlss-balanced.xml` kept). The owner asked about Auto, Quality or Balanced; offered Balanced (recommended), Quality, or staying on Performance, with the estimates about 50 to 53 fps at stations for Balanced and 40 to 45 for Quality `[inferred from the pixel counts, about +30 % and +75 %]`. Auto was advised against: how the game picks is not known, and a preset that moves by itself would blur the comparisons. 3 is taken to be Balanced from the menu's list order (Native AA, Auto, Quality, Balanced, Performance; Performance is 4) `[inferred]`. Watch the GPU memory: 9.0 GB of the recommended 9.3 at Performance `[seen]`; the stats panel colors it amber at 90 % and red at 97 %. `frames compare` names the step `Upscaling`, read against change 6's runs.
- **Change 7 replaced before any session, by a new baseline (2026-12-12, 7:28 PM, the owner's choice): DLSS preset Auto and Textures Quality High.** The owner, about 7:27 PM: try *Upscaling* Auto and Textures Quality High, the game's default, "and see what that baseline is", after the lead advised holding textures at Medium for GPU memory and against Auto (not known how it picks). Written with the game closed: `Upscaling` 1 (Auto, the menu list's second item `[inferred]`) and `SysSpec_TextureQuality` 2 to 3; Texture Detail stays Medium; a dated copy `attributes.2026-12-12-1928.before-dlss-auto-textures-high.xml` kept. Two settings at once, so `frames compare` reads it as more than one change, never judged: it is a new baseline, as the owner asked.
  - **What Textures Quality changes** `[game, Engine\Config\CVarGroups\sys_spec_TextureQuality.cfg]`: Medium (2) a streaming pool of 2,300 MB with mip bias 0.5 (textures half a level blurrier) and min LOD bias 0; High (3, the game's default) 3,300 MB, mip bias 0, min LOD bias -1; Very High (4) 4,300 MB. Texture Detail (`r_LayerBlendResolution`): Medium 256, High 512. At Medium and Performance the menu showed 9.0 GB of the recommended 9.3 GB `[seen, 7:14 PM]`: High's extra 1,000 MB of pool may pass it; watch for stutter and the stats panel's GPU memory.
  - **Which scale Auto picks** shows in `Game.log`'s start line "Reallocating render resources with scale factor ...". The 7:13 PM session logged the presets as the owner clicked through them in the menu, 7:14:17 to 7:15:02 PM `[seen]`: 0.67 (2560x1440, Quality), 0.57 (2195x1235, Balanced), 0.50 (1920x1080, Performance). If Auto logs 0.50, it is Performance at this 4K output `[inferred]`.
- **Settled, the owner's decision (2026-12-12, about 7:48 PM): Performance, Transformer, Medium across the board, and High for the settings that offer only Low and High.** The owner tried Auto and High textures in the 7:29 to 7:47 PM session and adjusted the settings in the menu. `Game.log` `[seen]`: the session started with `Upscaling` 1 (Auto) at scale factor **0.50 (1920x1080)**, so Auto is Performance at this 4K output; Quality (0.67, 2560x1440) from 7:42 to 7:45 PM, then 0.50 again. The file the game rewrote at the 7:47 PM quit `[seen]`: `Upscaling` 4 (Performance), `UpscalingModel` 1 (Transformer), `UpscalingTechnique` 2 (DLSS), `SysSpec` 2 with every group at 2 (Medium; `SysSpec_TextureQuality` back to 2) but `SysSpec_TextureFiltering` 3 and `SysSpec_TextureGround` 3 (High), the three film effects 0, `FOV` 49, `WindowMode` 2. **These are the settings now**; further changes only on the owner's word (step 7 of *The order after the baseline*: the owner is content). The 7:29 PM run holds more than one settings state and is not read as a step.
- **Correction (2026-12-12, about 7:50 PM): FOV 49 most likely never took effect.** The owner: the graphics menu still showed FOV **85**, and "that was the lowest setting" `[told]`. The game's settings defaults (`Data\Libs\Config\Profiles\default\attributes.xml` in `Data.p4k`) define `FOV` as `cl_fov` with default 55.0, beside `FOV - Combat` (`cl_fovCombat`, 55) and `FOV - Social` (`cl_fovSocial`, 45) `[game]`; 55 vertical at 16:9 is 85.6 degrees horizontal `[worked out]`, so the menu shows the horizontal angle and its lowest step is the default. The file's 49 is under that floor: the game keeps it in the file and writes it back at each quit, but runs at its minimum `[inferred from the owner's reading]`. So the "film effects + FOV" step of the afternoon measured the film effects alone, and the owner's "little difference" with the FOV is explained. The earlier lines here that call FOV 49 held or ran rest on the file only; the FOV of about 78 horizontal that the owner wanted is below what the game allows on this screen.
  The `FOV` entry was then **deleted** from `attributes.xml` on the owner's word ("can we just delete our entry and so it uses the defualt", about 7:50 PM), with the game closed and a dated copy `attributes.2026-12-12-1950.before-fov-entry-removed.xml` kept; the game falls back to its default 55.0 and may write it back at its next quit `[inferred]`. A run with no `FOV` entry reads a different settings state in `frames compare`, the same picture as before.
- **This morning's frame rate, read 2026-12-13 (T682): worse at New Babbage only, and not shown to come
  from a setting.** The owner, about 7:15 AM: the frame rate was bad this morning, and they wonder
  whether the Transformer model suits this GPU `[told]`. Two sessions, the first on the settled
  settings: 6:11 to 6:35 AM, which ended in a crash to desktop at New Babbage, and 6:36 to 7:13 AM,
  both mostly at New Babbage (the hangar, a shop, the fabricator), with MIC-L5 early in the first.
  - **The settings the game ran with** `[seen]`: the game's crash handler saved its settings at 6:36 AM
    (`%LOCALAPPDATA%\Star Citizen\Crashes\cvar.dump`): DLSS (`r.TSR.Technique` 2), the Transformer
    model (`r.TSR.UpscalingModel` 1), Performance (`r.TSR.UpscalingPreset` 4), every quality group
    Medium but Texture Filtering and Ground Textures High, the Medium texture pool (2,300 MB, mip bias
    0.5), the three film effects off. Both sessions' logs: "DLSS initialized successfully" and scale
    factor 0.50 (1920x1080). The file the game rewrote at the 7:13 AM quit holds the same, with `FOV` 55
    written back by the game. The game ran its default field of view in every run since 2026-12-12 (the
    49 was under the menu's floor), so the FOV is no difference between the states below `[inferred]`.
  - **By group, every run's seconds pooled** `[seen, the dashboard's reading]`: the median frame time,
    with the seconds and runs behind it, by the rules of *What counts as a real gain*, the sides chosen
    by state rather than by the two newest (`frames compare` alone compares only this morning's two
    runs, which differ in the file's `FOV` line only). "-": under a minute.

    | Group, situation | CIG TSR (Dec 11-12) | DLSS CNN, film effects on | DLSS CNN, film effects off | DLSS Transformer (Dec 12, 7:13 PM) | This morning |
    | --- | --- | --- | --- | --- | --- |
    | Stanton cities (New Babbage), on foot | 16.7 ms (864 s, 1 run) | 24.7 ms (67 s, 1 run, just after a crash respawn) | - | - | **20.3 ms** (2,489 s, 2 runs) |
    | Stanton cities (New Babbage), in a seat | 22.4 ms (62 s, 1 run) | - | - | - | 24.7 ms (256 s, 2 runs) |
    | Stanton stations, on foot | 25.9 ms (493 s, 1 run, Port Tressler) | 16.7 ms (210 s, 1 run) | 16.7 ms (1,474 s, 3 runs) | 15.9 ms (484 s, 1 run) | 16.7 ms (383 s, 1 run, MIC-L5) |
    | Stanton stations, in a seat | 19.3 ms (391 s, 1 run) | 17.5 ms (357 s, 1 run) | 17.5 ms (653 s, 3 runs) | - | 17.5 ms (84 s, 1 run) |
    | No place, in a seat | 14.4 ms (633 s, 2 runs) | 15.9 ms (1,555 s, 2 runs) | 15.1 ms (616 s, 3 runs) | - | 15.9 ms (236 s, 1 run) |

    - **New Babbage on foot: a loss shown** against the one run there under CIG TSR: 16.7 to 20.3 ms
      (+22 %; about 57 to 47 frames a second), the 1 % low 33.3 to 24.9 fps; with no ship channel open
      on both sides (walking the city) 16.7 to 21.3 ms (+28 %; 810 s, 872 s). In two-minute steps the
      TSR run read 16.7 ms in six of its seven; this morning read 17.5 to 24.7 ms, and 22.4 to 24.7 ms
      from 7:02 AM to the quit (about 38 to 45 frames a second). Both sides read GPU-bound (80 % of the
      time before, 84 and 86 % this morning), capped 0 %. In a seat there: 22.4 to 24.7 ms (+10 %, one
      minute before).
    - **MIC-L5, the same morning, read as in every DLSS run before** (on foot 16.7 ms, 1 % low 31.8;
      in a seat 17.5 ms), and the Transformer's own session of 2026-12-12 read 15.9 ms on foot there:
      no cost of the Transformer model shows at that station, within the reading's 5 % step.
    - **What it cannot show:** the TSR run at New Babbage is one run, three settings away (the
      technique, the model, the film effects), at another hour, doing something else (walking the city
      against unloading in a hangar, a shop and the fabricator); New Babbage has no run under DLSS CNN
      but 67 s after a crash. The only other city measured, Levski under DLSS CNN on 2026-12-12, read
      20.3 and 23.5 ms on foot (the table of the private note), a different system and group.
  - **The crash** `[seen, the game's crash report]`: an access violation inside the game's own code;
    the report says "Is GPU crash: No", "Is out of video memory: No", "Is out of system memory: No".
    Not a GPU, driver or memory fault by the game's own account.
  - **Outside the game** `[seen, Windows' System and Application logs, the evening before to 7:20 AM]`:
    no display-driver reset, hardware error or unexpected power event; the PC was shut down at 8:20 PM
    and started fresh at 6:10 AM; the only update was an antivirus signature at 6:20 AM, with no scan;
    the GPU driver is the one the game's log named on 2026-12-11. An editor with a Claude session was
    open from 6:48 AM, inside the second session (against the rule below), and did light work from 6:49
    to 6:52 AM; the first session, without it, read as slow. No record of GPU memory, clock or power
    exists for these sessions: the stats panel keeps no history and the frame rows carry no GPU
    telemetry.
  - **Read** `[inferred]`: the bad frame rate was New Babbage, the heaviest place in these runs. The
    settings are not shown to be its cause: the Transformer model shows no cost at MIC-L5, measured
    the same morning, and if its cost is fixed per frame (the upscaler's work follows the output size,
    not the scene), a cost too small to show there could not add the 3.6 ms seen at New Babbage. Two things the data cannot rule out: GPU memory running over at New Babbage alone
    (the menu showed 9.0 GB of the recommended 9.3 at these settings on 2026-12-12, 7:14 PM, and no
    reading exists for this morning), and the city's load at that hour.
  - **What would settle it:** a session at New Babbage with the model back on CNN (one attribute,
    `UpscalingModel` 0), doing the same things, read against this morning by `frames compare`; and a
    per-second GPU memory reading during play (the stats panel shows it live; nothing records it).
- **The outside research and the owner's choices, 2026-12-13 (T683, about 7:33 AM).** The owner asked
  for research into what owners of this GPU run in Star Citizen, and whether CIG TSR suits it better
  than the Transformer model. The verdict (detail in the research note, not in this repo):
  - **The Transformer model costs about 1.4 ms a frame over CNN** at this PC's case, 4K output from
    1920x1080 `[worked out from NVIDIA's own table, DLSS Programming Guide rev 310.6.0: for that case
    the guide gives CNN 0.87 / 1.40 ms and Transformer presets J, K 2.06 / 3.17 ms on the two cards
    either side of this one]`, plus about 110 MB of GPU memory: about 3 frames a second at 47 to 50,
    only where the GPU is the limit. DLSS 4.5's newer presets (L, M) would cost several times more;
    NVIDIA calls them best on RTX 40 and later `[ref, the same guide]`. The menu does not offer them
    and no driver override is set here `[seen]`: never add one.
  - **CIG recommends DLSS on NVIDIA cards and TSR on the others** `[ref, CIG's support article, via a
    summary: the page refuses the fetch tool]`; this PC's runs showed no real difference between them.
  - **Cities are limited by the CPU and the server on every PC** `[ref, PC Games Hardware, May 6, 2026:
    the fastest CPUs and GPUs at 46 to 68 fps at Levski, all CPU-limited]`: no setting makes New
    Babbage 60.
  - **The owner's choices (about 7:33 AM):** keep the Transformer model and today's settings unchanged
    `[told]`; NVIDIA's DLSS indicator on for one session, to show the DLSS library and preset the game
    really uses (`ShowDlssIndicator` 1024 in the driver's `NGXCore` registry key, set about 7:33 AM
    through an admin prompt the owner accepted `[seen]`; back to 0 after that session); and a
    once-a-second GPU-memory record with the frame capture (T684). The owner noticed that the menu's
    *Auto Detect* sets every quality group to Low `[told]`; it was not applied (the file the game wrote
    at the 7:13 AM quit still holds Medium `[seen]`). **Next:** one New Babbage session on these settings,
    read with the indicator's capture and the GPU-memory record (played at 8:38 AM, read in the next two
    entries).
- **The DLSS indicator, read 2026-12-13 (the 8:38 AM session)** `[seen, the owner's Game Bar capture of
  8:40:25 AM, lower left, read by the lead]`: "Render Preset: K", "DLSS v310.2.1 (default_nda) VK cubin:
  fatbin HDR NGX (1920,1080 -> 3840,2160)", "AppID: 141959980 (0x876232c) custom_engine_generic",
  "Autoexposure: OFF". So the game runs **the DLSS library it ships, 310.2.1**, not the newer copy the
  driver holds (the research took that newer copy to be the likely one `[inferred then, now seen to be
  wrong]`), with **preset K**, the lighter first-generation Transformer preset (not DLSS 4.5's heavier L
  or M), at Performance, 1920x1080 to 3840x2160, through Vulkan, in HDR. K is one of the two presets the
  cost above was worked out for (J, K), so the estimate of about 1.4 ms a frame over CNN stands. The
  indicator was switched off again at 9:27 AM (`ShowDlssIndicator` read back 0) `[seen]`.
- **The 8:38 AM session read, 2026-12-13 (T688): New Babbage the same as this morning, and the card's
  memory near its limit everywhere but not run out there.** Settings unchanged (the run's own record:
  DLSS, the Transformer model, Performance, Medium) `[seen]`. One run, 8:39 to 9:26 AM, 2,811 s: New
  Babbage from the 8:40 AM spawn, a jump to Nyx and Levski, New Babbage again after a respawn at
  9:05:52 AM, Port Tressler, New Babbage after another spawn about 9:24 AM, and a crash to desktop at
  *Exit to Menu* `[seen, Game.log and the run]`.
  - **At the same place, every run's seconds pooled** `[seen, the dashboard's reading]`: median frame
    time, with the seconds and runs behind it. The verdicts are the group rule's (*What counts as a real
    gain*), the sides chosen by state as in the morning's read.

    | Place, situation | CIG TSR (Dec 11-12) | DLSS CNN (Dec 12) | This morning (6:11, 6:36 AM) | 8:38 AM |
    | --- | --- | --- | --- | --- |
    | New Babbage, on foot | 16.7 ms (864 s, 1 run), 1 % low 33.3 fps | 24.7 ms (67 s, 1 run) | 20.3 ms (2,489 s, 2 runs), 1 % low 24.9 | **21.3 ms** (951 s, 1 run), 1 % low 22.6 |
    | New Babbage, in a seat | 22.4 ms (62 s, 1 run) | - | 23.5 ms (228 s, 2 runs) | 20.3 ms (155 s, 1 run) |
    | Port Tressler, on foot | 25.9 ms (493 s, 1 run) | - | - | 24.7 ms (261 s, 1 run) |
    | Port Tressler, in a seat | 25.9 ms (192 s, 1 run) | - | - | 24.7 ms (128 s, 1 run) |
    | Levski, on foot | - | 22.4 ms (1,123 s, 2 runs) | - | 19.3 ms (312 s, 1 run) |
    | Levski, in a seat | - | 23.5 ms (413 s, 2 runs) | - | 25.9 ms (173 s, 1 run) |
    | Nyx Gateway (Stanton side), in a seat | 16.7 ms (245 s, 1 run) | - | - | 17.5 ms (222 s, 1 run) |
    | No place, in a seat | 14.4 ms (633 s, 2 runs) | 15.1 to 15.9 ms (5 runs) | 15.9 ms (236 s, 1 run) | 13.1 ms (454 s, 1 run, another ship) |

    - **New Babbage on foot: the same as this morning** (+5 % against noise of 5 %: no gain or loss
      shown); against the one CIG TSR run still +28 %, "loss shown", one run on each side, as in the
      morning's read. In a seat there: 22.4 to 20.3 ms against TSR (-9 %, noise 9 %): no gain shown.
    - **Within this one session, on identical settings,** New Babbage on foot read 18.4 ms for its first
      255 s (8:40 to 8:44 AM), 22.4 ms for 600 s after the 9:05 AM respawn and 28.6 ms for its last 96 s;
      two-minute steps from 17.5 to 28.6 ms. That spread is wider than the gap to the one TSR run.
    - **Port Tressler reads the same under DLSS as under TSR** (25.9 to 24.7 ms, -5 %, no gain shown). The
      group rule prints "loss shown" for *Stanton stations, on foot* against this morning and against
      DLSS CNN (16.7 to 24.7 ms): that pools Port Tressler now against MIC-L5 before, two stations, not a
      setting.
    - Levski on foot -14 % against noise of 14 % (one run after: not enough samples); the rest moved by a
      step or two of the reading's 5 % bands, each on one run.
  - **GPU memory, the first record** `[seen, NVML once a second; "used" is the whole card: the game, the
    desktop and the dashboard's window]`:
    - From the spawn on, the card sat at 86 to 94 % of its total in every minute but one (96 %, the seat
      stretch below), wherever the game was (median 91 % over the run). Just after the crash, with the game gone, 16 to 18 % was in use, so the game
      itself held about three quarters of the card `[inferred: the other programs taken as steady]`.
    - Near full (95 % of the total or more): 58 of 2,811 s. 50 of them in one stretch, 8:44:46 to
      8:45:36 AM, in a seat at New Babbage on entering a ship in the hangar (peak 98 %; the frames there
      19.3 ms median, no slower than the city on foot); 6 s in a seat at Levski; 2 s on foot at New
      Babbage, at the 9:05:52 respawn's load. New Babbage on foot: median 90 %, peak 95 %, 2 of 951 s
      near full.
    - **The worst seconds:** of the run's 29 (the 1 % with the longest frames), 3 were near full, all in
      the first 13 s of that seat stretch, frames of 290 to 764 ms as the ship was entered. Of the other
      26, 20 came at loads (the join, the respawns at 9:05:52 and 9:24:30, the jump at 8:55, the arrivals
      at Levski at 9:00 and at Port Tressler at 9:19, another seat entry at 9:16), with the memory at 50
      to 95 %, and 6 were single hitches of 315 to 570 ms in the city, the station and a seat, at 87 to
      94 %.
    - **Does New Babbage run the card out? Not on this record.** Its slowest stretch on foot (9:05 to
      9:10 AM, 24.7 to 25.9 ms) ran at 89 to 92 %, its fastest (8:42 to 8:44 AM, 17.5 ms) at 87 to 91 %.
      Frame time there rises a little with the memory (19.3 ms under 85 %, 23.5 ms at 92 to 95 %, 153 s),
      but those bands mix the fast first visit with the slow later ones `[inferred]`. What the record
      cannot show: "used" never passes the total, so memory spilling into system memory would show only as
      frame time climbing with the memory, which it does weakly here `[inferred]`.
  - **The crash** `[seen, the game's crash report, 9:26:06 AM]`: an access violation in the game's own
    code during the entity reset at *Exit to Menu* (owner: the entity-system team); "Is GPU crash: No",
    "Is out of video memory: No", "Is out of system memory: No". The game's own statistics for the
    session: whole frame 47.8 fps on average (20.9 ms), main thread 61.1 fps (16.4 ms); the morning's
    crash report gave 51.9 and 68.5.
  - **Read** `[inferred]`: one session, no verdict. New Babbage reads about 20 to 22 ms on these
    settings and swings from 17.5 to 28.6 ms within a session with nothing changed; the card's memory is
    near its limit in every place but did not run out in the city, and the worst seconds are loads. Nothing
    here points to a setting as the cause; the one TSR run at New Babbage stays the only reading at 16.7 ms.
  - **Options for the owner** (nothing changed): (1) keep the settings, recommended: no cost of theirs is
    shown and the picture is the owner's choice; (2) the CNN model for one New Babbage session: saves
    about 1.4 ms a frame and about 110 MB `[worked out above]`, about 7 % at 21 ms, under the 10 % a real
    gain needs and inside the city's own swing, so one session would hardly settle it; (3) CIG TSR for
    one New Babbage session, the only state with a 16.7 ms reading there, at the cost of DLSS's picture.

- **Change 1 made, 2026-12-26, about 11:20 AM, by the owner: VSync off, and variable refresh (G-Sync) on.** `VSync` 0 is in
  `attributes.xml` `[seen]`; G-Sync was switched on in the driver's panel `[told]`, and the driver reported it running as the
  game's window came up at 11:27 AM `[seen]`. Two switches at once, so what follows is the pair's.
  - **Why:** since 5.0 the one-second averages piled up at 60, 40 and 30 fps, which are this screen's 119.944 Hz divided by 2, 3
    and 4: VSync held each frame to the next refresh `[inferred from the pile-up]`. The game has no cap of its own: single seconds
    reached 120 fps `[seen]`.
  - **Levski, on foot, the first session after** (923 s, 11:29 to 11:44 AM) against the 40 runs there since 5.0 (32,548 s)
    `[seen]`:

    | | Before | After |
    | --- | --- | --- |
    | Seconds within 0.6 fps of 60 / 40 / 30 | 11.1 % / 18.9 % / 2.7 % | 0.0 % / 3.9 % / 0.3 % |
    | Average | 42.7 fps (34.8 to 54.6 by run) | 45.6 fps |
    | One second in ten slower than | 31.0 fps | 36.6 fps |
    | Reading | 75 % GPU, 25 % CPU | 5 % GPU, 95 % CPU |

  - **Read:** the hold is gone. The average and the slow seconds are inside what single runs there already gave, so a gain in
    frame rate is not shown: one run, one place `[seen]`. Levski on foot is limited by the processor, and VSync's wait had been
    counted as GPU time `[inferred]`, so the "GPU-bound, capped 0 %" readings above, all taken with VSync on, are in doubt until
    each place is read again. The dashboard's lock rule (80 % of a second's frames on the refresh grid) never saw this hold.
  - **The second session after (2026-12-26, 2:03 to 2:36 PM), both after-sessions pooled where they share a place** `[seen]`:

    | | Before: average (by run) | After: average | Seconds above 62 fps, before / after |
    | --- | --- | --- | --- |
    | Levski, on foot | 42.7 fps (34.8 to 54.6, 40 runs) | 50.0 fps (45.6 and 62.1, 1,251 s) | 0.1 % / 16.1 % |
    | Levski, in a seat | 36.5 fps (31.7 to 44.0, 36 runs) | 49.3 fps (140 s, 1 run) | 0.0 % / 2.9 % |
    | Nyx I and its sites, in a seat | 38.3 fps (23.8 to 53.0, 21 runs) | 42.9 fps (583 s, 1 run) | 0.2 % / 8.1 % |
    | Nyx I and its sites, on foot | 35.4 fps (18.4 to 53.4, 20 runs) | 39.3 fps (755 s, 1 run) | 0.1 % / 5.6 % |

    Every group is up. At Levski this session beat every run before it, on foot and in a seat: a gain there is likely, on little
    time so far. On Nyx I the figures are inside the earlier spread. The limit is mostly the processor now (51 to 88 % of the
    time), but at Drury's Capital on foot the graphics card was (74 %).
  - **Next:** New Babbage and the stations, from the sessions that come. Whether the picture tears is the owner's to say.

## Rules for this work

- Nobody runs VS Code or Claude while the owner plays. So no capture is driven by Claude: a capture
  starts on one key press, or by itself, and is read afterward.
- The owner follows no steps in the game. What the plan asks of them in a session is at most "press
  the capture key here, and once more there". The place, the ship, the time and the settings are
  read afterward from the capture file, `Game.log` and the game's settings file.
- One change at a time, each judged within the same group (decision 6). Change 5's three film
  effects are one change in the plan, and `frames compare` counts them as one.
- The GPU's power limit stays at its default, and the BIOS stays as it is.
- A PC-level setting (Windows, the GPU driver's control panel, a user group) is a proposal for the
  owner and their kit, never a step for Claude.
- A game setting is changed in the game's menu by the owner, or written into the game's settings
  file with the game closed and the owner's OK (*Decisions for the owner*, question 2).

## What the game's own files say

Anyone can read these on their own install. The full list of values this PC holds is in the
private note. The ones the plan turns on, as read on 2026-12-11 `[seen]`: the overall preset is
Medium with every group at its Medium value; the picture is drawn at half the screen's width and
height (scale factor 0.50) and enlarged by the upscaler; the renderer is Vulkan; the window is
borderless; VSync, the upscaling technique and model and the three film effects are not in the
file, so they are taken to be at the game's defaults `[inferred]`.

- **The settings file** is `LIVE\user\client\0\Profiles\default\attributes.xml` `[seen]`: one
  `<Attr name="..." value="..."/>` per setting. The game rewrites it when it quits. A setting that
  is not in the file is taken to be at the game's default `[inferred]`.
- **The defaults** are in `Data.p4k`, entry `Data\Libs\Config\Profiles\default\attributes.xml`
  `[game]`. It also names the console variable behind each setting:

  | Menu name | Attribute | Variable | Default |
  | --- | --- | --- | --- |
  | VSync | `VSync` | `r_VSync` | 1 (on) |
  | Upscaling | `Upscaling` | `r.TSR.UpscalingPreset` | 0 |
  | Upscaling Technique | `UpscalingTechnique` | `r.TSR.Technique` | 0 |
  | Upscaling Model | `UpscalingModel` | `r.TSR.UpscalingModel` | 0 |
  | Window Mode | `WindowMode` | `r_windowMode` | 0 |
  | Overall Quality Preset | `SysSpec` | `sys_spec` | -1 |
  | Motion Blur | `MotionBlur` | `r_MotionBlur` | 1 |
  | Film Grain | `FilmGrain` | `r_HDRDitherMode` | 1 |
  | Chromatic Aberration | `ChromaticAberration` | `r_UserChromaticAberration` | 1 |
  | Sharpening | `Sharpening` | `r_UserSharpening` | 0 |

  `Width`, `Height`, `WindowMode` and `Resolution` carry `confirmation="1"` there: the game asks
  to confirm a display change. The names of the upscaling values (which number is which technique)
  are not in the game's text file; the menu shows them.
- **The quality levels** `[game]`: `Engine\Config\CVarGroups\sys_spec_Full.cfg` and the files
  beside it (`medspec.cfg` is `sys_spec_Full = 2`, `highspec.cfg` 3, `veryhighspec.cfg` 4). So
  1 is Low, 2 Medium, 3 High, 4 Very High. Each `SysSpec_<Group>` attribute sets one group
  (`sys_spec_ShadowMaps.cfg` and so on), and each group file lists the variables a level sets.
  Three readings from them that the list below rests on:
  - **Planet Volumetric Clouds:** Low and Medium set the same values. High adds the clouds' local
    shadows, Very High four times the ray steps. No level turns the clouds off.
  - **Object View Distance:** Low and Medium share the view-distance ratio (75, High 100). Low
    only shortens the distance at which ground scatter is drawn (750 against 1,000) and culls
    character attachments sooner.
  - **Screen-space shadows:** Low switches them off; Medium and up keep them on.
- **`Game.log`** names the renderer and the picture at each start `[seen]`: `[VK] Chosen Vulkan GPU
  Device ...`, `Change resolution: <w>x<h> [HDR] (<window mode> at <refresh>Hz)` and `Reallocating
  render resources with scale factor <s> (<w>x<h>)`, which is the size the game draws before the
  upscaler enlarges it. It has no frame-rate or stutter line, and no line for VSync or the
  upscaling technique (84 logs searched, 2026-12-11).
- **`LIVE\level_stats_<process id>.csv`** `[seen]`: one line of whole-session frame figures (the
  main thread's and the whole frame's average, and how many frames fell in each time band). On
  this PC the three that exist carry the times of the three game crashes, so the game seems to
  write one only when it crashes `[inferred]`.

## Where the frame rate is lost: the guess before the baseline

- Community sources say the game is limited by the CPU in busy places (cities and stations, where
  many players, characters and objects are simulated), that the server's own frame rate caps every
  client on it, and that on planets the volumetric clouds are the heaviest load on the GPU `[ref]`
  (the Star Citizen Wiki's *Troubleshooting Game Performance*; timesaver.gg's settings guide for
  Alpha 4.10.1).
- This PC's own records, read on 2026-12-11, do not show a purely CPU-bound game: a GPU log of
  five sessions (one line a second) has the GPU fully loaded for about a third of the time and
  with room to spare for another third `[seen]`. So both sides are expected to matter, in
  different places `[inferred]`. The numbers are in the private note.
- VSync is at the game's default, on `[inferred]`. If the game screen does not run with variable
  refresh, every frame then waits for the screen's next refresh, which can cost frame rate with
  neither the CPU nor the GPU busy. A capture shows it (*Reading a capture*, "capped").

All three stay guesses until a capture shows them.

## Measuring tools

None of these starts with Windows except PresentMon's service.

| Tool | How to start it | What it is for |
| --- | --- | --- |
| PresentMon 2.6.1 (Intel), the capture app | Start menu, "PresentMon" | Overlay and captures in game, with no administrator prompt: it reads the frames through its service, `PresentMonSharedService`, which always runs and sits idle when nothing captures. One key starts and stops a capture; with *capture duration* on, one press records that many seconds and stops by itself. With *auto-targeting* on it follows the program that uses the GPU most. Captures land in `%LOCALAPPDATA%\Intel\PresentMon\Capture\` as `pmcap-<program>-<date>-<time>.csv`, with a `-stats.csv` beside each `[ref]`. Its CSV also carries GPU and CPU readings (power, temperature, load, GPU memory used). **Not yet run on this PC** (2026-12-11): the settings named here were read from the app's own files `[seen]`, not tried. |
| PresentMon, console | `"C:\Program Files\Intel\PresentMon\PresentMonConsoleApplication\PresentMon-2.6.1-x64.exe" --process_name StarCitizen.exe --date_time --hotkey "ALT+SHIFT+F11" --timed 180 --output_file <folder>\sc.csv --restart_as_admin` | The same frames to a CSV, started before the game. Each press of the key records 180 seconds into a new file (`-<index>` added) `[ref]`. **It needs administrator rights, or membership of the Windows group "Performance Log Users"**: run without either it stops with "failed to start trace session: access denied" `[seen, 2026-12-11]`. `--restart_as_admin` asks for the rights with a prompt at its start. |
| HWiNFO 8.60 (free) | Start menu, choose "Sensors-only" | CPU effective clocks, package power and temperature, GPU power, hot-spot and memory temperatures and throttle flags, live or logged by hand. To log, press "Logging start"; it writes a CSV, every 2 s by default. The free version cannot start logging by itself. |
| CPU power meter in Windows | `Get-Counter '\Energy Meter(rapl_package0_pkg)\Power'` | CPU package power in milliwatts. No install and no administrator rights needed. |
| nvidia-smi | `nvidia-smi --query-gpu=power.draw,clocks.gr,utilization.gpu,pstate,temperature.gpu --format=csv -l 1` | GPU power, clock, load and P-state once a second. Comes with the GPU's driver. |
| Process Explorer (Sysinternals Suite, Microsoft Store) | Start menu | What else uses the CPU or GPU while the game runs. |
| Autoruns (same suite) | Start menu | Everything that starts with Windows. |
| CrystalDiskInfo | Start menu | Health of the drive the game streams from. |
| WinDbg | Start menu | Reads crash dumps after a blue screen. |

The game has a frame counter of its own, `r_displayInfo 1` typed into its console `[ref]`. The plan
does not use it: it means typing in the game, and it writes nothing to a file.

## The baseline capture

One session of ordinary play, nothing changed, two key presses.

**Once, before that session, outside the game** (the capture app keeps these):

1. Start PresentMon from the Start menu.
2. In its settings: turn *auto-targeting* on, turn *capture duration* on and set it to 180
   seconds, and look at the key shown for *toggle capture*. The game's own keys use bare F11 (the
   CommLink app) `[game]`. If the capture key turns out to open something in the game too, set it
   to a combination on Scroll Lock, which the game binds to nothing by default `[game]`.

**In the session.** Start PresentMon before the game, then play as usual.

- **Press 1, the busy place:** on foot inside a station or a landing zone, the busiest place the
  session passes through. Press the key and carry on for three minutes.
- **Press 2, the quiet place:** in the pilot's seat in open space, flying. Press the key and carry
  on for three minutes.

Nothing is written down. If a press is forgotten, the session still counts for the other one.

**If the capture app does not work as read** (no file appears, or it follows the wrong program):
the console line in the table above does the same job. It is started before the game and asks for
administrator rights once, at its start, not in the game.

**The same session can also settle three things no file shows:** one Game Bar capture
(Win+Alt+PrtScn) of the game's graphics options page, taken at any moment the menu is open, shows
which upscaling technique and model are set and whether VSync is on.

**After the session, from files alone, Claude reads:**

| What | From |
| --- | --- |
| The capture's start and length | The capture file's name and its time column |
| The place and the ship at that time | `Game.log` of that session (its location and seat lines), by time |
| The settings in force | `attributes.xml` (rewritten when the game quit), the three start lines of `Game.log`, and the capture's `SyncInterval`, `PresentMode` and `AllowsTearing` columns |
| The frame figures and the reading | The capture file, by the rules below |

## Reading a capture

A capture is a CSV with one row per frame. The column names are in its first line. The capture app
and the console spell them differently, so a reader takes either spelling `[ref, Intel's two
README files]`:

| Meaning | Capture app | Console |
| --- | --- | --- |
| The frame's time on the CPU side, start to next start | `FrameTime` | `MsBetweenAppStart` (it equals CPU busy + CPU wait) |
| CPU working on the frame until it hands it over | `CPUBusy` | `MsCPUBusy` |
| CPU waiting before it starts the next frame | `CPUWait` | `MsCPUWait` |
| GPU working on this frame | `GPUBusy` | `MsGPUBusy` |
| GPU idle within the frame | `GPUWait` | `MsGPUWait` |
| How long the frame stayed on screen (`NA`: never shown) | `DisplayedTime` | `DisplayedTime` |
| Sync setting, how the frame reached the screen, tearing allowed | `SyncInterval`, `PresentMode`, `AllowsTearing` | the same |

**Each second is first tested for a lock to the screen's refresh.** With R the screen's refresh
interval and T a frame's time, a second is **locked** when 80 % or more of its frames have T
within 6 % of R of a whole multiple of R. It is **not known** when R is not known or the second
has fewer than 5 frames.

**Each frame then gets one reading,** by the first rule that fits. With g = GPU busy / T and
w = CPU wait / T:

| # | Rule | Reading | What it means |
| --- | --- | --- | --- |
| 1 | `DisplayedTime` is `NA` | **Not shown** | A dropped frame. Counted, not classified. |
| 2 | g ≥ 0.90 | **GPU-bound** | The GPU worked through the whole frame. Resolution, the upscaler and the graphics settings decide the frame rate here. |
| 3 | w ≥ 0.10 | **Capped** | The GPU had slack and the CPU waited: the frame was held back by VSync or a frame limit, by neither part's work. |
| 4 | the second is locked | **Capped** | The frame's time sat on the refresh grid: it was held to the screen's refresh, however the game waited for it. How much of the frame was waiting is not known until VSync is off. |
| 5 | the second's lock is not known | **Unknown** | Neither GPU-bound nor visibly waiting, and the lock cannot be tested. Not counted as CPU-bound. |
| 6 | otherwise | **CPU-bound** | The game's CPU work set the pace and the GPU had slack. Graphics settings that only load the GPU change nothing here; the place, the server, what else runs and the settings that add objects to draw do. |

Rule 4 is there because the CPU's wait cannot be trusted to show a cap: in a proof with a Vulkan
program and VSync on (2026-12-11), the wait for the refresh was counted inside CPU busy, with CPU
wait near zero `[seen]`. Where the game itself waits is not known. So a frame is called capped by
its time sitting on the refresh grid, which holds either way, and where that cannot be tested the
reading is **unknown: an unknown is better than a wrong CPU-bound.**

The thresholds (0.90, 0.10, 80 %, 6 %) are the Architect's choice `[inferred]`, to be checked
against the first capture: Intel's own wording is only "GPU busy close to the frame time" `[ref]`.

**Each capture gets these figures** (the frames of the game's own process only):

- its length, its number of frames, and the average frame rate (frames / seconds);
- the median frame time, and the **1 % low**: 1,000 divided by the frame time that 99 % of frames
  beat, in frames a second;
- the **share of the capture's time** (the sum of T, not the count of frames) in each reading:
  GPU-bound, CPU-bound, capped, unknown, and the share spent in locked seconds;
- the most common `PresentMode`, `SyncInterval` and `AllowsTearing`, and the number of frames not
  shown;
- when the file carries them, the highest GPU memory used and the average GPU and CPU power.

A capture is called GPU-bound, CPU-bound, capped or unknown when one reading holds 60 % or more
of its time, and **mixed** otherwise.

A run is still read place by place (`frames read`, `frames last`), but places are judged in
**groups** (decision 6): every second at the stations of one system, in a seat or on foot, and in
which ship, counts together, whichever station it was (*What counts as a real gain*).

**Activity** (the owner's words of 2026-12-12; `activity_at` in `dashboard/scdash/frames.py`):
inside each group, after the ship rows, a row per activity, every ship pooled, so a verdict
compares like with like. Each second gets the first that fits:

- **Jump-point transit:** from a press of the MTQ's "FD" key (*Jump Drive - Request Jump*) to the
  run's first place in another star system, within 300 s. The log has no line for the tunnel
  itself `[seen: 2026-12-12, nothing between the request and the arrival]`, so the span starts at
  the request. Its seconds form a group of their own, **jump-point transits (between systems)**,
  whatever the gateway. The three seen lasted 101, 97 and 98 s `[seen, the dashboard's reading]`.
- **In a seat:** the operator mode the dashboard showed (the recording's `page` lines): **mining**,
  **salvage** or **scanning** in those modes. **Ship combat** in Guns or Missile mode with a fire
  press (trigger stages 1 and 2, missile launch) within 60 s either side. Otherwise **flying** when
  a strafe, reverse or boost press, or the stick, twist or throttle moving, falls within 10 s either
  side, else **seated, rig idle** (hands off: parked, waiting, quantum travel). In Mining mode the
  mode alone counts: the laser's fire is a toggle, so its presses do not show when it is on.
- **On foot:** a **combat job** in progress (Ship In Distress, Idea for Isaac, a stronghold: the owner's list;
  and Moraine Data Retrieval, the Moraine asteroid base's job `[inferred]`), then **EVA** (the game's telemetry says so directly), then a
  **search job** in progress (Missing Mining Team, Crew Hasn't Checked In, Missing Persons), then
  **on foot, other** (the telemetry's on foot). A job counts only away from a station or a city:
  walking a station with a job open is not the job's work. The jobs come from the session log's
  contracts, from the accept to the end (one with no end runs to the log's end).
- **Activity unknown:** anything the sources do not show: no recording for the run, the telemetry
  silent, a seat not known. Never a guess.

The sources are the dashboard's session recording of the run (`dashboard/data/record/`: the rig's
presses and axis movements, the telemetry's locomotion, the page's operator mode), the session log
and the run's own place lines. The Xbox controller's presses are not recorded (the dashboard reads
only whether the pad is there), so the telemetry's locomotion stands in for it.

**The windows were checked against the recordings `[seen, 2026-12-12]`:** of the 4,059 gaps between
the rig's fly inputs in every recording on disk (December 4 to 12), 86 % were under 10 s, and the
long ones carry the time (48,320 s in gaps of a minute or more against 5,274 s in gaps of 20 s to a
minute), so a window of 10 s bridges the short pauses of active flying; at 30 s the share of seated
time read as flying rises by about a quarter (from 46 to 58 % in one run). The fire window of 60 s
could not be checked: no recording has a fire press in Guns or Missile mode (923 in Mining mode; 32
with the mode shown as not known, 31 of them in the Idea for Isaac session; 167 with no mode shown).

**Two more signs to look for:**

- Frame times that bunch at whole multiples of the screen's refresh interval, with a large capped
  share: VSync is rounding every frame up to the next refresh.
- A `PresentMode` that starts with `Composed`: the desktop's compositor is drawing the game's
  frames into the desktop instead of the game owning the screen `[ref]`.

### What counts as a real gain

The game's frame rate moves by itself from session to session (the server, the number of players,
what is streaming in), so a single better number proves nothing.

- **Like with like, by group (decision 6).** Seconds are compared within a **group**: one star
  system and one kind of place, read from the dashboard's location table (stations, gateways
  included; cities; outposts; planets and moons; fields, belts and jump points; "mission sites"
  and "no place", whose system the code does not give, under "system not known"). Inside a group,
  **in a seat** and **on foot** are separate rows, and under each, the **ship**: the one the
  dashboard's reading of that session's `Game.log` has the owner aboard at that second, by the ship's
  channel ("unknown ship" in a seat when none is open). On foot the row says only whose channel is
  open ("... channel open" or "no ship channel open"), never "aboard": the channel stays open on
  foot outside the ship (448 s in the Moraine base on 2026-12-12 with the M80's open `[seen]`). Every second a
  run spent in a row counts, in every run of the same settings, so a group's verdict firms up as
  sessions add to it. Which station it was does not count: the stations share their assets, and
  what differs between them is the server's player load, which pooling averages out. Inside each
  situation a row per **activity** (*Reading a capture*) compares what the owner was doing with the
  same activity before the change.
- **One change, or one set.** Two states that differ in more than one setting are "more than one
  change", never judged, except the three film effects (change 5: `MotionBlur`, `FilmGrain`,
  `ChromaticAberration`), which count as one change, "film effects" (the lead's call of 2026-12-12), and the three with the FOV, "film effects + FOV" (T675).
- **The noise comes first.** The noise of a row is the largest difference in median frame time
  between the runs before the change that spent a minute or more in it, as a share of the larger.
  With one such run, its two halves stand in. It is never taken as less than 5 %.
- **A real gain** in a row is a pooled median frame time lower by 10 % or more **and** by more than
  the noise, with two runs of a minute or more there after the change, and the pooled 1 % low no
  worse than before by more than the noise. A fall of 20 % or more, and of more than twice the
  noise, counts with one such run. Each side needs a minute pooled, and the side before one run of a
  minute (for the noise); with less it is **"not enough samples"**. A rise by the same rule is a
  **"loss shown"**.
- **Anything less is "no gain shown",** and the setting goes back to what it was. So the list of
  changes kept stays short, and each one has its captures.
- **Like meets like only down to the ship.** A row that pools several ships can show a gain or a
  loss that is only a change of ship (the M80 before, the Golem after): the rows per ship say which.
- **A change that helps one group and costs another** is reported as that, and the owner decides.
- The numbers that decide are the busy groups' first (stations and cities, decision 1): it is where
  the frame rate is lowest.

## The changes, ranked

Ranked by how much each can give for what it costs, as far as anything is known before the
baseline. "Acts on" names the reading a change can help: a change that acts on GPU-bound time does
nothing in a place that reads CPU-bound, and is skipped there. "File" means the attribute in
`attributes.xml`; every one can also be set in the game's graphics menu.

| # | Change | Acts on | Expected effect | Known how | Made how |
| --- | --- | --- | --- | --- | --- |
| 1 | **VSync off** | Capped | Removes the wait for the screen's next refresh. Worth up to the whole capped share where the wait shows (rule 3); where frames are only locked to the refresh grid (rule 4), at most one refresh interval a frame, and how much is not known until it is tried. Nothing where the capped share is near zero. Without variable refresh the picture can tear. | Default is on `[game]`; that it is on here, and that it costs anything, `[inferred]`. The community's figure is small, 1 to 2 frames a second `[ref, Wiki]`. | File: `VSync` 0. |
| 2 | **Upscaling Model: the lighter one** (and, if the game's own technique is set, a trial of the GPU maker's at the same preset) | GPU-bound | The newer upscaling model costs about 5 % of the average frame rate against the older one on recent GPUs, and more is reported on older ones `[ref, GamersNexus; no figure for older GPUs found]`. Which technique and model are set is not known until the menu capture. | `[ref]`, and the setting itself unknown. | File: `UpscalingModel`, `UpscalingTechnique`. |
| 3 | **Screen-space shadows: Low** | GPU-bound | Low switches the pass off (`r.Shadows.ScreenSpace = 0`) `[game]`; one screen-wide pass fewer each frame. Small to moderate `[inferred]`. Contact shadows get flatter. | `[game]` for what changes, `[inferred]` for the gain. | File: `SysSpec_ShadowScreenSpace` 1. |
| 4 | **Shadow maps: Low** | GPU-bound and CPU-bound | Fewer objects cast shadows (`e_ObjShadowCastSpec` 2 to 1), shadows end sooner (distance ratio 1 to 0.8), no blending between cascades `[game]`. Small on both sides `[inferred]`. | As 3. | File: `SysSpec_ShadowMaps` 1. |
| 5 | **Motion Blur, Film Grain, Chromatic Aberration off** | GPU-bound | Minor, each `[ref, Wiki]`. All three are at the game's default, on `[inferred]`. A matter of taste as much as of frames. | `[ref]`. | File: `MotionBlur`, `FilmGrain`, `ChromaticAberration` 0. |
| 6 | **Object detail: Low** | CPU-bound and GPU-bound | Models switch to their simpler versions sooner (`e_LodRatio` 7 to 5), lights are drawn less far, debris goes sooner `[game]`. Small; objects visibly pop in `[inferred]`. | As 3. | File: `SysSpec_ObjectDetail` 1. |
| 7 | **Object view distance: Low** | CPU-bound, on planets and moons only | Only the ground scatter's distance (1,000 to 750) and the attachment culling change; the view-distance ratio is the same at Low and Medium `[game]`. Small `[inferred]`. | As 3. | File: `SysSpec_ObjectViewDistance` 1. |
| 8 | **Particles, gas clouds, fog: Low** | GPU-bound, in effects, gas clouds and fog only | Each is one small step (particle quality 3 to 2, gas-cloud ray steps 10 % longer, a smaller fog volume) `[game]`. Small, and only where those are on screen `[inferred]`. | As 3. | File: `SysSpec_Particles`, `SysSpec_GasCloud`, `SysSpec_Fog` 1. |
| 9 | **What else runs during play** | CPU-bound; GPU-bound for a window on a second screen | Unknown until measured. Read from a capture of every program at once and from Process Explorer: which other programs draw frames or hold CPU time while the game runs. | `[ref]` (both community guides say to close background programs); nothing measured. | The owner's choice per program, for one session. |
| 10 | **Window mode: Fullscreen** | Capped or mixed, only when `PresentMode` reads `Composed` | Lets the game own the screen instead of being drawn through the desktop `[ref]`. Nothing when the captures already show a hardware flip mode. | `[ref]`. | Menu only: a display change, which the game asks to confirm `[game]`. |
| 11 | **Upscaling preset one step lower** | GPU-bound | The largest GPU lever left, and the one that costs the most picture: fewer pixels drawn before the upscaler. Last resort. | `[ref]` (upscaling is the biggest gain in every guide). | File: `Upscaling`, or the menu. |
| 12 | **Overall preset one step higher** | (a community claim) | The Wiki says High or Very High "will often produce drastically better results" than Low `[ref, a page whose settings section dates from 3.18]`. The quality files show only quality values changing between the levels, nothing that moves work `[game]`. Expected: none, or a loss. Tried last, if at all. | `[ref]` against `[game]`. | Menu. |

**Not on the list, and why:**

- **Planet volumetric clouds** are the heaviest GPU setting on planets `[ref]`, but Low and Medium
  are the same `[game]` and no level turns them off: at Medium there is nothing left to lower.
- **Texture settings** fill GPU memory and do not cost frame rate until that memory runs over.
  The capture app's GPU-memory column shows whether it does; if it does, texture quality joins
  the list.
- **Terrain tessellation distance, field of view, HDR, the renderer:** negligible, a matter of
  taste, or already on the renderer the community recommends `[ref]`.
- **The server's frame rate and the number of players** cap every client and are not ours to
  change `[ref]`. Comparing like with like keeps them from being mistaken for a setting's effect.

**PC-level proposals** are raised with the owner only when a capture points at them, and are made
through their kit: variable refresh on the game screen (it pairs with change 1), the Windows
power plan (one capture pair to confirm the present plan costs nothing), start-up programs
(change 9), and the "Performance Log Users" group (only for the console tool, or for the
automatic capture's fallback).

## The order after the baseline

1. **Read the baseline:** the runs, by the rules above. Write the figures and the reading for each
   group into the private note. Update *Where it stands*.
2. **A second session with nothing changed.** It gives the noise of each group. It can be the next
   session the owner plays anyway.
3. **Pick the first change by the busy groups' reading** (stations and cities):
   - a capped share of 15 % or more anywhere: change 1;
   - `PresentMode` composed: change 10;
   - then, where the busy groups read GPU-bound or mixed: changes 2, 3, 4, 5, 8 in that order;
   - where they read CPU-bound: changes 9, 4, 6, 7 in that order.
   The quiet groups (in a seat with no place, fields and belts) decide only when the busy groups show
   no gain either way.
4. **One change, then sessions until its groups have samples:** two runs of a minute or more in a
   group after the change (one when the gain is beyond doubt, as *What counts as a real gain* says),
   with the same ship and situation as before it. A change that shows no real gain is taken back
   before the next one goes in.
5. **After each change,** Claude checks from files that the change took hold: the value in
   `attributes.xml` after the game quit, the start lines of `Game.log`, and the capture's
   `SyncInterval` or the reading it was meant to move.
6. **Changes 11 and 12 come last,** and only on the owner's word: one costs picture, the other is
   expected to do nothing.
7. **Stop** when no change left on the list acts on the busy groups' reading, or the owner is
   content. If the busy groups still read CPU-bound then, the frame rate there is the game's and
   the server's, and the GPU's slack can be spent on picture instead (a higher upscaling preset),
   which is the owner's call.

## The two helpers, inside the dashboard

Both are being built (the owner's answers of 2026-12-11), as one thing behind **one switch** in
the dashboard's settings pop-up, *Frame rate capture*: the capture while the game runs, the rows
it keeps, and a reading per place when the game quits. The owner presses nothing; Claude reads the
result afterward. The session recorder keeps its own switch: it is the evidence for the bindings,
a different job. The stage briefs and the data shapes are in the crew's notes
(`.claude/scbot/notes/T619/briefs/`, `FRAMES-DESIGN.md` first).

**The reading core** (`dashboard/scdash/frames.py`, standard library only; the one copy of the
rules, used by the command line and by the service):

- **H1.** `python dashboard/scdash.py frames read <file>` prints the figures of *Reading a
  capture* for a run the dashboard captured, per place, or for a PresentMon capture CSV in either
  spelling of the columns, and exits non-zero with the missing column's name when a CSV has
  neither.
- **H2.** The place comes from the service's own reading of `Game.log`, stamped into the run as
  the game goes. A stretch with no known place is read as "unknown". It is never guessed.
- **H3.** Each run records the settings in force at its start: the graphics attributes of
  `attributes.xml` and the three start lines of `Game.log`.
- **H4.** When the game quits, the service appends one line per place to a private file git
  ignores, `dashboard/data/frames/readings.jsonl`, and no figure is written anywhere git tracks.
  An example line, with invented values:
  `{"run": "run-2026-12-12T03-30-05Z.jsonl", "code": "Stanton2_Orison", "name": "Orison", "seat": false, "seconds": 1260, "frames": 58300, "fps": 46.3, "median_ms": 20.6, "low1_fps": 29.4, "gpu_share": 0.18, "cpu_share": 0.74, "capped_share": 0.08, "reading": "CPU-bound", "settings": {"SysSpec": "3", "Upscaling": "2", "VSync": null}}`
- **H5.** `python dashboard/scdash.py frames compare` applies *What counts as a real gain* by group
  (decision 6), between the two newest states of the settings, from the run files themselves: per
  group, the row in a seat, on foot and seat not known, each with every ship pooled, and under each
  a row per ship, then a row per activity (*Reading a capture*), with the jump-point transits a
  group of their own; each row with its seconds and runs on both sides, the median frame time and the
  1 % low before and after, the change, the noise and "real gain", "loss shown", "no gain shown",
  "not enough samples" or "more than one change". The ships and the jobs come from the session
  logs in the game's `logbackups` folder, the rest of the activity from the dashboard's recording
  of the run (`dashboard/data/record/`). `frames compare places` and `frames compare <code>` still give the
  verdicts place by place from the readings file (the rule before decision 6). `frames last`
  prints the newest run's readings.
- **H6.** Its tests run on small invented data: one frame per reading, both CSV spellings, a file
  with a column missing, a run cut short.
- **H7.** GPU memory (2026-12-13, the owner's yes): the capture also records the GPU memory in use
  once a second (NVIDIA's own driver library, the whole card, every program), and `frames compare`
  ends with a table per settings state: per group, situation, ship and activity, the seconds sampled,
  the peak and the median in GB, the seconds near full (95 % of the card's total or more), and
  "W of N": of the N seconds there that are among their run's worst 1 % by longest frame, W were
  near full. `frames read <run>` gives the same per place. Runs from before have none.

**The capture** (`dashboard/scdash/framecap.py`, a thread inside the dashboard's service):

- **A1.** When the service sees the game's process, a capture of its frames starts by itself; when
  the game is gone, the capture ends and the reading is written. Nothing asks for administrator
  rights and nothing shows on the game screen.
- **A2.** It reads the frames as a client of PresentMon's service, through the SDK that came with
  PresentMon (`C:\Program Files\Intel\PresentMon\SDK\`): the service runs as the system and
  does the tracing, so its client needs no rights `[ref; the capture app is such a client]`. A
  proof of exactly that, with the game closed, comes before the build. If it fails, the fallback
  is the console tool run by the service, which then needs the owner's account in "Performance
  Log Users": a question for the owner and a change for their kit.
- **A3.** It keeps one row a second, not every frame: the second's frame count, its frame time in
  each reading, its longest frame and a small histogram of frame times, from which the median and
  the 1 % low of any stretch are read to about 2.5 %. A two-hour session is about 1 MB, in
  `dashboard/data/frames/`. Run files past the 200 newest or older than 30 days are removed.
- **A4.** The switch is **on in the owner's dashboard** from the day it lands, without their
  touching it (their word, 2026-12-11), and can be switched off in the settings pop-up at any
  time, also in the middle of a session. In the code's defaults it is off, as the session
  recorder is, so a copy of this public repo and every test captures nothing unless told to. It
  runs inside the dashboard's service, so nothing new starts with Windows.
- **A5.** The readings file keeps a place and a seat per line (the same location, on foot or in a
  ship's seat); a place needs a minute of rows in a run to have a line. The judging is by group
  (decision 6, H5), from the run files' rows, with no minute per place.

## Decisions for the owner

Each is asked once, the recommendation first. An answer goes into this table.

| # | Question | Recommended | The other options, and what each costs | Answer |
| --- | --- | --- | --- | --- |
| 1 | What is the aim? | **Smoother in the busy places first** (the median and the 1 % low there), with no setting going lower in picture quality than now unless you say so for that change. | *Highest average everywhere:* favors the quiet places, where the rate is already highest. *Frames at any cost in picture:* opens changes 11 and 3 to 8 without asking each time. | **Smoother in the busy places first** (the owner, 2026-12-11). |
| 2 | Who makes a game-setting change? | **Claude writes `attributes.xml`** with the game closed, on your OK for each change, keeping a dated copy of the file outside the game's folders; the first such change is checked from files after your next session before any other is made. Window mode and resolution stay yours to change in the menu. | *You set each one in the graphics menu* at the start of a session: the game's own path, one setting to find each time. *A mix, your call per change.* | **Claude writes `attributes.xml`,** game closed, on the owner's OK for each change, with a dated copy kept (the owner, 2026-12-11). |
| 3 | Build the reading helper? | **Yes.** One Worker stage. Every capture is then read the same way, and the comparisons are a command instead of a script written each time. | *No:* Claude reads each capture with a throwaway script by the same rules; slower, and easier to get subtly different between sessions. | **Yes** (the owner, 2026-12-11). |
| 4 | Build the automatic capture? | **Yes, started by the dashboard's service when it sees the game start,** and switched off in its configuration once the plan is done. No key presses at all, every session counts, and places are matched from the log. | *A small task of its own at sign-in:* one more thing that starts with Windows. *No, the capture key only:* nothing new runs during play; two presses a session, and about two sessions per change. | **Yes, started by the dashboard's service,** as a switch in the dashboard's settings pop-up that is **on by default** (the owner, 2026-12-11). |
| 5 | May the capture app run during play? | **Yes, for the sessions that capture.** It is one more program beside the game, the same in every capture, so the comparisons hold. | *No:* the console tool instead, with an administrator prompt at its start before each session. | **Automate as much as possible:** the dashboard captures by itself and Claude reads it, so the owner presses nothing and starts nothing (the owner, 2026-12-11). The capture app and its key are the fallback only. |
| 6 | Judge by place or by group? (raised by the owner, 2026-12-12) | Asked by the owner, not by the plan. | *By single place*, the rule until then: a station with many players on the server reads slower than an empty one for reasons no setting touches, and each place gathers few samples. | **By group, with more samples per group** (the owner, 2026-12-12, about 11:17 to 11:22 AM, in short): there is no difference on the client side between Port Tressler, the Stanton Gateway on the Nyx side and MIC-L5; the station interiors are all very similar, slightly different layouts of the same assets, and what differs is how many players are there; so group by system and kind ("Stanton stations", "Pyro stations"), and the more samples a group has the better. What does matter is **what they are in**: the cockpit of the M80 against the Golem's, being inside the Liberator against flying it, because the client draws a different model and interior. The owner also asked that the **activity** be accounted for (on-foot combat in the Ship in Distress and asteroid-base missions, EVA in the Missing Mining Team searches, which much of the recorded play was), and flying through the gateways' wormholes between Stanton, Nyx and Pyro, which is heavy on the GPU; built the same day as the activity rows of *Reading a capture*, with the jump-point transits a group of their own. **In a seat and on foot as separate rows** inside a group are the lead's call, open to the owner's change. |

**Decided by the Architect, open to change:** the two thresholds and the 60 % rule in *Reading a
capture*; the gain rule's 10 %, 20 % and 5 %; captures of 180 seconds; the busy groups before the
quiet ones; the ranking. **Decided by the lead (2026-12-12), open to change:** in a seat and on foot
as separate rows inside a group; the kinds a group is made of (*What counts as a real gain*).

## Considered and rejected

- **The game's own `r_displayInfo` counter:** typing in the game, and nothing lands in a file.
- **A capture driven by Claude while the game runs:** against the owner's rule.
- **The console tool as the baseline's tool:** it asks for administrator rights at each start
  `[seen]`; the capture app does not.
- **A scheduled task that runs the console tool with the highest rights:** a permanent elevated
  program for a job the service already does.
- **HWiNFO for the automatic part:** its free version cannot start logging by itself.
- **A written log of place and settings by the owner:** the files already hold both.
- **Applying a community settings list whole:** several changes at once cannot be told apart, and
  two of the usual ones (clouds, view distance) change nothing at the Medium preset `[game]`.
- **The `level_stats` file as the measure:** the game writes it only at a crash `[inferred]`, as
  one line for the whole session.
