# Credits and third-party notices

## AI-generated development

All development of AsciiWall was carried out using artificial intelligence (AI) tools under the direction of 4F686167, the project maintainer. The maintainer defined requirements, tested the software and provided feedback. Code and documentation were generated and revised using AI. No claim of independent authorship of all material is made.

## Upstream inspiration and attribution

AsciiWall is an independent Python/GTK/OpenGL wallpaper project inspired by [asciify-engine](https://github.com/ayangabryl/asciify-engine) and its [gallery](https://asciify.org/), created by ayangabryl. It is not an official port or endorsed by the original author.

Upstream copyright: Copyright (c) 2026 ayangabryl. The upstream [MIT license](https://github.com/ayangabryl/asciify-engine/blob/main/LICENSE) is retained in LICENSE. See also the upstream [third-party notices](https://github.com/ayangabryl/asciify-engine/blob/main/THIRD_PARTY.md). Third-party material remains subject to its applicable licenses.

The provenance of individual shader implementations and character ramps, including the `asciify` ramp, has not been fully established. AI generation does not establish independent authorship or eliminate third-party license obligations. No additional copyright ownership claim is made. If you identify material requiring additional attribution or licensing, please notify the maintainer.

## Runtime dependencies

Python, GTK 3, PyGObject, Cairo/Pycairo, NumPy, GTK Layer Shell, Pango and system OpenGL/EGL libraries are installed separately through the distribution package manager. Their respective licenses apply. Fonts are selected from the user's installed fonts. No separate font binaries or JavaScript vendor libraries are included in this distribution.

## Specific upstream acknowledgments

Several character ramps correspond to those in asciify-engine's
src/studio/characters.ts, including the 70-level character ramp
attributed upstream to Paul Bourke.

Similarities also exist between GLSL hash functions in AsciiWall
and asciify-engine. The original MIT notice is retained.

Upstream archive used for the character, palette and Blue Noise adaptations (including the latest supplied archive):
b3eecd025cec6b1a16ac43b6cb09195d1f02ad90

This comparison is not a guarantee of complete source provenance.

## Experimental finishes update

The five-stop palette values are adapted from asciify-engine `src/kit/shader-palettes.ts` (MIT, Copyright (c) 2026 ayangabryl). The new display shader branches are AI-generated implementations inspired by upstream finish concepts, not a pixel-identical port. No new third-party assets are bundled.


## Additional upstream material

The 128×128 Blue Noise rank table is adapted from asciify-engine `src/studio/blue-noise.ts` (quantized to 8 bits). Six additional character ramps are adapted from `src/studio/characters.ts`. The upstream MIT notice is retained; full third-party provenance is not guaranteed.
