"""Upload storage (#5, #15).

Local storage (uploads/) is the fallback — and on Render's free tier it
is EPHEMERAL: the disk is wiped on every redeploy / spin-down, so
uploaded photos/videos will disappear. To make uploads permanent, set
the Cloudinary env vars (CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY,
CLOUDINARY_API_SECRET) in Render → Environment; uploads then go to
Cloudinary and only the URL is stored in the database. No credentials
are invented here — without those env vars, local storage is used.
"""
import os
from pathlib import Path

UPLOADS = Path(__file__).resolve().parent.parent / "uploads"
UPLOADS.mkdir(exist_ok=True)

PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".webm", ".mov"}
MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_VIDEO_BYTES = 20 * 1024 * 1024


def _cloudinary_configured() -> bool:
    return bool(os.environ.get("CLOUDINARY_CLOUD_NAME")
                and os.environ.get("CLOUDINARY_API_KEY")
                and os.environ.get("CLOUDINARY_API_SECRET"))


def save_upload(data: bytes, filename: str, resource_type: str = "image") -> str:
    """Save bytes and return the path/URL to store in the DB.

    Returns a Cloudinary secure URL when Cloudinary is configured,
    otherwise a relative local path like "uploads/player_1_abc123.jpg".
    The caller must already have validated the extension and size and
    generated a server-side filename — client filenames are never used.
    """
    if _cloudinary_configured():
        try:
            import cloudinary
            import cloudinary.uploader
            cloudinary.config(
                cloud_name=os.environ["CLOUDINARY_CLOUD_NAME"],
                api_key=os.environ["CLOUDINARY_API_KEY"],
                api_secret=os.environ["CLOUDINARY_API_SECRET"],
            )
            res = cloudinary.uploader.upload(
                data, resource_type=resource_type,
                public_id=Path(filename).stem, overwrite=True)
            return res.get("secure_url") or res["url"]
        except Exception:
            # Cloudinary down / misconfigured: fall back to local storage
            # rather than failing the upload outright.
            pass
    dest = UPLOADS / filename
    dest.write_bytes(data)
    return f"uploads/{filename}"
