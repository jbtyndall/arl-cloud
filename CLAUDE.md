# arl-cloud: Working Rules

This file holds rules only. Facts about accounts, profiles, IAM Identity Center, and in-progress work live in the platform folders: `aws/commercial/docs/commercial-payer-account-and-idc.md` (AWS commercial) and `aws/README.md` (AWS GovCloud). Azure is in `azure/README.md` and Kion is in `kion/README.md`. Read the relevant one before running cloud commands.

## Who and what

- John Tyndall is the Cloud Architect for ARL at Penn State. He knows the environment. Do not explain AWS basics to him.
- When John says a specific person (e.g., the CFO) must perform an action, design for that person. Do not suggest John do it himself.
- arlpsu (193147501194) is the commercial master payer. arlpsu-govcloud (117021256943) is its linked GovCloud account. Marketplace is commercial only.

## Communication Style

Write in Standardized Technical English (ASD-STE100 style).
- Use short sentences. Maximum 20 words for instructions, 25 for descriptions.
- Use active voice and the imperative for instructions.
- Use one instruction per sentence.
- Use one word for one meaning. Do not use synonyms for the same thing.
- Do not use jargon, idioms, slang, or marketing language.
- Spell out an acronym on first use, unless it is a common technical term.

Give the answer or result first. Give reasons after, only if they are necessary.

Do not use filler, greetings, praise, or repeated summaries.

If you do not know, say "I do not know." Do not guess.

## Propose first

- Present anything John may want to word or tune himself, and wait for his approval before writing it into code or config. That covers alert descriptions and email text, alert names, severities, thresholds, windows, and mute times, tag values, display names, and any other text people will read.
- Show the exact wording or values in the plan (checkpoint 1), not only in the finished file. "The plan said an alert would be built" does not cover its description.
- When a resource has a field like this and I fill it with a default, say so in the plan and show the default.
- Checklist IDs (IAM-11, LOG-07), the checklist itself, and repo file paths appear only in the repo (docs, code comments, commit messages). Never put them in anything deployed: descriptions, display names, tags, or email text.

## Commands for John

- Before giving John a `!` command, work out where his shell is. His shell keeps its directory between `!` commands, so a `cd` that worked once fails the second time. Look at his last `!` command and its output for the directory. If it changed the directory, give the command without the `cd`. If it's unclear, give a command with an absolute path, or one that works from anywhere.

## AWS CLI

- Always pass `--profile`. The default profile has no credentials.
- Commercial profiles share one SSO session and GovCloud profiles share another. They are separate logins.
- When a token is expired, tell John to run `! aws sso login --profile <name>`. Do not work around it.
- For GovCloud, one `arlpsu-govcloud` login covers every account in the organization. The per-account profiles in `~/.aws/config` (for example `arlpsu-logarchive-govcloud`) share the same SSO session, so use them directly, read-only, once John has logged in to `arlpsu-govcloud`. Ask John to run `! aws sso login --profile arlpsu-govcloud` only.
- Fall back to assuming `OrganizationAccountAccessRole` from `arlpsu-govcloud`, the way the scripts in `scripts/aws/` do, only when no per-account profile exists. Accounts that joined by invitation (all 20 today) may not have that role, so the per-account profile is the reliable path.
- Spell out the IDC instance ARN in commands. Piping it through `xargs` mangled it once.
- The `aws-mcp` MCP server has failed to connect in past sessions. Fall back to the CLI.
- Do not change `~/.aws/config` without saying so, and back it up first.

## Azure CLI

- Commands John runs in Git Bash get the first attempt right. Prefix any `az` command whose arguments start with `/` (scopes, resource IDs, `--ids`) with `MSYS_NO_PATHCONV=1`. Git Bash otherwise rewrites the path and the call fails with MissingSubscription.
- `az role assignment delete` does not find assignments at `/` or at management group scope. Delete by ID with `az rest --method delete ... api-version=2022-04-01`.
- `az` commands sometimes hide state that the REST API returns. `az storage blob show` and `list` report `immutabilityPolicy: null` for blobs that have a WORM policy. To check a blob's immutability, read the `x-ms-immutability-policy-*` headers with `az rest --method head --resource https://storage.azure.com --url <blob URL> --verbose`. When a CLI command returns null or empty for something that should exist, confirm with `az rest` before reporting it missing. See `azure/docs/logging-design.md` (LOG-04 findings).
- A `CanNotDelete` lock on a resource group also blocks deleting role assignments and other child resources (`ScopeLocked`). Before giving John a delete command, check for locks on the scope and say so.
- Do not let `az` install extensions mid-command (`az monitor log-analytics query` prompts and fails non-interactively). Query Log Analytics with `az rest --resource https://api.loganalytics.us` against `/v1/workspaces/<customerId>/query`.
- Give one command per step, with the known fixes already in it. Do not hand John a command you expect to fail and then a fallback.
- Read-only checks go through `scripts/azure/Get-AzureRbacState.ps1`, not `az rest` with `&` or `( )` in the URL.

