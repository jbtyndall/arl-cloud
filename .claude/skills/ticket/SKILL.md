---
name: ticket
description: Create or update a ticket record in tickets/. Use when John says "new ticket it-xxxxxx", gives a ticket number with the request text, or reports an update on an existing ticket (for example "IT-232444: requester replied ...").
---

# Ticket records

Ticket records live in `tickets/`. Read `tickets/README.md` first for the naming convention and the index. Use `tickets/it-232444.md` as the model for structure and tone.

Arguments: a ticket number (for example `it-232444`), optionally followed by the request text or an update.

## Rules

- File name is the ticket number in lowercase: `tickets/it-232444.md`. The title inside uses uppercase: `IT-232444`.
- Never run `git add` or `git commit`. Finish by giving John the `git add` command, a blank line, the commit message, and a next step. Run `git status` first and list only the files that belong in the commit.
- Do not invent the request. If John did not paste the request text, ask for it.
- Do not mark a reply as sent until John gives you the final text. Until then, put the draft under `## Draft reply` and set the status to `Draft`.
- Replies to other teams are plain language. Say what is needed and why. Never include commands.
- Follow the global writing rules: American English, Oxford comma, no em dashes.
- Do not include secrets, credentials, or personal data beyond the requester's name.
- Set `Last updated` to today's date whenever the file changes.

## New ticket

1. Check whether `tickets/<number>.md` already exists. If it does, switch to the update steps.
2. Work out the platform (AWS, Azure, Kion, or other). Read the relevant docs before drafting: `aws/README.md` and `aws/docs/`, `azure/README.md`, `kion/README.md`. Say which docs you checked and what you did not check.
3. Draft a reply for John to review. Ask questions the docs cannot answer instead of guessing.
4. Create `tickets/<number>.md` with these sections in this order:
   - Title: `# IT-xxxxxx: <short subject>`
   - `Last updated: <date>`
   - A table with Ticket (a link in the form `[IT-xxxxxx](https://help.arl.psu.edu/browse/IT-xxxxxx)`), Requester, Opened, Platform, and Status
   - `## Request` (the original text, quoted)
   - `## Reply sent (<date>)` once John confirms the final text, or `## Draft reply` before that
   - `## What the reply is based on` (repo doc paths and the facts taken from them)
   - `## Open items`
5. Add a row to the index table in `tickets/README.md`: ticket link, subject, status.

## Update an existing ticket

1. Read the existing record.
2. Add the update to the record under a dated heading, for example `## Update (2026-12-10)`. Keep earlier sections intact. Do not rewrite history.
3. Revise `Status` in the header table and `## Open items` to match the new state. Remove open items that are done.
4. Update the status in the `tickets/README.md` index row.
5. If the update changes platform facts (an account created, a firewall rule requested), record the identifier, such as the account name and ID, in the ticket. Update the relevant platform doc too if the change belongs there.

## Convert to a folder

If a ticket gains attachments or evidence, move it to `tickets/<number>/README.md`, put the files beside it, and update the index link. Tell John before doing this.
