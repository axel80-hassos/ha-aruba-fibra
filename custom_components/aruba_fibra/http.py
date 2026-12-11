"""Download dei PDF delle fatture, solo per utenti autenticati.

I PDF stanno in /config/aruba_fibra (non in /config/www, che è pubblica):
contengono codice fiscale, indirizzo e IBAN. La card ottiene un link firmato
e temporaneo con il comando websocket 'auth/sign_path'.
"""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path
import re

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import PDF_API, PDF_DIR

_SAFE = re.compile(r"^[A-Za-z0-9_]{6,64}$")


class ArubaPdfView(HomeAssistantView):
    """GET /api/aruba_fibra/pdf/<numero>"""

    url = PDF_API + "/{numero}"
    name = "api:aruba_fibra:pdf"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._dir = Path(hass.config.path(PDF_DIR))

    async def get(self, request: web.Request, numero: str) -> web.StreamResponse:
        if not _SAFE.match(numero):
            return web.Response(status=HTTPStatus.BAD_REQUEST)
        path = self._dir / f"{numero}.pdf"
        if not await self._hass.async_add_executor_job(path.is_file):
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.FileResponse(
            path,
            headers={
                "Content-Type": "application/pdf",
                "Content-Disposition": f'inline; filename="Aruba_{numero}.pdf"',
                "Cache-Control": "private, no-store",
            },
        )