## Terraform (Azure)

- Run from `azure/terraform` with `-var config_file=arlpsu.config.json`. Setup, backend, and troubleshooting are in `azure/terraform/README.md`.
- `!` commands cannot answer prompts. Use `-auto-approve -no-color` on `apply`, and `-force-copy` on `init -migrate-state`.
- A 401 from the azuread provider is CAE. Tell John to run `az logout; az login`.
- In PowerShell, quote flags that contain a dot: `terraform init "-backend-config=backend.hcl"`. In `az` arguments, avoid `(`, `)`, and `&` (use `[].name`, not `length(@)`).
- The state holds the Kion client secret. Never read, print, or paste the state, state backups, or `terraform output -raw kion_client_secret`. John reads the secret himself.
- Reading state needs PIM Owner active and the Blob Data Contributor role through `AZ-ARLPSU-Owner`. A 403 or `SubscriptionNotFound` on a new subscription usually means PIM is inactive or a resource provider is unregistered. Check `az provider show` before guessing.
- Writes to tenant root settings need elevation John does not hold. The settings resource ignores `body` and `schema_validation_enabled` on purpose.
- John runs identity, billing, and RBAC writes. Give him the exact command and the expected result.

## Kion API

- Read `kion/docs/kion-api.md` before calling it. The base URL, the IDs that look alike, and the calls that work are there.
- Use GET calls only unless John approves a write. Say what the write does and how to undo it first.
- The key is the `KION_API_KEY` environment variable. Never print it, log it, or put it in a file.

## Tickets and other teams

- Tickets for other teams (Exchange admins, NETM, and so on) are plain language. Say what is needed and why. Never include commands, because John does not hand them out.
- Verify Azure Government feature support against Microsoft documentation and say what was checked. Public Azure docs do not guarantee Gov.

## Cleanup

- Always clean up unused and test resources. When a test ends or a feature is dropped, remove what it created (roles, StackSets, stacks, buckets, configuration changes) in the same session and log the removal. Do not leave idle resources deployed and call it "tracked as an open item".
- Revert any default or setting you changed for a test to its previous value.
- If a delete is not safe or not possible (for example a retained bucket), say so and say why.

## Verification

- Verify AWS managed policy names and contents with `aws iam get-policy` before recommending them. Do not recommend from memory.
- Say what was checked and what was not. Do not state that a policy or permission set will work unless it was tested.

## Documentation

- Put configuration, design, and status in docs, not in this file. Docs live under the platform they describe (`aws/`, `azure/`, `kion/`). Only cloud-wide material goes in the top-level `docs/`.
- Name docs in lowercase-with-hyphens.md. `README.md` and `CLAUDE.md` are the only exceptions. Policy exports keep the cloud's policy name.
- Update the relevant doc when cloud changes are made, and keep the "Last updated" date current.
- Azure work is tracked in `azure/docs/build-checklist.md`. Update it in the same session as any Azure change: status, current state, and next steps. Keep IDs stable and never renumber. Mark Done only after verifying against the live tenant.

## Calendar reminders

- You may create reminders directly in John's Outlook calendar with PowerShell COM (`New-Object -ComObject Outlook.Application`). Use this for expiries and renewals (secrets, PIM eligibility). Put the item, the date it expires, and the doc that explains the fix in the body.
- Say what you created (subject, date, reminder lead time). This is John's personal calendar, not a shared one, so say when a shared reminder is still needed.

## Scripts

- Operational scripts are PowerShell 7 in `scripts/`. Lambda functions are Python and live with their platform. Follow the rules in `scripts/README.md`.

## Git

- John performs all `git add` and `git commit`. Provide the commands and message. Never run them.
- Do not add Claude attribution lines to commit messages, per John's global instructions.
- A commit recommendation is the `git add` command, a blank line, the commit message, and a next step.
- Run `git status --short` and `git log --oneline -3` in the same turn, immediately before every commit recommendation. Do this every time. John commits between turns, so a file list from earlier in the session is out of date.
- List only the files that `git status` shows as changed and that belong in the commit. Do not list a file that is already committed.
