# Free HD

Run **Free-HD.exe** from the Windows download. Live Editor opens first. Choose **CFW Builder** in the same window to edit firmware. Select **Open firmware** to use the saved names from your POD HD Pro X or HD500X image. The optional local startup-profile.txt names the initial file. It does not identify what is installed on the hardware.

**Free HD does not unlock HD Model Packs.** Free HD can open compatible custom firmware and display the models it contains. Seeing a model in the editor does not mean your POD can use it. All three apps leave existing pack authorizations unchanged.

## Tone Library

Choose **Tone Library → NAM** to see the A2 Lite versions shared with the DT builder. **+ Add files** imports multiple compatible 48 kHz captures at noon. If you already calibrated that capture, reimporting keeps your settings. **+ NAM** lets you edit levels and knob references. Choose **NAM Lab** to save another reference setting or export a simulation file. Both save actions keep the model in the shared local library.

To recover an older **.fhmodel**, include its original **.nam** in the selection if the capture is missing from the saved collection and Favorites. Free HD checks that the capture reproduces the file byte for byte. The library stores captures and settings in Documents/DT Studio/Tone Library/NAM. DT50 Head Heavy 30 can use converted models. The PC NAM Slot reads original captures. These entries cannot be assigned to HD firmware slots.

Choose **Tone Library** in the top bar. You can browse the whole library before opening a target. Search by name or choose **Amps**, **Preamps**, **Effects** or **Cabs**. Click any column heading to sort. Click it again to reverse the order. Size sorts by bytes, using the smaller end of a range first. Unknown sizes stay at the bottom.

Each model has one row per type. **Devices** lists the families that supplied data. A **+** count means more families are listed in **Details**. Double-click a model or choose **Details** to see distinct copies, including cabinet and mic options. Identical model data from multiple devices shares one entry. Same-sized copies with different contents stay separate. Choose **Select copy** to use a particular one.

- **+ Add files** adds supported HD, Firehawk, AMPLIFi TT, Vetta, DT and PODxt images to the local collection. Import a supported TMF before the Vetta files. DT sources preserve all 30 Normal and 30 Low Volume records. PODxt 3.01 images are archived only.
- **Scan installed** indexes local POD Farm and GearBox resources and reads PODxt, Bass PODxt and HD147 model lists from a supported Line 6 Edit installation.
- **Native HD** uses a local HD record. **HD match** uses a corresponding HD model from your stock source. **Experimental** identifies a Pro X conversion that still needs hardware testing. **Saved data** means a record is available for study without a working HD conversion.
- Gray **Catalog only** rows have names without model data in the selected sources. Gray **Read only** rows have an HD record that cannot be assigned independently. You can inspect either in **Details**. Name-only sources do not count as copies. If another source supplies a usable copy, the combined row stays active. When HD donors or experimental conversions are present, **Hide unsupported** starts checked. Clear it to show the full archive. This setting lasts for the current editor session. Choose **Fits target** to require an available slot in the current draft. Choosing a catalog, read-only or saved-data filter clears the checkbox.
- Open a target in CFW Builder and choose **Fits target** under **All formats**. Pick a copy and a destination, then **Replace in draft**. Each action edits one slot. Use **Undo** or **Check firmware** before exporting. Identical slot copies are excluded. Exports still have to pass the full checks.
- Mark a copy **Liked**, **Played**, **Silent** or **Cut out**. Results stay in your local Library. **Export CSV** keeps detailed source records and identifiers for the filtered list. Keep the Library folder when updating. Browsing and editing drafts leave the device untouched.

## Live Editor

**Stock** uses Free HD's own drawings. **Imported** looks for the local POD HD Pro X Edit or HD500X Edit 2.27 artwork. To choose a different source, select a loaded amp, cab or pedal, then **… → Source**. You can select an installed folder, its `res` folder, `App.imb` or a supported installer. If nothing is installed, click **Imported** to choose a source.

Imported pictures are suggestions based on the current model name. The same picture can represent a full amp and its preamp. A few models, including Mississippi Criminal, can use local GearBox faceplates when HD Edit artwork is enabled. Unmatched models keep the Free HD drawings. Click **…** to change a picture or return to **Automatic**. **Use stock** changes only that model. Picture choices are local preferences and do not affect patches or audio.

### Add from an installer

Choose **Tone Library → Add files** or **CFW Builder → Add to library**. Pick an installer or ZIP from a source you trust. Free HD reads selected resources without installing or launching the vendor software. Installer, 7z and MSI inspection needs 7-Zip in its default Windows installation folder. ZIP support is built in.

