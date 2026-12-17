# Edit Project format v1 (`syt.edit_project`)

Silent handoff package written under `{project}/edit_project/` after a successful Semantic YT Studio render. Consumed by the separate **Semantic Cut** editor. Not a CapCut draft.

## Layout

```
edit_project/
  project.json
  timeline.json
  media/
    manifest.json
    vo/ …
    video/ …
    image/ …
    audio/ …
  README.txt
```

## `project.json`

| Field | Type | Notes |
|-------|------|--------|
| `format_version` | int | `1` |
| `format_id` | string | `"syt.edit_project"` |
| `project_id` | string | Studio project id |
| `title` | string | |
| `source_app` | string | `"Semantic YT Studio"` |
| `source_project_root` | string | Absolute path (informational) |
| `created_at` | string | ISO timestamp |
| `resolution` | string | e.g. `"1920x1080"` |
| `fps` | number | usually `30` |
| `duration` | number | Voiceover end (`audio_end`) |
| `render_settings` | object | zoom, captions, smart-editing snapshot, style flags |
| `warnings` | string[] | e.g. hybrid/story limitations |
| `parity` | object | `{ "shared_renderer": true, "voiceover_spine": true }` |

## `media/manifest.json`

Array of:

| Field | Type |
|-------|------|
| `media_id` | string |
| `rel_path` | string under `media/` |
| `kind` | `voiceover` \| `video` \| `image` \| `music` \| `sfx` \| `ambience` \| `other` |
| `original_name` | string |
| `sha256` | string |
| `bytes` | int |
| `duration` | number (0 for stills when unknown) |
| `width` / `height` | number or null |
| `role_hint` | string |

Media files are **copied** (no symlinks). Timeline clips reference `media_id` only.

## `timeline.json`

| Field | Notes |
|-------|--------|
| `version` | `1` |
| `audio_end` | float |
| `tracks` | `{ id, type, name, locked, muted, solo }` |
| `clips` | see below |

Track `type` values: `video`, `overlay`, `image`, `text`, `graphics`, `voiceover`, `music`, `ambience`, `sfx`.

### Clip

| Field | Notes |
|-------|--------|
| `id` | string |
| `track_id` | string |
| `start` / `end` | timeline seconds |
| `media_id` | string or null |
| `source_in` / `source_out` | media trim |
| `speed` / `volume` / `muted` | |
| `transform` | scale, position_x/y, rotation, opacity, crop |
| `motion` | null or `{ type: "ken_burns", style, amount, zoom_in }` |
| `transition_in` / `transition_out` | `{ type, duration, direction }` |
| `animation_in` / `animation_out` | `{ preset, duration }` |
| `text` / `graphics` | optional payloads |
| `effects` | array (empty in v1; reserved) |
| `baked` | bool |
| `metadata` | scene_number, studio_event_id, … |
| `volume_keyframes` | optional `[{ t, v }, …]` (music ducking) |

Effects live on the **clip/slot**. Replacing `media_id` keeps motion, transitions, and animations.

## Kill switch

Default **on**. Disable with env `SYT_EXPORT_EDIT_PROJECT=0` (or settings key `export_edit_project: false`). No Settings UI.

## Cleanup

When the user confirms “Delete downloaded assets?”, Studio also removes `edit_project/` silently (dialog text unchanged).
