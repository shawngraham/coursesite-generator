---
title: Instructor & Colophon
nav_title: About
nav_order: 6
section: "{{config.course_code}} • Course Info"
subtitle: Office hours, contact details, and how this site is built.
---

## Instructor Information

- **Course:** {{config.site_title}} ({{config.term}})
- **Department:** {{config.department}}
- **Instructor:** {{config.instructor.name}}
- **Office Hours:** {{config.instructor.office_hours}} ({{config.instructor.office_location}})
- **Email:** [{{config.instructor.email}}](mailto:{{config.instructor.email}})

## Site Colophon

This course website is generated from Markdown and `config.json` via `build.py` and served on GitHub Pages.
