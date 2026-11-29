"""Ghozt Band Cyberpunk Theme - Neon color palette.

Provides CYBERPUNK_THEME_RGB: RGB 0-1 float tuples for use with
Kivy graphics (Color(*COLORS[...])) and widget colors.
Hex values match the README color scheme.
"""

# Hex reference (from README):
#   Background  Deep Black    #0a0e27
#   Panels      Dark Blue     #1a1f3a
#   Primary     Neon Cyan     #00ffff
#   Secondary   Neon Magenta  #ff00ff
#   Highlight   Neon Pink     #ff1493

CYBERPUNK_THEME = {
    'bg_dark': '#0a0e27',
    'bg_panel': '#1a1f3a',
    'neon_cyan': '#00ffff',
    'neon_magenta': '#ff00ff',
    'neon_pink': '#ff1493',
    'neon_green': '#00ff66',
    'neon_yellow': '#ffff00',
    'neon_purple': '#9933ff',
    'status_error': '#ff3333',
    'text_primary': '#f2f2f2',
    'text_secondary': '#99a3bf',
}


def _hex_to_rgb(hex_color):
    """Convert '#rrggbb' to a (r, g, b) tuple of 0-1 floats."""
    hex_color = hex_color.lstrip('#')
    return (
        int(hex_color[0:2], 16) / 255.0,
        int(hex_color[2:4], 16) / 255.0,
        int(hex_color[4:6], 16) / 255.0,
    )


CYBERPUNK_THEME_RGB = {
    name: _hex_to_rgb(value) for name, value in CYBERPUNK_THEME.items()
}
