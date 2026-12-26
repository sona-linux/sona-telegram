# Sona Telegram: files of this computer, made ready to be sent, without a
# window: what kind a file is, a photo made as small as Telegram wants it,
# how long a video is, who sings a song.
#
# Copyright (C) 2026 Chase and the Sona team. GPL-3.0-or-later.

import mimetypes
import os
import re
import time

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, Gio, GLib  # noqa: E402

PHOTO_SIDE = 2560           # pixels; Telegram makes no photo larger
STORY = 1080, 1920          # and wants a story to be just this
PHOTOS = ("image/jpeg", "image/png", "image/webp", "image/bmp", "image/tiff", "image/heif", "image/avif")
ALBUM = 10                  # Telegram takes this many together
UNKNOWN = "application/octet-stream"


def type_of(path):
    kind, sure = Gio.content_type_guess(path, None)
    if not sure:
        try:
            with open(path, "rb") as f:
                kind, _sure = Gio.content_type_guess(path, f.read(4096))
        except OSError:
            pass
    mime = Gio.content_type_get_mime_type(kind) or UNKNOWN
    # Without the desktop's list of file types, by the end of the name.
    return mime if mime != UNKNOWN else mimetypes.guess_type(path)[0] or UNKNOWN


def kind_of(path):
    """photo, video, gif, audio or file."""
    mime = type_of(path)
    if mime in PHOTOS:
        return "photo"
    if mime == "image/gif":
        return "gif"
    if mime in ("video/mp4", "video/quicktime"):
        return "video"
    if mime.startswith("audio/"):
        return "audio"
    return "file"


def picture_of(path):
    """The picture in a file: no side over PHOTO_SIDE, turned the right
    way, and white where one could look through."""
    info = GdkPixbuf.Pixbuf.get_file_info(path)
    width, height = info[1], info[2]
    if max(width, height) > PHOTO_SIDE:
        picture = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, PHOTO_SIDE, PHOTO_SIDE, True)
    else:
        picture = GdkPixbuf.Pixbuf.new_from_file(path)
    picture = picture.apply_embedded_orientation() or picture
    if picture.get_has_alpha():
        picture = picture.composite_color_simple(picture.get_width(), picture.get_height(),
                                                 GdkPixbuf.InterpType.BILINEAR, 255, 64, 0xFFFFFF, 0xFFFFFF)
    return picture


def save_photo(picture, path, folder, now=None):
    """Writes a photo that is made from the file at path, without what a
    camera wrote into that (where it was taken). app.py takes these away
    after some days."""
    out = os.path.join(folder, "photo-%d-%s.jpg" % (int((now or time.time()) * 1000), os.path.basename(path)[:40]))
    picture.savev(out, "jpeg", ["quality"], ["88"])
    return out


def photo(path, folder, now=None):
    """(path, width, height) of a photo as Telegram takes it."""
    picture = picture_of(path)
    return save_photo(picture, path, folder, now), picture.get_width(), picture.get_height()


