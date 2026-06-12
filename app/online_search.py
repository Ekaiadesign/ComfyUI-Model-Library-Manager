from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from urllib.error import HTTPError

from .model_inspector import inspect_model
from .utils import MODEL_EXTENSIONS, infer_model_type_from_path


@dataclass
class OnlineCandidate:
    filename: str
    repo_id: str
    repo_file: str
    url: str
    confidence: str
    model_type: str = "unknown"
    suggested_folder: str = ""
    size_bytes: int | None = None
    source: str = "Hugging Face"
    notes: str = ""


def search_online_model(filename_or_path: str, limit_per_source: int = 8) -> list[OnlineCandidate]:
    candidates: list[OnlineCandidate] = []
    try:
        candidates.extend(search_huggingface_model(filename_or_path, limit=limit_per_source))
    except Exception:
        pass
    try:
        candidates.extend(search_huggingface_dataset(filename_or_path, limit=limit_per_source))
    except Exception:
        pass
    try:
        candidates.extend(search_github_model(filename_or_path, limit=limit_per_source))
    except Exception:
        pass
    try:
        candidates.extend(search_civitai_model(filename_or_path, limit=limit_per_source))
    except Exception:
        pass
    return _deduplicate(candidates)


def search_huggingface_model(filename_or_path: str, limit: int = 8) -> list[OnlineCandidate]:
    filename = Path(filename_or_path.replace("\\", "/")).name
    if not filename:
        return []

    candidates: list[OnlineCandidate] = []
    seen_repos = set()
    for search_text in _search_terms(filename):
        query = urllib.parse.quote(search_text)
        url = f"https://huggingface.co/api/models?search={query}&limit={limit}"
        raw_models = _get_json(url)
        if not isinstance(raw_models, list):
            continue
        for item in raw_models:
            repo_id = item.get("modelId") or item.get("id")
            if not repo_id or repo_id in seen_repos:
                continue
            seen_repos.add(repo_id)
            try:
                details = _get_json(f"https://huggingface.co/api/models/{urllib.parse.quote(repo_id, safe='/')}")
            except Exception:
                continue
            siblings = details.get("siblings", []) if isinstance(details, dict) else []
            for sibling in siblings:
                repo_file = sibling.get("rfilename")
                if not repo_file:
                    continue
                if Path(repo_file).suffix.lower() not in MODEL_EXTENSIONS:
                    continue
                confidence = _match_confidence(filename, repo_file, repo_id)
                if not confidence:
                    continue
                file_url = f"https://huggingface.co/{repo_id}/resolve/main/{urllib.parse.quote(repo_file, safe='/')}"
                repo_path = Path(repo_file)
                folder_type = infer_model_type_from_path(repo_path) or "unknown"
                inspection = inspect_model(repo_path, folder_type=folder_type)
                size_bytes = _as_int(sibling.get("size") or sibling.get("sizeBytes"))
                if size_bytes is None:
                    size_bytes = _remote_size(file_url)
                candidates.append(
                    OnlineCandidate(
                        filename=filename,
                        repo_id=repo_id,
                        repo_file=repo_file,
                        url=file_url,
                        confidence=confidence,
                        model_type=inspection.model_type,
                        suggested_folder=inspection.suggested_folder,
                        size_bytes=size_bytes,
                        notes=details.get("pipeline_tag", "") if isinstance(details, dict) else "",
                    )
                )
    return _deduplicate(candidates)


def search_huggingface_dataset(filename_or_path: str, limit: int = 8) -> list[OnlineCandidate]:
    filename = Path(filename_or_path.replace("\\", "/")).name
    if not filename:
        return []

    candidates: list[OnlineCandidate] = []
    seen_repos = set()
    for search_text in _search_terms(filename):
        query = urllib.parse.quote(search_text)
        url = f"https://huggingface.co/api/datasets?search={query}&limit={limit}&full=true"
        raw_datasets = _get_json(url)
        if not isinstance(raw_datasets, list):
            continue
        for item in raw_datasets:
            repo_id = item.get("id")
            if not repo_id or repo_id in seen_repos:
                continue
            seen_repos.add(repo_id)
            siblings = item.get("siblings", []) if isinstance(item, dict) else []
            if not siblings:
                try:
                    details = _get_json(f"https://huggingface.co/api/datasets/{urllib.parse.quote(repo_id, safe='/')}")
                    siblings = details.get("siblings", []) if isinstance(details, dict) else []
                except Exception:
                    siblings = []
            for sibling in siblings:
                repo_file = sibling.get("rfilename")
                if not repo_file or Path(repo_file).suffix.lower() not in MODEL_EXTENSIONS:
                    continue
                confidence = _match_confidence(filename, repo_file, repo_id)
                if not confidence:
                    continue
                file_url = f"https://huggingface.co/datasets/{repo_id}/resolve/main/{urllib.parse.quote(repo_file, safe='/')}"
                repo_path = Path(repo_file)
                folder_type = infer_model_type_from_path(repo_path) or "unknown"
                inspection = inspect_model(repo_path, folder_type=folder_type)
                size_bytes = _as_int(sibling.get("size") or sibling.get("sizeBytes"))
                if size_bytes is None:
                    size_bytes = _remote_size(file_url)
                candidates.append(
                    OnlineCandidate(
                        filename=filename,
                        repo_id=repo_id,
                        repo_file=repo_file,
                        url=file_url,
                        confidence=confidence,
                        model_type=inspection.model_type,
                        suggested_folder=inspection.suggested_folder,
                        size_bytes=size_bytes,
                        source="Hugging Face dataset",
                    )
                )
    return _deduplicate(candidates)


