# ComfyUI Model Library Manager

Version: `0.10.0`

Portable Windows desktop tool for managing heavy ComfyUI models between:

- a slow HDD/external `models` folder, treated as the master source;
- the fast `ComfyUI/models/` folder on an SSD, treated as a rebuildable working cache.

The app copies models from the library to ComfyUI on demand, scans workflows, reports missing files, backs up SSD-only models to the library, and only deletes SSD cache files after safety checks. It never deletes files from the library.

## Quick Start

For double-click usage on Windows:

- `Install dependencies and run.bat`: creates a local `.venv`, installs dependencies, and opens the app.
- `Run ComfyUI Model Library Manager.bat`: opens the app after dependencies are installed.
- `Build portable EXE.bat`: builds a PyInstaller executable in `dist/ComfyUIModelLibraryManager/`.

```powershell
cd comfyui_model_library_manager
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Configuration, databases, logs, reports, and profiles live beside the app:

- `config.json`
- `data/model_index.sqlite`
- `logs/app.log`
- `reports/`
- `profiles/`

No AppData, Program Files, registry writes, environment variables, admin rights, symlinks, or `extra_model_paths.yaml` are required.

## Setup

Open the `Setup` tab.

1. Choose the ComfyUI `models` folder. Selecting the ComfyUI root still works; the app will use its `models` subfolder.
2. Choose one library `models` folder.
3. Click `Test paths`.
4. If `ComfyUI/models/` does not exist, let the app create the standard model folders.
5. Click `Save configuration`.
6. Click `Reindex library`.

If the library drive is disconnected, it is shown as unavailable but is not removed from config.

## Compare Models Folders

Open `Models`.

1. Click `Compare Models folders`.
2. The table shows models that are only in ComfyUI, only in the library, in both places, or conflicting by size.
3. Review `Type`, `Confidence`, `Source`, `Suggested folder`, and `Folder check`.
4. Use the search field to find a specific model by name or path.
5. Select rows and use `Copy selected ComfyUI -> Library` to back up SSD models.
6. Select rows and use `Copy selected Library -> ComfyUI` to restore or prepare SSD models.
7. Select rows marked `In both` and use `Delete selected from ComfyUI` to remove safe SSD cache copies.

All model tables can be sorted by clicking a column header.

The local model inspector tries to reduce `unknown` types by checking:

- the current folder;
- `.safetensors` metadata and tensor-name hints;
- filename patterns such as `t5xxl`, `vae`, `lora`, `controlnet`, `upscale`, `clip_vision`, and `ipadapter`;
- extension hints for `.ckpt` and `.gguf`.

If a model appears to be in the wrong subfolder, `Folder check` shows a suggested destination such as `text_encoders`.

## Prepare A Workflow

Open `Prepare Workflow`.

1. Choose a ComfyUI `.json`, `.png`, or `.webp`, or paste JSON manually.
2. Click `Analyze workflow`.
3. Review the table.
4. Click `Copy missing models` to copy only models marked `TO_COPY`.
5. Click `Search missing models online` to query Hugging Face and GitHub for models that are not in ComfyUI or the library.
6. Click `Download` on an individual row, or `Download downloadable models` to download all rows with a selected URL.
7. Use `Export workflow model report` for a JSON report.

Supported workflow inputs:

- API/prompt JSON with numbered nodes and `class_type`;
- UI/graph JSON with `nodes`;
- PNG/WebP metadata when Pillow can read embedded `workflow`, `prompt`, `comfy`, `ComfyUI`, or `parameters` JSON;
- pasted JSON text.

Deletion requires explicit confirmation and a checkbox. By default, files are sent to the Windows Recycle Bin through `send2trash`.

## Status Meaning

Workflow statuses:

- `READY`: already exists in the correct ComfyUI SSD folder.
- `TO_COPY`: found in library and ready to copy to SSD.
- `WRONG_FOLDER`: exists somewhere inside `ComfyUI/models`, but not in the expected subfolder for its detected type.
- `MISSING_IN_LIBRARY`: required by workflow but not found in the indexed library.
- `AMBIGUOUS`: more than one possible library match exists.
- `UNKNOWN_TYPE`: detected as a model file but destination type is unknown.
- `CONFLICT`: reserved for same-name mismatch cases.

Cache statuses:

- `In library`: the model is only in the library models folder.
- `In ComfyUI`: the model is only in the ComfyUI models folder.
- `In both`: the model exists in both places with matching size and is safe to delete from ComfyUI after confirmation.
- `Conflict`: the same relative path exists in both places but size differs.

## CLI

The CLI uses the same portable `config.json`.

```powershell
python -m app.cli index-library
python -m app.cli scan-workflow path\to\workflow.json
python -m app.cli prepare path\to\workflow.json --copy
python -m app.cli report path\to\workflow.json --output reports\workflow_report.json
python -m app.cli scan-comfyui-cache
python -m app.cli compare-cache-with-library
python -m app.cli cache-report --output reports\cache_report.json
```

Safety-sensitive bulk backup/delete commands are intentionally conservative in the MVP; the UI exposes the safer confirmation workflow.

## Custom Node Rules

Edit `data/default_rules.json` to add model fields for custom nodes:

```json
{
  "MyCustomLoader": [
    {
      "input": "model_name",
      "type": "checkpoint"
    }
  ]
}
```

The parser also recursively scans every workflow string for model-like filenames with these extensions:

`.safetensors`, `.ckpt`, `.pt`, `.pth`, `.bin`, `.gguf`, `.onnx`

Unknown matches go to `models/_unknown_from_workflows` unless you add a rule.

## Internet Downloads

Downloads are explicit and safe-by-default:

- the app never downloads automatically;
- online lookup only starts when you click `Search missing models online`;
- downloads only start when you click a row `Download` button or `Download downloadable models`;
- online lookup sends filenames to Hugging Face and GitHub search;
- files are downloaded as `.partial` first;
- final rename happens only after size/hash checks when configured;
- downloaded models go to the detected ComfyUI destination folder.

Create `data/model_catalog.json` from `data/model_catalog.example.json` and add real URLs:

```json
{
  "models": [
    {
      "filename": "ae.safetensors",
      "model_type": "vae",
      "url": "https://huggingface.co/owner/repo/resolve/main/ae.safetensors",
      "sha256": null,
      "size_bytes": null,
      "notes": "Optional note"
    }
  ]
}
```

When a workflow requires `ae.safetensors` and it is not in ComfyUI or the library, the row becomes `DOWNLOADABLE` and can be downloaded directly into the suggested folder.

If no catalog entry exists, `Search missing models online` searches Hugging Face and GitHub by filename and fills the row with the best candidate URL, source repo, confidence, inferred model type, suggested ComfyUI folder, and download size when the source or remote file provides it. Review the URL before downloading.

GitHub code search may be rate-limited or require authentication depending on GitHub's current API policy. In that case, Hugging Face results still work and GitHub can be retried later.

## Portable EXE

```powershell
pip install -r requirements.txt
pyinstaller --noconfirm --windowed --name ComfyUIModelLibraryManager --icon data/assets/ekaiadesign_logo.ico main.py
```

The included `Build portable EXE.bat` creates:

- `dist/ComfyUIModelLibraryManager/ComfyUIModelLibraryManager.exe`
- `dist/ComfyUIModelLibraryManager-portable.zip`

Upload the portable `.zip` as a GitHub Release asset. The app derives all internal paths from the executable folder when frozen with PyInstaller.

## App Updates

Open `Tools` and click `Check for updates` to check GitHub Releases.

The updater:

- compares the current app version with the latest GitHub Release tag;
- downloads a `.zip` release asset with progress and cancellation;
- closes the app before replacing files;
- preserves local `config.json`, `logs/`, `reports/`, `profiles/`, `updates/`, and `.git`;
- reopens the app after the update script finishes.

For EXE builds, publish a portable `.zip` asset in GitHub Releases. If a release only has GitHub's automatic source archive, the app will not update the EXE build from inside the app.

## License

No license has been selected yet. Add a `LICENSE` file before publishing the repository if you want others to use, modify, or redistribute the code under specific terms.

## Safety Rules

- Never delete library files.
- Never move library files.
- Never delete SSD cache models automatically.
- Never delete SSD cache models without explicit confirmation.
- Never delete SSD cache models without verified backup unless the hidden advanced option is enabled.
- Ignore `.json`, `.txt`, `.yaml`, `.yml`, `.png`, `.jpg`, `.jpeg`, `.webp`, and `.partial` files as model candidates.
