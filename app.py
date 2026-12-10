"""Entrypoint principal da aplicação web Dash — Pulso Econômico Brasil."""

from __future__ import annotations

import os

import dash_bootstrap_components as dbc
from dash import Dash

from src.callbacks import register_callbacks
from src.config import GOOGLE_FONTS_URL
from src.layout import build_layout

app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP, GOOGLE_FONTS_URL],
    title="Pulso Econômico Brasil — Storytelling com Dados",
    suppress_callback_exceptions=False,
    meta_tags=[{"name": "viewport", "content": "width=device-width, initial-scale=1"}],
)

server = app.server
app.layout = build_layout()
register_callbacks(app)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8050))
    app.run(debug=False, host="0.0.0.0", port=port)
