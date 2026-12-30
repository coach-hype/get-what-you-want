# Set it up with your assistant

**What this is:** where to find the steps for the assistant you use.
**Why it exists:** each assistant has its own tools, and the core works the same with all of them.
**Benefits:** you read one short page, not five.
**How to use it:** find your row and open the setup page.
**One next step:** open the setup page in your row.

| Assistant | Set up | Page you can look at | Tested from start to finish |
|---|---|---|---|
| Claude Duet | [setup](claude/SETUP.md) | [page](claude/SPACE.md) | Not yet |
| Muse Bot | [setup](muse/SETUP.md) | [page](muse/SPACE.md) | Not yet |
| ChatGPT Dots | [setup](chatgpt/SETUP.md) | [your computer](other/SPACE.md) | Not yet |
| Grok Bot | [setup](grok/SETUP.md) | [your computer](other/SPACE.md) | Not yet |
| Any other assistant | [setup](SETUP.md) | [your computer](other/SPACE.md) | Not yet |

"Tested" means a person did all of this on a clean account: set it up, had a voice or typed check-in, lost the chat, and came back the next day. When you have done it, put the date in `tested_on` for that assistant in `ssot/config.example.json`, then run `python3 scripts/render_public.py`.

It was built first for voice assistants you can talk over. It also works by typing, one message at a time.
