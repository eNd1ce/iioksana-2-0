# handlers package

# === media handlers registration ===
try:
    from . import photo as _photo
    from . import gif as _gif
    from . import video as _video

    def setup_media(client):
        _photo.setup(client)
        _gif.setup(client)
        _video.setup(client)
except Exception as _e:
    # если чего-то нет — не ломаем импорт
    def setup_media(client):
        pass
