import asyncio
import contextlib
import shutil
from pathlib import Path
from typing import Literal, Optional
from urllib.parse import quote

from fastapi import Body, Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.auth import AUTH_COOKIE_NAME, is_authenticated, make_auth_token, require_auth
from app.config import Settings, get_settings
from app.models import (
    CropMode,
    CropRequest,
    ExportExcelRequest,
    ImportAIJsonRequest,
    LoginRequest,
    ProductItem,
    RecognizePhotoRequest,
    SaveDefaultTemplateRequest,
)
from app.services.default_template import ensure_default_template
from app.services.excel_service import export_to_excel, inspect_template
from app.services.image_service import crop_image, normalize_bbox, normalize_uploaded_image, smart_crop_image
from app.services.session_store import SessionStore
from app.services.vision_service import build_prompt, parse_ai_items, recognize_photo_via_api


def _get_store(settings: Settings = Depends(get_settings)) -> SessionStore:
    return SessionStore(settings.temp_root)


def _safe_template_path(templates_dir: Path, template_id: str) -> Path:
    clean_name = Path(template_id).name
    if not clean_name or clean_name != template_id or not clean_name.lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="无效的模板文件名")
    path = templates_dir / clean_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"模板 {clean_name} 不存在")
    return path


def _crop_parsed_items(
    store: SessionStore,
    session_id: str,
    raw_items: list[dict],
    crop_mode: CropMode = "auto_aspect",
) -> list[ProductItem]:
    items: list[ProductItem] = []
    for raw in raw_items:
        crop_id: Optional[str] = None
        crop_url: Optional[str] = None
        if raw.get("photo_id"):
            photo_path = store.try_get_image_path(session_id, raw["photo_id"])
            if photo_path:
                jpg_bytes = smart_crop_image(
                    photo_path,
                    raw["bbox"],
                    text_bbox=raw.get("text_bbox"),
                    crop_mode=crop_mode,
                    rotation=raw.get("rotation", 0),
                )
                crop_id = store.save_crop(session_id, jpg_bytes)
                crop_url = f"/api/sessions/{session_id}/images/{crop_id}"
        items.append(
            ProductItem(
                **raw,
                crop_image_id=crop_id,
                crop_url=crop_url,
            )
        )
    return items


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    ensure_default_template(settings.resolve_templates_dir())
    store = SessionStore(settings.temp_root)

    async def _cleanup_loop():
        while True:
            await asyncio.sleep(600)
            store.cleanup_expired(settings.session_ttl_minutes)

    task = asyncio.create_task(_cleanup_loop())
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="Auto Quote Excel", version="1.0.0", lifespan=lifespan)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/config")
def get_public_config(request: Request, settings: Settings = Depends(get_settings)):
    provider = "mock" if settings.mock_ai else ("gemini" if settings.gemini_api_key else ("openai" if settings.openai_api_key else "none"))
    return {
        "auth_required": bool(settings.access_password),
        "authenticated": is_authenticated(request, settings),
        "api_enabled": bool(settings.gemini_api_key or settings.openai_api_key),
        "api_provider": provider,
        "mock_ai": settings.mock_ai,
        "max_upload_mb": settings.max_upload_mb,
    }


@app.post("/api/auth/login")
def login(body: LoginRequest, response: Response, settings: Settings = Depends(get_settings)):
    if not settings.access_password:
        return {"ok": True}
    if body.password != settings.access_password:
        raise HTTPException(status_code=401, detail="访问密码错误")
    token = make_auth_token(settings)
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=7 * 24 * 3600,
    )
    return {"ok": True}


@app.post("/api/auth/logout")
def logout(response: Response):
    response.delete_cookie(AUTH_COOKIE_NAME)
    return {"ok": True}


@app.post("/api/sessions", dependencies=[Depends(require_auth)])
def create_session(store: SessionStore = Depends(_get_store)):
    return {"session_id": store.create_session()}


@app.delete("/api/sessions/{session_id}", dependencies=[Depends(require_auth)])
def delete_session(session_id: str, store: SessionStore = Depends(_get_store)):
    store.delete_session(session_id)
    return {"ok": True}


