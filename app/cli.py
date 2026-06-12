from __future__ import annotations

import argparse
from pathlib import Path

from .cache_manager import compare_cache_with_library, scan_comfyui_cache
from .config import load_config
from .copy_manager import safe_copy_model
from .model_finder import resolve_required_models
from .model_index import ModelIndex
from .report_manager import export_cache_report, export_workflow_report
from .utils import human_size, setup_logging
from .workflow_parser import load_workflow_from_file, parse_required_models


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    parser = argparse.ArgumentParser(prog="comfyui-model-library-manager")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("index-library")
    scan = sub.add_parser("scan-workflow")
    scan.add_argument("workflow")
    prepare = sub.add_parser("prepare")
    prepare.add_argument("workflow")
    prepare.add_argument("--copy", action="store_true")
    report = sub.add_parser("report")
    report.add_argument("workflow")
    report.add_argument("--output", required=True)
    sub.add_parser("scan-comfyui-cache")
    sub.add_parser("compare-cache-with-library")
    cache_report = sub.add_parser("cache-report")
    cache_report.add_argument("--output", required=True)
    sub.add_parser("backup-cache-models").add_argument("--filter", default="needs_backup")
    sub.add_parser("delete-cache-models").add_argument("--safe-only", action="store_true")
    args = parser.parse_args(argv)

    config = load_config()
    index = ModelIndex()

    if args.command == "index-library":
        count = index.rebuild_index(config.library_roots)
        print(f"Indexed {count} model files.")
        return 0

    if args.command in {"scan-workflow", "prepare", "report"}:
        workflow_path = Path(args.workflow)
        workflow = load_workflow_from_file(workflow_path)
        models = resolve_required_models(parse_required_models(workflow), config, index)
        _print_required(models)
        if args.command == "prepare" and args.copy:
            for model in models:
                if model.status == "to_copy" and model.library_path and model.destination_path:
                    safe_copy_model(model.library_path, model.destination_path)
                    print(f"[COPIED] {model.name} -> {model.destination_path}")
        if args.command == "report":
            export_workflow_report(str(workflow_path), models, Path(args.output))
        return 0

    if args.command in {"scan-comfyui-cache", "compare-cache-with-library", "cache-report"}:
        models = scan_comfyui_cache(config)
        if args.command != "scan-comfyui-cache":
            models = compare_cache_with_library(models, index, verify_hash=config.hash_mode == "full_hash")
        _print_cache(models)
        if args.command == "cache-report":
            export_cache_report(models, Path(args.output))
        return 0

    if args.command in {"backup-cache-models", "delete-cache-models"}:
        print("This safety-sensitive command is available in the UI/MVP core, but bulk CLI execution is intentionally conservative.")
        return 0
    return 1


def _print_required(models) -> None:
    print("Required models:")
    for model in models:
        dest = model.destination_path.parent.name if model.destination_path else ""
        print(f"[{model.status.upper()}] {model.name} -> {dest}")


def _print_cache(models) -> None:
    print("ComfyUI cache:")
    for model in models:
        print(f"[{model.backup_status}] {model.filename} - {human_size(model.size_bytes)}")


if __name__ == "__main__":
    raise SystemExit(main())
