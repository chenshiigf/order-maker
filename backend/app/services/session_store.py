import json
import re
import shutil
import time
import uuid
from pathlib import Path
from typing import Optional

from fastapi import HTTPException

from app.models import PhotoMeta

_UUID_HEX_RE = re.compile(r"^[0-9a-f]{32}$")


def validate_uuid_id(value: str, label: str = "ID") -> str:
    """Validate 32-char lowercase hex UUID to prevent path traversal."""
    if not value or not _UUID_HEX_RE.match(value):
        raise HTTPException(status_code=400, detail=f"无效的 {label}")
    return value


class SessionStore:
    """Ephemeral filesystem-backed session store under temp_root."""

    def __init__(self, temp_root: str) -> None:
        self.root = Path(temp_root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _session_dir(self, session_id: str) -> Path:
        validate_uuid_id(session_id, "session_id")
        return self.root / session_id

    def _touch(self, session_dir: Path) -> None:
        (session_dir / ".last_active").write_text(str(time.time()), encoding="utf-8")

    def create_session(self) -> str:
        session_id = uuid.uuid4().hex
        sdir = self.root / session_id
        (sdir / "images").mkdir(parents=True, exist_ok=True)
        (sdir / "templates").mkdir(parents=True, exist_ok=True)
        (sdir / "photos.json").write_text("[]", encoding="utf-8")
        self._touch(sdir)
        return session_id

    def ensure_session(self, session_id: str) -> Path:
        sdir = self._session_dir(session_id)
        if not sdir.is_dir():
            raise HTTPException(status_code=404, detail="会话不存在或已过期，请刷新页面")
        self._touch(sdir)
        return sdir

    def _read_photos_raw(self, sdir: Path) -> list[dict]:
        meta_path = sdir / "photos.json"
        if not meta_path.is_file():
            return []
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except json.JSONDecodeError:
            return []

    def _write_photos_raw(self, sdir: Path, records: list[dict]) -> None:
        # Re-index sequentially starting at 1 so UI labels and prompt numbers stay contiguous.
        for idx, rec in enumerate(records, start=1):
            rec["photo_index"] = idx
        (sdir / "photos.json").write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")

    def _to_photo_meta(self, session_id: str, rec: dict) -> PhotoMeta:
        pid = rec["photo_id"]
        return PhotoMeta(
            photo_id=pid,
            photo_index=rec["photo_index"],
            filename=rec["filename"],
            width=rec["width"],
            height=rec["height"],
            url=f"/api/sessions/{session_id}/images/{pid}",
        )

    def add_photo(
        self,
        session_id: str,
        jpeg_bytes: bytes,
        filename: str,
        width: int,
        height: int,
    ) -> PhotoMeta:
        sdir = self.ensure_session(session_id)
        photo_id = uuid.uuid4().hex
        img_path = sdir / "images" / f"{photo_id}.jpg"
        img_path.write_bytes(jpeg_bytes)

        records = self._read_photos_raw(sdir)
        records.append(
            {
                "photo_id": photo_id,
                "photo_index": len(records) + 1,
                "filename": filename or f"photo_{len(records) + 1}.jpg",
                "width": width,
                "height": height,
            }
        )
        self._write_photos_raw(sdir, records)
        return self._to_photo_meta(session_id, records[-1])

    def list_photos(self, session_id: str) -> list[PhotoMeta]:
        sdir = self.ensure_session(session_id)
        records = self._read_photos_raw(sdir)
        return [self._to_photo_meta(session_id, r) for r in records]

    def delete_photo(self, session_id: str, photo_id: str) -> list[PhotoMeta]:
        sdir = self.ensure_session(session_id)
        validate_uuid_id(photo_id, "photo_id")
        records = self._read_photos_raw(sdir)
        remaining = [r for r in records if r.get("photo_id") != photo_id]
        if len(remaining) == len(records):
            raise HTTPException(status_code=404, detail="照片不存在")
        img_path = sdir / "images" / f"{photo_id}.jpg"
        if img_path.is_file():
            img_path.unlink()
        self._write_photos_raw(sdir, remaining)
        return [self._to_photo_meta(session_id, r) for r in remaining]

    def get_photo_path(self, session_id: str, photo_id: str) -> Path:
        return self.get_image_path(session_id, photo_id)

    def save_crop(self, session_id: str, jpeg_bytes: bytes) -> str:
        sdir = self.ensure_session(session_id)
        crop_id = uuid.uuid4().hex
        (sdir / "images" / f"{crop_id}.jpg").write_bytes(jpeg_bytes)
        return crop_id

    def get_image_path(self, session_id: str, image_id: str) -> Path:
        sdir = self.ensure_session(session_id)
        validate_uuid_id(image_id, "image_id")
        img_path = sdir / "images" / f"{image_id}.jpg"
        if not img_path.is_file():
            raise HTTPException(status_code=404, detail="图片不存在")
        return img_path

    def try_get_image_path(self, session_id: str, image_id: str) -> Optional[Path]:
        if not image_id or not _UUID_HEX_RE.match(image_id):
            return None
        sdir = self._session_dir(session_id)
        img_path = sdir / "images" / f"{image_id}.jpg"
        return img_path if img_path.is_file() else None

    def save_uploaded_template(self, session_id: str, xlsx_bytes: bytes) -> str:
        sdir = self.ensure_session(session_id)
        tpl_id = uuid.uuid4().hex
        (sdir / "templates" / f"{tpl_id}.xlsx").write_bytes(xlsx_bytes)
        return tpl_id

    def get_uploaded_template_path(self, session_id: str, template_id: str) -> Path:
        sdir = self.ensure_session(session_id)
        validate_uuid_id(template_id, "uploaded_template_id")
        tpl_path = sdir / "templates" / f"{template_id}.xlsx"
        if not tpl_path.is_file():
            raise HTTPException(status_code=404, detail="上传的模板文件已过期或不存在")
        return tpl_path

    def delete_session(self, session_id: str) -> None:
        sdir = self._session_dir(session_id)
        if sdir.exists():
            shutil.rmtree(sdir, ignore_errors=True)

    def cleanup_expired(self, ttl_minutes: int) -> int:
        if not self.root.is_dir():
            return 0
        cutoff = time.time() - max(1, ttl_minutes) * 60
        removed = 0
        for child in self.root.iterdir():
            if not child.is_dir():
                continue
            marker = child / ".last_active"
            try:
                mtime = float(marker.read_text(encoding="utf-8")) if marker.is_file() else child.stat().st_mtime
            except (OSError, ValueError):
                mtime = child.stat().st_mtime
            if mtime < cutoff:
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        return removed
