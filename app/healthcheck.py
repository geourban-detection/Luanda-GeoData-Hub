from __future__ import annotations

import ssl
from urllib.request import urlopen

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    scheme = "https" if settings.tls_cert_file else "http"
    url = f"{scheme}://127.0.0.1:8000/health/ready"
    context = ssl._create_unverified_context() if scheme == "https" else None
    with urlopen(url, timeout=3, context=context) as response:
        if response.status != 200:
            raise SystemExit(f"API readiness returned HTTP {response.status}")


if __name__ == "__main__":
    main()