@app.post("/api/sessions/{session_id}/photos", dependencies=[Depends(require_auth)])
async def upload_photos(
    session_id: str,
    files: list[UploadFile] = File(...),
    store: SessionStore = Depends(_get_store),
    settings: Settings = Depends(get_settings),
):
    store.ensure_session(session_id)
    max_bytes = settings.max_upload_mb * 1024 * 1024
    added = []
    for f in files:
        raw = await f.read()
        if not raw:
            continue
        if len(raw) > max_bytes:
            raise HTTPException(status_code=413, detail=f"文件 {f.filename} 超过 {settings.max_upload_mb}MB 限制")
        try:
            jpg_bytes, w, h = normalize_uploaded_image(raw)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"无法读取图片 {f.filename}: {exc}")
        added.append(store.add_photo(session_id, jpg_bytes, f.filename or "photo.jpg", w, h))

    all_photos = store.list_photos(session_id)
    return {
        "added": added,
        "photos": all_photos,
        "prompts": {
            "gemini": build_prompt(all_photos, target="gemini"),
            "chatgpt": build_prompt(all_photos, target="chatgpt"),
        },
    }


@app.delete("/api/sessions/{session_id}/photos/{photo_id}", dependencies=[Depends(require_auth)])
def remove_photo(
    session_id: str,
    photo_id: str,
    store: SessionStore = Depends(_get_store),
):
    photos = store.delete_photo(session_id, photo_id)
    return {
        "photos": photos,
        "prompts": {
            "gemini": build_prompt(photos, target="gemini"),
            "chatgpt": build_prompt(photos, target="chatgpt"),
        },
    }


@app.get("/api/sessions/{session_id}/prompt", dependencies=[Depends(require_auth)])
def get_session_prompt(
    session_id: str,
    target: Literal["gemini", "chatgpt"] = "gemini",
    store: SessionStore = Depends(_get_store),
):
    photos = store.list_photos(session_id)
    return {"target": target, "prompt": build_prompt(photos, target=target)}


@app.post("/api/sessions/{session_id}/import-ai-json", dependencies=[Depends(require_auth)])
def import_ai_json(
    session_id: str,
    body: ImportAIJsonRequest,
    store: SessionStore = Depends(_get_store),
):
    photos = store.list_photos(session_id)
    try:
        raw_items, warnings = parse_ai_items(body.raw_text, photos, coord_format=body.coord_format)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    items = _crop_parsed_items(store, session_id, raw_items, crop_mode=body.crop_mode)
    return {"items": items, "warnings": warnings}


@app.post("/api/sessions/{session_id}/photos/{photo_id}/recognize", dependencies=[Depends(require_auth)])
async def recognize_photo(
    session_id: str,
    photo_id: str,
    body: Optional[RecognizePhotoRequest] = Body(default=None),
    store: SessionStore = Depends(_get_store),
    settings: Settings = Depends(get_settings),
):
    opts = body or RecognizePhotoRequest()
    photos = store.list_photos(session_id)
    photo = next((p for p in photos if p.photo_id == photo_id), None)
    if not photo:
        raise HTTPException(status_code=404, detail="照片不存在")
    img_path = store.get_photo_path(session_id, photo_id)
    raw_items, warnings = await recognize_photo_via_api(img_path, photo, settings)
    items = _crop_parsed_items(store, session_id, raw_items, crop_mode=opts.crop_mode)
    return {"items": items, "warnings": warnings}


@app.post("/api/sessions/{session_id}/crop", dependencies=[Depends(require_auth)])
def manual_crop(
    session_id: str,
    body: CropRequest,
    store: SessionStore = Depends(_get_store),
):
    img_path = store.get_photo_path(session_id, body.photo_id)
    # Manual CropperJS coordinates need zero extra safety padding
    bbox = normalize_bbox(body.bbox, padding_ratio=0.0)
    jpg_bytes = crop_image(img_path, bbox, rotation=body.rotation)
    crop_id = store.save_crop(session_id, jpg_bytes)
    return {
        "crop_image_id": crop_id,
        "crop_url": f"/api/sessions/{session_id}/images/{crop_id}",
        "bbox": bbox,
    }


@app.get("/api/sessions/{session_id}/images/{image_id}", dependencies=[Depends(require_auth)])
def get_image(
    session_id: str,
    image_id: str,
    store: SessionStore = Depends(_get_store),
):
    img_path = store.get_image_path(session_id, image_id)
    return FileResponse(
        img_path,
        media_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=3600"},
    )


def _get_default_template_id(tpl_dir: Path) -> str:
    marker = tpl_dir / ".default_template"
    if marker.is_file():
        name = marker.read_text(encoding="utf-8").strip()
        if name and (tpl_dir / name).is_file():
            return name
    return "default_order.xlsx"


def _build_template_list(tpl_dir: Path) -> list[dict]:
    ensure_default_template(tpl_dir)
    default_id = _get_default_template_id(tpl_dir)
    items = []
    if tpl_dir.is_dir():
        for p in sorted(tpl_dir.glob("*.xlsx")):
            if p.name.startswith("~$"):
                continue
            items.append(
                {
                    "template_id": p.name,
                    "name": "内置《订货单》模板" if p.name == "default_order.xlsx" else p.stem,
                    "is_default": p.name == default_id,
                }
            )
    items.sort(key=lambda x: (not x["is_default"], x["template_id"]))
    return items


