"""Starts the site: python main.py"""

import sys

from basiccms import create_app
from basiccms.config import ConfigError

try:
    app = create_app()
except ConfigError as error:
    sys.exit(f"Configuration problem: {error}")

if __name__ == "__main__":
    from waitress import serve

    settings = app.config["SETTINGS"]
    print(f"Serving {settings.site_name} on http://{settings.host}:{settings.port}")
    serve(
        app,
        host=settings.host,
        port=settings.port,
        threads=8,
    )