def story_photo(path, folder, now=None):
    """The path of a photo as Telegram wants a story: upright, of just
    that size. All of the photo is there, with black around it."""
    picture = picture_of(path)
    width, height = STORY
    by = min(width / picture.get_width(), height / picture.get_height())
    w, h = max(1, round(picture.get_width() * by)), max(1, round(picture.get_height() * by))
    whole = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width, height)
    whole.fill(0x000000FF)
    picture.scale_simple(w, h, GdkPixbuf.InterpType.BILINEAR).copy_area(
        0, 0, w, h, whole, (width - w) // 2, (height - h) // 2)
    return save_photo(whole, path, folder, now)


def about_media(path):
    """{duration, width, height, title, performer} of a video or music, as
    far as GStreamer can tell."""
    out = {"duration": 0, "width": 0, "height": 0, "title": "", "performer": ""}
    try:
        gi.require_version("Gst", "1.0")
        gi.require_version("GstPbutils", "1.0")
        from gi.repository import Gst, GstPbutils
        Gst.init(None)
        info = GstPbutils.Discoverer.new(5 * Gst.SECOND).discover_uri(GLib.filename_to_uri(os.path.abspath(path), None))
        out["duration"] = int(round(info.get_duration() / Gst.SECOND))
        for stream in info.get_video_streams():
            if not stream.is_image():
                out["width"], out["height"] = stream.get_width(), stream.get_height()
                break
        tags = info.get_tags()
        if tags is None and info.get_audio_streams():
            tags = info.get_audio_streams()[0].get_tags()
        if tags is not None:
            for key, tag in (("title", Gst.TAG_TITLE), ("performer", Gst.TAG_ARTIST)):
                got, value = tags.get_string(tag)
                if got:
                    out[key] = value
    except (ImportError, ValueError, GLib.Error, AttributeError):
        pass
    return out


def content(path, caption, folder, as_file=False, hidden=False, goes=None):
    """The InputMessageContent for a file; caption is a formattedText.
    goes: a MessageSelfDestructType, for a photo or video that goes away
    after they opened it."""
    kind = "file" if as_file else kind_of(path)
    local = {"@type": "inputFileLocal", "path": path}
    if kind == "photo":
        try:
            small, width, height = photo(path, folder)
        except GLib.Error:
            kind = "file"
        else:
            return {"@type": "inputMessagePhoto", "photo": {
                "@type": "inputPhoto", "photo": {"@type": "inputFileLocal", "path": small},
                "width": width, "height": height}, "caption": caption, "has_spoiler": hidden,
                "self_destruct_type": goes}
    if kind == "video":
        about = about_media(path)
        return {"@type": "inputMessageVideo", "video": {
            "@type": "inputVideo", "video": local, "duration": about["duration"], "width": about["width"],
            "height": about["height"], "supports_streaming": True}, "caption": caption, "has_spoiler": hidden,
            "self_destruct_type": goes}
    if kind == "gif":
        return {"@type": "inputMessageAnimation", "animation": {"@type": "inputAnimation", "animation": local},
                "caption": caption, "has_spoiler": hidden}
    if kind == "audio":
        about = about_media(path)
        return {"@type": "inputMessageAudio", "audio": {
            "@type": "inputAudio", "audio": local, "duration": about["duration"],
            "title": about["title"] or os.path.splitext(os.path.basename(path))[0],
            "performer": about["performer"]}, "caption": caption}
    return {"@type": "inputMessageDocument", "document": {
        "@type": "inputDocument", "document": local, "disable_content_type_detection": True}, "caption": caption}


def goes_away(after):
    """A MessageSelfDestructType: after "" it stays, "0" it can be opened
    once, "10" it goes away ten seconds after they opened it."""
    if not after:
        return None
    if after == "0":
        return {"@type": "messageSelfDestructTypeImmediately"}
    return {"@type": "messageSelfDestructTypeTimer", "self_destruct_time": int(after)}


GROUP = {"inputMessagePhoto": "seen", "inputMessageVideo": "seen", "inputMessageAudio": "heard",
         "inputMessageDocument": "files"}


def albums(contents):
    """Contents put together as Telegram sends them: photos and videos,
    music, and files, up to ten together; the rest one by one."""
    out = []
    for c in contents:
        group = GROUP.get(c["@type"])
        if group and out and len(out[-1]) < ALBUM and GROUP.get(out[-1][-1]["@type"]) == group:
            out[-1].append(c)
        else:
            out.append([c])
    return out


def place_of(words):
    """(latitude, longitude) from "40.71, -74.00", or from an address of
    Google Maps, OpenStreetMap or Apple Maps; or None."""
    words = (words or "").strip()
    number = r"(-?\d{1,3}(?:\.\d+)?)"
    for pattern in (r"@%s,%s" % (number, number), r"[?&](?:q|ll|query|sll|destination)=(?:loc:)?%s(?:,|%%2C)\+?%s"
                    % (number, number), r"#map=\d+/%s/%s" % (number, number),
                    r"mlat=%s&mlon=%s" % (number, number), r"^geo:%s,%s" % (number, number),
                    r"^%s\s*[,; ]\s*%s$" % (number, number)):
        found = re.search(pattern, words)
        if found:
            lat, lon = float(found.group(1)), float(found.group(2))
            if abs(lat) <= 90 and abs(lon) <= 180:
                return lat, lon
    return None
