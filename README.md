# Free HD | Line 6 POD HD Pro X, HD500X, DT25 and DT50 editor

Edit POD HD presets and build HD or DT firmware in one Windows app. For DT25 and DT50, open **CFW Builder → DT** and choose **DT Live** to edit voices. The older standalone apps are still available below.

[Community field guide](docs/field-guide.md) · [Amp, preamp, effects and cab list](docs/models.md) · [Emulator coverage worksheet](docs/p26-coverage.csv) · [llms.txt](llms.txt)

Find compatible Firehawk and AMPLIFi TT sources, compare Normal and Low Volume voices, and learn how Free HD handles Neural Amp Modeler (NAM) captures. The guides describe the source tree. Check the release notes for features in each download.

<img width="1814" height="1272" alt="Free HD Windows editor workspace" src="https://github.com/user-attachments/assets/fb311462-d3a9-466b-81cb-3f83f1ed21e6" />

**Free HD does not unlock HD Model Packs.** Free HD can open compatible custom firmware and display the models it contains. Seeing a model in the editor does not mean your POD can use it. All three apps leave existing pack authorizations unchanged.

| Download for Windows x64 | Start here if you want to… |
| --- | --- |
| [**Free HD 0.5.1 Preview**](https://github.com/GUMMIBRI/FreeHD/releases/download/v0.5.1-preview.1/Free-HD.exe) | Edit HD presets, build HD or DT firmware, and browse your local Tone Library. |
| [**DT Live 0.4.0**](https://github.com/GUMMIBRI/FreeHD/releases/download/v0.4.0-preview.10/DT-Live.exe) | See both DT banks, edit voices over MIDI, or recall your saved EQ. |
| [**DT CFW Builder 0.4.0**](https://github.com/GUMMIBRI/FreeHD/releases/download/v0.4.0-preview.10/DT-CFW-Builder.exe) | Choose DT models, prepare voice assignments and export a firmware file with its model list. |

[Release notes](https://github.com/GUMMIBRI/FreeHD/releases/tag/v0.5.1-preview.1) · [SHA-256 checksums](https://github.com/GUMMIBRI/FreeHD/releases/download/v0.5.1-preview.1/SHA256SUMS.txt) · [Support GUMMIBRI on Ko-fi](https://ko-fi.com/gummibri)

**Experimental preview.** You supply your own files. No firmware, model payloads, third-party editors or personal presets are included. These unsigned apps run without installing Python. Hardware acceptance, on-device labels and audio have not been verified for this release. Keep your originals. Do not flash experimental exports.

## Start with 0.5.1

- **Using Monkey, HD Edit, or ASIO?** Keep the Line 6 driver. You can edit files offline and save presets with Free HD. The installer for the experimental USB driver is excluded.
- **Already using WinUSB on a Pro X?** Open the matching HD firmware. Click **Receive POD** in Live Editor to display the active setlist, slot, amp and effects. **Back to local setlist** brings back your draft. **Follow POD** listens for changes and pauses when you edit. Preset reads no longer run on a timer. USB edits stay on the computer.
- **Building a bank?** Pick **HD** for Pro X or HD500X and try **Auto-place amps** to preview compatible slots. Pick **DT** for DT25 or DT50. **Fi** adds Firehawk and AMPLIFi sources to the library.
- **Working with NAM?** The preview includes the library and offline level tools. The PC plug-in, external SHARC tools and native DT50 NAM export are outside this Windows download. See the [source build notes](Free-HD/README.md#building-on-windows).

One Pro X returned a live preset during development. The new Follow behavior has only been tested with simulated USB traffic. See the [USB guide](Free-HD/README.md#free-hd-usb-preview) before testing.

## Tone Library

Open **Tone Library** to browse amps, preamps, cabs and effects from your files. Identical copies share one entry. **Details** shows which devices supplied each version. Click a column to sort by name, size or device family.

1. Open your target firmware in **CFW Builder** and add your source files.
2. In **Tone Library**, check **Hide unsupported** and choose **Fits target** to find candidates for your draft.
3. Choose a copy and a slot, then select **Replace in draft**. Use **Check firmware** before saving a separate copy. Keep your existing Library folder when updating.

**Experimental** conversions can sound different or distort, especially preamps. **Catalog only** means the editor has a name without usable model data. The local audio measurement prototype is excluded from this release. [Workshop guide](Free-HD/README.md)

## Pro X editing

- **HD Pro X 2.62 imports** use six controls and fit the processing chain to the destination. The editor uses a matching native route for HD147 Insane, Chunk Chunk and Line 6 Recto. It accounts for the extra space other conversions need.
- **Try Mississippi Criminal offline.** Open your Pro X image, select **Full** and slot **19**, then load a supported Firehawk or AMPLIFi TT file under **Vetta / TMF**. Select Mississippi Criminal and replace the amp. Check the draft before exporting a new file.
- **Panel names** previews the two amp names with the font from your firmware. **Check firmware** verifies all 15 sections and both controller copies on supported Pro X images.
- **Save repaired copy** appears under **Check firmware** for eligible older exports with stale checksums. It keeps the original. No firmware download is needed from this project.

A hardware tester heard Mississippi Criminal, HD147 Insane, Chunk Chunk and Line 6 Recto on a Pro X using experimental development images. We compared 23 rebuilt model records with the listening build offline. Other combinations, preamps and device stability remain experimental.

## Preview 4 features

- **Check firmware** opens a temporary copy of your draft in the Live Editor reader. Review full amps, preamps, matched names, duplicate records and embedded preset references. Double-click a row to edit that slot.
- **All models** groups matching copies across your local library. Filter by family, style or size. Open a target to add it automatically, or use **+ Add to library** to import sources.
- **Vetta / TMF** accepts Vetta HD and Combo 2.50 with a compatible Firehawk or AMPLIFi TT template. Two Vetta variants are experimental approximations. HD147 uses catalog matches.
- **Restore stock** uses your original 2.62 image for supported slots. **Discard edit** removes a pending edit.
- Save over an existing export, project, preset or setlist with one confirmation. **Use this firmware** reuses an unchanged export in Live Editor.

## Also included from Preview 3

* **Pair an amp and its preamp.** Choose **Both** to change a matched pair in one step. **Undo** restores both. **Full** or **Preamp** changes just one side. **All** shows the complete list and edits the selected row.
* **Find Firehawk and AMPLIFi TT amps.** In CFW Builder, select **Vetta / TMF** to see detected files or browse for your own. The Pro X importer supports 83 shared legacy amp entries. Another 29 Firehawk entries use matching models from a stock POD image.
* **See the saved setlist names.** Live Editor reads the eight default names in the firmware, including L6LINK <-> DT, User 1 and User 2. Open a bundle to use the names you saved on your POD.

[Read the Pro X compatibility and storage notes](Free-HD/FIREHAWK.md) before experimenting. Some preamp changes move several model records. The preview shows how many. The separate DT downloads are from Preview 10.

## Free HD · Live Editor

Follow the signal from input to output through two amp paths. Drag an effect to a path, or choose **+ FX Loop** to place a send and return. **Remove** puts a pedal or cabinet into the session tray. Select the destination slot, even in another preset, and choose the item from the tray. Use **Save preset** or **Save setlist** to keep the result.

![Free HD showing the signal chain, amp controls and setlist](screenshots/hd-live.png)

## Free HD · CFW Builder

Open a target file on the **CFW Builder** tab. Choose a slot on the left. **All** shows 91 positions on supported 2.62 images. Choose **+ Add to library** to bring in another source, then drag a compatible replacement from the right. **Effects & cabs** supports compatible replacements and swaps. **Check firmware** reviews the draft. **Export firmware** saves an offline file and a report.

![HD Pro X firmware builder showing target slots and donor models](screenshots/hd-builder.jpg)

## DT Live · Normal and Low Volume

Compare all 30 Normal positions with all 30 Low Volume positions. Names come from your selected file. MIDI reports slot numbers. The screenshot shows one custom setup, so your own model names can differ.

![DT Live comparing both model banks with voice assignments](screenshots/dt-models.png)

## DT Live · Voice controls

Pick a voice in either row to see the amp, EQ, power and reverb controls. Confirm your selection before sending changes. A remembered profile can display names even while disconnected.

![DT Live with two rows of voices and power, EQ and reverb controls](screenshots/dt-live.png)

## Use the apps together

1. In DT CFW Builder, export a DT bank. Keep the accompanying `.models.json` file with it.
2. In DT Live, open the matching DT firmware and choose **Models 30 + 30 → Load labels**. The app checks the bank and all 60 model fingerprints before filling unknown labels.
3. In Free HD, choose **DT models 30+30 → Open DT file** to view that list alongside a POD project. **Use this list** remembers a local reference. It does not detect or change what is installed on an amp.

Free HD works with the HD Pro X and HD500X 2.62 layouts. Its grid edits local files. For POD transfers with the Line 6 driver, save your file and open it separately in Line 6 Edit. DT Studio targets DT25 and DT50 firmware 2.00. DT Live can send real MIDI edits when connected.

## Guides and source

- [Free HD guide and Windows build](Free-HD/README.md) · [Firehawk and AMPLIFi TT guide](Free-HD/FIREHAWK.md) · [Credits](Free-HD/CREDITS.md)
- [DT Studio guide and Windows builds](DT-Studio/README.md) · [Third-party notices](DT-Studio/notices)

Independent community project. Line 6 and other product names belong to their respective owners.
