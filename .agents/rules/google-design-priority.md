---
trigger: model_decision
description: Prioritize Google Design Workflow, installed Google design skills, and docs/design-knowledge-base.md for any webpage, UI, CSS, image, or video task.
---

# Design Workflow Priority Rule

When the user asks to create, redesign, or polish a **webpage / UI / CSS**, **image**, or **video**:

1. **Read & Follow `google-design-workflow`** (`~/.agents/skills/google-design-workflow/SKILL.md`) first.
2. **Reference the Knowledge Base** at [docs/design-knowledge-base.md](file:///C:/AI/asset100/docs/design-knowledge-base.md).
3. **For Web/UI tasks**:
   - Check/extract `DESIGN.md` (`stitch-extract-design-md`), structure requirements (`enhance-prompt`), verify modern web APIs (`modern-web-guidance`), apply visual craft (`gemini-frontend-design`), and check accessibility (`a11y-debugging`).
4. **For Image tasks**:
   - Use the **Nano Banana** natural-language prompt structure + Keep Clause before invoking `image-generator`.
5. **For Video tasks**:
   - Use the **Veo 3.1** 5-part director formula (`[Camera] + [Subject] + [Action] + [Setting] + [Style]` + Audio Cues).
