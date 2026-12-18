#!/usr/bin/env python3
"""
Narkbot - narcs on failed programs.

Watches GitHub Actions workflow runs. If one fails, emails you
(and a second person) with what broke and a link to the run.

Runs anywhere Python 3 runs: GitHub Actions, your Chromebook, a server.

Setup (environment variables):
  GITHUB_TOKEN   token with actions:read on the repos you watch
  WATCH_REPOS    comma list, e.g. Jtack6769/Quote_challenge,Jtack6769/qcevent
  WATCH_OWNER    or just an owner, e.g. Jtack6769 - watches every repo
                 they own, however many there are
  SMTP_HOST      e.g. smtp.gmail.com
  SMTP_PORT      587 (default)
  SMTP_USER      the sending email address
  SMTP_PASS      app password for that address (never your real password)
  MAIL_TO        comma list of who gets narc'd to, e.g. you@mail.com,other@mail.com
  REPO_MAIL_TO   optional, more important program = more emails, per repo:
                 Jtack6769/Quote_challenge=you@mail.com,boss@mail.com;owner/repo=you@mail.com
                 Repos not listed here fall back to MAIL_TO.
  AUTO_RERUN     1 = repush the failed run (rerun failed jobs) before
                 emailing, and say so in the email. Needs actions:write.
                 Default 0 = just narc, touch nothing.
  POLL_SECONDS   0 = check once and exit (default). >0 = keep watching.
"""
import json
import os
import smtplib
import ssl
import sys
import time
import urllib.request
from email.message import EmailMessage

SEEN_FILE = os.environ.get("SEEN_FILE", ".narkbot_seen.json")


def env(name, default=""):
    return os.environ.get(name, default).strip()


def load_seen():
    try:
        with open(SEEN_FILE) as f:
            return set(json.load(f))
    except Exception:
        return set()


def save_seen(seen):
    with open(SEEN_FILE, "w") as f:
        json.dump(sorted(seen)[-500:], f)


