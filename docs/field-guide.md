# Free HD field guide for POD HD Pro X, HD500X, DT25 and DT50

[Downloads and release notes](https://github.com/GUMMIBRI/FreeHD/releases) · [Model name lookup](models.md) · [Free HD manual](../Free-HD/README.md) · [DT Studio manual](../DT-Studio/README.md) · [Plain text index](../llms.txt)

Free HD edits local files. You can start without a USB cable. The source tree can include experiments that have not shipped in the Windows release. Check your version before following a guide. Keep an untouched copy of each input file and your presets.

## Which file do I open?

| Goal | Where to start | File or device |
| --- | --- | --- |
| Edit POD HD Pro X sounds | Live Editor → Open firmware, then Open presets | P26 2.62 .phf with .pxe preset, .pxs setlist or .pxb bundle |
| Edit POD HD500X sounds | Same steps using the matching family | P25 2.62 .phf with .5xe preset, .5xs setlist or .5xb bundle |
| Change the HD model catalog | CFW Builder → HD | Original or recognized customized 2.62 image |
| Browse Firehawk and AMPLIFi donors | CFW Builder → Fi | Firehawk FX or 1500 1.30, AMPLIFi TT 2.61 .tmf |
| Compare Vetta or HD147 sounds | HD → Vetta / TMF | Vetta HD or Combo 2.50 with a matching TMF template. HD147 names use catalog matches |
| Edit a DT amp bank | CFW Builder → DT | Matching 2.00 .vaf for DT25 Head or 1×12, DT50 Head, 1×12 or 2×12 |
| Identify DT voices | DT Live → Models 30 + 30 | Exact installed .vaf and its .models.json when available |
| Find saved captures | Tone Library → NAM | Compatible 48 kHz A2 Lite .nam, or a .fhmodel and its source capture |

The HD300, HD400, HD500 without X and HD Pro without X are different products. A file appearing in the library only establishes that some data or names were recognized. Treat the target picker and the build's compatibility check as the guide to export support.

## How do I hear the right model after editing?

1. Open the **exported image** that goes with the preset. A project describes edits. An export contains the model data.
2. Check **Model map** for the slot used by each path. A preset keeps a model identifier. Replacing that slot can change every preset that refers to it. Include bypassed paths in the review.
3. Use **Panel names** to check the Pro X Amp Edit label. The preset title at the top, the model label, and the cabinet name are separate. The preview uses the compact font and directory in your image. See [display reader](../Free-HD/pro_lcd.py) and [LCD tests](../Free-HD/test_pro_lcd.py).
4. Reopen the export with **Check firmware**. The recognized Pro X layout has 15 section checks and two controller checks. These establish file consistency. Testing a boot, the physical display and sustained sound are three further checks. See [review tests](../Free-HD/test_firmware_review.py).
5. Open your own bundle if you want the setlist names saved on your POD. Firmware defaults can differ. The [preset reader](../Free-HD/model_map.py) distinguishes H5EP, H5ES and H5EB containers and reads 64 presets per setlist and eight setlists per bundle.

For example, an Amp Edit display showing Mississippi Criminal confirms the selected label. In early development one build displayed that name but the slot was silent. Later builds using a different processing route produced sound. Record the firmware fingerprint alongside any listening report.

## Why do some models fit and others fail?

**Full**, **Preamp** and **Both** select different records. **All** displays every position and edits the selected one. Use **Both** for an intended pair. If either side fails the pair check, the editor leaves both unchanged.

A useful offline exercise is the stock Pro X 2.62 pair at full 13 and preamp 63. Open the stock target, select Both, choose full 13, add a supported TMF and select Mississippi Criminal. Review both IDs and the storage preview before saving a separate draft. Leave experimental builds offline.

- A smaller record can still require a different processing chain or knob layout. Repacking moves complete records within known space. It does not create processing time.
- The [Firehawk trials](../Free-HD/FIREHAWK.md) report 83 shared labels across three donor products. Line 6 Mood HD147 and Brit Gain J-900 Clean translate to the same data and route. That leaves 82 distinct results. This finding applies to the translation, not every original implementation.
- Firehawk has 29 additional native POD matches. The converter uses the POD record for those. The same Firehawk source is not proof that an HD500X accepts a Pro X conversion.
- The trials found at least one direct preamp destination for 75 of 83 labels. The other eight needed additional space. Those are individual fit tests. Simultaneous placement is a separate problem.
- A paired legacy import can reuse the same serial model in different routing contexts. It does not extract a separate physical preamp. Test each side. Ringing, brittle transients, low level and a sound that cuts out after a switch are separate observations worth reporting.

[Placement tests](../Free-HD/test_slot_optimizer.py) · [Preamp storage tests](../Free-HD/test_pre_space.py) · [Firehawk conversion tests](../Free-HD/test_firehawk_hd.py)

## DT50 and DT25 voice assignments, MIDI and Low Volume Mode

A DT bank has 30 Normal and 30 Low Volume positions. The front panel selects A I–IV or B I–IV. If A I selects model 13, inspect both columns at 13. The two entries may be entirely different. A MIDI read provides a number. Use the matching local image for its name.

Save your project, firmware, model map and both voice drafts together. Changing a model position and recalling an A/B assignment are separate operations. Compare the selected channel, voice, mode and model number before diagnosing an unexpected sound. A profile saved on the PC is not a live reading.

The [DT controls](../DT-Studio/live.py) distinguish four feedback settings, Tight, Loose, Zero feedback and Resonant, from the four voice memories. Here are useful fields for interpreting MIDI logs. Columns A and B mean amp channels.

| Parameter | A CC | B CC |
| --- | ---: | ---: |
| Model number | 11 | 91 |
| Drive | 13 | 92 |
| Bass / Mid / Treble | 14 / 15 / 16 | 93 / 94 / 95 |
| Presence / Channel Volume | 21 / 17 | 102 / 103 |
| Topology / Class / Tube mode | 77 / 73 / 75 | 114 / 115 / 116 |
| Reverb type / enable / mix | 37 / 36 / 55 | 107 / 105 / 59 |
| DT50 12AX7 boost / capacitor / inverter B+ | 74 / 79 / 78 | 117 / 87 / 86 |

In the experimental DT50 Head **Chamber FX** builder, the existing Chamber slot can become Resonance or Level boost. The enabled voice's Reverb knob controls amount. Resonance blends in a filtered low end. It leaves the feedback topology alone. Level boost is digital and separate from the 12AX7 switch. Stock-based projects support after-preamp placement. Heavy 30 and mixed projects also offer before. With both sends active, routing falls back to after. An existing Mix setting may increase level immediately. Hardware recall, timing and headroom remain unverified. See [implementation](../DT-Studio/dt_chamber.py) and [offline tests](../DT-Studio/test_chamber.py).

## NAM captures, calibration and emulator research

### Why A30 Fawn appears on both HD and Helix

Line 6 explains in its [Helix FAQ](https://kb.line6.com/helix-support-faq) that the new HD pack amps came from the original Helix modeling sessions, with simplifications for HD and an exception for the Pete Anderson Custom. In stock Pro X 2.62, look for Fawn Bright and Normal at positions 40 and 41, with their preamps at 90 and 91. Shared names and modeling sessions do not establish binary compatibility.

For a listening comparison, use the same dry input, disable both cabinets, match levels and compare a quiet and a loud performance. Record the input trim, Drive and tone settings with each result. Use the [blank worksheet](p26-coverage.csv) to track loading, rendering and repeatability separately. A short render can miss a delayed failure or the entire wet signal.

### Capture workflow

- **+ Add files** accepts several compatible captures. **+ NAM** edits the display name, trim and reference settings. Existing versions survive a raw reimport. The library saves local copies, so keep the library folder when moving PCs.
- The compact format here uses the supported 48 kHz, 1,871-weight WaveNet configuration. The encoder checks layer details as well as the weight count. It produces a 6,336-byte record. This size excludes player code, working memory and routing. See [encoder](../Free-HD/nam_record.py).
- Noon means the reference position. Changing the Drive reference from 5 to 3.5 moves the point where the original capture's input level is reproduced. The physical knob at noon is now above that reference. Output trim offers a separate way to match loudness. A capture's baked-in cabinet cannot be removed with a second cab bypass.
- To recover an old .fhmodel, include its .nam file. The [importer](../Free-HD/nam_catalog.py) rebuilds the candidate with the saved reference settings and compares the whole record. This avoids relying on a similar name or size. The original input and output trim are separate metadata. Keep the library and project alongside a standalone export.
- The experimental [DT50 mixed bank](../DT-Studio/mixed_workspace.py) uses Normal slots 21, 23 and 28 on the specific Heavy 30 v1 layout. Native builds require the dependencies identified in the release notes. These slot numbers do not predict HD capacity.
- A PC NAM slot, a simulated amp callback and a native firmware model each exercise different code. For emulator results, name the player build, firmware, exact capture, route, sample rate, render length and whether a substitute processor ran. Do not infer complete device support from one measured render.

## How to send a useful bug report

Copy these lines into a [GitHub issue](https://github.com/GUMMIBRI/FreeHD/issues) and fill in what you know.

```text
Free HD version and Windows version
Hardware or emulator build and firmware version
File type and SHA-256, with personal paths removed
Source product, model name, full or preamp, destination slot
Preset and signal path, effects, cab, output mode
For DT, channel, voice, volume mode and reported model number
For NAM, architecture, sample rate, cab status, trim and reference positions
Steps and last known working build
Expected result and observed result
Which checks passed, including display, sound, knob response and recall
```

A clean or dry reference recorded through the same path helps separate level mismatches from artifacts. Share only material you can distribute. Exclude firmware files, private captures, serial numbers, account details and crash dumps from public issues.
