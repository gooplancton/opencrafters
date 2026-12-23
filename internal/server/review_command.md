---
description: Review your solution to an OpenCrafters stage, like a pull request
argument-hint: "[stage number]"
allowed-tools: Bash(opencrafters review:*), Write(.opencrafters-review.json), Edit(.opencrafters-review.json)
---

Review my solution to an OpenCrafters stage and post the feedback to the OpenCrafters web app.

Stage: $ARGUMENTS (if this is blank, use the last stage I completed)

1. Run `opencrafters review context <stage>`, or `opencrafters review context` for the last completed stage. It prints the stage's instructions, what I changed to solve it, and how to write and post the review.
2. Follow what it prints.

Don't change my code. I want feedback, not fixes. The only file to write is `.opencrafters-review.json`, and posting the review deletes it.

If the `opencrafters` command is missing or can't reach its server, tell me what it said and stop.