def github_get(path, token):
    req = urllib.request.Request(
        "https://api.github.com" + path,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "narkbot",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def rerun_failed(repo, run_id, token):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/rerun-failed-jobs",
        data=b"",
        method="POST",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "narkbot",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status


def failed_runs(repo, token):
    data = github_get(f"/repos/{repo}/actions/runs?per_page=20&status=completed", token)
    return [r for r in data.get("workflow_runs", []) if r.get("conclusion") == "failure"]


def recipients_for(repo):
    # REPO_MAIL_TO: repo=email,email;repo2=email  (important repo, longer list)
    for part in env("REPO_MAIL_TO").split(";"):
        if "=" in part:
            name, emails = part.split("=", 1)
            if name.strip().lower() == repo.lower() and emails.strip():
                return emails.strip()
    return env("MAIL_TO")


def send_mail(subject, body, to):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = env("SMTP_USER")
    msg["To"] = to
    msg.set_content(body)
    host = env("SMTP_HOST", "smtp.gmail.com")
    port = int(env("SMTP_PORT", "587"))
    with smtplib.SMTP(host, port, timeout=30) as server:
        server.starttls(context=ssl.create_default_context())
        server.login(env("SMTP_USER"), env("SMTP_PASS"))
        server.send_message(msg)


def check_once(token, repos, seen):
    new_failures = 0
    for repo in repos:
        try:
            runs = failed_runs(repo, token)
        except Exception as e:
            print(f"narkbot: could not check {repo}: {e}", file=sys.stderr)
            continue
        for run in runs:
            key = f"{repo}:{run['id']}"
            if key in seen:
                continue
            seen.add(key)
            new_failures += 1
            rerun_note = ""
            if env("AUTO_RERUN") == "1":
                try:
                    rerun_failed(repo, run["id"], token)
                    rerun_note = "Action:   narkbot repushed it (reran the failed jobs)\n"
                except Exception as e:
                    rerun_note = f"Action:   narkbot tried to repush it, GitHub said no ({e})\n"
            subject = f"[narkbot] {repo} workflow FAILED: {run.get('name', 'workflow')}"
            body = (
                f"Narkbot report\n"
                f"--------------------\n"
                f"Repo:     {repo}\n"
                f"Workflow: {run.get('name')}\n"
                f"Branch:   {run.get('head_branch')}\n"
                f"Commit:   {run.get('head_sha', '')[:7]} "
                f"{(run.get('head_commit') or {}).get('message', '').splitlines()[0] if run.get('head_commit') else ''}\n"
                f"Who:      {(run.get('actor') or {}).get('login', '?')}\n"
                f"When:     {run.get('updated_at')}\n"
                f"Run:      {run.get('html_url')}\n"
                f"{rerun_note}"
            )
            print(subject)
            to = recipients_for(repo)
            if to and env("SMTP_USER"):
                send_mail(subject, body, to)
            else:
                print(body)
                print("(no MAIL_TO/SMTP_USER set, so no email sent)")
    return new_failures


def owner_repos(owner, token):
    repos, page = [], 1
    while True:
        batch = github_get(
            f"/users/{owner}/repos?per_page=100&page={page}&type=owner", token
        )
        if not batch:
            return repos
        repos += [r["full_name"] for r in batch if not r.get("archived")]
        page += 1


def main():
    token = env("GITHUB_TOKEN")
    repos = [r.strip() for r in env("WATCH_REPOS").split(",") if r.strip()]
    if env("WATCH_OWNER") and token:
        try:
            repos = sorted(set(repos) | set(owner_repos(env("WATCH_OWNER"), token)))
            print(f"narkbot: watching {len(repos)} repos")
        except Exception as e:
            print(f"narkbot: could not list owner repos: {e}", file=sys.stderr)
        return 2
    seen = load_seen()
    poll = int(env("POLL_SECONDS", "0"))
    while True:
        check_once(token, repos, seen)
        save_seen(seen)
        if poll <= 0:
            return 0
        time.sleep(poll)


if __name__ == "__main__":
    sys.exit(main())    
- name: Download a Build Artifact
  uses: actions/download-artifact@v8.0.2
  with:
    # Name of the artifact to download. If unspecified, all artifacts for the run are downloaded.
    name: # optional
    # IDs of the artifacts to download, comma-separated. Either inputs `artifact-ids` or `name` can be used, but not both.
    artifact-ids: # optional
          if not token or not repos:
        print("narkbot: set GITHUB_TOKEN and WATCH_REPOS or WATCH_OWNER first", file=sys.stderr)
        return 2
    # Destination path. Supports basic tilde expansion. Defaults to $GITHUB_WORKSPACE
    path: # optional
    # A glob pattern matching the artifacts that should be downloaded. Ignored if name is specified.
    pattern: # optional
    # When multiple artifacts are matched, this changes the behavior of the destination directories. If true, the downloaded artifacts will be in the same directory specified by path. If false, the downloaded artifacts will be extracted into individual named directories within the specified path.
    merge-multiple: # optional, default is false
    # The GitHub token used to authenticate with the GitHub API. This is required when downloading artifacts from a different repository or from a different workflow run. If this is not specified, the action will attempt to download artifacts from the current repository and the current workflow run.
    github-token: # optional
    # The repository owner and the repository name joined together by "/". If github-token is specified, this is the repository that artifacts will be downloaded from.
    repository: # optional, default is ${{ github.repository }}
    # The id of the workflow run where the desired download artifact was uploaded from. If github-token is specified, this is the run that artifacts will be downloaded from.
    run-id: # optional, default is ${{ github.run_id }}
    # If true, the downloaded artifact will not be automatically extracted/decompressed. This is useful when you want to handle the artifact as-is without extraction.
    skip-decompress: # optional, default is false
    # The behavior when a downloaded artifact's digest does not match the expected digest. Options: ignore, info, warn, error. Default is error which will fail the action.
    digest-mismatch: # optional, default is error    
