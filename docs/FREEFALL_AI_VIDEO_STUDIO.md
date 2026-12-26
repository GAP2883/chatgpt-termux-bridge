# Freefall AI Video Studio

Status: Architecture proposal / implementation plan
Date: 2026-12-26

## Selected operating model

- Orchestrator: extend the existing ChatGPT Termux Bridge MCP server.
- Automation: approval-gated at each consequential production stage.
- Project storage: Google Drive, with a local working cache only where required.
- Compatibility: additive changes only. Preserve the existing Termux polling protocol, fixed action allowlist, NotebookLM companion, Octop actions, My Mobile Render Cloud actions, Freefall projects, credentials, and current Render deployment.
- Development branch: feature/freefall-ai-video-studio (branched from master). Do not merge or deploy until reviewed and explicitly approved.

## Architecture

ChatGPT is the creative director and user-facing controller. The Bridge is the authenticated orchestration and project-state service. External applications remain independent workers/tools:

1. NotebookLM / Gemini
   - Prepare source-grounded research and the complete Hindi narration/script.
   - Use the existing NotebookLM Android Companion only for supported UI actions.
   - Prefer documented Gemini APIs for deterministic script/audio tasks where available and separately configured.
   - Do not assume NotebookLM has a public API for Audio Overview or video generation.
2. Google Flow
   - Generate visual references, characters, shots, and scene clips.
   - No public Flow automation API is assumed. Initially use a user-operated Flow session or an explicitly approved browser/UI automation adapter. Never store Google passwords or bypass MFA.
3. Antigravity
   - Acts as the local editing/build worker through its own MCP/local workspace.
   - Receives a project manifest and approved assets; uses available editing tools (for example FFmpeg/Blender) to assemble, synchronize narration, subtitles, music, and render.
   - It must not be assumed to expose a remote API until an actual supported interface is configured.
4. Google Drive
   - Stores project manifest, source text, approved script, audio, generated clips, edit timeline, render, and delivery metadata.
   - OAuth tokens belong in encrypted environment/secret storage, never in Git or project manifests.

High-level flow:

ChatGPT -> Bridge MCP -> project state / approval queue -> Drive project folder
                                      |-> NotebookLM/Gemini script and audio stage
                                      |-> Flow visual generation stage
                                      |-> Antigravity editing/render stage
                                      -> validation and final Drive delivery

## Project lifecycle

Use explicit states and immutable stage outputs:

DRAFT -> SOURCE_READY -> SCRIPT_PENDING_APPROVAL -> SCRIPT_APPROVED
-> AUDIO_PENDING_APPROVAL -> AUDIO_APPROVED
-> VISUALS_PENDING_APPROVAL -> VISUALS_APPROVED
-> EDIT_PENDING_APPROVAL -> RENDER_PENDING_APPROVAL -> COMPLETE

Each stage records provider, input/output Drive file IDs, timestamps, status, error summary, and approval actor/time. Retries must be idempotent and must not overwrite approved assets. Store new revisions as new files/revisions.

## Initial MCP tool surface

Read-only / project management:
- video_studio_status
- video_studio_list_projects
- video_studio_get_project
- video_studio_list_assets
- video_studio_get_approval_queue

Project creation and preparation:
- video_studio_create_project
- video_studio_attach_source_text
- video_studio_create_scene_plan
- video_studio_prepare_drive_folder

Approval-gated transitions:
- video_studio_submit_stage
- video_studio_approve_stage
- video_studio_reject_stage
- video_studio_retry_stage

Provider adapters (added only when verified):
- notebooklm_companion_status / notebooklm_script_handoff
- gemini_script_generate / gemini_tts_generate
- flow_prepare_scene_prompts / flow_import_approved_clips
- antigravity_prepare_edit_package / antigravity_render_status / antigravity_import_render

Do not expose generic shell, arbitrary URL fetch, arbitrary local path, arbitrary browser actions, or unrestricted Drive operations as MCP tools. Use fixed actions, validated project IDs, scoped Drive folder IDs, size limits, MIME checks, and audit logs.

## Approval policy

