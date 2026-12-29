# Free HD

Run **Free-HD.exe** from the Windows download. Live Editor opens first. Choose **CFW Builder** in the same window to edit firmware. Select **Open firmware** to use the saved names from your POD HD Pro X or HD500X image. The optional local startup-profile.txt names the initial file. It does not identify what is installed on the hardware.

**Free HD does not unlock HD Model Packs.** Free HD can open compatible custom firmware and display the models it contains. Seeing a model in the editor does not mean your POD can use it. All three apps leave existing pack authorizations unchanged.

## Tone Workshop · Preview 10

Choose **Tone Workshop** in the top bar. You can browse the whole library before opening a target. Search by name or choose **Amps**, **Preamps**, **Effects** or **Cabs**. Click any column heading to sort. Click it again to reverse the order. Size sorts by bytes, using the smaller end of a range first. Unknown sizes stay at the bottom.

Each model has one row per type. **Devices** lists the families that supplied data. A **+** count means more families are listed in **Details**. Double-click a model or choose **Details** to see distinct copies, including cabinet and mic options. Identical model data from multiple devices shares one entry. Same-sized copies with different contents stay separate. Choose **Select copy** to use a particular one.

- **+ Add files** adds supported HD, Firehawk, AMPLIFi TT, Vetta, DT and PODxt images to the local collection. Import a supported TMF before the Vetta files. DT sources preserve all 30 Normal and 30 Low Volume records. PODxt 3.01 images are archived only.
- **Scan installed** indexes local POD Farm and GearBox resources and reads PODxt, Bass PODxt and HD147 model lists from a supported Line 6 Edit installation.
- **Native HD** uses a local HD record. **HD match** uses a corresponding HD model from your stock source. **Experimental** identifies a Pro X conversion that still needs hardware testing. **Saved data** means a record is available for study without a working HD conversion.
- Gray **Catalog only** rows have names without model data in the selected sources. Gray **Read only** rows have an HD record that cannot be assigned independently. You can inspect either in **Details**. Name-only sources do not count as copies. If another source supplies a usable copy, the combined row stays active. Check **Hide unsupported** to see only HD donors and experimental conversions. This setting lasts for the current editor session. Choose **Fits target** to require an available slot in the current draft. Choosing a catalog, read-only or saved-data filter clears the checkbox.
- Open a target in CFW Builder and choose **Fits target** under **All formats**. Pick a copy and a destination, then **Replace in draft**. Each action edits one slot. Use **Undo** or **Check firmware** before exporting. Identical slot copies are excluded. Exports still have to pass the full checks.
- Mark a copy **Liked**, **Played**, **Silent** or **Cut out**. Results stay in your local Library. **Export CSV** keeps detailed source records and identifiers for the filtered list. Keep the Library folder when updating. Browsing and editing drafts leave the device untouched.

## Live Editor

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

**Live USB** opens a separate local Line 6 Edit session with model names from the selected firmware. Save a preset here and open it there for hardware transfer. The grid does not stream edits to the POD. **MIDI** sends messages only when you select an output and press Send. No MIDI confirmation or device-side readback is implied.

## CFW Builder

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

## Files and build

Choose your own HD Pro X P26 or HD500X P25 main firmware with the 2.62 layout. Compatible custom files can be reopened. Start with **Open firmware** to work on presets, or **CFW Builder → Open target firmware** for a firmware draft. **Fits only** filters replacement records by compatibility. Export is an offline experiment. Do not flash experimental files. No device acceptance or on-screen names have been verified.

Choose **Vetta / TMF** and select a detected file or browse for a TMF. Choose **Full**, **Preamp**, or **Both**. **All** shows every slot and changes only the selected row. **Fits only** filters choices. On a stock Pro X, choose **Both** at 13 for Mississippi Criminal and its preamp at 63. A repack moves amp records within the existing firmware space. Review the count before export. Firehawk FX and 1500 1.30 and AMPLIFi TT 2.61 share 83 experimental amp conversions. Firehawk also lists 29 HD matches sourced from the stock POD image. See [model and test notes](FIREHAWK.md). POD Farm supplies catalog information and selected defaults. This is an offline experiment. Do not flash these conversions.

Use Python 3.11 with Tk on Windows. From this folder, run **Start Free HD.cmd** for the source version or build the portable executable with these commands.

```powershell
python -m pip install pyinstaller==6.22.3
python -m PyInstaller --noconfirm "Free HD.spec"
```

Run `python -B -m unittest discover -v` from this folder. Integration tests need your own P25 and P26 2.62 originals, Firehawk 1.30 files, AMPLIFi TT 2.61, and local installations or samples for the sources being tested. Some tests depend on specific local custom files. These are not distributed. The packaging checks use `--test-studio`, `--self-test`, `--test-vetta` and `--test-import` with the original inputs available. See [third-party notices](../DT-Studio/notices) and [preset format credits](CREDITS.md).