* **HD Edit 2.27** supplies pictures. The Windows Pro X and HD500X installers were both tested. Keep the selected source available. Free HD reads it locally and does not bundle its pictures.
* **POD Farm and GearBox** support is experimental. The importer reads accessible .astwx and .ast packages, including model records for Tone Library. The tests used ZIPs containing installed resources. Nested and proprietary installers may require the installed folder instead. Archive records do not imply an available HD conversion.
* An installer cannot serve as target firmware. Open a matching PHF for the actual model names and slot assignments.

Follow the signal from **IN** through **SPLIT**, the two amp and cab paths, and **MIX** to **OUT**. A plus sign marks an empty slot. Click it and choose an effect. All available amp knobs appear in a single row.

* Drag a pedal onto another pedal to reorder it. Drop onto an amp to place it before that amp, or onto its cab to place it after the amp. The six path buttons also work by click or drop.
* **+ FX Loop** lets you choose a slot. Replacing an occupied slot keeps the outgoing pedal in the FX tray. The loop appears as **SEND / RTN**. When a loop is already present the same button locates it. The editor allows one loop per preset.
* Drag a pedal or cab to **Remove** to put it in the tray. **Keep a copy** leaves it in place too. Choose another slot or preset and open **FX tray** or **Cab tray**. Select a saved item or **Copy from saved preset**. The last 64 distinct blocks stay available until you change firmware or close the app. Use **Save preset** to keep a source for later. A saved preset contains slot numbers, so use the matching firmware for correct model names.
* Drag one cab onto the other or select **Swap cabs** to exchange them with their mic and early reflection settings. Cabinet slots stay on the two amp paths. **Undo** reverses the last change to a preset.
* **DT models 30+30** opens a local reference for Normal and Low Volume. Open a DT 2.00 VAF or a model list from DT Studio 0.4.0 and choose **Use this list** to remember it. The selection cannot tell which firmware is currently installed or change the POD or DT.

Select Amp A or Amp B in the grid. Use **Full amp** or **Preamp** beside the model menu. Each path is independent. Switching types carries the shared controls across if a single matching name is available. For a missing or ambiguous match, choose a model manually. The active block stays unchanged until you do. Undo restores the last edit.

Check **All cabs off** to bypass both cabs across all presets and setlists saved in this session. Both cabinet blocks show BYPASS. Clear the switch to restore the cab choices held in memory. A bypassed file saves No Cab on both paths. Keep the original if you want the cabs later. The switch starts unchecked on restart. It does not change the firmware, external Line 6 Edit session or POD hardware.

The setlist selector reads the eight default names from the opened firmware. For example, on the HD Pro X, L6LINK <-> DT starts with One Coil Brit and User 1 and User 2 start with New Tone. Open a recent bundle to see the names and presets saved from your own device. Free HD preserves the setlist name on export. The firmware file does not contain your live changes.

**Open presets** reads a single preset, a setlist or a bundle. **Import into slot** replaces only the selected preset. **Save preset** writes a new single file. **Save setlist** writes the selected group of 64. Each export is verified offline. Drag FX to reorder them, or select one to choose its path. DT settings apply separately to Amp A and B.

### Free HD USB preview

Keep the Line 6 driver if you need Monkey, HD Edit or POD audio. The experimental USB reader needs an HD Pro X already bound to WinUSB. This preview includes no driver installer. The editor can check Windows for a device without opening a USB session. An amber **USB ready** means WinUSB is available. A green dot records a successful read.

1. Open the matching Pro X firmware so model IDs use the correct names.
2. In Live Editor, choose **Receive POD** for a single snapshot. The editor checks two matching reads and displays the received preset separately, including the actual setlist and address.
3. Choose **Save preset** to keep a local copy. **Back to local setlist** returns to your previous slot and undo history. No preset is sent to the POD.
4. Optional **Follow POD** listens for device notifications and refreshes after a burst of changes. It starts off and pauses when you edit. If a device sends no notification, use **Refresh POD**. Stop Follow if the device stalls.

**USB** opens diagnostics and pauses Follow. **Check USB** checks Windows device information. **Read POD** takes a snapshot. Use **Show in Live** to see it in the main editor.

Use **Save capture** for a private local .gbci file or **Open capture** to review one offline. The USB panel's **Save preset** creates a Pro X .pxe directly from two matching recorded reads. This works without loading firmware. It keeps the captured cabs, ignores the editor's All cabs off switch and leaves the current draft alone. A Pro X preset stores model numbers. It needs the corresponding firmware on the POD to reproduce those sounds.

