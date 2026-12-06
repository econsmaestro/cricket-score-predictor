---
name: Company email
description: Which email address the owner wants used for contact and outgoing mail.
---
The owner wants cricpredict.team@gmail.com used both to be contacted on (owner notifications) and to contact others (outgoing app emails, replies sent on their behalf).

**Why:** the user said the company email "looks more polished" and is the one they wish to be contacted on and use to contact others.

**How to apply:** send owner notifications there and use it as the sender. The connected Gmail integration lacks profile/read scopes, so the app cannot discover its own address — it is configured via env vars instead.
