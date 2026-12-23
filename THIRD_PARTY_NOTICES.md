# Third-Party Notices

This bundle contains no third-party game assets, source code, audio, datasets
or font files of its own. It is an original game and pipeline written for this
order; rendered frames are original images produced with the Aileron font that
ships inside the installed Pillow build. The following external software is
used at **runtime or development time only** and is not redistributed inside
`src/`, `data/` or `evidence/`.

| Component | Version tested | Role | License | Source |
|---|---|---|---|---|
| CPython | 3.14.0 | runtime interpreter | PSF License 2.0 | <https://www.python.org/> |
| Pillow | 12.1.1 | PNG encoding/decoding, vector drawing, bundled default font | MIT-CMU (HPND-style) | <https://python-pillow.org/> / <https://github.com/python-pillow/Pillow> |
| Aileron Regular | bundled with Pillow 12.1.1 | the only typeface drawn into frames, loaded with `ImageFont.load_default(size=...)` | "No Rights Reserved" (public-domain-style dedication; use, modification and redistribution permitted by the author) | <https://dotcolon.net/fonts/aileron> |
| Git | 2.56.1 / 2.5x | provenance (`git_commit`, `git_tag`, clean-tree check); not needed to run the game | GPL v2 (not linked or redistributed) | <https://git-scm.com/> |

Notes:

- No font file is copied into this repository. Frame text is rasterised with
  the Aileron Regular font that ships inside the installed Pillow build; the
  author's page states "Aileron is No Rights Reserved" and allows use,
  modification and redistribution.
- Pillow is installed from PyPI or a wheel (`pip install -r requirements.txt`);
  its license text ships with the installed package. Only the standard
  library and Pillow are imported by this project (plus the optional `git`
  command for provenance).
- Checksums of the delivered PNG frames are specific to the recorded
  environment (Pillow 12.1.1, Python 3.14.0). `verify_trajectory.py --no-render`
  still verifies all state/input/CSV hashes when re-rendering is unavailable.
- No real production data, credentials, personal information, account data or
  third-party game assets are included anywhere in this bundle.

## Pillow wheel bundled components

Pillow binary wheels statically link several third-party libraries. They
arrive with the installed Pillow wheel and are **not** redistributed by this
bundle (`src/`, `data/` or `evidence/`). In the tested environment, the
installed file `pillow-12.1.1.dist-info/licenses/LICENSE` (76,436 bytes)
contains the combined license text for Pillow and the following components:

| Component | Version in tested wheel |
|---|---|
| brotli | 1.2.0 |
| freetype | 2.14.1 |
| harfbuzz | 12.3.0 |
| lcms2 | 2.17 |
| libavif | 1.3.0 |
| libjpeg-turbo | 3.1.3 |
| libpng | 1.6.53 |
| libwebp | 1.6.0 |
| openjpeg | 2.5.4 |
| tiff | 4.7.1 |
| xz | 5.8.2 |
| zlib-ng | 2.3.2 |

The exact set can vary with the wheel build and platform; consult the
installed `dist-info` license file or Pillow's repository
(<https://github.com/python-pillow/Pillow>) for the complete texts. This
project only calls Pillow's Python API (PNG encode/decode, ImageDraw and
ImageFont); it does not link these components directly, and Pillow packages
its own license texts when installed.
