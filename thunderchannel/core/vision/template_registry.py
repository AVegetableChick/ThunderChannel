"""Template configuration registry managing bundled and user-custom templates."""

from __future__ import annotations

import os
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Literal

import numpy as np
import yaml
from pydantic import ValidationError

from thunderchannel.core.logger import get_logger
from thunderchannel.core.paths import (
    get_bundled_templates_config_path,
    get_bundled_templates_dir,
    get_user_templates_dir,
)
from thunderchannel.core.vision.image_io import read_image_bgr, write_image_png
from thunderchannel.core.vision.models import TemplateSpec

_logger = get_logger("vision.registry")

TemplateSource = Literal["bundled", "user"]


def _atomic_write_yaml(target: Path, payload: dict[str, Any]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    rendered = yaml.safe_dump(
        payload,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
    )
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.stem}.",
        suffix=".tmp",
        dir=str(target.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(rendered)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _sanitize_filename_stem(template_id: str) -> str:
    # e.g., "dungeon.start_button" -> "start_button" if category prefix matches, or safe slug
    parts = template_id.split(".", 1)
    raw = parts[1] if len(parts) == 2 and parts[1] else template_id
    slug = re.sub(r"[^A-Za-z0-9_-]+", "_", raw).strip("_")
    return slug or "template"


def build_default_image_relpath(template_id: str, category: str) -> str:
    """Construct a clean relative POSIX image path ``<category>/<stem>.png``."""
    cat = re.sub(r"[^A-Za-z0-9_-]+", "_", category.strip() or "common").strip("_") or "common"
    stem = _sanitize_filename_stem(template_id)
    return f"{cat}/{stem}.png"


class TemplateRegistry:
    """Registry combining read-only bundled templates and writable user templates."""

    def __init__(
        self,
        user_templates_dir: Path | None = None,
        bundled_config_path: Path | None = None,
        bundled_images_dir: Path | None = None,
    ) -> None:
        self.user_templates_dir = (
            Path(user_templates_dir)
            if user_templates_dir is not None
            else get_user_templates_dir()
        )
        self.user_templates_dir.mkdir(parents=True, exist_ok=True)
        self.user_config_path = self.user_templates_dir / "templates.yaml"

        self.bundled_config_path = (
            Path(bundled_config_path)
            if bundled_config_path is not None
            else get_bundled_templates_config_path()
        )
        self.bundled_images_dir = (
            Path(bundled_images_dir)
            if bundled_images_dir is not None
            else get_bundled_templates_dir()
        )

        self._bundled_specs: dict[str, TemplateSpec] = {}
        self._user_specs: dict[str, TemplateSpec] = {}
        self.reload()

    def _parse_specs_file(self, path: Path) -> dict[str, TemplateSpec]:
        if not path.is_file():
            return {}
        try:
            raw_text = path.read_text(encoding="utf-8")
            if not raw_text.strip():
                return {}
            data = yaml.safe_load(raw_text)
        except (OSError, yaml.YAMLError) as exc:
            _logger.warning("读取模板配置失败 (%s): %s", path, exc)
            return {}

        if data is None:
            return {}
        items = data.get("templates", []) if isinstance(data, dict) else data
        if not isinstance(items, list):
            _logger.warning("模板配置格式无效 (%s): 期望 templates 列表", path)
            return {}

        parsed: dict[str, TemplateSpec] = {}
        for idx, entry in enumerate(items):
            if not isinstance(entry, dict):
                continue
            try:
                spec = TemplateSpec.model_validate(entry)
                parsed[spec.id] = spec
            except ValidationError as exc:
                _logger.warning("跳过无效模板项 (%s #%d): %s", path, idx, exc)
        return parsed

    def reload(self) -> None:
        """Reload both bundled and user template definitions from disk."""
        self._bundled_specs = self._parse_specs_file(self.bundled_config_path)
        self._user_specs = self._parse_specs_file(self.user_config_path)

    def _persist_user_specs(self) -> None:
        ordered = [
            self._user_specs[key].model_dump(mode="json")
            for key in sorted(self._user_specs.keys())
        ]
        payload = {
            "version": 1,
            "templates": ordered,
        }
        _atomic_write_yaml(self.user_config_path, payload)

    def list_templates(self, category: str | None = None) -> list[TemplateSpec]:
        """Return merged templates (user overrides bundled on matching ``id``)."""
        merged: dict[str, TemplateSpec] = dict(self._bundled_specs)
        merged.update(self._user_specs)
        specs = [merged[k] for k in sorted(merged.keys())]
        if category and category != "all":
            specs = [s for s in specs if s.category == category]
        return specs

    def list_categories(self) -> list[str]:
        """Return sorted list of known categories including standard defaults."""
        cats = {"common", "dungeon", "rewards", "mock"}
        for spec in self.list_templates():
            cats.add(spec.category)
        return sorted(cats)

    def get(self, template_id: str) -> TemplateSpec | None:
        """Look up a ``TemplateSpec`` by ID (user layer takes precedence)."""
        if template_id in self._user_specs:
            return self._user_specs[template_id]
        return self._bundled_specs.get(template_id)

    def get_source(self, template_id: str) -> TemplateSource | None:
        """Return ``'user'`` or ``'bundled'`` for ``template_id``, or ``None``."""
        if template_id in self._user_specs:
            return "user"
        if template_id in self._bundled_specs:
            return "bundled"
        return None

    def resolve_image_path(self, template_id: str) -> Path:
        """Resolve the filesystem path to the PNG image for ``template_id``."""
        if template_id in self._user_specs:
            spec = self._user_specs[template_id]
            user_candidate = (self.user_templates_dir / spec.image).resolve()
            if user_candidate.is_file():
                return user_candidate
            bundled_fallback = (self.bundled_images_dir / spec.image).resolve()
            if bundled_fallback.is_file():
                return bundled_fallback
            return user_candidate

        if template_id in self._bundled_specs:
            spec = self._bundled_specs[template_id]
            return (self.bundled_images_dir / spec.image).resolve()

        raise KeyError(f"未注册的模板 ID: {template_id}")

    def load_template_image(self, template_id: str) -> np.ndarray:
        """Read and return the BGR uint8 image for ``template_id``."""
        img_path = self.resolve_image_path(template_id)
        return read_image_bgr(img_path)

    def save_user_template(
        self,
        spec: TemplateSpec,
        image_bgr: np.ndarray | None = None,
    ) -> TemplateSpec:
        """Create or update a user template and optionally write its PNG image."""
        target_img_path = (self.user_templates_dir / spec.image).resolve()
        root_resolved = self.user_templates_dir.resolve()
        if root_resolved not in target_img_path.parents:
            raise ValueError(f"模板图片路径越界: {spec.image}")

        if image_bgr is not None:
            write_image_png(target_img_path, image_bgr)
        elif not target_img_path.is_file():
            # Check if overriding metadata of an existing bundled template: copy its image
            if spec.id in self._bundled_specs:
                bundled_img = (self.bundled_images_dir / self._bundled_specs[spec.id].image).resolve()
                if bundled_img.is_file():
                    write_image_png(target_img_path, read_image_bgr(bundled_img))
                else:
                    raise FileNotFoundError(f"缺少模板图像文件，请先框选裁剪图像: {target_img_path}")
            else:
                raise FileNotFoundError(f"缺少模板图像文件，请先框选裁剪图像: {target_img_path}")

        self._user_specs[spec.id] = spec
        self._persist_user_specs()
        _logger.info("已保存模板 [%s] (%s) -> %s", spec.id, spec.name, spec.image)
        return spec

    def delete_user_template(self, template_id: str, delete_image: bool = True) -> bool:
        """Remove a user template (and its image if unreferenced by other user templates)."""
        spec = self._user_specs.pop(template_id, None)
        if spec is None:
            return False

        self._persist_user_specs()
        if delete_image:
            still_used = any(other.image == spec.image for other in self._user_specs.values())
            if not still_used:
                img_path = (self.user_templates_dir / spec.image).resolve()
                if (
                    self.user_templates_dir.resolve() in img_path.parents
                    and img_path.is_file()
                ):
                    img_path.unlink(missing_ok=True)
        _logger.info("已删除用户模板 [%s]", template_id)
        return True

    def export_bundle(self, zip_path: Path | str, include_bundled: bool = False) -> int:
        """Export templates and their PNG files to a ``.zip`` archive."""
        specs = (
            self.list_templates()
            if include_bundled
            else [self._user_specs[k] for k in sorted(self._user_specs.keys())]
        )
        dest = Path(zip_path)
        dest.parent.mkdir(parents=True, exist_ok=True)

        exported_specs: list[dict[str, Any]] = []
        with zipfile.ZipFile(dest, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            written_arcs: set[str] = set()
            for spec in specs:
                img_path = self.resolve_image_path(spec.id)
                if not img_path.is_file():
                    _logger.warning("导出时跳过缺失图像的模板 [%s]: %s", spec.id, img_path)
                    continue
                arc_img = f"images/{spec.image}"
                if arc_img not in written_arcs:
                    zf.write(img_path, arcname=arc_img)
                    written_arcs.add(arc_img)
                exported_specs.append(spec.model_dump(mode="json"))

            manifest = yaml.safe_dump(
                {"version": 1, "templates": exported_specs},
                allow_unicode=True,
                sort_keys=False,
                default_flow_style=False,
            )
            zf.writestr("templates.yaml", manifest.encode("utf-8"))

        _logger.info("已导出 %d 个模板至素材包: %s", len(exported_specs), dest)
        return len(exported_specs)

    def import_bundle(self, zip_path: Path | str, overwrite: bool = True) -> int:
        """Import templates and PNG files from a ``.zip`` archive into user templates."""
        src = Path(zip_path)
        if not src.is_file():
            raise FileNotFoundError(f"素材包文件不存在: {src}")

        imported_count = 0
        user_root = self.user_templates_dir.resolve()

        with zipfile.ZipFile(src, mode="r") as zf:
            if "templates.yaml" not in zf.namelist():
                raise ValueError("素材包缺少 templates.yaml 清单文件")

            raw_manifest = zf.read("templates.yaml").decode("utf-8")
            data = yaml.safe_load(raw_manifest) or {}
            items = data.get("templates", []) if isinstance(data, dict) else []
            if not isinstance(items, list):
                raise ValueError("素材包 templates.yaml 格式无效")

            arc_names = set(zf.namelist())
            for entry in items:
                spec = TemplateSpec.model_validate(entry)
                if not overwrite and spec.id in self._user_specs:
                    continue

                arc_img = f"images/{spec.image}"
                if arc_img not in arc_names:
                    raise ValueError(f"素材包缺少模板 [{spec.id}] 对应的图片 {arc_img}")

                target_img = (self.user_templates_dir / spec.image).resolve()
                if user_root not in target_img.parents:
                    raise ValueError(f"检测到不安全的模板路径: {spec.image}")

                img_bytes = np.frombuffer(zf.read(arc_img), dtype=np.uint8)
                import cv2

                decoded = cv2.imdecode(img_bytes, cv2.IMREAD_COLOR)
                if decoded is None:
                    raise ValueError(f"无法解码素材包中的图片: {arc_img}")

                write_image_png(target_img, decoded)
                self._user_specs[spec.id] = spec
                imported_count += 1

        if imported_count > 0:
            self._persist_user_specs()
        _logger.info("已从 %s 导入 %d 个模板", src, imported_count)
        return imported_count
