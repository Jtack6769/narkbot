# narkbot

A little narc for your GitHub programs.

He watches every repository you own. When a workflow fails, he
emails you what broke, where it broke, who pushed it, and a link
straight to the failed run. He never narcs twice about the same
failure.

## The idea

GitHub will email you when something fails, if you go check the
box. narkbot goes further:

- **More important program, more emails.** Give a big repo a longer
  list and everybody on it gets hit. A small repo gets one or two.
- **He can repush the failure.** Flip one switch and he reruns the
  failed jobs first, then emails everybody saying it failed and
  that he already repushed it.
- **He watches everything.** Point him at your GitHub name and he
  finds every repo you own himself. Thirty repos, no list to keep
  up.

## Get your own

1. Click **Use this template** on the narkbot repo and create your
   own repo named `narkbot`. Everything copies in ready to commit.
2. In your new repo, go to **Settings > Secrets and variables >
   Actions** and add:
   - `NARKBOT_TOKEN` - a GitHub token that can read Actions on your
     repos (give it write if you want the repush switch)
   - `SMTP_USER` - the email address he sends from
   - `SMTP_PASS` - an app password for that address, never your
     real password
   - `MAIL_TO` - the emails that get hit, comma separated
3. In `.github/workflows/narkbot.yml`, change `WATCH_OWNER` to your
   GitHub name.
4. Go to the **Actions** tab, pick **Narkbot**, and click **Run
   workflow** to test him. After that he checks every 15 minutes.

That is all you have to put in: the emails that get hit.

## Add-ons

- **Tiered email lists:** add a secret `REPO_MAIL_TO` like
  `you/big-repo=you@mail.com,boss@mail.com;you/small-repo=you@mail.com`.
  Repos not listed fall back to `MAIL_TO`.
- **Repush the failure:** set `AUTO_RERUN: "1"` in the workflow
  file. Off by default - he only narcs until you tell him to touch
  things.
- **Watch specific repos only:** replace `WATCH_OWNER` with
  `WATCH_REPOS: you/repo1,you/repo2`.
- **Run him anywhere:** he is one Python file with nothing to
  install. `python3 narkbot.py` with the same settings as
  environment variables, on a Chromebook, a server, wherever.
  `POLL_SECONDS=900` keeps him watching.

## What he will not do

He only emails the addresses you put in. He does not go find
anybody's other emails, and he touches nothing unless you flip the
repush switch yourself.

## Why

Big things come from small things. One small bot, watching
everything, so a failure never sits quiet.
