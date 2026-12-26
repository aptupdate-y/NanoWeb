# Third-party software

NanoWeb includes original application and installer code licensed under AGPL-3.0. Browser engine artifacts are retrieved unmodified at installation from pinned npm packages. See vendor-lock.json for exact package URLs and SHA-512 integrity.

| Package | Version | License declared by package | Source upstream |
|---|---:|---|---|
| @mercuryworkshop/scramjet | 2.1.0 | AGPL-3.0-only | https://github.com/MercuryWorkshop/scramjet |
| @mercuryworkshop/scramjet-controller | 0.1.0 | AGPL-3.0-only | https://github.com/MercuryWorkshop/scramjet |
| @mercuryworkshop/libcurl-transport | 2.0.6 | AGPL-3.0-only | https://github.com/MercuryWorkshop/libcurl-transport |
| @mercuryworkshop/epoxy-transport | 3.0.2 | AGPL-3.0-only | https://github.com/MercuryWorkshop/epoxy-transport |

Original package license/README/package metadata files, when present, are retained under vendor/notices by the fetch script. Consult upstream sources and license notices. When conveying the combined work or operating a modified AGPL program over a network, provide the applicable corresponding source, including source for the exact versions of bundled components and instructions/scripts needed to build them, as required by their licenses. The project archive provides NanoWeb source; upstream links are references, not a guarantee of compliance for every downstream distribution. Do not remove notices.

Other dependencies:
- Python (PSF license), aiohttp (Apache-2.0) and its dependencies, supplied by the operating system or Python package manager.
- OpenSSL (Apache-2.0 for 3.x), supplied by the OS.
- Optional Cloudflare cloudflared, Apache-2.0, pinned binary and digest in scripts/fetch-cloudflared.py. Source: https://github.com/cloudflare/cloudflared. Not bundled in the release archive.
- Wisp protocol reference: https://github.com/MercuryWorkshop/wisp-protocol.

All trademarks belong to their respective owners. NanoWeb is independent; no endorsement is implied.
