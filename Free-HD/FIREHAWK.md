# Pro X offline trials

**Do not flash.** A valid file and a successful data comparison cannot establish that the hardware boots, routes audio correctly, controls gain safely or accepts the image.

## Evidence

Firehawk FX 1.30 and Firehawk 1500 1.30 produce the same translated parameter data and processing sequence for each of 13 models. The comparison excludes the slot-specific selector. The reference hashes in prox_routes.json match the local DT50 Heavy 30 build inspection. Only hashes and layout information ship with this project. Users supply the source files.

Mississippi Criminal uses 16 Firehawk stages, 68 source settings and 33 response tables with 567 points. The converter adds a channel volume stage matching the response observed in the Pro X preamps. The resulting 5,544 bytes fit 19 of the 30 original full slots on the tested Pro X 2.62 image. Class A-30TB leaves 920 bytes. The normalized record and route digest is 1b175fa8927e349b32561c9f92e6725a97d9b8611c5c42973bd3f56c2164e303.

The other trials are Angel P-Ball, Bomber X-TC, Brit Gain J-900 Dist, Brit JM Pre, Brit Gain J-2000, Brit J-2000 #2, Deity Crunch, Deity Lead, Line 6 Lunatic, Cali Diamond Plate, Line 6 Chunk Chunk and Line 6 Spinal Puppet.

## What the importer changes

The HD target retains its slot ID, original descriptor layout and selector. The importer updates the name and parameter record and writes the serial chain with its end marker into both measured Pro X DSP copies. It leaves the bytes beyond the new terminator unchanged. It checks the original chain fingerprints, rejects shared selectors and conflicting edits, verifies both written copies and compares every unrelated byte in the unpacked image. A recognized prior trial can be replaced again. Use the original Firehawk file to move a converted amp between images. A plain HD record copy cannot transfer its custom processing chain.

The original full-amp descriptor exposes more controls than the six-control trial. How the rack handles additional controls, level calibration, the shorter processing chain, preset recalls and DSP load is unknown. The preamp counterpart is unchanged. There is no change to authorization.

## POD Farm

The detected installation provided 79 catalog names and two 33,968-byte Mississippi Criminal resources in the HiGainPack and ilxplt ASTWX packages. Neither contained a plain HD model record or any of the 33 matching Firehawk control tables in either byte order. The importer uses Firehawk for DSP. POD Farm supplies model selection and, specifically for Mississippi Criminal, the six starting values read from its local factory Criminal.l6t. The tested values in converted control order were 63%, 59%, 56%, 53%, 44% and 50%. The six values are the only parameter differences from the neutral Firehawk trial. No POD Farm preset replaces the firmware conversion. The other 12 choices use Firehawk processing and neutral defaults.

## Reproduce

Run `python -B -m unittest -v test_firehawk_hd` with both original HD 2.62 images and Firehawk 1.30 TMFs in Downloads. The POD Farm test also needs the installed catalog and factory tone. Tests create only temporary images and include multi-model export, reopening and editing again, source changes, routing conflicts, saved project reproduction and the wide layout.
