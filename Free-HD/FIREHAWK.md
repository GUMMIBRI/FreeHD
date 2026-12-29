# Pro X offline trials

**Do not flash.** A valid file and a successful data comparison cannot establish that the hardware boots, routes audio correctly, controls gain safely or accepts the image.

## Using CFW Builder

Open the Pro X 2.62 target in CFW Builder. Select a slot and click **Vetta / TMF**. Choose a detected version or browse to a TMF. **Fits only** filters the library for the selected slot. On a stock Pro X, full slot 13 (Class A-30TB) accepts each of the 83 trials individually. **All** shows every slot and edits just the selected row. **Full** or **Preamp** edits one side. **Both** replaces a paired amp and preamp together. If either fails, neither edit is made. One Undo restores both.

## Paired preamps

* For an original Pro X 2.62 image choose **Both**, slot 13, **Vetta / TMF**, then **Mississippi Criminal**. Review full slot 13 and preamp 63. The full replacement frees enough room for its partner.
* For a preamp alone, select **Preamp** and check the space indicator. An earlier full swap may leave too little space for its partner. Available space depends on previous edits. Both selections are separate records and have independent IDs.
* Native HD pairs use the corresponding separate full and preamp records. A Firehawk or TT trial uses one serial model in both layouts. The converter does not isolate an analog preamp from a power amp or create a second voicing. The preamp uses its own slot ID and processing chain.
* Direct TMF preamp placement covers the 29 measured guitar preamp routes in 51–79. A **Repack** moves complete records into known free space and updates the directory. Export rereads the revised names, settings and routes. Other records keep their content. External firmware references, physical displays, preset recall and live audio are unverified.
* All 83 legacy amp entries were tested as preamps in separate batches. 75 have a stock preamp slot where they fit directly. The remaining eight need additional space. These counts do not describe simultaneous capacity.


| Source | Converted amp entries | Native POD matches |
| --- | ---: | ---: |
| Firehawk FX 1.30 | 83 | 29 |
| Firehawk 1500 1.30 | 83 | 29 |
| AMPLIFi TT 2.61 | 83 | 0 |

The three files produce identical results for each of the shared entries. The 83 labels give 82 unique results because Line 6 Mood HD147 and Brit Gain J-900 Clean have the same translated data and route. Keep the project with the export to preserve the selected name.

* **Trial** covers 74 direct conversions.
* **Grid trial** covers nine more. Some settings depend on two knobs together. Each 3 by 3 table is expanded to the POD's three-control layout by repeating the same values along the extra axis. The original values survive exactly. Hardware interpolation and audio response are untested.
* **HD match** uses the corresponding stock POD model for the selected full or preamp slot. These 29 Firehawk HD entries use a different internal format. They are not direct conversions. If prompted, import a stock POD 2.62 file for the same device, then select the Firehawk source again.

Only the amp data was tested here. This does not add TMF cabinet or effect conversion.

## What the display can tell you

The builder writes the new amp name into the model record and checks it on export. A preset has its own title, and the original preamp can still be selected after a full-only swap. Open the matching firmware in Free HD to see which name belongs to each slot. A Pro X displayed Mississippi Criminal during development. Its first version was silent, so a correct label alone cannot verify audio.

## Reference example

Mississippi Criminal uses 16 Firehawk stages, 68 source settings and 33 response tables with 567 points. The converter adds a channel volume stage matching the response observed in the Pro X preamps. This yields a 5,544-byte source record before fitting the full route. On stock Pro X 2.62, the final version fits 13 of the first 30 full slots. Slot 19 takes 5,848 bytes. Slot 13 takes 5,928 bytes and leaves 536 bytes. The normalized source digest is 1b175fa8927e349b32561c9f92e6725a97d9b8611c5c42973bd3f56c2164e303.

The other twelve entries in the initial trial were Angel P-Ball, Bomber X-TC, Brit Gain J-900 Dist, Brit JM Pre, Brit Gain J-2000, Brit J-2000 #2, Deity Crunch, Deity Lead, Line 6 Lunatic, Cali Diamond Plate, Line 6 Chunk Chunk and Line 6 Spinal Puppet.

## What the importer changes

Full conversions keep the slot ID and use six front-panel controls. For HD147 Insane, Chunk Chunk and Line 6 Recto the builder checks both existing copies of the corresponding native route and links to them. Other converted full amps fill the slot's processing chain with unity-gain stages before the final trim and volume controls. Both copies are verified. When a paired edit needs space, a newly generated control layout may give up 240 empty bytes. Repacked slots may have less room for a later stock restore. Keep the original.

Preamp conversion is separate and still experimental. Use the original source file to move a converted amp to a different image. The builder leaves device authorization unchanged.

## POD Farm

The detected installation provided 79 catalog names and two 33,968-byte Mississippi Criminal resources in the HiGainPack and ilxplt ASTWX packages. Neither contained a plain HD model record or any of the 33 matching Firehawk control tables in either byte order. The importer uses the companion TMF for DSP. POD Farm supplies model selection and, specifically for Mississippi Criminal, the six starting values read from its local factory Criminal.l6t. The tested values in converted control order were 63%, 59%, 56%, 53%, 44% and 50%. The six values are the only parameter differences from the neutral Firehawk trial. No POD Farm preset replaces the firmware conversion. Other paired trials use the TMF processing and standard starting controls.

## Reproduce

Run `python -B -m unittest -v test_firehawk_hd test_tmf` with both original HD 2.62 images and Firehawk 1.30 and AMPLIFi TT 2.61 TMFs in Downloads. The POD Farm test also needs the installed catalog and factory tone. Tests create only temporary images and include multi-model export, reopening and editing again, source changes, routing conflicts, saved project reproduction and the wide layout.
