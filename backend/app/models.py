from typing import Literal, Optional
from pydantic import BaseModel, Field

CropMode = Literal["auto_aspect", "4:3", "16:9", "free"]


class BBox(BaseModel):
    """Normalized bounding box on a 0..1000 coordinate grid."""

    x1: int = Field(default=0, ge=0, le=1000)
    y1: int = Field(default=0, ge=0, le=1000)
    x2: int = Field(default=1000, ge=0, le=1000)
    y2: int = Field(default=1000, ge=0, le=1000)


class PhotoMeta(BaseModel):
    photo_id: str
    photo_index: int
    filename: str
    width: int
    height: int
    url: str


class ProductItem(BaseModel):
    id: str
    photo_id: Optional[str] = None
    photo_index: Optional[int] = None
    crop_image_id: Optional[str] = None
    crop_url: Optional[str] = None
    bbox: Optional[BBox] = None
    text_bbox: Optional[BBox] = None
    raw_label: str = ""
    rotation: int = 0
    item_no: str = ""
    size: str = ""
    ctns: Optional[float] = None
    pcs_per_ctn: Optional[float] = None
    unit: str = "pcs"
    price: Optional[float] = None
    cbm: Optional[float] = None
    weight: Optional[float] = None


class ImportAIJsonRequest(BaseModel):
    raw_text: str
    coord_format: Literal["auto", "gemini_yx", "xy"] = "auto"
    crop_mode: CropMode = "auto_aspect"


class RecognizePhotoRequest(BaseModel):
    crop_mode: CropMode = "auto_aspect"


class CropRequest(BaseModel):
    photo_id: str
    bbox: BBox
    rotation: int = 0


class ExportExcelRequest(BaseModel):
    session_id: str
    template_id: Optional[str] = "default_order.xlsx"
    uploaded_template_id: Optional[str] = None
    sheet_name: Optional[str] = None
    data_start_row: int = 5
    preallocated_rows: int = 24
    trim_unused_rows: bool = True
    keep_template_item_no_if_empty: bool = True
    preserve_template_row_height: bool = True
    min_row_height_pt: Optional[float] = None
    embed_max_px: int = 1200
    column_mapping: dict[str, str]
    header_overrides: dict[str, str] = Field(default_factory=dict)
    items: list[ProductItem]
    filename: str = "订货单.xlsx"


class LoginRequest(BaseModel):
    password: str


class SaveDefaultTemplateRequest(BaseModel):
    session_id: str
    template_id: Optional[str] = None
    uploaded_template_id: Optional[str] = None
    filename: Optional[str] = None
