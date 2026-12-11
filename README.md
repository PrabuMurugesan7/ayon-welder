# AYON Welder

Windows integration for Welder 0.3.2 / PFX Build 003. The addon registers
the `welder` host, advertises `.weld` workfiles, honors AYON's explicit or
last-workfile launch choice, and displays the launch context in Welder's AYON
menu. Use **AYON → Workfiles…** to open AYON's standard tool for the live
document. A new comp uses AYON's resolution, pixel aspect, FPS, and frame
range with handles when the task provides those attributes.

Use **AYON → Loader…** to load published images, sequences, and clips
as Read nodes. **AYON → Scene Inventory…** lists those nodes and can
update, switch, or remove them. The AYON representation link is stored
on the Read node and saved in the `.weld` file.

For a compatible published model, cache, or animation, choose **Load Geo**
in Loader. It creates a ReadGeo node with the same Scene Inventory support.
OBJ loads natively. Alembic, USD, FBX, and glTF use Welder's Blender import
backend and require Blender to be available to Welder.

## Publish a workfile

Save the comp with **AYON → Workfiles…**, then open **AYON → Publish…**.
Publisher collects the current `.weld` as a Workfile product. Validation
checks the source path. Publishing saves the active document and stages
a copy for AYON's standard publish integration. Publisher options are
kept for the current dialog session.

## Create and publish outputs

Use **AYON → Create…** to add **Render (write)**, **Prerender (write)**,
or **Image (write)**. Each creates a Group containing an Input, any configured
preceding nodes, a Write, and an Output. The Group can connect to the selected
node. Its Python buttons run **Render Local** and toggle **Read From Rendered**.
Image uses one frame. Publish renders enabled outputs locally to AYON staging.

In project settings, open **Welder → Create** to set per-creator defaults.
**Default variants** controls the ordered variant suggestions in Publisher
for Render, Prerender, and Image.
Under **Preceding nodes**, add each node's name, Welder node class, and knobs
as a JSON object. For example, add a `Reformat` with
`{"resize":"fit","center":true}`. Nodes run in list order. An optional
incoming dependency connects to an earlier node by its configured name.
Existing standalone managed Writes remain publishable.

Under **Knobs**, edit the preset rows or add a native Welder knob name, value type,
and expected value. AYON applies those values to new Writes and checks new and
existing managed Writes against them during publish. For example, use Boolean `true` for `autocrop`, Text `half`
for `datatype`, or Color `[1, 0, 0, 1]` for `tile_color`.
Write paths and frame-range controls are managed by the addon.

Write directories follow **Core → Tools → Publish → Custom Staging
Directory Profiles**, including product name filters. The selected profile
references a staging template in Project Anatomy. If none matches, the
Write path uses `renders/welder/<product>` under the AYON task work
directory. Publisher updates managed Write paths from the previous local
`ay_tmp_*` fallback when it collects the comp.

**Generate reviewable** is enabled by default on each output in Publisher.
Welder applies the Rec.709 display transform from the comp's OCIO working
space, encodes a separate H.264 MOV with AYON's FFmpeg, and tags it
`webreview` for AYON Core to upload. For ACEScg comps the default is
**Rec.1886 Rec.709 - Display / ACES 2.0 - SDR 100 nits (Rec.709)**.
If the comp uses a different OCIO config, set the corresponding display
and view under **Welder → Publish**. Core's review upload integrator must
be enabled. The primary render uses the original Write node settings.

**Welder → Publish** controls the shot settings, render resolution, and
proxy-mode validation. Workfile shot attributes use task values with folder
values as fallback. Add `prerender` or another product type under **Skip
validation for product types** to bypass the project checks for those products.
The publish still checks that it has the Write, frames, and files it needs.

### Apply All Settings