def search_github_model(filename_or_path: str, limit: int = 8) -> list[OnlineCandidate]:
    filename = Path(filename_or_path.replace("\\", "/")).name
    if not filename:
        return []
    candidates: list[OnlineCandidate] = []
    candidates.extend(_search_github_code(filename, limit))
    candidates.extend(_search_github_repositories(filename, limit))
    return _deduplicate(candidates)


def search_civitai_model(filename_or_path: str, limit: int = 8) -> list[OnlineCandidate]:
    filename = Path(filename_or_path.replace("\\", "/")).name
    if not filename:
        return []
    candidates: list[OnlineCandidate] = []
    for search_text in _search_terms(filename):
        query = urllib.parse.quote(search_text)
        url = f"https://civitai.com/api/v1/models?query={query}&limit={limit}"
        raw = _get_json(url)
        items = raw.get("items", []) if isinstance(raw, dict) else []
        for item in items:
            repo_id = str(item.get("id") or item.get("name") or "unknown")
            for version in item.get("modelVersions", []) if isinstance(item, dict) else []:
                for file_info in version.get("files", []) if isinstance(version, dict) else []:
                    repo_file = file_info.get("name")
                    download_url = file_info.get("downloadUrl")
                    if not repo_file or not download_url or Path(repo_file).suffix.lower() not in MODEL_EXTENSIONS:
                        continue
                    confidence = _match_confidence(filename, repo_file, str(item.get("name") or ""))
                    if not confidence:
                        continue
                    repo_path = Path(repo_file)
                    folder_type = _civitai_type_to_model_type(item.get("type")) or infer_model_type_from_path(repo_path) or "unknown"
                    inspection = inspect_model(repo_path, folder_type=folder_type)
                    candidates.append(
                        OnlineCandidate(
                            filename=filename,
                            repo_id=repo_id,
                            repo_file=repo_file,
                            url=download_url,
                            confidence=confidence,
                            model_type=inspection.model_type,
                            suggested_folder=inspection.suggested_folder,
                            size_bytes=_size_kb_to_bytes(file_info.get("sizeKB")),
                            source="Civitai",
                            notes=str(version.get("name") or ""),
                        )
                    )
    return _deduplicate(candidates)


def _search_github_code(filename: str, limit: int) -> list[OnlineCandidate]:
    query = urllib.parse.urlencode({"q": f"{filename} in:path", "per_page": str(limit)})
    try:
        raw = _get_json(f"https://api.github.com/search/code?{query}", github=True)
    except HTTPError as exc:
        if exc.code in {401, 403}:
            return []
        raise
    items = raw.get("items", []) if isinstance(raw, dict) else []
    candidates: list[OnlineCandidate] = []
    for item in items:
        repo = item.get("repository") or {}
        repo_id = repo.get("full_name")
        repo_file = item.get("path") or item.get("name")
        if not repo_id or not repo_file:
            continue
        if Path(repo_file).suffix.lower() not in MODEL_EXTENSIONS:
            continue
        confidence = _match_confidence(filename, repo_file, repo_id)
        if not confidence:
            continue

        download_url = None
        size_bytes = None
        content_url = item.get("url")
        if content_url:
            try:
                content = _get_json(content_url, github=True)
                download_url = content.get("download_url") if isinstance(content, dict) else None
                size_bytes = _as_int(content.get("size")) if isinstance(content, dict) else None
            except Exception:
                download_url = None
        if not download_url:
            default_branch = repo.get("default_branch") or _github_default_branch(repo_id) or "main"
            download_url = f"https://raw.githubusercontent.com/{repo_id}/{urllib.parse.quote(default_branch, safe='')}/{urllib.parse.quote(repo_file, safe='/')}"
            size_bytes = _remote_size(download_url)

        repo_path = Path(repo_file)
        folder_type = infer_model_type_from_path(repo_path) or "unknown"
        inspection = inspect_model(repo_path, folder_type=folder_type)
        candidates.append(
            OnlineCandidate(
                filename=filename,
                repo_id=repo_id,
                repo_file=repo_file,
                url=download_url,
                confidence=confidence,
                model_type=inspection.model_type,
                suggested_folder=inspection.suggested_folder,
                size_bytes=size_bytes,
                source="GitHub",
                notes=item.get("html_url", ""),
            )
        )
    return _deduplicate(candidates)