Approval is mandatory before:
- submitting paid/credit-consuming generation jobs;
- sending source material to an external provider;
- accepting or replacing the approved narration/script;
- accepting generated clips into the edit;
- rendering/exporting the final deliverable;
- publishing or sharing the final video outside the user's private Drive folder.

Read-only status and project listing may run without approval. No unattended spend or public publishing.

## Storage layout in Google Drive

Freefall AI Video Studio/
  projects/<project-id>/
    project.json
    source/
    research/
    script/
    audio/
    visual-references/
    flow-clips/
    edit/
    renders/
    delivery/

The manifest stores Drive file IDs and metadata, not OAuth tokens or secrets. Use a Drive API adapter with least-privilege scopes and a dedicated root folder selected by the user.

## Security and preservation

- Keep existing Bridge API key, device token, MCP path secret, and NotebookLM companion token separate.
- Never print or commit secrets; do not request passwords or MFA codes.
- Keep the existing phone agent fixed-action allowlist; no arbitrary shell tool.
- Add a separate video-studio module and database tables/migrations; do not rewrite existing job tables or routes.
- Back up/migrate SQLite data before schema changes; use additive migrations only.
- Keep Freefall-Brain, Freefall-Android, OpenPhone Gap, Colab connector, Octop, and My Mobile Render Cloud independent.
- No changes to Render environment variables or deployment settings until explicitly approved.
- Feature branch only until tests, security review, and user approval pass.

## Implementation phases

### Phase 0 — Baseline and compatibility (first)
- Record master commit and existing endpoint/tool inventory.
- Run tests and inspect current Render configuration without changing it.
- Add architecture documentation and a feature-branch test plan.
- Confirm persistent storage availability for the current SQLite DB.

### Phase 1 — Core project manager (no external provider automation)
- Add isolated video_studio module and additive SQLite tables.
- Implement project, asset metadata, stage state, approvals, and audit log.
- Add MCP read/write tools with strict schemas and idempotency keys.
- Add tests proving existing Bridge routes and actions remain unchanged.

### Phase 2 — Google Drive adapter
- Create/select one dedicated Drive root folder.
- Implement scoped create/list/download/upload operations using OAuth.
- Test folder isolation, file-size limits, MIME validation, and token secrecy.

### Phase 3 — Script and narration
- Integrate Gemini API only after API key configuration and user consent.
- Keep NotebookLM Companion as an optional UI-assisted source/research route.
- Preserve the full source story and track coverage so no paragraphs are silently omitted.
- Require script and audio approval before visual production.

### Phase 4 — Google Flow handoff
- Generate scene prompts, shot list, character/style references, and naming manifest.
- Start with user-operated Flow generation and approved clip upload to Drive.
- Add browser/UI automation only after confirming a supported, stable session mechanism and explicit user approval.

### Phase 5 — Antigravity editing handoff
- Generate an edit package: ordered clips, narration, music, subtitles, timing notes, and render settings.
- Antigravity runs local editing with installed skills/tools.
- Return render metadata and final MP4 to the project Drive folder.
- Validate duration, audio presence, clip order, subtitles, and file integrity.

### Phase 6 — End-to-end pilot
- Pilot with the Durvasa Rishi / Gopis / Yamuna story.
- Compare the final narration against the full original story.
- Verify every scene is represented and both Yamuna statements are preserved exactly.
- Review output quality, permissions, cost, retries, and recovery before production use.

## Acceptance criteria

- Existing Bridge health, MCP tools, phone polling, NotebookLM companion, Octop, and mobile-render actions continue to work.
- No existing file or project is overwritten.
- Every project stage has a visible state and audit record.
- No paid generation, final render, or external publication occurs without approval.
- All project assets are stored in the chosen Drive folder and referenced by stable Drive IDs.
- The final video can be reproduced from the approved manifest and assets.

## Open implementation dependencies

- Google Drive OAuth application/consent and least-privilege scopes.
- Gemini API key if Gemini API generation is selected; this is separate from NotebookLM access.
- User-approved method for Flow handoff; no public Flow API is assumed.
- Antigravity MCP/local worker configuration and available editing skills.
- Persistent Render disk or managed database decision for project state.