Use **Apply All Settings** in the studio menu to refresh the current task
and folder values from AYON and apply resolution, pixel aspect, FPS, and frame
range with handles to the open scene. Task attributes take precedence over
folder attributes. When Core color management is enabled and a profile
matches, Welder also applies its OCIO config. Applying OCIO from the menu
requires the Welder editor build with scene API support for OCIO. Use
**Set Resolution**, **Set Frame Range**, or **Set Colorspace** to apply
only the selected settings. Set Frame Range includes FPS and handles.

### Deadline

In Publisher, set a Render or Prerender instance's **Render target** to
**Farm rendering** for the render and dependent AYON Publish jobs.
Only review-enabled `render` products generate a Baking MOV. **Use existing frames** publishes locally without rerendering
the Write. **Use existing frames - farm** queues the optional bake and
publish against the existing sequence. **Local machine rendering** is
the default. Image has the local targets.

The bundle needs AYON Deadline, a matching **Collect Deadline JobInfo**
profile, and the studio's `Welder` worker plugin. The worker must be able
to reach the shared AYON workfile, its inputs, and the render directory.
Farm output goes directly in each Write's configured work render folder.
Resubmitting reuses that folder and overwrites matching output files.
Keep the workfile product enabled when submitting render or baking jobs.
Both jobs use the workfile published in the same run as `SceneFile` and
select their own internal `WriteNode`. The Baking MOV job reads the rendered sequence and
applies the configured Rec.709 display transform. AYON Deadline passes the
MOV to Core's burn-in step. The dependent Publish job then encodes the
review as H.264 for web playback before uploading it to AYON.

## Build and install

1. Run `python -B create_package.py -o package`.
2. Upload `package/welder-0.1.26.zip` in AYON's Addons administration.
3. Clone a test bundle and add `welder` alongside Core and Applications.
   The local reference versions are Core `1.9.12+dev` and Applications
   `1.4.6`, with Nuke `0.4.15+dev` as the workflow reference.
4. In the test bundle settings, open Applications → Application Definitions
   → Additional Applications. Create an enabled group with application name
   `welder`, label `Welder`, and host name `welder`. Add an enabled variant
   named `0-3-2` with label `0.3.2` and point its Windows executable to
   `dist\Welder\bin\welder_ui.exe` inside the local Welder installation.
   Leave arguments empty. The addon supplies the startup path.
5. Include `welder/0-3-2` in the compositing task's Applications filter if it
   uses an allowlist. Start Launcher on the test bundle and launch from a shot
   with a compositing task.

## Verify

- In Welder, open the AYON menu and check the project, folder, and task.
- The folder appears on one row with breadcrumb separators. Clicking it
  prints the exact AYON path in the Script Editor output.
- Open **Workfiles…**, save the comp as a versioned `.weld`, and check that
  it appears in the Workfiles list. Close the tool to return to the editor.
  Welder's current scripting API rejects opening another comp while there
  are unsaved edits. Save or undo those edits before opening from Workfiles.
- Launch with an existing `.weld` selected and verify it opens before the
  context menu is installed. Launch without a workfile and verify a blank
  comp opens.
- Keep the Windows executable and its adjacent Python runtime together.
  The launch hook runs the AYON startup script with the Script Editor closed.
  Welder's `--run-script` entry point skips the normal personal `init.py`
  startup in this build.

### Welder versions on Deadline

In Deadline Monitor, open **Configure Plugins → Welder → Welder Render Executables**. Enter the worker CLI paths in the field for each version.
Enter alternate worker paths on separate lines. Add new version fields in
`custom/plugins/Welder/Welder.param` using the `RenderExecutable0_3_2` naming format.
The native submission dialog lists versions with configured paths. AYON
derives the version from the launched Applications variant, such as
`welder/0-3-2`, and uses it for both render and baking jobs. To override it
through a Deadline profile, set Additional Plugin Info to
`{"Version": "0.3.2"}`. Deadline requires a version for every Welder job.
Install the updated Deadline repository plugin and configure the mappings
before enabling versioned submissions.
