# Credits and third-party notices

AsciiWall is an independent Python/GTK/OpenGL wallpaper project inspired by [asciify-engine](https://github.com/ayangabryl/asciify-engine) and its [gallery](https://asciify.org/), created by ayangabryl. It is not an official port or endorsed by the original author. Development included assistance from ChatGPT.

The supplied project archive contains an MIT license bearing Copyright (c) 2026 ayangabryl. That notice is retained in LICENSE. The upstream license and the origin of individual shader implementations and character ramps must be independently verified before public redistribution. This document does not claim that all code was independently written or that every component is covered by MIT.

## Runtime dependencies

Python, GTK 3, PyGObject, Cairo/Pycairo, NumPy, GTK Layer Shell, Pango and system OpenGL/EGL libraries are installed separately through the distribution package manager. Their respective licenses apply. Fonts are selected from the user's installed fonts; no font binaries are included in this archive.

No bundled JavaScript libraries or font binaries were present in the supplied archive. This is not a complete source-provenance audit. Consult the upstream third-party notices and retain all applicable notices for any reused material before publication.

The upstream repository and MIT copyright notice were checked on December 9, 2026. The upstream source tree could not be retrieved for a full comparison in the audit environment. In particular, the `asciify` character ramp and the GPU effect implementations require provenance review. The existing license notice is preserved; no additional ownership claim is made.
