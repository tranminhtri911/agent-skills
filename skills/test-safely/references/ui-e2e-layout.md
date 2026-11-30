# UI E2E: rendered layout checks and UX findings (FE-010, FE-014)

## Layout check for every UI E2E run

Include a rendered layout check for the screens and states exercised, even if the request only says to run E2E.

- Use `verify-ui` and the available `ui-ux-pro-max` to check, at target widths and affected breakpoints, for: horizontal overflow, overlap, clipping, text wrapping, controls moving to another row, and added rows/items.
- Use targeted DOM assertions where the expected layout can be expressed reliably, and open the rendered screen or captures to judge visual reflow.
- During implementation, reproduce and fix confirmed layout regressions within the task scope, then rerun the failing case and nearby widths.
- In a test-only run, record the defect and its reproduction evidence.
- Include long content and enough synthetic items to trigger wrapping or scrolling where relevant.
- Passing clicks/text assertions does not establish layout quality. Report behavior results and the layout inspection evidence separately, including any layout checks not performed.

## UX findings

Also report unusual UI or UX that conflicts with the established product context, target users/roles or business flow (for example SaaS workspace/billing context or end-user task clarity).

- Include evidence, user impact and a suggested improvement or clarification.
- Distinguish confirmed defects from uncertain concerns and optional suggestions.
- Report these findings even when tests pass, without expanding the task into an unrequested redesign or business-rule change.