Open the matching Pro X firmware for **Compare**. The local column shows the draft before export. The capture column shows the recorded preset. Clear **Differences only** to see matching settings. Other data flags changes outside the comparable controls, including settings belonging to different models. Identical preset data compares the 4,096 preset bytes only. It cannot establish which firmware is installed. **Copy to local slot** asks before replacing the editor slot and clearing any local DT MIDI choices for that slot. Use Undo to restore the previous draft. One Pro X returned a snapshot in a development build. The new Follow behavior has been verified with simulated events only.

The Line 6 driver blocks this direct transport. Binding an entire device to WinUSB can remove ASIO, HD Edit and updater access. There is no automatic setup. Use the original Line 6 driver for the vendor applications. **POD MIDI** provides the external MIDI workflow. **MIDI** sends messages only on request.

Optional Linux capture with Python 3.10+, PyUSB and libusb on a separate host uses `python3 capture_prox_linux.py --read new.gbci`. It needs a configured POD with an available control interface and USB permissions. It stops if a kernel driver owns that interface. The adapter and protocol have been tested with simulated traffic only.

USB interoperability references include the [Linux POD HD driver](https://github.com/torvalds/linux/blob/master/sound/usb/line6/podhd.c), [baltitenger's Pro X project](https://github.com/baltitenger/l6-podhdprox) and [Microsoft's WinUSB APIs](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/using-winusb-api-to-communicate-with-a-usb-device).

## CFW Builder

### Auto-place amps

1. Open the target firmware, add your model sources, then choose **Auto-place amps**. Choose **Full amps**, **Amp + preamp** or **Preamps**. Each mode makes one batch. You can run another batch on the same draft.
2. Click your must-haves first. Use **Find** or the style filter and **Add shown** to fill out the selection. The bulk button adds one version per new name. Choose different versions by hand if you want to compare them. **Here** means a matching model is already present. Click it to keep that slot.
3. In the right column, **Yes** allows replacement and **Keep** reserves the slot. **Stock only** starts with recognizable unchanged models. **All** also allows replacement of custom sounds. Existing draft edits stay locked and shared or unknown destinations are omitted. Space is displayed in bytes.
4. Choose **Preview placement**. Free HD compares slot sizes, control layouts and available processing chains. The matching step favors fitting more requests, then earlier choices, then efficient use of space. The final batch must also pass the existing in-memory firmware build checks. Interdependent routing and storage constraints can require a smaller batch. Click any result for details, especially skipped models.
5. **Apply to draft** makes one undoable change. **Back** lets you change the selection. **Cancel** leaves the draft alone. Use **Save project** or **Export firmware** separately when ready.

**Allow preamp repacking** lets the existing Pro X writer reclaim verified space in the amp section. A record can move in storage without changing its slot number. The preview lists these moves. Turn this off to require fixed allocations. Model pairs always stay together. Preamp conversions are experimental and some exhibit ringing or clipping. Passing the offline checks does not establish device acceptance, audio quality, real-time DSP limits or which models your hardware can use.

## Check a firmware file or draft

In **CFW Builder**, open your target and click **Check firmware**. Free HD reads the current file or assembles your draft in a temporary folder and opens it with the Live Editor reader. The check leaves the target and draft unchanged. Double-click a row to edit the slot.

* **Pair** lists full or preamp slots with the same base name. Multiple candidates require manual selection. **Unpaired** includes full-only models and preamps whose original full amp was replaced.
* **Duplicates** shows every member of a group with matching model data. Each slot keeps its own ID. Changing one can affect presets that use it. A duplicate does not guarantee that a particular replacement fits.
* **Presets** counts embedded presets referencing the slot on either path, including bypassed paths. To check your own saved presets, use **Model map** and open a preset, setlist or bundle.
* **Check labels** lists unrecognized data, ambiguous IDs and naming discrepancies. **Panel names** can suggest corrections for known records. A label match does not establish hardware compatibility or sound.

Choose **Restore stock** for a supported slot after adding an original 2.62 image for your target. **Discard edit** returns a draft slot to its state when opened. After export, choose **Use this firmware** to open the saved result in Live Editor. Free HD checks that the draft and the exported bytes still match before reusing the file.

### Checking an HD Pro X 2.62 export

Open the exported PHF and choose **Check firmware**. Look for **15/15 section checks** and **2/2 controller checks**. These verify the contents of the file. Only a hardware test can establish whether the POD installed and runs it.

An edited export updates checksums in the audio sections it changes. Saving an unchanged file preserves its exact bytes, including any old mismatches. For an older editor export, open the file with no pending edits and choose **Check firmware → Save repaired copy**. Choose a new .phf filename and reopen the copy to verify it. The button appears only for a recognized Pro X layout with errors confined to the two controller sections and the model section. The repair updates additive checksums without replacing models or presets. It cannot distinguish stale sums from corrupt content. Use only a known export and keep your original. If other sections fail, rebuild from your original 2.62 image. The companion JSON report lists the results under `internal_checks`.

### HD Pro X Amp Edit display

For a recognized Pro X 2.62 image, **CFW Builder → Panel names → Amps** shows two LCD strips. Select a row to compare the full amp with the preamp that originally shared its position. The slots can now hold different models. The preview draws the proposed names with the compact font from your own firmware. The preset title and the names in an external editor are separate.

When a recognized model has an outdated label, export offers to correct it, keep it, or cancel. Use **Panel names** to review all suggested corrections first. **Undo** reverses a correction in your draft. Free HD leaves unknown records alone. For supported Pro X images the export report includes `amp_edit_lcd` with measured text widths by model ID and any unverified IDs. This check reads back the actual exported file contents. It does not establish which image the hardware installed, which slot is selected, or whether the device is running it.

### Keep your amps with Free HD

Choose **Add to library** to import one or more firmware files. Opening a target from Live Editor or CFW Builder saves a local copy too. **My firmware** reopens saved POD targets by name. The short identifier distinguishes different edits with the same filename. Save a project separately to keep a draft.

**Restore stock** puts the factory model back in a selected slot using a stock image for the same POD. **Discard edit** returns to the opened file. On a Pro X, a recognized previous conversion may require restoring both copies of the original processing chain. If another slot still uses the converted sound, the builder checks for an unused chain and records the relocation in the export report. Keep this experimental operation offline.

When a file adds no new playable models, the library keeps your search, sort, genre, slot and selection in place. Both Firehawk 1.30 images share one catalog. Names with identical processing are grouped in All models. Select the family to browse every named catalog entry.

Select **All models** in the source list to browse the selected amp type across your library. Filter by **HD models**, **Firehawk / AMPLIFi**, **Vetta / HD147**, or **POD Farm**. HD models prefers a stock HD Pro X or HD500X bank when available. Without a stock copy it shows the open bank. HD300 and DT firmware cannot yet supply amp records here. HD147 entries use catalog matches, with no direct ROM import. Individual custom files stay under **My firmware → Saved builds** and contribute their models to All models. Identical processing data and settings share a row. Select a row to see which sources contain it. Different versions can share a name. The **HD** or **TMF** suffix distinguishes native POD models from conversions. Search also checks source names and known aliases. Choose a family and select **Source order** to see the catalog order.

Firmware exports, projects, presets and setlists can replace existing files. Select the existing filename and confirm once. A firmware export lists the firmware and its companion JSON report together if both exist. Cancel leaves them unchanged. Saving over your open firmware reloads the saved image for the next edit. Keep a separate original and save outside the managed **Library** folder.

**Genre** uses suggested styles based on model names. **Sort** groups by genre or orders by name or record size. **Smallest first** and **Largest first** show parameter bytes. DSP usage and processing chain capacity are separate constraints. **Fits only** checks the selected destination.

**Vetta / TMF** accepts Vetta HD and Combo 2.50 firmware in SYX format. Supply Firehawk FX or 1500 1.30 or AMPLIFi TT 2.61 as a processing template. Free HD checks the library and local firmware locations. Both Vetta files have the same amp bank, so either file is sufficient.

* **Vetta Brit J-800** applies the Vetta grid and a derived drive response to the matching Plexi Jump Lead processing layout.
* **Vetta Cali Diamond Plate** applies the three differing Vetta grid values to the Cali Diamond Plate template.
* The remaining 77 entries use matching TMF models. These are catalog matches. Fixed settings, channel volume and DSP processing come from the template or POD conversion. The two variants are experimental approximations. No device or audio verification has been performed. Keep exports offline.

Keep the **Library** folder beside the executable when moving Free HD. The folder includes your local firmware copies. Keep it private and back it up separately. Delete neither the files inside **Sources** nor individual model records if you want saved projects to remain usable.

Use **Use this firmware** to carry the profile between tabs. In **Effects & cabs**, drag between two rows on the left to swap compatible slots. Drag a replacement from the right onto a slot on the left to replace it. Both sides of a swap must fit. Restore clears a single pending replacement. Undo in the main window reverses a whole swap. Export saves the firmware and a matching report. **Panel names** compares full and preamp names side by side. **Use matched amp names** corrects known, mismatched labels in the draft after review. Firmware exports are offline experiments. See [references](CREDITS.md).

## DT power and voices

Select **Amp A** or **Amp B** in Live Editor. The first DT row edits the POD preset. Topology sets negative feedback (I Tight, II Loose, III Zero NFB, IV Resonant). Class and tube mode stay independent. Free HD USB shows these values from a preset capture. They do not confirm the physical DT's current state.

The MIDI row chooses a DT memory from A I through B IV. Either POD path can target either DT channel. Voice Off leaves recall disabled. Keep skips an individual setting. The DT50 adds 12AX7 boost (Normal volume mode only), phase inverter B+ voltage and feedback capacitor X/Y. Set all three to Keep for a DT25.

Save preset or setlist to keep MIDI choices in an adjacent .dt.json file. Keep the files together. Free HD checks the exact preset or setlist before loading its companion. The POD does not read the companion or recall those choices automatically. Importing a different preset clears unmatched MIDI choices. Undo restores them.

**DT MIDI** requires two MIDI cables directly to the DT running 2.00. Keep the amp in standby with Master down. Choose Scan ports, select the adapter input and output, then Read DT. Recall voice switches memory only. Apply power settings checks identity and the active voice again, sends to that channel, then checks the response. Changes can persist on the DT. An incomplete read after sending may mean some changes took effect. Check before retrying. This workflow has been tested with simulated replies only. See the [Line 6 MIDI guide](https://line6.com/media/dt50/DT_MIDIGuide_v2_0_RevA_English.pdf).

## Files and build

Choose your own HD Pro X P26 or HD500X P25 main firmware with the 2.62 layout. Compatible custom files can be reopened. Start with **Open firmware** to work on presets, or **CFW Builder → Open target firmware** for a firmware draft. **Fits only** filters replacement records by compatibility. Export is an offline experiment. Do not flash experimental files. No device acceptance or on-screen names have been verified.

Choose **Vetta / TMF** and select a detected file or browse for a TMF. Choose **Full**, **Preamp**, or **Both**. **All** shows every slot and changes only the selected row. **Fits only** filters choices. On a stock Pro X, choose **Both** at 13 for Mississippi Criminal and its preamp at 63. A repack moves amp records within the existing firmware space. Review the count before export. Firehawk FX and 1500 1.30 and AMPLIFi TT 2.61 share 83 experimental amp conversions. Firehawk also lists 29 HD matches sourced from the stock POD image. See [model and test notes](FIREHAWK.md). POD Farm supplies catalog information and selected defaults. This is an offline experiment. Do not flash these conversions.

## Building on Windows

Use Python 3.11 with Tk and an x64 Visual Studio developer shell with MSVC. Start in the Free-HD directory. Build the offline level meter before packaging. Run **Start Free HD.cmd** for the source version.

```powershell
python -m pip install pyinstaller==6.22.3 pillow==13.0.0 python-rtmidi==1.5.8
.\nam_slot\probe.cmd
python -m PyInstaller --noconfirm "Free HD.spec"
```

The optional experimental DT50 Head NAM export uses [nocaseguy/hx-stomp-nam](https://github.com/nocaseguy/hx-stomp-nam/tree/5b4388bebaa836b6b0b78805409818898ede46cd) under its [GPLv3 license](https://github.com/nocaseguy/hx-stomp-nam/blob/5b4388bebaa836b6b0b78805409818898ede46cd/LICENSE). For a local research build set the environment variable `FREEHD_NAM_ROOT` to your trusted checkout before launching the Python source or running PyInstaller. This loads its assembler and A2 source. Only the specific Heavy 30 v1 DT50 Head layout is recognized. No base image or capture is supplied. Leave the variable unset to reproduce the public preview. The NAM Slot plug-in and Tone Match hardware experiments are separate from this package.

Run `python -B -m unittest discover -v` from this folder. Integration tests need your own P25 and P26 2.62 originals, Firehawk 1.30 files, AMPLIFi TT 2.61, and local installations or samples for the sources being tested. Some tests depend on specific local custom files. These are not distributed. The packaging checks use `--test-studio`, `--self-test`, `--test-vetta` and `--test-import` with the original inputs available. See [third-party notices](../DT-Studio/notices) and [preset format credits](CREDITS.md).