def _search_github_repositories(filename: str, limit: int) -> list[OnlineCandidate]:
    candidates: list[OnlineCandidate] = []
    seen_repos = set()
    repo_limit = max(3, min(limit, 6))
    for search_text in _search_terms(filename):
        if len(seen_repos) >= repo_limit:
            break
        query = urllib.parse.urlencode({"q": search_text, "per_page": str(limit)})
        try:
            raw = _get_json(f"https://api.github.com/search/repositories?{query}", github=True)
        except HTTPError as exc:
            if exc.code in {401, 403}:
                continue
            raise
        items = raw.get("items", []) if isinstance(raw, dict) else []
        for repo in items:
            repo_id = repo.get("full_name")
            if not repo_id or repo_id in seen_repos:
                continue
            if len(seen_repos) >= repo_limit:
                break
            seen_repos.add(repo_id)
            default_branch = repo.get("default_branch") or _github_default_branch(repo_id) or "main"
            candidates.extend(_search_github_releases_for_repo(filename, repo_id))
            tree_url = (
                f"https://api.github.com/repos/{urllib.parse.quote(repo_id, safe='/')}/git/trees/"
                f"{urllib.parse.quote(default_branch, safe='')}?recursive=1"
            )
            try:
                tree_data = _get_json(tree_url, github=True)
            except Exception:
                continue
            for entry in tree_data.get("tree", []) if isinstance(tree_data, dict) else []:
                repo_file = entry.get("path")
                if entry.get("type") != "blob" or not repo_file or Path(repo_file).suffix.lower() not in MODEL_EXTENSIONS:
                    continue
                confidence = _match_confidence(filename, repo_file, repo_id)
                if not confidence:
                    continue
                download_url = (
                    f"https://raw.githubusercontent.com/{repo_id}/"
                    f"{urllib.parse.quote(default_branch, safe='')}/{urllib.parse.quote(repo_file, safe='/')}"
                )
                repo_path = Path(repo_file)
                folder_type = infer_model_type_from_path(repo_path) or "unknown"
                inspection = inspect_model(repo_path, folder_type=folder_type)
                candidates.append(
                    OnlineCandidate(
                        filename=filename,
                        repo_id=repo_id,
                        repo_file=repo_file,
                        url=download_url,
                        confidence=confidence,
                        model_type=inspection.model_type,
                        suggested_folder=inspection.suggested_folder,
                        size_bytes=_as_int(entry.get("size")) or _remote_size(download_url),
                        source="GitHub",
                        notes=repo.get("html_url", ""),
                    )
                )
    return _deduplicate(candidates)


def _search_github_releases_for_repo(filename: str, repo_id: str) -> list[OnlineCandidate]:
    candidates: list[OnlineCandidate] = []
    url = f"https://api.github.com/repos/{urllib.parse.quote(repo_id, safe='/')}/releases?per_page=10"
    try:
        releases = _get_json(url, github=True)
    except HTTPError as exc:
        if exc.code in {401, 403, 404}:
            return []
        raise
    except Exception:
        return []
    if not isinstance(releases, list):
        return []
    for release in releases:
        tag_name = release.get("tag_name", "") if isinstance(release, dict) else ""
        for asset in release.get("assets", []) if isinstance(release, dict) else []:
            repo_file = asset.get("name")
            download_url = asset.get("browser_download_url")
            if not repo_file or not download_url or Path(repo_file).suffix.lower() not in MODEL_EXTENSIONS:
                continue
            confidence = _match_confidence(filename, repo_file, repo_id)
            if not confidence:
                continue
            repo_path = Path(repo_file)
            folder_type = infer_model_type_from_path(repo_path) or "unknown"
            inspection = inspect_model(repo_path, folder_type=folder_type)
            candidates.append(
                OnlineCandidate(
                    filename=filename,
                    repo_id=repo_id,
                    repo_file=repo_file,
                    url=download_url,
                    confidence=confidence,
                    model_type=inspection.model_type,
                    suggested_folder=inspection.suggested_folder,
                    size_bytes=_as_int(asset.get("size")),
                    source="GitHub",
                    notes=f"release {tag_name}".strip(),
                )
            )
    return candidates


