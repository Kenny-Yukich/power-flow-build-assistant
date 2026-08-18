# Power-flow-build-assistant

A Microsoft Copilot Studio agent that turns "I need a flow that does X" into a
verified, step-by-step Power Automate build guide — without inventing connector
names.

Ask it to build something and you get a fixed structure every time: what you're
building, the trigger→action→result shape, a seven-bullet description you paste
straight into Power Automate's Copilot prompt box, then a step-by-step guide to
verify and configure what Copilot generated. It also handles the three requests
that usually derail this kind of agent — troubleshooting a failing flow, sharing
a flow, and explaining how one works — without pretending a new flow needs to be
generated.

## The problem it actually solves

Power Automate Copilot will happily generate a flow from a vague prompt, and the
result looks right. The failure mode isn't that it refuses — it's that it invents
a connector name, an action label, or a premium-licensing claim, and the person
following the guide burns twenty minutes looking for a menu item that doesn't
exist. That erodes trust in the whole platform faster than a flat "I don't know."

So the interesting part of this agent isn't the output format. It's the
**verification discipline** in the system prompt:

- Never state an exact connector, trigger, action, or field label unless it's
  verified from Microsoft's documentation, a user-supplied screenshot, or the
  visible conversation. Otherwise say `exact name not verified` and hand back a
  safe search phrase.
- Premium connectors get flagged explicitly, and unverified premium status is
  labelled as unverified rather than guessed.
- Power Automate Copilot output is always framed as a **starter draft that must
  be reviewed**, never as a finished flow.
- One clarifying question maximum, then a provisional guide with assumptions
  stated — instead of a list of questions that stalls the conversation.

`docs/PROMPT-DESIGN-NOTES.md` has the iteration log: the specific failure modes
found in review and the edits made to close each one. That document is the most
useful thing here if you're writing prompts for a Copilot Studio agent of your
own.

## What's in the box

```
agent/
├── agent.mcs.yml          the system prompt and GPT metadata
├── settings.mcs.yml       channels, auth, generative settings
├── topics/                5 intake topics + 13 system topics
└── knowledge/             two Microsoft Learn knowledge sources
eval/
└── eval-set.csv           26 question/expected-response pairs
tools/
├── set_prefix.py          set your Dataverse publisher prefix before import
└── scrub_audit.py         pre-publish leak scanner
tests/
└── test_agent_definition.py
```

The five intake topics are the domain logic: `BuildFlowIntake`,
`TroubleshootFlowIntake`, `ApprovalFlowIntake`, `HttpApiFlowIntake`, and
`ShareFlowIntake`.

## Importing it

**1. Set your publisher prefix.** Copilot Studio namespaces schema names by your
Dataverse publisher prefix. This repo ships the placeholder `demo_`:

```bash
python tools/set_prefix.py --prefix mycorp --dry-run   # preview
python tools/set_prefix.py --prefix mycorp
```

Find yours in the Power Platform admin center under **Solutions → Publisher**,
or run `pac org who`.

**2. Zip and import.** Zip the contents of `agent/` and import it in Copilot
Studio. Then reconnect the two Microsoft Learn knowledge sources — knowledge
bindings are environment-specific and do not travel with the definition.

**3. Adjust the system prompt.** The prompt says "for your organization." Replace
that with your org's name and add any house rules — which connectors are
approved, where to file tickets, your naming conventions for flows.

## Running the tests

```bash
pip install pytest pyyaml
pytest
```

48 tests. Half are structural — every YAML file parses, required keys exist, the
seven-bullet output contract is intact, the eval set is well formed. The other
half are **leak guards**: they fail if an employer name, tenant GUID, non-example
email address, UNC path, corporate SharePoint host, or `.mcs/` artifact ever
appears in the repo.

That second half is the part worth copying. This agent was extracted from a
working internal deployment, and the guard tests are what make it safe to keep
syncing changes from that deployment without re-auditing 22 files by hand every
time. If you're publishing a Copilot Studio agent, `.mcs/conn.json` is the file
that will leak your tenant — it holds `TenantId`, `EnvironmentId`, `AgentId`, the
Dataverse org URL, and the exporting user's email address. It's the first entry
in `.gitignore` here for that reason.

## Notes and limitations

- **Knowledge sources don't transfer.** The `knowledge/` YAML files reference
  Microsoft Learn URLs, but the actual bindings are created per environment.
  Expect to reconnect them.
- **No test harness for agent responses.** The eval set is 26 question/response
  pairs, but Copilot Studio has no local runner — validation is YAML parsing plus
  reviewing responses by hand against the eval set. If you build a harness for
  this, a PR would be genuinely welcome.
- **Interface labels drift.** The verification rules exist precisely because
  Power Automate's connector and action labels change. The agent is designed to
  degrade to "not verified, here's how to check" rather than go stale silently.
- **Model hint.** `agent.mcs.yml` carries a `modelNameHint`. Change it to
  whatever your environment offers.

## License

MIT — see [LICENSE](LICENSE).

---

<sub>An independent personal project. Not affiliated with, endorsed by, or
representing any employer. All sample data is synthetic. Power Automate,
Copilot Studio, Dataverse, and SharePoint are trademarks of Microsoft
Corporation; this project is not affiliated with or endorsed by Microsoft.</sub>
