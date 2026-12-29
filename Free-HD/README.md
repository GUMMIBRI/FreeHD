# Free HD

Run **Free-HD.exe** from the Windows download. Live Editor opens first. Choose **CFW Builder** in the same window to edit firmware. Select **Open firmware** to use the saved names from your POD HD Pro X or HD500X image. The optional local startup-profile.txt names the initial file. It does not identify what is installed on the hardware.

**Free HD does not unlock HD Model Packs.** Free HD can open compatible custom firmware and display the models it contains. Seeing a model in the editor does not mean your POD can use it. All three apps leave existing pack authorizations unchanged.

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

Use **Use this firmware** to carry the profile between tabs. In **Effects & cabs**, drag between two rows on the left to swap compatible slots. Drag a replacement from the right onto a slot on the left to replace it. Both sides of a swap must fit. Restore clears a single pending replacement. Undo in the main window reverses a whole swap. Export saves a new firmware file. **Panel names** compares full and preamp names side by side. **Use matched amp names** corrects known, mismatched labels in the draft after review. Firmware exports are offline experiments. See [references](CREDITS.md).

## Files and build

Choose your own HD Pro X P26 or HD500X P25 main firmware with the 2.62 layout. Compatible custom files can be reopened. Start with **Open firmware** to work on presets, or **CFW Builder → Open target firmware** for a firmware draft. **Fits only** filters replacement records by compatibility. Export is an offline experiment. Do not flash experimental files. No device acceptance or on-screen names have been verified.

Choose **Firehawk / TT** and select a detected file or browse for a TMF. Choose **Full**, **Preamp**, or **Both**. **All** shows every slot and changes only the selected row. **Fits only** filters choices. On a stock Pro X, choose **Both** at 13 for Mississippi Criminal and its preamp at 63. A repack moves amp records within the existing firmware space. Review the count before export. Firehawk FX and 1500 1.30 and AMPLIFi TT 2.61 share 83 experimental amp conversions. Firehawk also lists 29 HD matches sourced from the stock POD image. See [model and test notes](FIREHAWK.md). POD Farm supplies catalog information and selected defaults. This is an offline experiment. Do not flash these conversions.

Use Python 3.11 with Tk on Windows. From this folder, run **Start Free HD.cmd** for the source version or build the portable executable with these commands.

```powershell
python -m pip install pyinstaller==6.22.3
python -m PyInstaller --noconfirm "Free HD.spec"
```

Run `python -B -m unittest discover -v` from this folder. Integration tests need your own P25 and P26 2.62 originals, Firehawk 1.30 files, AMPLIFi TT 2.61, and local installations or samples for the sources being tested. Some tests depend on specific local custom files. These are not distributed. The packaging checks use `--test-studio`, `--self-test` and `--test-import` with the original inputs available. See [third-party notices](../DT-Studio/notices) and [preset format credits](CREDITS.md).