def _match_confidence(filename: str, repo_file: str, repo_id: str = "") -> str | None:
    filename_lower = filename.lower()
    repo_name_lower = Path(repo_file).name.lower()
    repo_file_lower = repo_file.lower()
    if repo_name_lower == filename_lower:
        return "high"
    if filename_lower in repo_file_lower:
        return "medium"
    stem = Path(filename_lower).stem
    if stem and stem in Path(repo_name_lower).stem:
        return "low"
    target_tokens = _model_tokens(filename)
    file_tokens = _model_tokens(repo_file)
    repo_tokens = _model_tokens(repo_id)
    if target_tokens and set(target_tokens) == set(file_tokens):
        return "high" if Path(filename_lower).suffix == Path(repo_name_lower).suffix else "medium"
    if target_tokens and set(target_tokens).issubset(set(file_tokens)):
        return "medium"
    if target_tokens:
        file_overlap = set(target_tokens) & set(file_tokens)
        if not file_overlap:
            return None
        combined = set(file_tokens) | set(repo_tokens)
        overlap = set(target_tokens) & combined
        if len(overlap) >= max(2, len(set(target_tokens)) - 1):
            return "low"
    return None


def _search_terms(filename: str) -> list[str]:
    stem = Path(filename).stem
    tokens = _model_tokens(filename)
    terms = [
        filename,
        stem,
        stem.replace("_", "-"),
        stem.replace("-", " "),
        " ".join(tokens),
    ]
    if len(tokens) > 2:
        non_version_tokens = [token for token in tokens if not re.search(r"\d", token)]
        terms.extend(
            [
                " ".join(tokens[:2]),
                " ".join(tokens[:3]),
                " ".join(tokens[-3:]),
                " ".join(non_version_tokens),
                " ".join(token for token in tokens if token not in {"fp16", "fp32", "bf16"}),
            ]
        )
    result = []
    seen = set()
    for term in terms:
        clean = " ".join(str(term).replace(".", " ").split())
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            result.append(clean)
    return result


def _model_tokens(value: str) -> list[str]:
    stem = Path(value.replace("\\", "/")).stem
    stem = re.sub(r"([a-z])([A-Z])", r"\1 \2", stem)
    stem = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", stem)
    tokens = re.findall(r"[a-z0-9]+", stem.lower())
    return [token for token in tokens if token not in {"safetensors", "ckpt", "pt", "pth", "bin", "model"}]


def _get_json(url: str, github: bool = False):
    headers = {"User-Agent": "ComfyUIModelLibraryManager/1.0"}
    if github:
        headers["Accept"] = "application/vnd.github+json"
        headers["X-GitHub-Api-Version"] = "2022-11-28"
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def _civitai_type_to_model_type(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip().lower()
    mapping = {
        "checkpoint": "checkpoint",
        "lora": "lora",
        "locon": "lora",
        "controlnet": "controlnet",
        "vae": "vae",
        "upscaler": "upscale_model",
        "textualinversion": "embedding",
    }
    return mapping.get(normalized)


def _size_kb_to_bytes(value) -> int | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    if parsed <= 0:
        return None
    return int(parsed * 1024)


def _remote_size(url: str) -> int | None:
    try:
        request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "ComfyUIModelLibraryManager/1.0"})
        with urllib.request.urlopen(request, timeout=15) as response:
            header = response.headers.get("Content-Length")
            size = int(header) if header and header.isdigit() else None
            return size if size and size > 0 else None
    except Exception:
        return None


def _as_int(value) -> int | None:
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, str) and value.isdigit():
        parsed = int(value)
        return parsed if parsed > 0 else None
    return None


def _github_default_branch(repo_id: str) -> str | None:
    try:
        data = _get_json(f"https://api.github.com/repos/{urllib.parse.quote(repo_id, safe='/')}", github=True)
        return data.get("default_branch") if isinstance(data, dict) else None
    except Exception:
        return None


def _deduplicate(candidates: list[OnlineCandidate]) -> list[OnlineCandidate]:
    seen = set()
    result = []
    rank = {"high": 0, "medium": 1, "low": 2}
    source_rank = {"Hugging Face": 0, "GitHub": 1}
    for candidate in sorted(
        candidates,
        key=lambda item: (rank.get(item.confidence, 9), source_rank.get(item.source, 9), item.repo_id, item.repo_file),
    ):
        key = (candidate.source, candidate.repo_id, candidate.repo_file)
        if key in seen:
            continue
        seen.add(key)
        result.append(candidate)
    return result