@app.get("/api/templates", dependencies=[Depends(require_auth)])
def list_templates(settings: Settings = Depends(get_settings)):
    tpl_dir = settings.resolve_templates_dir()
    return {"templates": _build_template_list(tpl_dir)}


@app.post("/api/templates/save-default", dependencies=[Depends(require_auth)])
def save_default_template(
    body: SaveDefaultTemplateRequest,
    store: SessionStore = Depends(_get_store),
    settings: Settings = Depends(get_settings),
):
    store.ensure_session(body.session_id)
    tpl_dir = settings.resolve_templates_dir()
    ensure_default_template(tpl_dir)

    if body.uploaded_template_id:
        src = store.get_uploaded_template_path(body.session_id, body.uploaded_template_id)
        raw_name = Path(body.filename or "custom_default.xlsx").name
        if not raw_name.lower().endswith(".xlsx"):
            raw_name = f"{raw_name}.xlsx"
        # Prevent overwriting built-in default_order.xlsx accidentally unless explicit
        dest_name = raw_name if raw_name != "default_order.xlsx" else "custom_order.xlsx"
        try:
            shutil.copyfile(src, tpl_dir / dest_name)
        except OSError as exc:
            raise HTTPException(status_code=500, detail=f"保存模板到 templates 目录失败: {exc}")
        chosen = dest_name
    elif body.template_id:
        _safe_template_path(tpl_dir, body.template_id)
        chosen = body.template_id
    else:
        raise HTTPException(status_code=400, detail="请先选择或上传要设为默认的模板")

    try:
        (tpl_dir / ".default_template").write_text(chosen, encoding="utf-8")
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"记录默认模板失败: {exc}")

    return {"default_template_id": chosen, "templates": _build_template_list(tpl_dir)}


@app.post("/api/templates/inspect", dependencies=[Depends(require_auth)])
async def inspect_template_endpoint(
    session_id: str = Form(...),
    template_id: Optional[str] = Form(default=None),
    sheet_name: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    store: SessionStore = Depends(_get_store),
    settings: Settings = Depends(get_settings),
):
    store.ensure_session(session_id)
    uploaded_template_id: Optional[str] = None

    if file is not None:
        raw = await file.read()
        if not raw:
            raise HTTPException(status_code=400, detail="上传的模板文件为空")
        uploaded_template_id = store.save_uploaded_template(session_id, raw)
        tpl_path = store.get_uploaded_template_path(session_id, uploaded_template_id)
    elif template_id:
        tpl_dir = settings.resolve_templates_dir()
        ensure_default_template(tpl_dir)
        tpl_path = _safe_template_path(tpl_dir, template_id)
    else:
        raise HTTPException(status_code=400, detail="请指定 template_id 或上传 .xlsx 文件")

    try:
        info = inspect_template(tpl_path, sheet_name=sheet_name)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"解析 Excel 模板失败: {exc}")

    return {
        "template_id": template_id,
        "uploaded_template_id": uploaded_template_id,
        **info,
    }


@app.post("/api/export/excel", dependencies=[Depends(require_auth)])
def export_excel_endpoint(
    body: ExportExcelRequest,
    store: SessionStore = Depends(_get_store),
    settings: Settings = Depends(get_settings),
):
    store.ensure_session(body.session_id)
    if body.uploaded_template_id:
        tpl_path = store.get_uploaded_template_path(body.session_id, body.uploaded_template_id)
    else:
        tpl_dir = settings.resolve_templates_dir()
        ensure_default_template(tpl_dir)
        tpl_path = _safe_template_path(tpl_dir, body.template_id or "default_order.xlsx")

    xlsx_bytes = export_to_excel(
        tpl_path,
        body,
        image_resolver=lambda img_id: store.try_get_image_path(body.session_id, img_id),
    )

    out_name = (body.filename or "订货单.xlsx").strip()
    if not out_name.lower().endswith(".xlsx"):
        out_name += ".xlsx"
    encoded = quote(out_name)

    return StreamingResponse(
        iter([xlsx_bytes]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=\"export.xlsx\"; filename*=UTF-8''{encoded}"},
    )


_dist_dir = get_settings().resolve_frontend_dist_dir()
if _dist_dir:
    _assets_dir = _dist_dir / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        index_file = _dist_dir / "index.html"
        return HTMLResponse(index_file.read_text(encoding="utf-8"))
