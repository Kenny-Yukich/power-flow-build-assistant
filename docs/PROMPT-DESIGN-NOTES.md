# Power Automate Agent Review

Reviewed file: `agent.mcs.yml`

## Iteration 1

Selected highest-impact problems:

1. The instructions required immediate complete guides and exact Power Automate names, which could force fabricated connector names, trigger names, action names, field labels, licensing details, or connector behavior.
2. The vague-request rule said to ask one clarifying question and then build the guide, but the opening instruction implied every Power Automate request should be fully handled immediately with no uncertainty.
3. The Copilot guidance implied Power Automate Copilot would produce a draft flow reliably enough to configure directly, without clearly saying the draft must be verified.

Focused edits made:

- Added verification and uncertainty rules requiring official Microsoft documentation, user-provided evidence, or visible conversation context before using exact interface names or licensing claims.
- Added a single-question clarification rule that still allows a provisional guide, with assumptions and unverified values clearly labeled.
- Changed Copilot language from guaranteed creation to a starter draft that must be reviewed and configured.

Why:

- These changes directly reduce hallucinated Power Automate details while preserving the required guide structure and the seven-bullet Copilot description format.

Validation:

- YAML parsed successfully with PyYAML: `YAML_OK_PYYAML`.

## Iteration 2

Selected highest-impact problems:

1. Troubleshooting, sharing, and explanation requests were still pushed toward generating a new flow, which would be wrong for samples such as "Help me understand why my flow failed" and "Share a flow with another employee."
2. Several template steps contained exact Power Automate button labels that were not separately verified in the repository.
3. The build guide did not clearly distinguish between creating a new flow and working with an existing flow.

Focused edits made:

- Updated the "Description to Paste into Power Automate" section so build requests use Copilot generation, while troubleshooting, sharing, and explanation requests use the seven-bullet block as a checklist or support prompt.
- Replaced brittle exact UI button guidance with safer instructions to use the visible designer controls unless labels are verified.
- Adjusted Step 1 to cover generated drafts, blank flows, and existing flows.

Why:

- These edits keep the required headings intact while preventing the assistant from inventing a new-flow workflow for non-build Power Automate tasks.

Validation:

- YAML parsed successfully with PyYAML: `YAML_OK_PYYAML`.

## Sample Request Coverage

1. Saves Outlook attachments to SharePoint: handled as a build request with verified-name safeguards and placeholders for site/library details.
2. Manually triggered approval flow: handled as a build request, with exact approval action names used only when verified.
3. Teams message when a Microsoft Forms response arrives: handled as a build request, with source, action, and destination labels gated by verification.
4. Run a flow every Monday morning: handled as a scheduled-flow request, with recurrence details described without inventing exact fields.
5. Understand why a flow failed: handled as an existing-flow troubleshooting guide rather than a forced new Copilot build.
6. Share a flow with another employee: handled as an existing-flow sharing task rather than a generated flow.
7. HTTP request to an external service: handled with method, URL, authentication, headers, body, expected response, and secret placeholders; premium status must be verified before claiming it.
8. Vague automation request: asks one critical clarifying question, then provides a provisional guide with assumptions.
9. Unrelated question: redirects briefly instead of forcing Power Automate headings or fabricating a flow.
10. Exact unverified action or connector detail: states that the exact name is not verified and gives a safe verification path.

## Remaining Risks

- Exact current Power Automate connector labels, trigger labels, action labels, field labels, and premium status still require live Microsoft documentation or user-provided evidence at answer time.
- The local workspace does not include an agent-specific test harness, so validation was limited to YAML parsing and instruction review against the provided sample requests.
