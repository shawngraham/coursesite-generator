---
title: Course Overview
nav_title: Home
nav_order: 1
section: HISTXXX A Static Course Website
subtitle: Everyone loves a site generator
description: Home page for your course
---

I got tired of always fighting with other people's jekyll or hugo or whatever course site generators. So I figured, what the hell. Behold! A single python script that drops your markdown through a template and spits out a course website.

And yeah, I know:

![https://imgs.xkcd.com/comics/isolation.png](https://imgs.xkcd.com/comics/standards.png)


## Local Development

```bash
python build.py
python -m http.server --directory docs 8000
```

Open http://localhost:8000 in your browser. Click Eras in the header (or press E) to switch between PLATO IV, Dial-Up BBS, Early Web (1995), Web 2.0, and Modern modes, or link directly with ?era=plato, ?era=bbs, ?era=web1995, ?era=web20, or ?era=modern.

Adding Course Content

Create or edit .md files inside content/ and rerun python build.py. Supported media shortcodes:

```
    {{image src="static/media/example.png" alt="..." caption="..."}}

    {{video src="static/media/clip.mp4" caption="..."}} or {{video youtube="VIDEO_ID" caption="..."}}

    {{audio src="static/media/clip.wav" title="..." caption="..."}}

    {{map lat="40.11" lon="-88.22" zoom="13" label="..." caption="..."}}

    {{model src="static/media/artifact.glb" alt="..." caption="..."}}

    {{iframe src="https://..." title="..." height="400" caption="..."}}
```

## example:

{{image src="static/media/arpanet-1969.svg" alt="Diagram of the December 1969 4-node ARPANET topology" caption="Figure 1: The original four ARPANET Interface Message Processor (IMP) nodes in December 1969."}}

## Ok, so:

1. Update your content.
2. Set up your config.json as desired.
3. Run `python build.py` to generate the `docs/` output folder and starter media files.
4. Preview locally with `python -m http.server --directory docs 8000`.
5. Push to GitHub and enable **Settings → Pages → GitHub Actions** (using `.github/workflows/deploy.yml`) or **Deploy from a branch (`main` / `/docs`)**.

To spin up a new course (e.g., HIST5706 without the Era switcher, or another media history course with it enabled):

Edit config.json (change course_code, site_title, instructor, quick_info, eras.storage_key, and optionally set "eras": { "enabled": false }).

